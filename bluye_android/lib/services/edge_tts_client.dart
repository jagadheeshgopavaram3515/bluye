import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data' show BytesBuilder;

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'edge_tts_drm.dart';

/// Direct Edge-TTS WebSocket synthesizer + audio playback matching
/// `backend/assistant/tts/engine.py` voices and script auto-detection:
/// - Telugu -> `te-IN-MohanNeural`
/// - Hindi (Devanagari) -> `hi-IN-MadhurNeural`
/// - Tamil -> `ta-IN-PallaviNeural`
/// - English / Romanised -> `en-GB-ThomasNeural`
///
/// Uses `EdgeTtsDrm.generateSecMsGecV2()` (`Sec-MS-GEC-Version: 2-143.0.3650.75`)
/// and writes MP3 bytes to a temporary file for reliable Android MediaPlayer/
/// ExoPlayer decoding + AudioFocus playback.
class EdgeTtsClient {
  EdgeTtsClient({
    AudioPlayer? audioPlayer,
    http.Client? httpClient,
    this.enableAudioPlayback = true,
    this.skipNetworkSynthesis = false,
  })  : _player = audioPlayer,
        _http = httpClient ?? http.Client();

  static const String voiceEn = 'en-GB-ThomasNeural';
  static const String voiceHi = 'hi-IN-MadhurNeural';
  static const String voiceTe = 'te-IN-MohanNeural';
  static const String voiceTa = 'ta-IN-PallaviNeural';

  final AudioPlayer? _player;
  AudioPlayer? _ownedPlayer;
  final http.Client _http;
  final bool enableAudioPlayback;
  final bool skipNetworkSynthesis;

  bool _speaking = false;
  int _speakToken = 0;
  String? _lastError;
  File? _lastTempFile;

  bool get isSpeaking => _speaking;
  String? get lastError => _lastError;

  Future<AudioPlayer> _getPlayer() async {
    final p = _player ?? (_ownedPlayer ??= AudioPlayer());
    await p.setAudioContext(
      AudioContext(
        android: const AudioContextAndroid(
          isSpeakerphoneOn: false,
          stayAwake: false,
          contentType: AndroidContentType.speech,
          usageType: AndroidUsageType.assistant,
          audioFocus: AndroidAudioFocus.gainTransientMayDuck,
        ),
      ),
    );
    await p.setReleaseMode(ReleaseMode.stop);
    await p.setVolume(1.0);
    return p;
  }

  static String detectVoice(String text) {
    for (final rune in text.runes) {
      if (rune >= 0x0C00 && rune <= 0x0C7F) return voiceTe;
      if (rune >= 0x0B80 && rune <= 0x0BFF) return voiceTa;
      if (rune >= 0x0900 && rune <= 0x097F) return voiceHi;
    }
    return voiceEn;
  }

  static ({String rate, String pitch}) styleForEmotion(String emotion) {
    return switch (emotion) {
      'happy' || 'laughing' => (rate: '+6%', pitch: '+4Hz'),
      'curious' => (rate: '+3%', pitch: '+2Hz'),
      'serious' || 'sad' => (rate: '-4%', pitch: '-2Hz'),
      'anger' || 'excited' => (rate: '+8%', pitch: '+4Hz'),
      _ => (rate: '+0%', pitch: '+0Hz'),
    };
  }

  /// Speak [text] using Edge-TTS and return `true` if audio played cleanly.
  Future<bool> speak(
    String text, {
    String emotion = 'Talking',
    String? fastApiBridgeUrl,
  }) async {
    final clean = text.trim();
    if (clean.isEmpty) return false;
    final token = ++_speakToken;
    _lastError = null;

    await stop();
    _speaking = true;

    try {
      if (skipNetworkSynthesis) {
        _speaking = false;
        return enableAudioPlayback;
      }

      Uint8List? mp3 = await synthesizeMp3(clean, emotion: emotion);
      if ((mp3 == null || mp3.isEmpty) &&
          fastApiBridgeUrl != null &&
          fastApiBridgeUrl.trim().isNotEmpty) {
        mp3 = await _synthesizeFastApi(clean, fastApiBridgeUrl.trim(), emotion);
      }

      if (token != _speakToken || mp3 == null || mp3.isEmpty) {
        _speaking = false;
        debugPrint('[BLUYE_TTS] synthesis returned empty (${_lastError ?? "unknown"})');
        return false;
      }
      if (!enableAudioPlayback) {
        _speaking = false;
        return true;
      }

      final tempFile = File(
        '${Directory.systemTemp.path}${Platform.pathSeparator}bluye_tts_$token.mp3',
      );
      await tempFile.writeAsBytes(mp3, flush: true);
      final prevTemp = _lastTempFile;
      _lastTempFile = tempFile;
      if (prevTemp != null && prevTemp.path != tempFile.path) {
        unawaited(prevTemp.delete().catchError((_) => prevTemp));
      }

      final player = await _getPlayer();
      final completer = Completer<void>();
      late final StreamSubscription<void> sub;
      sub = player.onPlayerComplete.listen((_) {
        if (!completer.isCompleted) completer.complete();
      });

      try {
        await player.play(DeviceFileSource(tempFile.path));
        await completer.future.timeout(
          const Duration(seconds: 30),
          onTimeout: () {},
        );
      } finally {
        await sub.cancel();
      }
      _speaking = false;
      return token == _speakToken;
    } catch (exc) {
      _lastError = exc.toString();
      _speaking = false;
      debugPrint('[BLUYE_TTS] playback failed: $exc');
      return false;
    }
  }

  Future<void> stop() async {
    _speaking = false;
    try {
      await _player?.stop();
      await _ownedPlayer?.stop();
    } catch (_) {
      // Ignore stop errors.
    }
  }

  Future<Uint8List?> synthesizeMp3(
    String text, {
    String emotion = 'Talking',
  }) async {
    for (var attempt = 0; attempt < 2; attempt++) {
      final res = await _synthesizeAttempt(text, emotion: emotion);
      if (res != null) return res;
      if (attempt == 0 &&
          (_lastError?.contains('403') ?? false)) {
        final synced = await _syncServerClockSkew();
        if (synced) continue;
      }
      break;
    }
    return null;
  }

  Future<bool> _syncServerClockSkew() async {
    final client = HttpClient();
    try {
      final req = await client
          .getUrl(
            Uri.parse(
              'https://speech.platform.bing.com/consumer/speech/synthesize/readaloud/edge/v1',
            ),
          )
          .timeout(const Duration(seconds: 6));
      final resp = await req.close().timeout(const Duration(seconds: 6));
      await resp.drain<void>();
      final dateStr = resp.headers.value(HttpHeaders.dateHeader);
      if (dateStr == null || dateStr.isEmpty) return false;
      final serverUtc = HttpDate.parse(dateStr).toUtc();
      final localUtc = DateTime.now().toUtc();
      EdgeTtsDrm.clockSkewSeconds =
          serverUtc.difference(localUtc).inSeconds;
      debugPrint(
        '[BLUYE_TTS] Adjusted Edge clock skew: ${EdgeTtsDrm.clockSkewSeconds}s',
      );
      return true;
    } catch (exc) {
      debugPrint('[BLUYE_TTS] Clock skew sync failed: $exc');
      return false;
    } finally {
      client.close(force: true);
    }
  }

  Future<Uint8List?> _synthesizeAttempt(
    String text, {
    required String emotion,
  }) async {
    final voice = detectVoice(text);
    final style = styleForEmotion(emotion);
    final connId = _randomHex(32);
    final secMsGec = EdgeTtsDrm.generateSecMsGecV2();
    final muid = _randomHex(32).toUpperCase();
    WebSocket? ws;
    try {
      ws = await _connectEdgeWebSocket(
        connId: connId,
        secMsGec: secMsGec,
        muid: muid,
      );

      final timestamp = _edgeTimestamp();
      ws.add(
        'X-Timestamp:$timestamp\r\n'
        'Content-Type:application/json; charset=utf-8\r\n'
        'Path:speech.config\r\n\r\n'
        '{"context":{"synthesis":{"audio":{"metadataoptions":'
        '{"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"false"},'
        '"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n',
      );

      final reqId = _randomHex(32);
      final escaped = _escapeXml(text);
      final ssml =
          "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='en-US'>"
          "<voice name='$voice'>"
          "<prosody pitch='${style.pitch}' rate='${style.rate}' volume='+0%'>"
          '$escaped'
          '</prosody></voice></speak>';

      ws.add(
        'X-RequestId:$reqId\r\n'
        'Content-Type:application/ssml+xml\r\n'
        'X-Timestamp:${timestamp}Z\r\n'
        'Path:ssml\r\n\r\n'
        '$ssml',
      );

      final audioBuf = BytesBuilder(copy: false);
      final done = Completer<void>();

      ws.listen(
        (dynamic data) {
          if (data is String) {
            if (data.contains('Path:turn.end')) {
              if (!done.isCompleted) done.complete();
            }
          } else if (data is List<int>) {
            final bytes = data is Uint8List ? data : Uint8List.fromList(data);
            if (bytes.length >= 2) {
              final headerLen = (bytes[0] << 8) | bytes[1];
              final bodyStart = 2 + headerLen;
              if (bodyStart < bytes.length) {
                final headerStr = utf8.decode(
                  bytes.sublist(2, bodyStart),
                  allowMalformed: true,
                );
                if (headerStr.contains('Path:audio')) {
                  audioBuf.add(bytes.sublist(bodyStart));
                }
              }
            }
          }
        },
        onDone: () {
          if (!done.isCompleted) done.complete();
        },
        onError: (Object err) {
          _lastError = err.toString();
          if (!done.isCompleted) done.complete();
        },
      );

      await done.future.timeout(
        const Duration(seconds: 12),
        onTimeout: () {},
      );
      final result = audioBuf.takeBytes();
      if (result.isEmpty) {
        _lastError ??= 'Edge-TTS returned 0 audio bytes';
        return null;
      }
      return result;
    } catch (exc) {
      _lastError = 'Edge-TTS WebSocket error: $exc';
      debugPrint('[BLUYE_TTS] $_lastError');
      return null;
    } finally {
      await ws?.close();
    }
  }

  Future<Uint8List?> _synthesizeFastApi(
    String text,
    String baseUrl,
    String emotion,
  ) async {
    try {
      final cleanBase = baseUrl.endsWith('/')
          ? baseUrl.substring(0, baseUrl.length - 1)
          : baseUrl;
      final resp = await _http
          .post(
            Uri.parse('$cleanBase/tts'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'text': text, 'emotion': emotion}),
          )
          .timeout(const Duration(seconds: 10));
      if (resp.statusCode == 200 && resp.bodyBytes.isNotEmpty) {
        return resp.bodyBytes;
      }
      _lastError = 'FastAPI /tts HTTP ${resp.statusCode}';
    } catch (exc) {
      _lastError = 'FastAPI /tts error: $exc';
    }
    return null;
  }

  static String _edgeTimestamp() {
    final now = DateTime.now().toUtc();
    const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    const months = [
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'May',
      'Jun',
      'Jul',
      'Aug',
      'Sep',
      'Oct',
      'Nov',
      'Dec',
    ];
    final wd = weekdays[now.weekday - 1];
    final mo = months[now.month - 1];
    final d = now.day.toString().padLeft(2, '0');
    final h = now.hour.toString().padLeft(2, '0');
    final m = now.minute.toString().padLeft(2, '0');
    final s = now.second.toString().padLeft(2, '0');
    return '$wd $mo $d ${now.year} $h:$m:$s GMT+0000 (Coordinated Universal Time)';
  }

  static String _escapeXml(String raw) {
    return raw
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&apos;');
  }

  static String _randomHex(int len) {
    final rng = math.Random.secure();
    const hex = '0123456789abcdef';
    return List.generate(len, (_) => hex[rng.nextInt(16)]).join();
  }

  /// Performs a Title-Case HTTP/1.1 WebSocket upgrade over [SecureSocket] so
  /// Microsoft Edge ReadAloud's frontdoor does not reject lowercase `dart:io`
  /// headers with HTTP 403.
  Future<WebSocket> _connectEdgeWebSocket({
    required String connId,
    required String secMsGec,
    required String muid,
  }) async {
    final socket = await SecureSocket.connect(
      'speech.platform.bing.com',
      443,
      timeout: const Duration(seconds: 8),
    );
    final wsKey = base64Encode(
      List<int>.generate(16, (_) => math.Random.secure().nextInt(256)),
    );
    final pathAndQuery =
        '/consumer/speech/synthesize/readaloud/edge/v1'
        '?TrustedClientToken=${EdgeTtsDrm.trustedClientToken}'
        '&ConnectionId=$connId'
        '&Sec-MS-GEC=$secMsGec'
        '&Sec-MS-GEC-Version=${EdgeTtsDrm.secMsGecVersion}';
    final req = 'GET $pathAndQuery HTTP/1.1\r\n'
        'Host: speech.platform.bing.com\r\n'
        'Upgrade: websocket\r\n'
        'Connection: Upgrade\r\n'
        'Sec-WebSocket-Key: $wsKey\r\n'
        'Sec-WebSocket-Version: 13\r\n'
        'Pragma: no-cache\r\n'
        'Cache-Control: no-cache\r\n'
        'Origin: chrome-extension://jdiccldimpdaibmpdkjnbmckianbfold\r\n'
        'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
        '(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0\r\n'
        'Accept-Language: en-US,en;q=0.9\r\n'
        'Cookie: muid=$muid;\r\n\r\n';
    socket.write(req);
    await socket.flush();

    // Listen ONCE on the SecureSocket: buffer until \r\n\r\n, then forward
    // all remaining WebSocket frame bytes into _BufferedSocket's controller.
    final headerBuf = <int>[];
    var headersDone = false;
    final headerCompleter = Completer<String>();
    final controller = StreamController<Uint8List>();

    socket.listen(
      (chunk) {
        if (headersDone) {
          if (!controller.isClosed) controller.add(chunk);
          return;
        }
        headerBuf.addAll(chunk);
        final str = utf8.decode(headerBuf, allowMalformed: true);
        final idx = str.indexOf('\r\n\r\n');
        if (idx != -1) {
          headersDone = true;
          final bodyStart = idx + 4;
          if (bodyStart < headerBuf.length) {
            controller.add(Uint8List.fromList(headerBuf.sublist(bodyStart)));
          }
          if (!headerCompleter.isCompleted) {
            headerCompleter.complete(str.substring(0, idx));
          }
        }
      },
      onError: (Object e, StackTrace st) {
        if (!headerCompleter.isCompleted) headerCompleter.completeError(e, st);
        if (!controller.isClosed) controller.addError(e, st);
      },
      onDone: () {
        if (!headerCompleter.isCompleted) {
          headerCompleter.complete(utf8.decode(headerBuf, allowMalformed: true));
        }
        if (!controller.isClosed) controller.close();
      },
    );

    final rawHeaders = await headerCompleter.future.timeout(
      const Duration(seconds: 8),
    );
    final statusLine = rawHeaders.split('\r\n').first;
    if (!statusLine.contains('101')) {
      await controller.close();
      await socket.close();
      throw WebSocketException('Edge-TTS upgrade failed: $statusLine');
    }
    return WebSocket.fromUpgradedSocket(
      _BufferedSocket(socket, controller),
      serverSide: false,
    );
  }

  void dispose() {
    unawaited(stop());
    _ownedPlayer?.dispose();
    if (_lastTempFile != null) {
      unawaited(_lastTempFile!.delete().catchError((_) => _lastTempFile!));
    }
  }
}

class _BufferedSocket extends Stream<Uint8List> implements Socket {
  _BufferedSocket(this._inner, this._controller);

  final SecureSocket _inner;
  final StreamController<Uint8List> _controller;

  @override
  StreamSubscription<Uint8List> listen(
    void Function(Uint8List event)? onData, {
    Function? onError,
    void Function()? onDone,
    bool? cancelOnError,
  }) {
    return _controller.stream.listen(
      onData,
      onError: onError,
      onDone: onDone,
      cancelOnError: cancelOnError,
    );
  }

  @override
  Encoding get encoding => _inner.encoding;
  @override
  set encoding(Encoding value) => _inner.encoding = value;
  @override
  void add(List<int> data) => _inner.add(data);
  @override
  void addError(Object error, [StackTrace? stackTrace]) =>
      _inner.addError(error, stackTrace);
  @override
  Future addStream(Stream<List<int>> stream) => _inner.addStream(stream);
  @override
  Future close() => _inner.close();
  @override
  void destroy() => _inner.destroy();
  @override
  Future get done => _inner.done;
  @override
  Future flush() => _inner.flush();
  @override
  InternetAddress get address => _inner.address;
  @override
  int get port => _inner.port;
  @override
  InternetAddress get remoteAddress => _inner.remoteAddress;
  @override
  int get remotePort => _inner.remotePort;
  @override
  bool setOption(SocketOption option, bool enabled) =>
      _inner.setOption(option, enabled);
  @override
  Uint8List getRawOption(RawSocketOption option) => _inner.getRawOption(option);
  @override
  void setRawOption(RawSocketOption option) => _inner.setRawOption(option);
  @override
  void write(Object? object) => _inner.write(object);
  @override
  void writeAll(Iterable objects, [String separator = '']) =>
      _inner.writeAll(objects, separator);
  @override
  void writeCharCode(int charCode) => _inner.writeCharCode(charCode);
  @override
  void writeln([Object? object = '']) => _inner.writeln(object);
}

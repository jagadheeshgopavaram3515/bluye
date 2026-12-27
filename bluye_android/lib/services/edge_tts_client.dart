import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';
import 'package:crypto/crypto.dart';
import 'package:http/http.dart' as http;

/// Direct Edge-TTS WebSocket synthesizer + audio playback matching
/// `backend/assistant/tts/engine.py` voices and script auto-detection:
/// - Telugu -> `te-IN-MohanNeural`
/// - Hindi (Devanagari) -> `hi-IN-MadhurNeural`
/// - Tamil -> `ta-IN-PallaviNeural`
/// - English / Romanised -> `en-GB-RyanNeural` (or `en-GB-ThomasNeural`)
///
/// Falls back to an optional configured FastAPI `/tts` endpoint if Edge
/// WebSocket is blocked on a restricted network.
class EdgeTtsClient {
  EdgeTtsClient({
    AudioPlayer? audioPlayer,
    http.Client? httpClient,
    this.enableAudioPlayback = true,
    this.skipNetworkSynthesis = false,
  })  : _player = audioPlayer,
        _http = httpClient ?? http.Client();

  static const String _trustedClientToken = '6A5AA1D4EAFF4E9FB37E23D68491D6F4';
  static const String _chromiumFullVersion = '130.0.2849.68';
  static const String _secMsGecVersion = '1-$_chromiumFullVersion';
  static const int _winEpochOffsetS = 11644473600;

  static const String voiceEn = 'en-GB-RyanNeural';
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

  bool get isSpeaking => _speaking;

  AudioPlayer _getPlayer() {
    if (_player != null) return _player;
    return _ownedPlayer ??= AudioPlayer();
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

    await stop();
    _speaking = true;

    try {
      if (skipNetworkSynthesis) {
        _speaking = false;
        return enableAudioPlayback;
      }
      Uint8List? mp3 = await _synthesizeEdgeWs(clean, emotion: emotion);
      if ((mp3 == null || mp3.isEmpty) &&
          fastApiBridgeUrl != null &&
          fastApiBridgeUrl.trim().isNotEmpty) {
        mp3 = await _synthesizeFastApi(clean, fastApiBridgeUrl.trim(), emotion);
      }
      if (token != _speakToken || mp3 == null || mp3.isEmpty) {
        _speaking = false;
        return false;
      }
      if (!enableAudioPlayback) {
        _speaking = false;
        return true;
      }

      final player = _getPlayer();
      final completer = Completer<void>();
      late final StreamSubscription<void> sub;
      sub = player.onPlayerComplete.listen((_) {
        if (!completer.isCompleted) completer.complete();
      });

      try {
        await player.play(BytesSource(mp3, mimeType: 'audio/mpeg'));
        await completer.future.timeout(
          const Duration(seconds: 30),
          onTimeout: () {},
        );
      } finally {
        await sub.cancel();
      }
      _speaking = false;
      return token == _speakToken;
    } catch (_) {
      _speaking = false;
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

  Future<Uint8List?> _synthesizeEdgeWs(
    String text, {
    required String emotion,
  }) async {
    final voice = detectVoice(text);
    final style = styleForEmotion(emotion);
    final connId = _randomHex(32);
    final secMsGec = _generateSecMsGec();
    final url =
        'wss://speech.platform.bing.com/consumer/speech/synthesize/readaloud/edge/v1'
        '?TrustedClientToken=$_trustedClientToken'
        '&ConnectionId=$connId'
        '&Sec-MS-GEC=$secMsGec'
        '&Sec-MS-GEC-Version=$_secMsGecVersion';

    WebSocket? ws;
    try {
      ws = await WebSocket.connect(
        url,
        headers: {
          'Origin': 'chrome-extension://jdiccldimpdaibmpdkjnbmckianbfold',
          'User-Agent':
              'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0',
        },
      ).timeout(const Duration(seconds: 8));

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
        onError: (_) {
          if (!done.isCompleted) done.complete();
        },
      );

      await done.future.timeout(
        const Duration(seconds: 12),
        onTimeout: () {},
      );
      final result = audioBuf.takeBytes();
      return result.isNotEmpty ? result : null;
    } catch (_) {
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
    } catch (_) {
      // Ignore bridge error.
    }
    return null;
  }

  static String _generateSecMsGec() {
    final unixSeconds = DateTime.now().toUtc().millisecondsSinceEpoch ~/ 1000;
    var ticks = unixSeconds + _winEpochOffsetS;
    ticks -= ticks % 300;
    final ticks100ns = ticks * 10000000;
    final input = '$ticks100ns$_trustedClientToken';
    return sha256.convert(utf8.encode(input)).toString().toUpperCase();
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

  void dispose() {
    unawaited(stop());
    _ownedPlayer?.dispose();
  }
}

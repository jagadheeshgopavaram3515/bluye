import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data' show BytesBuilder;

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;

import 'dragon_dialogue.dart';
import 'edge_tts_drm.dart';

/// Direct Edge-TTS WebSocket synthesizer + audio playback matching
/// `backend/.env` + `backend/assistant/tts/engine.py` voices and styles:
/// - Telugu -> `te-IN-MohanNeural` (rate `-10%`, pitch `+3Hz`)
/// - Hindi (Devanagari) -> `hi-IN-SwaraNeural`
/// - Tamil -> `ta-IN-PallaviNeural`
/// - English / Romanised -> `en-US-AndrewNeural`
///
/// Uses `EdgeTtsDrm.generateSecMsGecV2()` (`Sec-MS-GEC-Version: 2-143.0.3650.75`)
/// and writes MP3 bytes to a temporary file for reliable Android MediaPlayer/
/// ExoPlayer decoding + AudioFocus playback.
class EdgeTtsClient {
  EdgeTtsClient({
    AudioPlayer? audioPlayer,
    http.Client? httpClient,
    MethodChannel? streamMethodChannel,
    EventChannel? streamEventChannel,
    this.enableAudioPlayback = true,
    this.skipNetworkSynthesis = false,
    this.enableStreamingPlayback = true,
  })  : _player = audioPlayer,
        _http = httpClient ?? http.Client(),
        _streamMethod =
            streamMethodChannel ?? const MethodChannel('bluye/tts_stream'),
        _streamEvents =
            streamEventChannel ?? const EventChannel('bluye/tts_stream_events');

  static const String voiceEn = 'en-US-AndrewNeural';
  static const String voiceHi = 'hi-IN-SwaraNeural';
  static const String voiceTe = 'te-IN-MohanNeural';
  static const String voiceTa = 'ta-IN-PallaviNeural';
  static const String teluguRate = '-10%';
  static const String teluguPitch = '+3Hz';

  final AudioPlayer? _player;
  AudioPlayer? _ownedPlayer;
  final http.Client _http;
  final MethodChannel _streamMethod;
  final EventChannel _streamEvents;
  final bool enableAudioPlayback;
  final bool skipNetworkSynthesis;
  final bool enableStreamingPlayback;

  bool _speaking = false;
  int _speakToken = 0;
  String? _lastError;
  int _lastAudioBytes = 0;
  File? _lastTempFile;
  WebSocket? _activeWs;
  VoidCallback? _cancelActiveStreamWait;
  bool _nativeStreamActive = false;
  int _lastWsConnectMs = 0;
  int _lastFirstChunkMs = 0;
  int _lastFirstAudibleMs = 0;
  int _lastSynthTotalMs = 0;
  int _lastPlaybackTotalMs = 0;
  bool _lastUsedStreaming = false;

  bool get isSpeaking => _speaking;
  String? get lastError => _lastError;
  int get lastAudioBytes => _lastAudioBytes;
  int get lastWsConnectMs => _lastWsConnectMs;
  int get lastFirstChunkMs => _lastFirstChunkMs;
  int get lastFirstAudibleMs => _lastFirstAudibleMs;
  int get lastSynthTotalMs => _lastSynthTotalMs;
  int get lastPlaybackTotalMs => _lastPlaybackTotalMs;
  bool get lastUsedStreaming => _lastUsedStreaming;

  Future<AudioPlayer> _getPlayer() async {
    final p = _player ?? (_ownedPlayer ??= AudioPlayer());
    await p.setAudioContext(
      AudioContext(
        android: const AudioContextAndroid(
          isSpeakerphoneOn: false,
          stayAwake: false,
          contentType: AndroidContentType.speech,
          usageType: AndroidUsageType.assistant,
          audioFocus: AndroidAudioFocus.gainTransient,
        ),
      ),
    );
    await p.setReleaseMode(ReleaseMode.stop);
    await p.setVolume(1.0);
    return p;
  }

  static String detectVoice(String text, {String? preferredLanguage}) {
    final lang = DragonDialogue.detectLanguage(
      text,
      fallback: preferredLanguage ?? 'en',
    );
    return switch (lang) {
      'te' => voiceTe,
      'ta' => voiceTa,
      'hi' => voiceHi,
      _ => voiceEn,
    };
  }

  static ({String rate, String pitch}) styleFor(String voice, String emotion) {
    if (voice == voiceTe) {
      return (rate: teluguRate, pitch: teluguPitch);
    }
    return styleForEmotion(emotion);
  }
  /// Strips markdown `*` stage-direction markers matching `engine.py`.
  static String preprocessText(String text) => text.replaceAll('*', '').trim();

  static ({String rate, String pitch}) styleForEmotion(String emotion) {
    return switch (emotion) {
      'happy' || 'laughing' => (rate: '+6%', pitch: '+4Hz'),
      'curious' => (rate: '+3%', pitch: '+2Hz'),
      'serious' || 'sad' => (rate: '-4%', pitch: '-2Hz'),
      'excited' || 'anger' => (rate: '+10%', pitch: '+6Hz'),
      'empathetic' => (rate: '-6%', pitch: '-4Hz'),
      _ => (rate: '+0%', pitch: '+0Hz'),
    };
  }

  /// Pre-connects and upgrades a live Edge ReadAloud WebSocket while Gemini
  /// runs so synthesis sends SSML with ~0 ms connection/handshake latency.
  WebSocket? _warmWs;
  DateTime? _warmWsAt;
  Future<void>? _warmingFuture;

  Future<void> warmUp() async {
    if (skipNetworkSynthesis) return;
    if (_warmWs != null &&
        _warmWs!.readyState == WebSocket.open &&
        _warmWsAt != null &&
        DateTime.now().difference(_warmWsAt!) < const Duration(seconds: 18)) {
      return;
    }
    if (_warmingFuture != null) return _warmingFuture!;
    _warmingFuture = () async {
      try {
        await _warmWs?.close().catchError((_) {});
        _warmWs = null;
        _warmWsAt = null;
        _warmWs = await _openFreshEdgeWebSocket(
          connId: _randomHex(32),
          secMsGec: EdgeTtsDrm.generateSecMsGecV2(),
          muid: _randomHex(32).toUpperCase(),
        );
        _warmWsAt = DateTime.now();
      } catch (_) {
        _warmWs = null;
        _warmWsAt = null;
      } finally {
        _warmingFuture = null;
      }
    }();
    return _warmingFuture!;
  }

  /// Speak [text] using Edge-TTS and return `true` if audio played cleanly.
  /// [onPlaybackStart] fires only when valid audio is ready to play.
  Future<bool> speak(
    String text, {
    String emotion = 'Talking',
    String? preferredLanguage,
    String? fastApiBridgeUrl,
    VoidCallback? onPlaybackStart,
  }) async {
    final clean = preprocessText(text);
    if (clean.isEmpty) return false;
    final token = ++_speakToken;
    await _stopActivePlaybackOnly();
    if (token != _speakToken) return false;
    _lastError = null;
    _lastAudioBytes = 0;
    _lastWsConnectMs = 0;
    _lastFirstChunkMs = 0;
    _lastFirstAudibleMs = 0;
    _lastSynthTotalMs = 0;
    _lastPlaybackTotalMs = 0;
    _lastUsedStreaming = false;
    _speaking = true;

    try {
      if (skipNetworkSynthesis) {
        if (enableAudioPlayback) {
          onPlaybackStart?.call();
        }
        _speaking = false;
        return enableAudioPlayback;
      }

      if (enableAudioPlayback && enableStreamingPlayback) {
        final streamOutcome = await _speakStreaming(
          clean,
          emotion: emotion,
          preferredLanguage: preferredLanguage,
          token: token,
          onPlaybackStart: onPlaybackStart,
        );
        if (streamOutcome == _StreamSpeakOutcome.played) {
          _speaking = false;
          return token == _speakToken;
        }
        if (streamOutcome == _StreamSpeakOutcome.cancelled) {
          _speaking = false;
          return false;
        }
        // Else: native stream unsupported or failed before playback -> fall back below.
      }

      Uint8List? mp3 = await synthesizeMp3(
        clean,
        emotion: emotion,
        preferredLanguage: preferredLanguage,
      );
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
      _lastAudioBytes = mp3.length;
      if (!enableAudioPlayback) {
        onPlaybackStart?.call();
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
        onPlaybackStart?.call();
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

  Future<_StreamSpeakOutcome> _speakStreaming(
    String text, {
    required String emotion,
    String? preferredLanguage,
    required int token,
    VoidCallback? onPlaybackStart,
  }) async {
    for (var attempt = 0; attempt < 2; attempt++) {
      if (token != _speakToken) return _StreamSpeakOutcome.cancelled;
      final res = await _speakStreamingAttempt(
        text,
        emotion: emotion,
        preferredLanguage: preferredLanguage,
        token: token,
        onPlaybackStart: onPlaybackStart,
      );
      if (res != _StreamSpeakOutcome.retryClockSkew) {
        return res;
      }
      final synced = await _syncServerClockSkew();
      if (!synced) return _StreamSpeakOutcome.fallback;
    }
    return _StreamSpeakOutcome.fallback;
  }

  Future<_StreamSpeakOutcome> _speakStreamingAttempt(
    String text, {
    required String emotion,
    String? preferredLanguage,
    required int token,
    VoidCallback? onPlaybackStart,
  }) async {
    final voice = detectVoice(text, preferredLanguage: preferredLanguage);
    final style = styleFor(voice, emotion);
    final totalSw = Stopwatch()..start();

    bool nativeStarted = false;
    StreamSubscription<dynamic>? streamSub;
    final playbackDone = Completer<bool>();
    var firstAudibleFired = false;

    try {
      final started = await _streamMethod.invokeMethod<bool>('startStream', {
        'streamId': token,
        'prebufferBytes': 720,
      });
      if (started != true) return _StreamSpeakOutcome.fallback;
      nativeStarted = true;
      _nativeStreamActive = true;
    } on MissingPluginException {
      return _StreamSpeakOutcome.fallback;
    } on FlutterError {
      return _StreamSpeakOutcome.fallback;
    } catch (_) {
      return _StreamSpeakOutcome.fallback;
    }

    streamSub = _streamEvents.receiveBroadcastStream().listen(
      (dynamic raw) {
        if (raw is! Map) return;
        final id = (raw['streamId'] as num?)?.toInt();
        if (id != token) return;
        final type = raw['type']?.toString();
        if (type == 'first_audible') {
          if (!firstAudibleFired && token == _speakToken) {
            firstAudibleFired = true;
            _lastFirstAudibleMs = totalSw.elapsedMilliseconds;
            debugPrint(
              '[BLUYE_TTS_STREAM] first_audible ws_connect_ms=$_lastWsConnectMs '
              'first_chunk_ms=$_lastFirstChunkMs first_audible_ms=$_lastFirstAudibleMs '
              'voice=$voice',
            );
            onPlaybackStart?.call();
          }
        } else if (type == 'playback_complete') {
          if (!playbackDone.isCompleted) playbackDone.complete(true);
        } else if (type == 'stream_error') {
          _lastError = raw['message']?.toString() ?? 'Native TTS stream error';
          if (!playbackDone.isCompleted) playbackDone.complete(false);
        }
      },
      onError: (Object err) {
        _lastError = err.toString();
        if (!playbackDone.isCompleted) playbackDone.complete(false);
      },
    );

    WebSocket? ws;
    var receivedBytes = 0;
    var firstChunkLogged = false;
    try {
      final connSw = Stopwatch()..start();
      ws = await _connectEdgeWebSocket(
        connId: _randomHex(32),
        secMsGec: EdgeTtsDrm.generateSecMsGecV2(),
        muid: _randomHex(32).toUpperCase(),
      );
      connSw.stop();
      _lastWsConnectMs = connSw.elapsedMilliseconds;
      _activeWs = ws;

      if (token != _speakToken) {
        return _StreamSpeakOutcome.cancelled;
      }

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

      final wsDone = Completer<void>();
      ws.listen(
        (dynamic data) {
          if (token != _speakToken) {
            if (!wsDone.isCompleted) wsDone.complete();
            return;
          }
          if (data is String) {
            if (data.contains('Path:turn.end')) {
              if (!wsDone.isCompleted) wsDone.complete();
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
                  final audioChunk = bytes.sublist(bodyStart);
                  if (audioChunk.isNotEmpty) {
                    if (!firstChunkLogged) {
                      firstChunkLogged = true;
                      _lastFirstChunkMs = totalSw.elapsedMilliseconds;
                    }
                    receivedBytes += audioChunk.length;
                    _lastAudioBytes = receivedBytes;
                    unawaited(
                      _streamMethod
                          .invokeMethod<bool>('feedChunk', {
                            'streamId': token,
                            'chunk': audioChunk,
                          })
                          .catchError((_) => false),
                    );
                  }
                }
              }
            }
          }
        },
        onDone: () {
          if (!wsDone.isCompleted) wsDone.complete();
        },
        onError: (Object err) {
          _lastError = err.toString();
          if (!wsDone.isCompleted) wsDone.complete();
        },
      );

      await wsDone.future.timeout(const Duration(seconds: 12), onTimeout: () {});
      _lastSynthTotalMs = totalSw.elapsedMilliseconds;

      if (token != _speakToken) {
        return _StreamSpeakOutcome.cancelled;
      }

      if (receivedBytes == 0) {
        unawaited(
          _streamMethod
              .invokeMethod<void>('stopStream', {'streamId': token})
              .catchError((_) {}),
        );
        if (_lastError?.contains('403') ?? false) {
          return _StreamSpeakOutcome.retryClockSkew;
        }
        return _StreamSpeakOutcome.fallback;
      }

      await _streamMethod.invokeMethod<void>('finishStream', {'streamId': token});
      _cancelActiveStreamWait = () {
        if (!playbackDone.isCompleted) playbackDone.complete(false);
      };
      final ok = await playbackDone.future.timeout(
        const Duration(seconds: 35),
        onTimeout: () => firstAudibleFired,
      );
      _cancelActiveStreamWait = null;
      if (token != _speakToken) {
        return _StreamSpeakOutcome.cancelled;
      }
      totalSw.stop();
      _lastPlaybackTotalMs = totalSw.elapsedMilliseconds;
      _lastUsedStreaming = ok && firstAudibleFired;
      if (!firstAudibleFired && ok && token == _speakToken) {
        onPlaybackStart?.call();
      }
      debugPrint(
        '[BLUYE_TTS_STREAM] completed ws_connect_ms=$_lastWsConnectMs '
        'first_chunk_ms=$_lastFirstChunkMs first_audible_ms=$_lastFirstAudibleMs '
        'synth_total_ms=$_lastSynthTotalMs playback_total_ms=$_lastPlaybackTotalMs '
        'bytes=$receivedBytes voice=$voice',
      );
      return ok ? _StreamSpeakOutcome.played : _StreamSpeakOutcome.fallback;
    } catch (exc) {
      _lastError = 'Edge-TTS stream error: $exc';
      debugPrint('[BLUYE_TTS_STREAM] error=$_lastError');
      if (nativeStarted) {
        unawaited(
          _streamMethod
              .invokeMethod<void>('stopStream', {'streamId': token})
              .catchError((_) {}),
        );
      }
      if (_lastError!.contains('403') && receivedBytes == 0) {
        return _StreamSpeakOutcome.retryClockSkew;
      }
      return firstAudibleFired
          ? _StreamSpeakOutcome.played
          : _StreamSpeakOutcome.fallback;
    } finally {
      _cancelActiveStreamWait = null;
      _nativeStreamActive = false;
      await streamSub.cancel();
      if (identical(_activeWs, ws)) {
        _activeWs = null;
      }
      await ws?.close();
    }
  }

  Future<void> stop() async {
    ++_speakToken;
    await _stopActivePlaybackOnly();
  }

  Future<void> _stopActivePlaybackOnly() async {
    _speaking = false;
    _cancelActiveStreamWait?.call();
    _cancelActiveStreamWait = null;
    if (_activeWs != null) {
      try {
        await _activeWs?.close();
      } catch (_) {}
      _activeWs = null;
    }
    if (_nativeStreamActive) {
      _nativeStreamActive = false;
      try {
        await _streamMethod.invokeMethod<void>('stopStream');
      } catch (_) {
        // Pure unit tests or unsupported platform.
      }
    }
    if (_player != null || _ownedPlayer != null) {
      try {
        await _player?.stop();
        await _ownedPlayer?.stop();
      } catch (_) {
        // Ignore stop errors.
      }
    }
  }

  Future<Uint8List?> synthesizeMp3(
    String text, {
    String emotion = 'Talking',
    String? preferredLanguage,
  }) async {
    final clean = preprocessText(text);
    if (clean.isEmpty) return null;
    for (var attempt = 0; attempt < 2; attempt++) {
      final res = await _synthesizeAttempt(
        clean,
        emotion: emotion,
        preferredLanguage: preferredLanguage,
      );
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
    String? preferredLanguage,
  }) async {
    final voice = detectVoice(text, preferredLanguage: preferredLanguage);
    final style = styleFor(voice, emotion);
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
    if (_warmWs == null && _warmingFuture != null) {
      await _warmingFuture!.catchError((_) {});
    }
    final warm = _warmWs;
    final warmAt = _warmWsAt;
    _warmWs = null;
    _warmWsAt = null;
    if (warm != null &&
        warm.readyState == WebSocket.open &&
        warmAt != null &&
        DateTime.now().difference(warmAt) < const Duration(seconds: 18)) {
      return warm;
    }
    unawaited(warm?.close().catchError((_) {}));
    return _openFreshEdgeWebSocket(
      connId: connId,
      secMsGec: secMsGec,
      muid: muid,
    );
  }

  Future<WebSocket> _openFreshEdgeWebSocket({
    required String connId,
    required String secMsGec,
    required String muid,
  }) async {
    final pathAndQuery =
        '/consumer/speech/synthesize/readaloud/edge/v1'
        '?TrustedClientToken=${EdgeTtsDrm.trustedClientToken}'
        '&ConnectionId=$connId'
        '&Sec-MS-GEC=$secMsGec'
        '&Sec-MS-GEC-Version=${EdgeTtsDrm.secMsGecVersion}';

    final fresh = await SecureSocket.connect(
      'speech.platform.bing.com',
      443,
      timeout: const Duration(seconds: 8),
    );
    final wsKey = base64Encode(
      List<int>.generate(16, (_) => math.Random.secure().nextInt(256)),
    );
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
    fresh.write(req);
    await fresh.flush();

    final headerBuf = <int>[];
    var headersDone = false;
    final headerCompleter = Completer<String>();
    final controller = StreamController<Uint8List>();

    fresh.listen(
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
      await fresh.close();
      throw WebSocketException('Edge-TTS upgrade failed: $statusLine');
    }
    return WebSocket.fromUpgradedSocket(
      _BufferedSocket(fresh, controller),
      serverSide: false,
    );
  }

  void dispose() {
    unawaited(stop());
    unawaited(_warmWs?.close().catchError((_) {}));
    _warmWs = null;
    _ownedPlayer?.dispose();
    if (_lastTempFile != null) {
      unawaited(_lastTempFile!.delete().catchError((_) => _lastTempFile!));
    }
  }
}

enum _StreamSpeakOutcome {
  played,
  fallback,
  cancelled,
  retryClockSkew,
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

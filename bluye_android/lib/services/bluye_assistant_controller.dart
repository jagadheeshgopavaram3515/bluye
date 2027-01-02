import 'dart:async';
import 'dart:ui' show AppLifecycleState;

import 'package:flutter/foundation.dart';

import '../models/voice_diagnostics.dart';
import 'audio_capture_bridge.dart';
import 'credential_store.dart';
import 'dragon_dialogue.dart';
import 'edge_tts_client.dart';
import 'gemini_client.dart';
import 'memory_store.dart';
import 'navigation_intent_parser.dart';
import 'navigation_service.dart';
import 'realtime_search_service.dart';
import 'stomach_service.dart';

/// Drives Bluye's assistant presentation state (`idle | listening | thinking | speaking`),
/// reaction emotion (`Talking | laughing | anger | hungry | sad | curious | greeting | goodbye`),
/// mode (`normal | beast`), continuous microphone VAD capture, Gemini STT + 7-key LLM,
/// SQLite Memory V2, Realtime Search, Edge-TTS playback, and voice-controlled navigation.
class BluyeAssistantController extends ChangeNotifier {
  BluyeAssistantController({
    required NavigationService navigationService,
    required AudioCaptureSource audioCapture,
    required GeminiClient geminiClient,
    required EdgeTtsClient ttsClient,
    required MemoryStore memoryStore,
    required CredentialStore credentialStore,
    RealtimeSearchService? realtimeSearch,
    StomachService? stomachService,
    this.requireReactionGate = false,
  })  : _navigation = navigationService,
        _audio = audioCapture,
        _gemini = geminiClient,
        _tts = ttsClient,
        _memory = memoryStore,
        _credentials = credentialStore,
        _realtime = realtimeSearch,
        _stomach = stomachService ?? StomachService(memoryStore: memoryStore);

  static const Duration echoCooldown = Duration(milliseconds: 350);

  final NavigationService _navigation;
  final AudioCaptureSource _audio;
  final GeminiClient _gemini;
  final EdgeTtsClient _tts;
  final MemoryStore _memory;
  final CredentialStore _credentials;
  final RealtimeSearchService? _realtime;
  final StomachService _stomach;
  final bool requireReactionGate;

  Completer<void>? _reactionGateCompleter;

  StreamSubscription<AudioCaptureEvent>? _audioSub;
  String _state = 'idle';
  String _emotion = 'idle';
  String _mode = 'normal';
  String _reply = "Hey, I'm here. Where are we headed?";
  bool _listening = false;
  bool _sessionActive = false;
  bool _muted = false;
  bool _disposed = false;
  int _turnSeq = 0;
  int _speakSeq = 0;
  String _lastNavInstruction = '';
  String _currentLanguage = 'en';
  String _lastAcceptedTranscript = '';
  DateTime? _lastTranscriptAt;
  Stopwatch? _turnStopwatch;
  int? _stopwatchTurnId;
  VoiceDiagnostics _diagnostics = const VoiceDiagnostics();

  final bool _musicActive = false;
  final String _song = '';
  final String _artist = '';
  final bool _playing = false;

  Timer? _idleResetTimer;

  String get state => _state;
  String get emotion => _emotion;
  String get mode => _mode;
  String get reply => _reply;
  String get currentLanguage => _currentLanguage;
  StomachService get stomach => _stomach;
  bool get listening => _listening;
  bool get listeningSessionActive => _sessionActive;
  bool get isMuted => _muted;
  VoiceDiagnostics get diagnostics => _diagnostics;
  bool get musicActive => _musicActive;
  String get song => _song;
  String get artist => _artist;
  bool get playing => _playing;

  Future<void> initialize({
    bool autoStartListening = true,
    bool speakGreeting = true,
  }) async {
    if (autoStartListening && speakGreeting) {
      unawaited(_tts.warmUp());
    }
    await _memory.init();
    await _stomach.init();
    _audioSub ??= _audio.events.listen(_onAudioEvent);
    if (autoStartListening) {
      unawaited(_gemini.discoverModelsIfNeeded());
      await startListeningSession(speakGreeting: speakGreeting);
    }
  }

  /// Starts or resumes Bluye's continuous listening loop.
  Future<void> startListeningSession({bool speakGreeting = false}) async {
    _idleResetTimer?.cancel();
    var permitted = await _audio.hasPermission();
    if (!permitted) {
      permitted = await _audio.requestPermission();
    }
    if (!permitted) {
      _sessionActive = false;
      _listening = false;
      _state = 'idle';
      _emotion = 'curious';
      _reply = 'Microphone permission denied. Grant audio access to talk to Bluye.';
      _diagnostics = _diagnostics.copyWith(
        micPermission: 'denied',
        listeningSessionActive: false,
        vadState: 'permission_denied',
        lastError: 'Microphone permission denied.',
      );
      notifyListeners();
      return;
    }

    _muted = false;
    _sessionActive = true;
    _listening = true;
    _state = 'listening';
    _emotion = 'idle';
    _reply = speakGreeting
        ? "Hey, I'm here. Where are we headed?"
        : 'Listening... speak naturally.';
    _diagnostics = _diagnostics.copyWith(
      micPermission: 'granted',
      listeningSessionActive: true,
      vadState: 'listening',
      lastError: '',
    );
    notifyListeners();
    await _audio.setPaused(speakGreeting);
    await _audio.startListening();

    if (speakGreeting) {
      final turn = ++_turnSeq;
      await _speakWithEdgeTts(
        "Hey, I'm here. Where are we headed?",
        emotion: 'greeting',
        turnId: turn,
      );
    }
  }

  void onNavigationAnnouncement(String text) {
    final clean = text.trim();
    if (clean.isEmpty) return;
    _lastNavInstruction = clean;
    unawaited(_speakWithEdgeTts(clean, emotion: 'Talking'));
  }

  /// Toggles continuous listening session (Mute / Unmute).
  /// When unmuting during TTS playback, triggers barge-in immediately.
  Future<void> toggleListening() async {
    _idleResetTimer?.cancel();
    if (_sessionActive) {
      _muted = true;
      _sessionActive = false;
      _listening = false;
      _state = 'idle';
      _emotion = 'idle';
      _reply = 'Microphone muted. Tap mic to resume listening.';
      _diagnostics = _diagnostics.copyWith(
        listeningSessionActive: false,
        vadState: 'muted',
      );
      notifyListeners();
      await _audio.stopListening();
      return;
    }

    ++_turnSeq;
    _cancelReactionGate();
    if (_tts.isSpeaking) {
      await _tts.stop();
    }
    await startListeningSession();
  }

  /// Handles Android app background/foreground lifecycle transitions.
  Future<void> handleLifecycleChange(AppLifecycleState lifecycleState) async {
    switch (lifecycleState) {
      case AppLifecycleState.paused:
      case AppLifecycleState.inactive:
      case AppLifecycleState.detached:
      case AppLifecycleState.hidden:
        if (_stomach.isFeeding) {
          _stomach.cancelFeeding();
        }
        _stomach.onAppBackgrounded();
        if (_sessionActive) {
          _listening = false;
          _state = 'idle';
          _diagnostics = _diagnostics.copyWith(
            listeningSessionActive: false,
            vadState: 'paused (background)',
          );
          notifyListeners();
          await _audio.stopListening();
        }
      case AppLifecycleState.resumed:
        _stomach.onAppResumed();
        if (!_muted) {
          await startListeningSession();
        }
    }
  }

  /// Diagnostics action for Settings screen: tests live Edge-TTS synthesis & playback.
  Future<bool> testEdgeTts() async {
    final turn = ++_turnSeq;
    final wasSession = _sessionActive;
    if (wasSession) {
      await _audio.setPaused(true);
    }
    await _speakWithEdgeTts(
      "Hey, I'm here. Edge TTS voice check complete.",
      emotion: 'Talking',
      turnId: turn,
    );
    return _tts.lastError == null;
  }

  void _onAudioEvent(AudioCaptureEvent event) {
    switch (event.type) {
      case AudioEventType.listeningStarted:
        _diagnostics = _diagnostics.copyWith(
          audioRecordState: event.audioRecordState ?? 'RECORDING',
          vadState: event.vadState ?? 'listening',
          listeningSessionActive: _sessionActive,
        );
        notifyListeners();
      case AudioEventType.audioLevel:
        final nextPeak =
            event.peakRms > _diagnostics.peakRms ? event.peakRms : _diagnostics.peakRms;
        _diagnostics = _diagnostics.copyWith(
          currentRms: event.rms,
          peakRms: nextPeak,
          noiseFloorRms: event.noiseFloorRms,
          capturedSegments: event.capturedSegments,
          acceptedSegments: event.acceptedSegments,
          rejectedNoiseSegments: event.rejectedSegments,
          vadState: event.vadState ?? _diagnostics.vadState,
          audioRecordState: event.audioRecordState ?? _diagnostics.audioRecordState,
        );
        notifyListeners();
      case AudioEventType.vadState:
        _diagnostics = _diagnostics.copyWith(
          noiseFloorRms: event.noiseFloorRms,
          capturedSegments: event.capturedSegments,
          acceptedSegments: event.acceptedSegments,
          rejectedNoiseSegments: event.rejectedSegments,
          lastRejectReason: event.rejectReason ?? _diagnostics.lastRejectReason,
          vadState: event.vadState ?? _diagnostics.vadState,
          audioRecordState: event.audioRecordState ?? _diagnostics.audioRecordState,
        );
        notifyListeners();
      case AudioEventType.speechStart:
        if (_state == 'listening') {
          _reply = 'Hearing you...';
        }
        unawaited(_tts.warmUp());
        _diagnostics = _diagnostics.copyWith(
          vadState: 'speaking',
          currentRms: event.rms,
          noiseFloorRms: event.noiseFloorRms,
          peakRms:
              event.peakRms > _diagnostics.peakRms ? event.peakRms : _diagnostics.peakRms,
        );
        notifyListeners();
      case AudioEventType.utteranceReady:
        _listening = false;
        final wav = event.wavBytes;
        _diagnostics = _diagnostics.copyWith(
          lastSegmentDurationMs: event.durationMs,
          lastWavBytes: wav?.length ?? 0,
          noiseFloorRms: event.noiseFloorRms,
          capturedSegments: event.capturedSegments,
          acceptedSegments: event.acceptedSegments,
          rejectedNoiseSegments: event.rejectedSegments,
          vadState: 'processing',
        );
        if (wav == null || wav.isEmpty) {
          _resumeListeningAfterTurn(_turnSeq);
          return;
        }
        unawaited(_audio.setPaused(true));
        unawaited(_processSpokenWav(wav));
      case AudioEventType.noSpeech:
        if (_sessionActive && !_muted) {
          _listening = true;
          _state = 'listening';
          _diagnostics = _diagnostics.copyWith(vadState: 'listening');
          notifyListeners();
        } else {
          _listening = false;
          _state = 'idle';
          _emotion = 'idle';
          _reply = "Didn't catch any speech. Tap the mic when ready.";
          notifyListeners();
        }
      case AudioEventType.error:
        _sessionActive = false;
        _listening = false;
        _state = 'idle';
        _reply = event.message ?? 'Microphone error.';
        _diagnostics = _diagnostics.copyWith(
          listeningSessionActive: false,
          vadState: 'error',
          audioRecordState: event.audioRecordState ?? 'error',
          lastError: event.message ?? 'Microphone error.',
        );
        notifyListeners();
    }
  }

  Future<void> _processSpokenWav(Uint8List wavBytes) async {
    final turn = ++_turnSeq;
    _turnStopwatch = Stopwatch()..start();
    _stopwatchTurnId = turn;
    final sttSw = Stopwatch()..start();
    _state = 'thinking';
    _emotion = 'idle';
    _reply = 'Transcribing...';
    _diagnostics = _diagnostics.copyWith(
      turnId: turn,
      sttStatus: 'transcribing',
      lastWavBytes: wavBytes.length,
    );
    notifyListeners();

    try {
      unawaited(_tts.warmUp());
      final transcript = await _gemini.transcribeAudio(wavBytes);
      sttSw.stop();
      if (turn != _turnSeq) return;

      if (transcript == null) {
        final keys = await _credentials.getGeminiKeys();
        if (turn != _turnSeq) return;
        if (keys.isEmpty) {
          _diagnostics = _diagnostics.copyWith(
            sttStatus: 'no_keys',
            lastSttMs: sttSw.elapsedMilliseconds,
            lastError: 'No Gemini API keys configured',
          );
          await _speakWithEdgeTts(
            'Add at least one Gemini API key in Settings so I can transcribe your voice.',
            emotion: 'curious',
            turnId: turn,
          );
        } else {
          final sttErr = _gemini.lastSttError ?? 'Gemini STT request failed.';
          _diagnostics = _diagnostics.copyWith(
            sttStatus: 'error',
            lastSttMs: sttSw.elapsedMilliseconds,
            geminiModel: _gemini.lastSttModel ?? _diagnostics.geminiModel,
            geminiKeySlot: _gemini.lastSttKeySlot != null
                ? 'slot_${_gemini.lastSttKeySlot}'
                : _diagnostics.geminiKeySlot,
            lastError: sttErr,
          );
          if (sttErr.contains('rejected') || sttErr.contains('INVALID')) {
            await _speakWithEdgeTts(
              'My Gemini API key was rejected. Check your key in Settings.',
              emotion: 'curious',
              turnId: turn,
            );
          } else {
            _reply = sttErr;
            notifyListeners();
            _resumeListeningAfterTurn(turn);
          }
        }
        return;
      }

      final cleanTranscript = transcript.trim();
      final isNoiseTag = RegExp(
        r'^[\[\(]?(?:no[\s_-]?speech|silence|noise|inaudible|music|wind|traffic|horn|applause|background)[\]\)]?$',
        caseSensitive: false,
      ).hasMatch(cleanTranscript);
      final meaningfulChars = RegExp(r'[a-zA-Z0-9\u0900-\u097F\u0C00-\u0C7F]')
          .allMatches(cleanTranscript)
          .length;
      if (cleanTranscript.isEmpty || isNoiseTag || meaningfulChars < 2) {
        _diagnostics = _diagnostics.copyWith(
          sttStatus: 'ignored_noise',
          lastSttMs: sttSw.elapsedMilliseconds,
        );
        _reply = 'Listening... speak naturally.';
        notifyListeners();
        _resumeListeningAfterTurn(turn);
        return;
      }

      final now = DateTime.now();
      if (_lastAcceptedTranscript.toLowerCase() == cleanTranscript.toLowerCase() &&
          _lastTranscriptAt != null &&
          now.difference(_lastTranscriptAt!) < const Duration(seconds: 6)) {
        _diagnostics = _diagnostics.copyWith(
          sttStatus: 'ignored_duplicate',
          lastSttMs: sttSw.elapsedMilliseconds,
        );
        _resumeListeningAfterTurn(turn);
        return;
      }
      _lastAcceptedTranscript = cleanTranscript;
      _lastTranscriptAt = now;

      _diagnostics = _diagnostics.copyWith(
        sttStatus: 'ok',
        lastSttMs: sttSw.elapsedMilliseconds,
        sttTranscript: cleanTranscript,
      );
      debugPrint(
        '[BLUYE_LATENCY] turn=$turn stt_ms=${sttSw.elapsedMilliseconds} '
        'model=${_gemini.lastSttModel ?? "-"} slot=${_gemini.lastSttKeySlot ?? 0}',
      );
      await handleUserPrompt(cleanTranscript, turnId: turn);
    } catch (e) {
      debugPrint('[BLUYE_VOICE] _processSpokenWav error: $e');
      _diagnostics = _diagnostics.copyWith(
        sttStatus: 'error',
        lastError: 'Voice pipeline error: $e',
      );
      _reply = 'Voice error: $e';
      notifyListeners();
      _resumeListeningAfterTurn(turn);
    }
  }

  void triggerReaction(String emotionName, {String? caption}) {
    _idleResetTimer?.cancel();
    final turn = ++_turnSeq;
    _listening = false;
    final line = caption ??
        switch (emotionName) {
          'laughing' => 'Haha, okay, that was actually pretty good.',
          'anger' => 'Watch it! Do not push my buttons right now.',
          'hungry' => 'Fuel? No, I want proper food right now.',
          'sad' => 'Alright... that actually stung a little.',
          'curious' => 'Wait — what are we looking at here?',
          'greeting' => 'Hey! Ready to roll whenever you are.',
          _ => "Hey, I'm here. Where are we headed?",
        };

    if (emotionName == 'sad' || emotionName == 'curious') {
      _state = 'idle';
      _emotion = emotionName;
      _reply = line;
      notifyListeners();
      return;
    }

    _state = 'speaking';
    _emotion = emotionName;
    _reply = line;
    notifyListeners();
    unawaited(
      _speakWithEdgeTts(line, emotion: emotionName, turnId: turn),
    );
  }

  void setBeastMode(bool enabled, {int? turnId}) {
    final prevMode = _mode;
    final nextMode = enabled ? 'beast' : 'normal';
    debugPrint(
      '[BLUYE_BEAST] ${enabled ? "activation_requested" : "deactivation_requested"} '
      'prev_mode=$prevMode next_mode=$nextMode',
    );
    if (prevMode == nextMode) {
      debugPrint('[BLUYE_BEAST] ignored_duplicate mode=$nextMode');
      return;
    }

    _idleResetTimer?.cancel();
    final turn = turnId ?? ++_turnSeq;
    _listening = false;
    _mode = nextMode;
    debugPrint('[BLUYE_BEAST] accepted prev_mode=$prevMode new_mode=$_mode');

    if (enabled) {
      // Automatically turn off continuous listening in Beast Mode until user taps the mic button.
      _muted = true;
      _sessionActive = false;
      _diagnostics = _diagnostics.copyWith(
        listeningSessionActive: false,
        vadState: 'muted (beast)',
      );
      unawaited(_audio.stopListening());
    }

    const text = 'Beast mode engaged. Hold onto your handlebars.';
    const offText = 'Standing down from beast mode.';
    notifyListeners();
    unawaited(
      _speakWithEdgeTts(
        enabled ? text : offText,
        emotion: enabled ? 'excited' : 'Talking',
        turnId: turn,
      ),
    );
  }

  void _cancelReactionGate() {
    final c = _reactionGateCompleter;
    _reactionGateCompleter = null;
    if (c != null && !c.isCompleted) {
      c.complete();
    }
  }

  void onReactionClipFinished() {
    _cancelReactionGate();
    if (_state == 'speaking') {
      _emotion = 'Talking';
      notifyListeners();
    }
  }

  /// Starts a swipe-to-feed turn if not already eating and stomach < 100%.
  bool tryStartFeeding() {
    if (_stomach.isFeeding) return false;
    if (_stomach.isFull) {
      final line = DragonDialogue.forStomach(100, _currentLanguage);
      unawaited(_speakWithEdgeTts(line, emotion: 'happy'));
      return false;
    }
    _idleResetTimer?.cancel();
    _cancelReactionGate();
    ++_turnSeq;
    _listening = false;
    if (_sessionActive) {
      unawaited(_audio.setPaused(true));
    }
    unawaited(_tts.stop());
    _reply = DragonDialogue.forStomach(_stomach.committedPercent, _currentLanguage);
    _stomach.beginFeeding();
    notifyListeners();
    return true;
  }

  void onEatingProgress(double progress01) {
    _stomach.updateFeedingProgress(progress01);
  }

  Future<void> onEatingComplete() async {
    if (!_stomach.isFeeding) return;
    await _stomach.completeFeeding();
    if (_disposed) return;
    // Brief handoff delay so eating.mp4 ExoPlayer releases its audio track
    // cleanly before Edge-TTS starts speaking on real devices.
    if (_tts.enableAudioPlayback) {
      await Future<void>.delayed(const Duration(milliseconds: 150));
      if (_disposed) return;
    }
    final line = DragonDialogue.forStomach(
      _stomach.committedPercent,
      _currentLanguage,
    );
    await _speakWithMemory(line, emotion: 'happy', turnId: _turnSeq);
  }

  void onEatingError() {
    _stomach.cancelFeeding();
    _resumeListeningAfterTurn(_turnSeq);
  }

  /// Processes a user voice/text prompt through:
  /// 1) Deterministic Beast / Navigation / Nav-Q&A / Command router
  /// 2) Gemini 7-key LLM with original Toothless `SYSTEM_PROMPT` & SQLite memory
  /// 3) Edge-TTS spoken playback
  Future<void> handleUserPrompt(String rawPrompt, {int? turnId}) async {
    final prompt = rawPrompt.trim();
    if (prompt.isEmpty) return;

    unawaited(_tts.warmUp());
    _currentLanguage = DragonDialogue.detectLanguage(
      prompt,
      fallback: _currentLanguage,
    );
    final turn = turnId ?? ++_turnSeq;
    if (_stopwatchTurnId != turn) {
      _turnStopwatch = Stopwatch()..start();
      _stopwatchTurnId = turn;
    }
    _idleResetTimer?.cancel();
    _listening = false;
    if (_sessionActive) {
      unawaited(_audio.setPaused(true));
    }
    _state = 'thinking';
    _emotion = 'idle';
    _reply = '"$prompt"';
    _diagnostics = _diagnostics.copyWith(
      turnId: turn,
      detectedLanguage: _currentLanguage,
    );
    notifyListeners();

    final isGuest = RegExp(
      r'\b(?:i\s+am|i\x27m|im|this\s+is)\b.{0,30}\b(?:friend|guest|brother|sister|cousin)\b',
      caseSensitive: false,
    ).hasMatch(prompt);
    try {
      await _memory.appendTurn('user', prompt);
      await _memory.extractAndStoreFromText(prompt, isGuest: isGuest);
    } catch (e) {
      debugPrint('[BLUYE_MEMORY] non-fatal memory write error: $e');
      _diagnostics = _diagnostics.copyWith(lastError: 'Memory error: $e');
    }
    if (turn != _turnSeq) return;

    // 1. Deterministic Navigation + Beast router (zero LLM latency)
    final navIntent = NavigationIntentParser.parse(prompt);
    switch (navIntent.kind) {
      case NavIntentKind.beastOn:
        setBeastMode(true, turnId: turn);
        return;
      case NavIntentKind.beastOff:
        setBeastMode(false, turnId: turn);
        return;
      case NavIntentKind.stop:
        _navigation.cancelRoute();
        await _speakWithMemory('Navigation cancelled. Map is clear.', turnId: turn);
        return;
      case NavIntentKind.whereToTurn:
        await _answerWhereToTurn(turnId: turn);
        return;
      case NavIntentKind.repeatInstruction:
        await _answerRepeatInstruction(turnId: turn);
        return;
      case NavIntentKind.howFar:
        await _answerHowFar(turnId: turn);
        return;
      case NavIntentKind.startBare:
        if (_navigation.snapshot.active) {
          await _answerWhereToTurn(turnId: turn);
        } else {
          await _speakWithMemory(
            'Where are we headed? Tell me your destination.',
            turnId: turn,
          );
        }
        return;
      case NavIntentKind.startDestination:
        final ok = await _navigation.navigateToQuery(navIntent.destination);
        if (!ok) {
          await _speakWithMemory(
            _navigation.snapshot.errorMessage ??
                'Could not start route to ${navIntent.destination}.',
            emotion: 'curious',
            turnId: turn,
          );
        }
        // When ok == true, onNavigationAnnouncement owns Edge-TTS + listening resume.
        return;
      case NavIntentKind.none:
        break;
    }

    // 2. Deterministic local time/date & memory delete commands
    final low = prompt.toLowerCase();
    if (RegExp(r'\bwhat(?:\x27s|\s+is)?\s+(?:the\s+)?time\b|\bcurrent\s+time\b')
        .hasMatch(low)) {
      final now = DateTime.now();
      final h12 = now.hour % 12 == 0 ? 12 : now.hour % 12;
      final mm = now.minute.toString().padLeft(2, '0');
      final suf = now.hour >= 12 ? 'PM' : 'AM';
      await _speakWithMemory('The time is $h12:$mm $suf.', turnId: turn);
      return;
    }

    if (low.startsWith('forget ') || low.startsWith('delete memory ')) {
      final kw = prompt.replaceFirst(
        RegExp(r'^(?:forget|delete\s+memory)\s+', caseSensitive: false),
        '',
      );
      final removed = await _memory.deleteByKeyword(kw);
      await _speakWithMemory(
        removed
            ? 'Cleared that memory for "$kw".'
            : 'No matching memory found for "$kw".',
        turnId: turn,
      );
      return;
    }

    // 2.5 Deterministic hunger / fullness check (zero Gemini API calls)
    if (DragonDialogue.isHungerOrFullnessQuery(prompt)) {
      final answer = DragonDialogue.answerHungerQuery(
        _stomach.committedPercent,
        _currentLanguage,
      );
      final emo = _stomach.isFull
          ? 'happy'
          : (_stomach.committedPercent <= 20 ? 'hungry' : 'curious');
      await _speakWithMemory(answer, emotion: emo, turnId: turn);
      return;
    }

    // 3. Realtime search (Weather, News, Live lookups)
    String? realtimeContext;
    if (_realtime != null && RealtimeSearchService.requiresRealtime(prompt)) {
      _reply = 'Checking live results...';
      notifyListeners();
      final rt = await _realtime.searchIfApplicable(
        prompt,
        latitude: _navigation.gps.latitude,
        longitude: _navigation.gps.longitude,
      );
      if (turn != _turnSeq) return;
      if (rt.handled) {
        if (rt.summaryContext.isNotEmpty) {
          realtimeContext = rt.summaryContext;
        } else if (rt.error != null) {
          realtimeContext = 'Realtime search unavailable: ${rt.error}';
        }
      }
    }

    // 4. Gemini 7-key conversational LLM with original personality & SQLite memory
    // Pre-connect Edge-TTS TLS socket in parallel with Gemini generation.
    unawaited(_tts.warmUp());
    _diagnostics = _diagnostics.copyWith(geminiStatus: 'generating');
    notifyListeners();

    List<ConversationTurn> history = const [];
    List<String> memories = const [];
    try {
      final (h, m) = await (
        _memory.recentTurns(limit: 10),
        _memory.recentMemories(limit: 10),
      ).wait;
      history = h;
      memories = m;
    } catch (e) {
      debugPrint('[BLUYE_MEMORY] non-fatal memory read error: $e');
    }
    final snap = _navigation.snapshot;
    final navContext = snap.active
        ? 'Active route to ${snap.destination}, remaining ${snap.remainingText}, '
            'ETA ${snap.etaText} (${snap.etaClock}), next maneuver: ${snap.nextStepText}'
        : null;

    final gemSw = Stopwatch()..start();
    final gem = await _gemini.generateReply(
      userText: prompt,
      history: history,
      memories: memories,
      navigationContext: navContext,
      stomachContext: _stomach.geminiContextLine,
      userLanguage: _currentLanguage,
      realtimeContext: realtimeContext,
      isGuest: isGuest,
    );
    gemSw.stop();
    if (turn != _turnSeq) return;

    _diagnostics = _diagnostics.copyWith(
      geminiModel: gem.modelUsed ?? '-',
      geminiKeySlot: gem.keySlotUsed != null ? 'slot_${gem.keySlotUsed}' : '-',
      geminiStatus: gem.isSuccess ? 'ok' : 'error',
      lastGeminiMs: gemSw.elapsedMilliseconds,
      lastError: gem.error ?? '',
    );
    debugPrint(
      '[BLUYE_LATENCY] turn=$turn gemini_ms=${gemSw.elapsedMilliseconds} '
      'model=${gem.modelUsed ?? "-"} slot=${gem.keySlotUsed ?? 0}',
    );

    if (gem.isSuccess) {
      await _speakWithMemory(gem.text, emotion: gem.emotion, turnId: turn);
      return;
    }

    await _speakWithMemory(
      gem.error ?? 'Gemini is unavailable right now.',
      emotion: 'curious',
      turnId: turn,
    );
  }

  Future<void> _answerWhereToTurn({required int turnId}) async {
    final snap = _navigation.snapshot;
    if (!snap.active) {
      await _speakWithMemory(
        'No active route right now. Tell me where to go.',
        turnId: turnId,
      );
      return;
    }
    final step = snap.nextStepText.isNotEmpty
        ? 'In ${snap.nextStepDistanceText}, ${snap.nextStepText}.'
        : 'Continue on your current route toward ${snap.destination}.';
    _lastNavInstruction = step;
    await _speakWithMemory(step, turnId: turnId);
  }

  Future<void> _answerRepeatInstruction({required int turnId}) async {
    final snap = _navigation.snapshot;
    if (_lastNavInstruction.isNotEmpty) {
      await _speakWithMemory(_lastNavInstruction, turnId: turnId);
      return;
    }
    if (snap.active && snap.nextStepText.isNotEmpty) {
      final msg = 'In ${snap.nextStepDistanceText}, ${snap.nextStepText}.';
      _lastNavInstruction = msg;
      await _speakWithMemory(msg, turnId: turnId);
      return;
    }
    await _speakWithMemory(
      'There is no previous navigation instruction yet.',
      turnId: turnId,
    );
  }

  Future<void> _answerHowFar({required int turnId}) async {
    final snap = _navigation.snapshot;
    if (!snap.active) {
      await _speakWithMemory('No destination is set right now.', turnId: turnId);
      return;
    }
    await _speakWithMemory(
      '${snap.destination} is ${snap.remainingText} away, about ${snap.etaText} arriving around ${snap.etaClock}.',
      turnId: turnId,
    );
  }

  Future<void> _speakWithMemory(
    String text, {
    String emotion = 'Talking',
    int? turnId,
  }) async {
    try {
      await _memory.appendTurn('assistant', text);
    } catch (e) {
      debugPrint('[BLUYE_MEMORY] non-fatal assistant turn write error: $e');
    }
    await _speakWithEdgeTts(text, emotion: emotion, turnId: turnId);
  }

  Future<void> _speakWithEdgeTts(
    String text, {
    required String emotion,
    int? turnId,
  }) async {
    final turn = turnId ?? _turnSeq;
    final speakSeq = ++_speakSeq;
    _idleResetTimer?.cancel();
    _cancelReactionGate();
    if (_sessionActive) {
      unawaited(_audio.setPaused(true));
    }

    // Browser parity (`VoiceController.tsx`):
    // - `laughing` and `hungry` play reaction video + MP3 first, then transition
    //   to `Talking` before Edge-TTS speaks.
    // - `anger` preserves its direct simultaneous playback path.
    final isGatedReaction =
        requireReactionGate && (emotion == 'laughing' || emotion == 'hungry');
    var effectiveEmotion = emotion;

    final selectedVoice = EdgeTtsClient.detectVoice(
      text,
      preferredLanguage: _currentLanguage,
    );

    if (isGatedReaction) {
      final gate = Completer<void>();
      _reactionGateCompleter = gate;
      _state = 'speaking';
      _emotion = emotion;
      _reply = text;
      _diagnostics = _diagnostics.copyWith(
        ttsVoice: selectedVoice,
        ttsStatus: 'reaction_gate',
        playbackState: 'reaction',
        turnId: turn,
      );
      notifyListeners();

      await gate.future.timeout(
        const Duration(seconds: 12),
        onTimeout: () {},
      );
      if (identical(_reactionGateCompleter, gate)) {
        _reactionGateCompleter = null;
      }
      if (turn != _turnSeq || speakSeq != _speakSeq) return;
      effectiveEmotion = 'Talking';
      _emotion = 'Talking';
      notifyListeners();
    }

    if (_disposed || turn != _turnSeq || speakSeq != _speakSeq) return;

    // Stay in thinking/idle until audio playback actually begins (unless already speaking after gate).
    _reply = text;
    _diagnostics = _diagnostics.copyWith(
      ttsVoice: selectedVoice,
      ttsStatus: 'synthesizing',
      playbackState: 'preparing',
      turnId: turn,
    );
    notifyListeners();

    final ttsSw = Stopwatch()..start();
    final bridgeUrl = await _credentials.getFastApiBridgeUrl();
    if (_disposed || turn != _turnSeq || speakSeq != _speakSeq) return;
    final played = await _tts.speak(
      text,
      emotion: effectiveEmotion,
      preferredLanguage: _currentLanguage,
      fastApiBridgeUrl: bridgeUrl,
      onPlaybackStart: () {
        if (_disposed || turn != _turnSeq || speakSeq != _speakSeq) return;
        ttsSw.stop();
        final totalMs = (_stopwatchTurnId == turn && _turnStopwatch != null)
            ? _turnStopwatch!.elapsedMilliseconds
            : ttsSw.elapsedMilliseconds;
        _turnStopwatch = null;
        _stopwatchTurnId = null;
        debugPrint(
          '[BLUYE_LATENCY] turn=$turn tts_ms=${ttsSw.elapsedMilliseconds} '
          'total_ms=$totalMs voice=$selectedVoice',
        );
        _state = 'speaking';
        _emotion = effectiveEmotion;
        _diagnostics = _diagnostics.copyWith(
          ttsVoice: selectedVoice,
          ttsStatus: 'ok',
          ttsBytes: _tts.lastAudioBytes,
          lastTtsMs: ttsSw.elapsedMilliseconds,
          lastTotalLatencyMs: totalMs,
          playbackState: 'playing',
        );
        notifyListeners();
      },
    );

    if (_disposed || turn != _turnSeq || speakSeq != _speakSeq) return;

    if (!played) {
      _diagnostics = _diagnostics.copyWith(
        ttsStatus: 'error',
        playbackState: 'failed',
        lastError: _tts.lastError ?? 'TTS synthesis failed',
      );
      notifyListeners();
      _scheduleIdleReturn(const Duration(seconds: 3), turnId: turn);
      return;
    }

    _diagnostics = _diagnostics.copyWith(
      ttsStatus: 'ok',
      ttsBytes: _tts.lastAudioBytes,
      playbackState: 'completed',
    );
    notifyListeners();

    if (_sessionActive && !_muted) {
      await Future<void>.delayed(echoCooldown);
    }
    if (speakSeq == _speakSeq) {
      _resumeListeningAfterTurn(turn);
    }
  }

  void _resumeListeningAfterTurn(int turn) {
    if (_disposed || turn != _turnSeq) return;
    if (_sessionActive && !_muted) {
      _listening = true;
      _state = 'listening';
      _emotion = 'idle';
      _diagnostics = _diagnostics.copyWith(
        vadState: 'listening',
        playbackState: 'idle',
        listeningSessionActive: true,
      );
      notifyListeners();
      unawaited(_audio.setPaused(false));
    } else {
      _listening = false;
      _state = 'idle';
      _emotion = 'idle';
      _diagnostics = _diagnostics.copyWith(playbackState: 'idle');
      notifyListeners();
    }
  }

  void _scheduleIdleReturn(Duration delay, {required int turnId}) {
    _idleResetTimer?.cancel();
    _idleResetTimer = Timer(delay, () {
      _resumeListeningAfterTurn(turnId);
    });
  }

  @override
  void dispose() {
    _disposed = true;
    ++_turnSeq;
    _cancelReactionGate();
    _idleResetTimer?.cancel();
    _audioSub?.cancel();
    _audio.dispose();
    _tts.dispose();
    _stomach.dispose();
    unawaited(_memory.close());
    super.dispose();
  }
}

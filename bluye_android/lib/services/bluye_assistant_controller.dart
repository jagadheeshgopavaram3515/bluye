import 'dart:async';

import 'package:flutter/foundation.dart';

import 'audio_capture_bridge.dart';
import 'credential_store.dart';
import 'edge_tts_client.dart';
import 'gemini_client.dart';
import 'memory_store.dart';
import 'navigation_intent_parser.dart';
import 'navigation_service.dart';
import 'realtime_search_service.dart';

/// Drives Bluye's assistant presentation state (`idle | listening | thinking | speaking`),
/// reaction emotion (`Talking | laughing | anger | hungry | sad | curious | greeting | goodbye`),
/// mode (`normal | beast`), real microphone VAD capture, Gemini STT + 7-key LLM,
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
  })  : _navigation = navigationService,
        _audio = audioCapture,
        _gemini = geminiClient,
        _tts = ttsClient,
        _memory = memoryStore,
        _credentials = credentialStore,
        _realtime = realtimeSearch;

  final NavigationService _navigation;
  final AudioCaptureSource _audio;
  final GeminiClient _gemini;
  final EdgeTtsClient _tts;
  final MemoryStore _memory;
  final CredentialStore _credentials;
  final RealtimeSearchService? _realtime;

  StreamSubscription<AudioCaptureEvent>? _audioSub;
  String _state = 'idle';
  String _emotion = 'idle';
  String _mode = 'normal';
  String _reply = "Hey, I'm here. Where are we headed?";
  bool _listening = false;
  String _lastNavInstruction = '';

  final bool _musicActive = false;
  final String _song = '';
  final String _artist = '';
  final bool _playing = false;

  Timer? _idleResetTimer;

  String get state => _state;
  String get emotion => _emotion;
  String get mode => _mode;
  String get reply => _reply;
  bool get listening => _listening;
  bool get musicActive => _musicActive;
  String get song => _song;
  String get artist => _artist;
  bool get playing => _playing;

  Future<void> initialize() async {
    await _memory.init();
    _audioSub ??= _audio.events.listen(_onAudioEvent);
  }

  void onNavigationAnnouncement(String text) {
    final clean = text.trim();
    if (clean.isEmpty) return;
    _lastNavInstruction = clean;
    unawaited(_speakWithEdgeTts(clean, emotion: 'Talking'));
  }

  Future<void> toggleListening() async {
    _idleResetTimer?.cancel();
    if (_listening) {
      _listening = false;
      _state = 'idle';
      _emotion = 'idle';
      notifyListeners();
      await _audio.stopListening();
      return;
    }

    // Barge-in: stop ongoing TTS when user taps the mic.
    await _tts.stop();

    var permitted = await _audio.hasPermission();
    if (!permitted) {
      permitted = await _audio.requestPermission();
    }
    if (!permitted) {
      _reply = 'Microphone permission denied. Grant audio access to talk to Bluye.';
      _state = 'idle';
      _emotion = 'curious';
      notifyListeners();
      return;
    }

    _listening = true;
    _state = 'listening';
    _emotion = 'idle';
    _reply = 'Listening... speak naturally.';
    notifyListeners();
    await _audio.startListening();
  }

  void _onAudioEvent(AudioCaptureEvent event) {
    switch (event.type) {
      case AudioEventType.listeningStarted:
        break;
      case AudioEventType.speechStart:
        _reply = 'Hearing you...';
        notifyListeners();
      case AudioEventType.utteranceReady:
        _listening = false;
        final wav = event.wavBytes;
        if (wav == null || wav.isEmpty) {
          _state = 'idle';
          notifyListeners();
          return;
        }
        unawaited(_processSpokenWav(wav));
      case AudioEventType.noSpeech:
        _listening = false;
        _state = 'idle';
        _emotion = 'idle';
        _reply = "Didn't catch any speech. Tap the mic when ready.";
        notifyListeners();
      case AudioEventType.error:
        _listening = false;
        _state = 'idle';
        _reply = event.message ?? 'Microphone error.';
        notifyListeners();
    }
  }

  Future<void> _processSpokenWav(Uint8List wavBytes) async {
    _state = 'thinking';
    _emotion = 'idle';
    _reply = 'Transcribing...';
    notifyListeners();

    final transcript = await _gemini.transcribeAudio(wavBytes);
    if (transcript == null || transcript.trim().isEmpty) {
      final keys = await _credentials.getGeminiKeys();
      if (keys.isEmpty) {
        await _speakWithEdgeTts(
          'Add at least one Gemini API key in Settings so I can transcribe your voice.',
          emotion: 'curious',
        );
      } else {
        _state = 'idle';
        _emotion = 'idle';
        _reply = "Didn't catch that clearly. Try again.";
        notifyListeners();
      }
      return;
    }

    await handleUserPrompt(transcript);
  }

  void triggerReaction(String emotionName, {String? caption}) {
    _idleResetTimer?.cancel();
    _listening = false;
    _state = emotionName == 'sad' || emotionName == 'curious' ? 'idle' : 'speaking';
    _emotion = emotionName;
    _reply = caption ??
        switch (emotionName) {
          'laughing' => 'Haha, okay, that was actually pretty good.',
          'anger' => 'Watch it! Do not push my buttons right now.',
          'hungry' => 'Fuel? No, I want proper food right now.',
          'sad' => 'Alright... that actually stung a little.',
          'curious' => 'Wait — what are we looking at here?',
          'greeting' => 'Hey! Ready to roll whenever you are.',
          _ => "Hey, I'm here. Where are we headed?",
        };
    notifyListeners();

    if (emotionName != 'sad' && emotionName != 'curious') {
      _scheduleIdleReturn(const Duration(seconds: 4));
    }
  }

  void setBeastMode(bool enabled) {
    _idleResetTimer?.cancel();
    _listening = false;
    _mode = enabled ? 'beast' : 'normal';
    const text = 'Beast mode engaged. Hold onto your handlebars.';
    const offText = 'Standing down from beast mode.';
    unawaited(
      _speakWithEdgeTts(
        enabled ? text : offText,
        emotion: enabled ? 'excited' : 'Talking',
      ),
    );
  }

  void onReactionClipFinished() {
    if (_state == 'speaking') {
      _emotion = 'Talking';
      notifyListeners();
    }
  }

  /// Processes a user voice/text prompt through:
  /// 1) Deterministic Beast / Navigation / Nav-Q&A / Command router
  /// 2) Gemini 7-key LLM with original Toothless `SYSTEM_PROMPT` & SQLite memory
  /// 3) Edge-TTS spoken playback
  Future<void> handleUserPrompt(String rawPrompt) async {
    final prompt = rawPrompt.trim();
    if (prompt.isEmpty) return;

    _idleResetTimer?.cancel();
    _listening = false;
    _state = 'thinking';
    _emotion = 'idle';
    _reply = '"$prompt"';
    notifyListeners();

    final isGuest = RegExp(
      r'\b(?:i\s+am|i\x27m|im|this\s+is)\b.{0,30}\b(?:friend|guest|brother|sister|cousin)\b',
      caseSensitive: false,
    ).hasMatch(prompt);
    await _memory.appendTurn('user', prompt);
    await _memory.extractAndStoreFromText(prompt, isGuest: isGuest);

    // 1. Deterministic Navigation + Beast router (zero LLM latency)
    final navIntent = NavigationIntentParser.parse(prompt);
    switch (navIntent.kind) {
      case NavIntentKind.beastOn:
        setBeastMode(true);
        return;
      case NavIntentKind.beastOff:
        setBeastMode(false);
        return;
      case NavIntentKind.stop:
        _navigation.cancelRoute();
        await _speakWithMemory('Navigation cancelled. Map is clear.');
        return;
      case NavIntentKind.whereToTurn:
        await _answerWhereToTurn();
        return;
      case NavIntentKind.repeatInstruction:
        await _answerRepeatInstruction();
        return;
      case NavIntentKind.howFar:
        await _answerHowFar();
        return;
      case NavIntentKind.startBare:
        if (_navigation.snapshot.active) {
          await _answerWhereToTurn();
        } else {
          await _speakWithMemory('Where are we headed? Tell me your destination.');
        }
        return;
      case NavIntentKind.startDestination:
        final ok = await _navigation.navigateToQuery(navIntent.destination);
        if (!ok) {
          await _speakWithMemory(
            _navigation.snapshot.errorMessage ??
                'Could not start route to ${navIntent.destination}.',
            emotion: 'curious',
          );
        }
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
      await _speakWithMemory('The time is $h12:$mm $suf.');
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
      );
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
      if (rt.handled) {
        if (rt.summaryContext.isNotEmpty) {
          realtimeContext = rt.summaryContext;
        } else if (rt.error != null) {
          realtimeContext = 'Realtime search unavailable: ${rt.error}';
        }
      }
    }

    // 4. Gemini 7-key conversational LLM with original personality & SQLite memory
    final history = await _memory.recentTurns(limit: 10);
    final memories = await _memory.recentMemories(limit: 10);
    final snap = _navigation.snapshot;
    final navContext = snap.active
        ? 'Active route to ${snap.destination}, remaining ${snap.remainingText}, '
            'ETA ${snap.etaText} (${snap.etaClock}), next maneuver: ${snap.nextStepText}'
        : null;

    final gem = await _gemini.generateReply(
      userText: prompt,
      history: history,
      memories: memories,
      navigationContext: navContext,
      realtimeContext: realtimeContext,
      isGuest: isGuest,
    );

    if (gem.isSuccess) {
      await _speakWithMemory(gem.text, emotion: gem.emotion);
      return;
    }

    // Graceful fallback when Gemini keys are not yet provisioned.
    await _speakWithMemory(
      gem.error ?? 'Gemini is unavailable right now.',
      emotion: 'curious',
    );
  }

  Future<void> _answerWhereToTurn() async {
    final snap = _navigation.snapshot;
    if (!snap.active) {
      await _speakWithMemory('No active route right now. Tell me where to go.');
      return;
    }
    final step = snap.nextStepText.isNotEmpty
        ? 'In ${snap.nextStepDistanceText}, ${snap.nextStepText}.'
        : 'Continue on your current route toward ${snap.destination}.';
    _lastNavInstruction = step;
    await _speakWithMemory(step);
  }

  Future<void> _answerRepeatInstruction() async {
    final snap = _navigation.snapshot;
    if (_lastNavInstruction.isNotEmpty) {
      await _speakWithMemory(_lastNavInstruction);
      return;
    }
    if (snap.active && snap.nextStepText.isNotEmpty) {
      final msg = 'In ${snap.nextStepDistanceText}, ${snap.nextStepText}.';
      _lastNavInstruction = msg;
      await _speakWithMemory(msg);
      return;
    }
    await _speakWithMemory('There is no previous navigation instruction yet.');
  }

  Future<void> _answerHowFar() async {
    final snap = _navigation.snapshot;
    if (!snap.active) {
      await _speakWithMemory('No destination is set right now.');
      return;
    }
    await _speakWithMemory(
      '${snap.destination} is ${snap.remainingText} away, about ${snap.etaText} arriving around ${snap.etaClock}.',
    );
  }

  Future<void> _speakWithMemory(
    String text, {
    String emotion = 'Talking',
  }) async {
    await _memory.appendTurn('assistant', text);
    await _speakWithEdgeTts(text, emotion: emotion);
  }

  Future<void> _speakWithEdgeTts(
    String text, {
    required String emotion,
  }) async {
    _idleResetTimer?.cancel();
    _state = 'speaking';
    _emotion = emotion;
    _reply = text;
    notifyListeners();

    final bridgeUrl = await _credentials.getFastApiBridgeUrl();
    final played = await _tts.speak(
      text,
      emotion: emotion,
      fastApiBridgeUrl: bridgeUrl,
    );

    if (!played) {
      // Keep caption readable briefly if audio synthesis failed offline.
      _scheduleIdleReturn(const Duration(seconds: 4));
      return;
    }

    if (_state == 'speaking') {
      _state = 'idle';
      _emotion = 'idle';
      notifyListeners();
    }
  }

  void _scheduleIdleReturn(Duration delay) {
    _idleResetTimer?.cancel();
    _idleResetTimer = Timer(delay, () {
      _state = 'idle';
      _emotion = 'idle';
      notifyListeners();
    });
  }

  @override
  void dispose() {
    _idleResetTimer?.cancel();
    _audioSub?.cancel();
    _audio.dispose();
    _tts.dispose();
    unawaited(_memory.close());
    super.dispose();
  }
}

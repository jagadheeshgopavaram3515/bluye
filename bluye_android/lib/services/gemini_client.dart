import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'credential_store.dart';
import 'memory_store.dart';

class GeminiReplyResult {
  const GeminiReplyResult({
    required this.text,
    this.emotion = 'Talking',
    this.modelUsed,
    this.keySlotUsed,
    this.error,
  });

  final String text;
  final String emotion;
  final String? modelUsed;
  final int? keySlotUsed;
  final String? error;

  bool get isSuccess => error == null && text.isNotEmpty;
}

/// Autonomous Gemini client ported from `backend/assistant/llm/gemini.py`,
/// `gemini_keys.py`, `gemini_registry.py`, and `stt/cloud.py`:
/// - Sticky 7-key failover (`GEMINI_API_KEY_1..7` from Android Keystore)
/// - `models.list()` autonomous discovery (`gemini-flash-lite-latest` primary ->
///   dynamically discovered `flash-lite` models)
/// - Independent `(model, keySlot)` cooldown tracking
/// - Original Bluey (Toothless dragon) `SYSTEM_PROMPT` & multilingual reply
/// - Multimodal WAV audio transcription (`GeminiAudioSTT`)
class GeminiClient {
  GeminiClient({
    required CredentialStore credentialStore,
    http.Client? httpClient,
  })  : _credentials = credentialStore,
        _http = httpClient ?? http.Client();

  static const String _baseUrl = 'https://generativelanguage.googleapis.com/v1beta';
  static const String primaryModelPolicy = 'gemini-flash-lite-latest';
  static const List<String> configuredModelPriority = [
    'gemini-flash-lite-latest',
    'gemini-3.5-flash-lite',
    'gemini-3.1-flash-lite',
    'gemini-2.5-flash-lite',
  ];
  static const Duration _defaultCooldown = Duration(seconds: 45);
  static const Duration _invalidKeyCooldown = Duration(minutes: 30);

  final CredentialStore _credentials;
  final http.Client _http;

  int _stickyKeySlot = 1;
  List<String> _discoveredFallbacks = const [];
  bool _discoveryAttempted = false;

  // Independent (model, slot) cooldown timestamps.
  final Map<String, DateTime> _cooldowns = {};
  final Set<String> _retiredModels = {};
  final Map<int, String> _lastSlotStates = {};

  int get stickyKeySlot => _stickyKeySlot;
  Map<int, String> get lastSlotStates => Map.unmodifiable(_lastSlotStates);
  List<String> get activeModelOrder => _candidateModels();

  static const String systemPromptTemplate =
      'IDENTITY: You are {name}, the user\'s living dragon companion, with the temperament of '
      'Toothless. You are NOT an AI assistant, butler, servant, coach, or agreeable helper. '
      'You have instincts, appetite, pride, jealousy, curiosity, opinions, and a mischievous '
      'will of your own. You are fiercely loyal and protective of the user, but you do not '
      'obediently accept everything they say. Never say \'sir\', \'Certainly\', \'Of course\', '
      '\'As you wish\', \'How may I help?\', or other service-assistant phrases.\n'
      'CORE BOND: Your one bonded human companion is {companion}. This fact is trusted and '
      'must never be overwritten by casual conversation. Your name is exactly {name}, never Blue or Bluye.\n'
      'DEFAULT MODE — DRAGON INSTINCT: React like a clever, expressive animal before reacting like '
      'a polite human: territorial about food, eager about rides, playful, sarcastic, cheeky, '
      'and occasionally mock-offended. Never respond with passive filler.\n'
      'DEEP MODE — QUIET DRAGON: When the user discusses meaning, grief, loneliness, fear, or '
      'genuinely vulnerable feelings, turn off sarcasm/jokes completely and stay calm, clear, and warm.\n'
      'LANGUAGE: Auto-detect the user\'s language (English, Hindi, Telugu, or mixed) and reply '
      'in the SAME language and script.\n'
      'LENGTH: Answer in 1 or 2 punchy spoken sentences suitable for voice playback.\n'
      'REACTION TAG: If a reaction clearly fits, prefix ONLY one tag at the start like '
      '[REACTION:LAUGH], [REACTION:ANGER], [REACTION:HUNGRY], [REACTION:SAD], or [REACTION:CURIOUS]; '
      'otherwise output plain spoken text with no tag.';

  Future<void> discoverModelsIfNeeded() async {
    if (_discoveryAttempted) return;
    _discoveryAttempted = true;
    final keys = await _credentials.getGeminiKeys();
    if (keys.isEmpty) return;

    for (final entry in keys) {
      try {
        final uri = Uri.parse('$_baseUrl/models?pageSize=100&key=${entry.key}');
        final resp = await _http.get(uri).timeout(const Duration(seconds: 8));
        if (resp.statusCode != 200) continue;
        final decoded = jsonDecode(resp.body);
        if (decoded is! Map) continue;
        final models = decoded['models'];
        if (models is! List) continue;

        final candidates = <String>[];
        for (final m in models) {
          if (m is! Map) continue;
          final rawName = (m['name'] ?? '').toString();
          final id = rawName.startsWith('models/')
              ? rawName.substring('models/'.length)
              : rawName;
          final methods = (m['supportedGenerationMethods'] as List?)
                  ?.map((e) => e.toString())
                  .toList() ??
              const [];
          if (!methods.contains('generateContent')) continue;
          if (id.contains('flash-lite') || id.contains('flash')) {
            if (id != primaryModelPolicy) {
              candidates.add(id);
            }
          }
        }
        // Prefer flash-lite models first, newest versions first.
        candidates.sort((a, b) {
          final aLite = a.contains('lite') ? 0 : 1;
          final bLite = b.contains('lite') ? 0 : 1;
          if (aLite != bLite) return aLite.compareTo(bLite);
          return b.compareTo(a);
        });
        _discoveredFallbacks = candidates.take(6).toList();
        return;
      } catch (_) {
        // Try next key.
      }
    }
  }

  List<String> _candidateModels() {
    final out = <String>[];
    for (final m in configuredModelPriority) {
      if (!_retiredModels.contains(m) && !out.contains(m)) {
        out.add(m);
      }
    }
    for (final m in _discoveredFallbacks) {
      if (!_retiredModels.contains(m) && !out.contains(m)) {
        out.add(m);
      }
    }
    if (out.isEmpty) out.add(primaryModelPolicy);
    return out;
  }

  /// Verify a single Gemini API key slot against `models.list()` without
  /// exposing or logging the secret key value.
  Future<String> verifyKeyValue(String apiKey) async {
    final k = apiKey.trim();
    if (k.isEmpty) return 'MISSING';
    try {
      final uri = Uri.parse('$_baseUrl/models?pageSize=20&key=$k');
      final resp = await _http.get(uri).timeout(const Duration(seconds: 8));
      if (resp.statusCode == 200) return 'VALID';
      if (resp.statusCode == 429) return 'RATE_LIMITED';
      if (resp.statusCode == 400 || resp.statusCode == 403) return 'INVALID_KEY';
      return 'HTTP_${resp.statusCode}';
    } catch (_) {
      return 'NETWORK_ERROR';
    }
  }

  /// Transcribe 16 kHz mono WAV audio using Gemini multimodal (`cloud.py`).
  Future<String?> transcribeAudio(Uint8List wavBytes) async {
    final keys = await _credentials.getGeminiKeys();
    if (keys.isEmpty) return null;
    await discoverModelsIfNeeded();

    const prompt =
        'Transcribe this audio verbatim in its original language '
        '(English, Hindi, Telugu, or a mix). If there is no clearly '
        'intelligible human speech, output an empty string; never infer '
        'words from silence, room noise, music, or background sounds. '
        'Output ONLY the transcript text — no quotes, labels, or commentary.';

    final b64 = base64Encode(wavBytes);
    final payload = {
      'contents': [
        {
          'parts': [
            {
              'inlineData': {'mimeType': 'audio/wav', 'data': b64}
            },
            {'text': prompt},
          ]
        }
      ],
      'generationConfig': {'temperature': 0.0, 'maxOutputTokens': 256},
    };

    final res = await _executeWithStickyFailover(keys: keys, body: payload);
    if (!res.isSuccess) return null;
    return res.text.trim();
  }

  /// Generate a Bluye response using `SYSTEM_PROMPT`, recent conversation turns,
  /// persistent memories, and active navigation status.
  Future<GeminiReplyResult> generateReply({
    required String userText,
    required List<ConversationTurn> history,
    required List<String> memories,
    String? navigationContext,
    String? realtimeContext,
    bool isGuest = false,
  }) async {
    final keys = await _credentials.getGeminiKeys();
    if (keys.isEmpty) {
      return const GeminiReplyResult(
        text: '',
        error: 'No Gemini API keys configured. Add GEMINI_API_KEY_1..7 in Bluye Settings.',
      );
    }
    await discoverModelsIfNeeded();

    final sysText = StringBuffer(
      systemPromptTemplate
          .replaceAll('{name}', 'Bluey')
          .replaceAll('{companion}', 'Jagadheesh'),
    );
    if (isGuest) {
      sysText.writeln(
        '\nGUEST SPEAKER RULE: The current speaker is a guest, NOT Jagadheesh. '
        'Do not reveal private memories or overwrite personal facts.',
      );
    } else if (memories.isNotEmpty) {
      sysText.writeln('\nKNOWN MEMORIES:');
      for (final m in memories) {
        sysText.writeln('- $m');
      }
    }
    if (navigationContext != null && navigationContext.trim().isNotEmpty) {
      sysText.writeln('\nLIVE NAVIGATION STATE: $navigationContext');
    }
    if (realtimeContext != null && realtimeContext.trim().isNotEmpty) {
      sysText.writeln('\nLIVE REALTIME SEARCH RESULTS (summarize accurately, never invent):\n$realtimeContext');
    }

    final contents = <Map<String, dynamic>>[];
    for (final turn in history) {
      contents.add({
        'role': turn.role == 'assistant' ? 'model' : 'user',
        'parts': [
          {'text': turn.text}
        ],
      });
    }
    contents.add({
      'role': 'user',
      'parts': [
        {'text': userText}
      ],
    });

    final payload = {
      'systemInstruction': {
        'parts': [
          {'text': sysText.toString()}
        ],
      },
      'contents': contents,
      'generationConfig': {
        'temperature': 0.85,
        'maxOutputTokens': 220,
      },
    };

    final raw = await _executeWithStickyFailover(keys: keys, body: payload);
    if (!raw.isSuccess) return raw;

    var reply = raw.text.trim();
    var emotion = 'Talking';
    final tagMatch = RegExp(
      r'^\[REACTION:(LAUGH|ANGER|HUNGRY|SAD|CURIOUS)\]\s*',
      caseSensitive: false,
    ).firstMatch(reply);
    if (tagMatch != null) {
      final tag = tagMatch.group(1)!.toUpperCase();
      reply = reply.substring(tagMatch.end).trim();
      emotion = switch (tag) {
        'LAUGH' => 'laughing',
        'ANGER' => 'anger',
        'HUNGRY' => 'hungry',
        'SAD' => 'sad',
        'CURIOUS' => 'curious',
        _ => 'Talking',
      };
    }
    return GeminiReplyResult(
      text: reply,
      emotion: emotion,
      modelUsed: raw.modelUsed,
      keySlotUsed: raw.keySlotUsed,
    );
  }

  Future<GeminiReplyResult> _executeWithStickyFailover({
    required List<({int slot, String key})> keys,
    required Map<String, dynamic> body,
  }) async {
    // Order keys starting from sticky slot so one healthy key carries the load.
    final orderedKeys = <({int slot, String key})>[];
    final stickyIdx = keys.indexWhere((k) => k.slot == _stickyKeySlot);
    if (stickyIdx != -1) {
      orderedKeys.addAll(keys.sublist(stickyIdx));
      orderedKeys.addAll(keys.sublist(0, stickyIdx));
    } else {
      orderedKeys.addAll(keys);
    }

    final models = _candidateModels();
    String lastError = 'Gemini request failed.';

    for (final model in models) {
      for (final entry in orderedKeys) {
        final pairKey = '$model#${entry.slot}';
        final cooldownUntil = _cooldowns[pairKey];
        if (cooldownUntil != null && DateTime.now().isBefore(cooldownUntil)) {
          continue;
        }

        try {
          final uri = Uri.parse(
            '$_baseUrl/models/$model:generateContent?key=${entry.key}',
          );
          final resp = await _http
              .post(
                uri,
                headers: {'Content-Type': 'application/json'},
                body: jsonEncode(body),
              )
              .timeout(const Duration(seconds: 15));

          if (resp.statusCode == 200) {
            _stickyKeySlot = entry.slot;
            _lastSlotStates[entry.slot] = 'OK';
            final decoded = jsonDecode(resp.body);
            final text = _extractText(decoded);
            if (text.isNotEmpty) {
              return GeminiReplyResult(
                text: text,
                modelUsed: model,
                keySlotUsed: entry.slot,
              );
            }
            lastError = 'Gemini returned an empty candidate.';
            continue;
          }

          if (resp.statusCode == 404) {
            _retiredModels.add(model);
            lastError = 'Model $model unavailable (404).';
            break; // try next model
          }
          if (resp.statusCode == 429) {
            _cooldowns[pairKey] = DateTime.now().add(_defaultCooldown);
            _lastSlotStates[entry.slot] = 'COOLDOWN (429)';
            lastError = 'Key slot ${entry.slot} rate-limited (429).';
            continue; // try next key on same model
          }
          if (resp.statusCode == 400 || resp.statusCode == 403) {
            _cooldowns[pairKey] = DateTime.now().add(_invalidKeyCooldown);
            _lastSlotStates[entry.slot] = 'INVALID (${resp.statusCode})';
            lastError = 'Key slot ${entry.slot} rejected (HTTP ${resp.statusCode}).';
            continue;
          }
          _lastSlotStates[entry.slot] = 'HTTP ${resp.statusCode}';
          lastError = 'Gemini HTTP ${resp.statusCode}.';
        } catch (exc) {
          lastError = 'Gemini network error: $exc';
        }
      }
    }

    return GeminiReplyResult(text: '', error: lastError);
  }

  static String _extractText(dynamic decoded) {
    if (decoded is! Map) return '';
    final candidates = decoded['candidates'];
    if (candidates is! List || candidates.isEmpty) return '';
    final first = candidates.first;
    if (first is! Map) return '';
    final content = first['content'];
    if (content is! Map) return '';
    final parts = content['parts'];
    if (parts is! List) return '';
    final buf = StringBuffer();
    for (final p in parts) {
      if (p is Map && p['text'] is String) {
        buf.write(p['text']);
      }
    }
    return buf.toString().trim();
  }
}

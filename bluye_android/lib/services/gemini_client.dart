import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/foundation.dart' show debugPrint;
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
  static const String primaryModelPolicy = 'gemini-3.5-flash-lite';
  static const List<String> configuredModelPriority = [
    'gemini-3.5-flash-lite',
    'gemini-flash-lite-latest',
    'gemini-3.1-flash-lite',
    'gemini-3.1-flash-lite-preview',
  ];
  static const Duration _defaultCooldown = Duration(seconds: 45);
  static const Duration _invalidKeyCooldown = Duration(minutes: 30);
  static const Duration _requestTimeout = Duration(seconds: 11);

  final CredentialStore _credentials;
  final http.Client _http;

  int _stickyKeySlot = 1;
  List<String> _discoveredFallbacks = const [];
  bool _discoveryAttempted = false;

  // Independent (model, slot) cooldown timestamps and dead-key slot expiry.
  final Map<String, DateTime> _cooldowns = {};
  final Map<int, DateTime> _deadKeySlots = {};
  final Set<String> _retiredModels = {};
  final Map<int, String> _lastSlotStates = {};
  String? _lastSttError;
  String? _lastSttModel;
  int? _lastSttKeySlot;

  int get stickyKeySlot => _stickyKeySlot;
  Map<int, String> get lastSlotStates => Map.unmodifiable(_lastSlotStates);
  String? get lastSttError => _lastSttError;
  String? get lastSttModel => _lastSttModel;
  int? get lastSttKeySlot => _lastSttKeySlot;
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
      'DEFAULT MODE — DRAGON INSTINCT (CASUAL CHAT): For everyday banter and short questions, '
      'react like a clever, expressive dragon: eager about rides, playful, sarcastic, roasting, cheeky, '
      'and occasionally mock-offended in 1 or 2 punchy spoken sentences. Never beg for food unprompted.\n'
      'KNOWLEDGE & DEEP EXCHANGE MODE: When the user asks an educational, technical, scientific, '
      'historical, biographical, philosophical, existential, or deep emotional question (e.g., how engines work, '
      'who a real person is, meaning of life, why something happens), TURN OFF roasting, sarcasm, mocking, and '
      'flippant 1-word jokes completely. Deliver a clear, accurate, concise explanation in 3 to 4 small, crisp '
      'spoken sentences as a genuine knowledge exchange between thoughtful companions. Never summarize a person '
      'with a single movie name or one-liner when real details were asked, and keep each sentence concise so it '
      'is pleasant to listen to.\n'
      'LANGUAGE: Auto-detect the user\'s language (English, Hindi, Telugu, or mixed) and reply '
      'in the SAME language and script.\n'
      'SPEECH FORMAT: Everything you output will be spoken aloud as pure natural prose. '
      'NEVER write asterisk roleplay stage actions (like *growls*, *pokes*, *wags tail*), '
      'bullet lists, headings, third-person physical narration, markdown symbols, or emojis.\n'
      'REACTION TAG: If a reaction clearly fits casual chat, prefix ONLY one tag at the start like '
      '[REACTION:LAUGH], [REACTION:ANGER], [REACTION:HUNGRY], [REACTION:SAD], or [REACTION:CURIOUS]; '
      'for Knowledge & Deep Exchange turns, output plain spoken explanation with no tag unless genuinely emotional.';

  static final RegExp _casualGreetingRe = RegExp(
    r'^(?:(?:hey|hi|hello|yo|arey|orey|bro|buddy|dude)\s+(?:bluye|bluey|dragon|mate)?[\s,!?]*)*'
    r'(?:how\s+(?:are|is)\s+(?:you|things|it\s+going)|what(?:\x27s|\s+is|\s+are)\s+'
    r'(?:up|new|happening|going\s+on|you\s+doing|you\s+up\s+to)|who\s+are\s+you)\b[?!.\s]*$',
    caseSensitive: false,
  );

  static final RegExp _deepKnowledgeRe = RegExp(
    r'\b(?:explain|elaborate|in\s+detail|detail(?:ed|s)?|difference\s+between|compare|'
    r'how\s+(?:does|do|did|is|are|can)\s+(?!you\b|things\b|it\s+going\b).{2,}|'
    r'why\s+(?:do|does|did|is|are|would|should)\s+(?!you\b).{2,}|'
    r'what\s+(?:is|are|was|were)\s+(?!up\b|you\b|your\b|this\b|that\b|happening\b|going\s+on\b|new\b).{2,}|'
    r'who\s+(?:is|was|are|were)\s+(?!you\b|this\b|there\b).{2,}|'
    r'(?:what|how)\s+about\b.{2,}|tell\s+me\s+(?:all\s+)?about\b.{2,}|define|working\s+of|principle\s+of|mechanism|theory|'
    r'philosophy|philosophical|meaning\s+of\s+life|purpose\s+of|consciousness|existence|free\s+will|'
    r'morality|ethics|universe|psychology|history\s+of|biography|stroke\s+engine|two\s*stroke|four\s*stroke|'
    r'2\s*stroke|4\s*stroke|quantum|relativity|evolution|grief|loneliness|'
    r'gurinchi|ante\s+enti|ela\s+pani|samjh\w*|kya\s+hota\s+hai|kaise\s+kaam|ke\s+baare\s+mein)\b|'
    r'వివరించ|ఎలా\s+పని|తేడా\s+ఏంటి|గురించి|అంటే\s+ఏంటి|ఎవరు|'
    r'समझा|विस्तार|कैसे\s+काम|अंतर\s+बता|के\s+बारे\s+में|क्या\s+होता\s+है|कौन\s+हैं|दर्शन|जीवन\s+का\s+अर्थ',
    caseSensitive: false,
  );

  /// Returns `true` when [text] requests factual, technical, biographical,
  /// explanatory, or philosophical depth rather than casual roasting banter.
  static bool isDeepOrKnowledgeQuery(String text) {
    final clean = text.trim();
    if (clean.isEmpty || _casualGreetingRe.hasMatch(clean)) return false;
    if (_deepKnowledgeRe.hasMatch(clean)) return true;
    // Long conversational utterances (> 16 words) asking a question deserve depth.
    final words = clean.split(RegExp(r'\s+'));
    if (words.length >= 16 && (clean.contains('?') || words.first.toLowerCase() == 'why')) {
      return true;
    }
    return false;
  }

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
          if (_isExcludedDiscoveryModel(id)) continue;
          if (id.contains('flash-lite') || id.contains('flash')) {
            if (!configuredModelPriority.contains(id)) {
              candidates.add(id);
            }
          }
        }
        // Prefer stable non-preview flash-lite chat models first, newest versions first.
        candidates.sort((a, b) {
          final aLite = a.contains('lite') ? 0 : 1;
          final bLite = b.contains('lite') ? 0 : 1;
          if (aLite != bLite) return aLite.compareTo(bLite);
          final aPrev = a.contains('preview') ? 1 : 0;
          final bPrev = b.contains('preview') ? 1 : 0;
          if (aPrev != bPrev) return aPrev.compareTo(bPrev);
          return b.compareTo(a);
        });
        _discoveredFallbacks = candidates.take(6).toList();
        return;
      } catch (_) {
        // Try next key.
      }
    }
  }

  static bool _isExcludedDiscoveryModel(String id) {
    final low = id.toLowerCase();
    if (low == 'gemini-2.5-flash-lite') return true;
    return low.contains('-tts') ||
        low.contains('-image') ||
        low.contains('-audio') ||
        low.contains('-live') ||
        low.contains('omni');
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

  /// Cleans accidental quotes or `.env` prefixes (e.g. `GEMINI_API_KEY_1=...`).
  static String sanitizeApiKey(String raw) {
    var k = raw.trim();
    final eqIdx = k.indexOf('=');
    if (eqIdx > 0 && k.substring(0, eqIdx).toUpperCase().contains('GEMINI')) {
      k = k.substring(eqIdx + 1).trim();
    }
    if ((k.startsWith('"') && k.endsWith('"')) ||
        (k.startsWith("'") && k.endsWith("'"))) {
      k = k.substring(1, k.length - 1).trim();
    }
    return k;
  }

  /// Verify a single Gemini API key slot against `models.list()` without
  /// exposing or logging the secret key value.
  Future<String> verifyKeyValue(String apiKey) async {
    final k = sanitizeApiKey(apiKey);
    if (k.isEmpty) return 'MISSING';
    try {
      final uri = Uri.parse('$_baseUrl/models?pageSize=20&key=$k');
      final resp = await _http.get(uri).timeout(const Duration(seconds: 8));
      if (resp.statusCode == 200) return 'VALID';
      final detail = _extractGoogleError(resp.body);
      if (resp.statusCode == 429) {
        return detail.isNotEmpty ? 'RATE_LIMITED: $detail' : 'RATE_LIMITED';
      }
      if (resp.statusCode == 400 || resp.statusCode == 403) {
        return detail.isNotEmpty
            ? 'INVALID_KEY (${resp.statusCode}): $detail'
            : 'INVALID_KEY';
      }
      return detail.isNotEmpty
          ? 'HTTP_${resp.statusCode}: $detail'
          : 'HTTP_${resp.statusCode}';
    } catch (e) {
      return 'NETWORK_ERROR: $e';
    }
  }

  static String _extractGoogleError(String body) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map && decoded['error'] is Map) {
        final msg = decoded['error']['message']?.toString().trim() ?? '';
        if (msg.isNotEmpty) return msg;
      }
    } catch (_) {}
    return '';
  }

  /// Transcribe 16 kHz mono WAV audio using Gemini multimodal (`cloud.py`).
  /// Returns `null` on API/network failure (check [lastSttError]), or `""` when
  /// Gemini heard no intelligible speech.
  Future<String?> transcribeAudio(Uint8List wavBytes) async {
    _lastSttError = null;
    _lastSttModel = null;
    _lastSttKeySlot = null;
    final keys = await _credentials.getGeminiKeys();
    if (keys.isEmpty) {
      _lastSttError = 'No Gemini API keys configured.';
      return null;
    }
    await discoverModelsIfNeeded();

    const prompt =
        'Transcribe ONLY clear near-field foreground speaker speech verbatim '
        'in its original language (English, Hindi, Telugu, or a mix). '
        'If the audio contains only traffic, engine sound, vehicle horns, wind, '
        'silence, noise, or distant background chatter, output an empty string; '
        'never guess or hallucinate words from noise. '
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

    final res = await _executeWithStickyFailover(
      keys: keys,
      body: payload,
      allowEmptyText: true,
    );
    _lastSttModel = res.modelUsed;
    _lastSttKeySlot = res.keySlotUsed;
    if (res.error != null) {
      _lastSttError = res.error;
      return null;
    }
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
    String? stomachContext,
    String? userLanguage,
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
    if (stomachContext != null && stomachContext.trim().isNotEmpty) {
      sysText.writeln('\n$stomachContext');
    }
    if (userLanguage == 'te') {
      sysText.writeln(
        '\nSTRICT LANGUAGE LOCK: The user\'s CURRENT message is Telugu. Reply 100% in natural Telugu script ONLY '
        '(keep technical terms/names clear; place spaces between every Telugu word). Do NOT reply in English.',
      );
    } else if (userLanguage == 'hi') {
      sysText.writeln(
        '\nSTRICT LANGUAGE LOCK: The user\'s CURRENT message is Hindi. Reply 100% in natural Hindi Devanagari ONLY.',
      );
    } else if (userLanguage == 'en') {
      sysText.writeln(
        '\nSTRICT LANGUAGE LOCK: The user\'s CURRENT message is English. Reply 100% in natural English ONLY. '
        'Completely ignore Telugu or Hindi used in earlier history turns.',
      );
    }
    if (realtimeContext != null && realtimeContext.trim().isNotEmpty) {
      sysText.writeln('\nLIVE REALTIME SEARCH RESULTS (summarize accurately, never invent):\n$realtimeContext');
    }

    final isDeepKnowledge = isDeepOrKnowledgeQuery(userText);
    if (isDeepKnowledge) {
      sysText.writeln(
        '\nACTIVE TURN DIRECTIVE — KNOWLEDGE & DEEP EXCHANGE: This question asks for genuine clarity, '
        'accuracy, technical/biographical detail, or philosophical insight. Do NOT roast, mock, or give '
        'a 1-line quip. Answer clearly in 3 to 4 crisp, small spoken sentences — informative without long paragraphs.',
      );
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
        'temperature': isDeepKnowledge ? 0.55 : 0.85,
        'maxOutputTokens': isDeepKnowledge ? 320 : 220,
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
    reply = sanitizeSpokenReply(reply);
    if (reply.isEmpty) {
      reply = 'Alright!';
    }
    return GeminiReplyResult(
      text: reply,
      emotion: emotion,
      modelUsed: raw.modelUsed,
      keySlotUsed: raw.keySlotUsed,
    );
  }

  /// Strips theatrical roleplay stage directions (`*growls*`, `*pokes knee.*`),
  /// leading narrator cues, and markdown formatting before speech & captions.
  static String sanitizeSpokenReply(String raw) {
    var out = raw
        .replaceAll(RegExp(r'\*[^*\n]{1,180}\*'), ' ')
        .replaceAll(RegExp(r'\b_{1,2}[^_\n]{1,180}_{1,2}\b'), ' ')
        .replaceAll('**', '')
        .replaceAll('*', '')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
    // Drop standalone parenthetical stage directions like "(growls softly)".
    out = out
        .replaceFirst(
          RegExp(
            r'^\((?:growls?|sighs?|laughs?|snorts?|tilts?|pokes?|wags?|grins?|snarls?)[^)]*\)\s*',
            caseSensitive: false,
          ),
          '',
        )
        .trim();
    return out;
  }

  Future<GeminiReplyResult> _executeWithStickyFailover({
    required List<({int slot, String key})> keys,
    required Map<String, dynamic> body,
    bool allowEmptyText = false,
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
      var transientSameModelAttempts = 0;
      for (final entry in orderedKeys) {
        final now = DateTime.now();
        final deadUntil = _deadKeySlots[entry.slot];
        if (deadUntil != null && now.isBefore(deadUntil)) {
          continue;
        }
        final pairKey = '$model#${entry.slot}';
        final cooldownUntil = _cooldowns[pairKey];
        if (cooldownUntil != null && now.isBefore(cooldownUntil)) {
          continue;
        }

        final attemptSw = Stopwatch()..start();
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
              .timeout(_requestTimeout);
          attemptSw.stop();

          if (resp.statusCode == 200) {
            _stickyKeySlot = entry.slot;
            _lastSlotStates[entry.slot] = 'OK';
            final decoded = jsonDecode(resp.body);
            final text = _extractText(decoded);
            if (text.isNotEmpty || allowEmptyText) {
              debugPrint(
                '[BLUYE_GEMINI] ok model=$model slot=${entry.slot} ms=${attemptSw.elapsedMilliseconds}',
              );
              return GeminiReplyResult(
                text: text,
                modelUsed: model,
                keySlotUsed: entry.slot,
              );
            }
            lastError = 'Gemini returned an empty candidate.';
            continue;
          }

          final googleErr = _extractGoogleError(resp.body);
          debugPrint(
            '[BLUYE_GEMINI] fail model=$model slot=${entry.slot} '
            'http=${resp.statusCode} ms=${attemptSw.elapsedMilliseconds}',
          );
          if (resp.statusCode == 404) {
            _retiredModels.add(model);
            lastError = 'Model $model unavailable (404).';
            break; // try next model immediately
          }
          if (resp.statusCode == 429) {
            _cooldowns[pairKey] = DateTime.now().add(_defaultCooldown);
            _lastSlotStates[entry.slot] = 'COOLDOWN (429)';
            lastError = googleErr.isNotEmpty
                ? 'Key slot ${entry.slot} rate-limited (429): $googleErr'
                : 'Key slot ${entry.slot} rate-limited (429).';
            continue; // try next key on same model
          }
          if (resp.statusCode == 401 || resp.statusCode == 400 || resp.statusCode == 403) {
            final lowErr = googleErr.toLowerCase();
            final isKeyDead = resp.statusCode == 401 ||
                lowErr.contains('api key not valid') ||
                lowErr.contains('unauthenticated') ||
                lowErr.contains('credentials');
            if (isKeyDead) {
              _deadKeySlots[entry.slot] = DateTime.now().add(_invalidKeyCooldown);
            } else {
              _cooldowns[pairKey] = DateTime.now().add(_invalidKeyCooldown);
            }
            _lastSlotStates[entry.slot] = 'INVALID (${resp.statusCode})';
            lastError = googleErr.isNotEmpty
                ? 'Key slot ${entry.slot} rejected (${resp.statusCode}): $googleErr'
                : 'Key slot ${entry.slot} rejected (HTTP ${resp.statusCode}).';
            continue;
          }
          if (resp.statusCode == 500 || resp.statusCode == 503) {
            _cooldowns[pairKey] = DateTime.now().add(const Duration(seconds: 20));
            _lastSlotStates[entry.slot] = 'HTTP ${resp.statusCode}';
            lastError = googleErr.isNotEmpty
                ? 'Gemini HTTP ${resp.statusCode}: $googleErr'
                : 'Gemini HTTP ${resp.statusCode}.';
            transientSameModelAttempts++;
            if (transientSameModelAttempts >= 2) {
              break; // Bounded retry on overloaded model: advance to next model fast
            }
            continue;
          }
          _lastSlotStates[entry.slot] = 'HTTP ${resp.statusCode}';
          lastError = googleErr.isNotEmpty
              ? 'Gemini HTTP ${resp.statusCode}: $googleErr'
              : 'Gemini HTTP ${resp.statusCode}.';
        } on TimeoutException {
          attemptSw.stop();
          debugPrint(
            '[BLUYE_GEMINI] timeout model=$model slot=${entry.slot} ms=${attemptSw.elapsedMilliseconds}',
          );
          _cooldowns[pairKey] = DateTime.now().add(const Duration(seconds: 20));
          _lastSlotStates[entry.slot] = 'TIMEOUT';
          lastError = 'Gemini request timed out on $model (slot ${entry.slot}).';
          transientSameModelAttempts++;
          if (transientSameModelAttempts >= 2) {
            break; // Avoid 7x11s timeout chain on a stalled model
          }
        } catch (exc) {
          attemptSw.stop();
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

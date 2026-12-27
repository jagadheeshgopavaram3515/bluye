# Personality preservation
VERIFIED: backend/assistant/llm/gemini.py SYSTEM_PROMPT and GeminiClient._build_prompt define character and context. Short source excerpts: “the user's living dragon companion” and “Use dry sarcasm, cheeky challenges”. Preserve the full source prompt as a versioned UTF-8 asset, not this abbreviated description.

The prompt defines companion identity, default playful dragon behavior, serious/deep mode, protective judgment, short spoken responses, navigation behavior, topic discipline and language/script matching. Do not turn rude/playful characterization into generic politeness or remove its existing distress safeguards. Identity wording uses configured ASSISTANT_NAME and PRIMARY_COMPANION_NAME; preserve exact configured output rather than correcting spellings based on marketing name.

_build_prompt classifies primary/guest speaker, hides primary memory/history from guests, injects real date/time and schedule rules, builds memory context and history and adds untrusted realtime evidence. _remember_current_speaker gates memory writes. These heuristics are not biometric authentication.

Stage 1 understanding, llm/interpretation.py reconciliation, llm/response_guard.py align_response and emotion/controller.py EmotionalController collectively govern affect and reaction. Port their controlled vocabularies, thresholds, guard precedence, history and repeat rules as contracts. Do not conflate genuine user anger with MOCK_ANNOYED avatar playback.

VoiceController PICKUP_LINE is a frontend greeting; api/websocket.py has deterministic beast/phone acknowledgements. Those are also personality surfaces. tts/engine.py detect_voice/style_for and config.VOICE_MAP control spoken identity. Preserve reaction assets and ordered reaction/TTS ownership from BluyeAvatar, including interruption behavior.

Target: Flutter presents responses; one Bluye conversation engine owns prompts and decisions. No SpaceJump planner or second personality. Golden fixtures should compare prompt sections, guest boundaries, current-language output, serious distress handling and action acknowledgements. Exact stochastic wording cannot be promised across provider/model changes. Behavioral equivalence REQUIRES TESTING; source responsibilities VERIFIED.


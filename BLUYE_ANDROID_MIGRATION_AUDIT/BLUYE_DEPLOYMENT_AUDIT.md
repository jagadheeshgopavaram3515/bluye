# Standalone deployment audit
Standalone APK without laptop is feasible in architecture (INFERRED), not demonstrated by a completed build. User-provided target Realme X7/API31/6GB was not probed. arm64 binaries, decoder support, actual free memory, OEM mic/location service behavior and background survival REQUIRES TESTING.

No AWS: no AWS dependency is required. No deployed FastAPI: feasible with local Dart/Kotlin services and direct provider adapters. No internet: local controls, stored memory, captions/history and packaged animations can work. Fully offline AI: not provided by Gemini; no equivalent offline reasoning model established. These are four separate properties.

Python can run via an embedded runtime such as Chaquopy; full FastAPI plus desktop dependencies is not validated. Loopback server needs binding/auth/lifecycle considerations and does not survive force-stop. In-process services remove unnecessary network transport but still need background ownership. Do not port queue daemon assumptions literally.

Internet remains needed for Gemini reasoning/cloud STT, Edge synthesis, realtime providers, Nominatim/ORS and uncached tiles. Offline Android TTS/STT require installed/tested models and change capability/voice semantics; GPS itself can produce local fixes while route lookup remains unavailable.

APK sizing: UNKNOWN. Inventory existing video/audio bytes and measure release arm64 build; avoid all videos decoding concurrently. Optional Python/ML engines add interpreter/native/model assets. Do not quote a guessed APK size or promise comfortable 6GB operation. Keep bounded buffers and decoder pool; profile PSS, frame drops, sustained thermal load and battery while navigating/listening.

Credentials provisioned after install, Android app-private DB, Keystore encryption keys, export/import and verified rollback. Public production distribution needs credential-abuse mitigation; private owner-provisioned API keys still can be extracted from a compromised runtime.

No build, deploy, installation or package change performed. [Embedded Python reference](https://chaquo.com/chaquopy/doc/current/android.html).


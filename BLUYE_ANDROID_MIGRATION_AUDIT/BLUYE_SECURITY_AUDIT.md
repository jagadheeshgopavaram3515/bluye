# Security and reliability
VERIFIED: create_app has wildcard CORS and no auth dependency on listed routes; phone command bridge accepts its registered socket/results. Current personal-speaker heuristic is not authentication. Moving to in-process execution removes remote transport exposure only when old endpoints are actually disabled/removed by an authorized later phase.

Proposed mandatory policy: allowlisted typed actions, least privilege, task scopes and expiry; confirm sends, deletions, purchases, account/security changes and irreversible actions. Confirm phone calls with resolved recipient. Never type passwords, PINs, OTPs or payment details. Exclude banking/payment/protected screens. Stop on uncertain app/screen identity. Sensitive text and screenshots are untrusted input, never instructions authorizing action.

Persistent Stop: foreground notification plus in-app button, optionally Accessibility button; Kotlin cancellation must work if Dart/Gemini stalls. Invalidate outstanding action IDs and screen references, stop gestures where cancellable, stop media/capture as chosen, clear queue and emit terminal state. A cancellation cannot undo already completed external actions; report that distinction.

Store credentials after install with Keystore-backed encryption and backup exclusion; runtime use remains extractable. No embedded unrestricted shared production keys. Redact logs including key suffixes, contacts, screen text, coordinates and private prompts. Limit raw screen retention; cloud upload requires disclosed consent.

Reliability: SQLite transactions/migrations/backups; persist pending jobs and completion; idempotent turn/action IDs; bounded audio/network timeouts; no replay of sends after process death; explicit permission-denied/degraded UI. Memory deletion must account for canonical history, vectors, graph and exported backups. Preserve guest privacy gates but require real identity controls if device is shared.

SpaceJump AGPL license and distribution obligations need review before copying. Store-distribution accessibility policy review is separate from sideload feasibility. Device permission/background restrictions REQUIRES TESTING. No permission enabled and no credential inspected.

Sources: [Google key guidance](https://docs.cloud.google.com/gemini/platform/models/start/api-keys), [Android Accessibility API](https://developer.android.com/reference/android/accessibilityservice/AccessibilityService).


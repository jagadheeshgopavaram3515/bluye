# Tool migration matrix
VERIFIED backend/assistant/tools/registry.py:build_default_registry registers 13 tools; router.py:_deterministic/try_tools and executor.py own routing/execution. Registry to_function_declarations exports schemas; allowlisting alone does not establish every handler is safe for every Android use.
| Registered tool | Classification | Android implementation | Status/limitations |
|---|---|---|---|
| open_app | ADAPT | Kotlin intents/package resolution | Preserve intent; app installed/visible |
| close_app | REPLACE platform mechanism | Home/recents with verified UI action | Cannot promise force-stop other apps |
| list_running_apps | ADAPT | Visible/accessible apps or consented usage access | No unrestricted process list |
| find_file | ADAPT | Storage Access Framework/document provider | Only granted trees |
| search_files | ADAPT | Same scoped repository | No arbitrary home directory |
| open_file | ADAPT | content URI + ACTION_VIEW | MIME grants; no host paths |
| open_folder | ADAPT | document provider picker | Not Windows Explorer |
| recent_files | ADAPT | granted-document metadata | OS-wide recents unavailable by default |
| open_url | PRESERVE intent/ADAPT handler | ACTION_VIEW | URL scheme validation |
| google_search | ADAPT | external browser search URL | Network; distinct from realtime evidence |
| youtube_search | ADAPT | app/web deep link | Search is not guaranteed media playback |
| read_page | REPLACE runtime mechanism | HTTP article extraction / explicit browser observation | Playwright Chromium not stock Android WebView |
| get_page_title | ADAPT | HTTP parsing or visible browser page | Consent/session-dependent |

Desktop apps.py uses app aliases/process operations, files.py desktop path assumptions and browser.py Playwright/desktop browser. Preserve result schemas and deterministic-first routing, but replace incompatible execution. No arbitrary shell tool should be added.

Other capabilities outside registry: websocket beast mode, phone actions, realtime search, navigation/places, reminders, memory and date/time commands. Preserve each through dedicated services; do not mistake a registry inventory for all capabilities.

Phone prototype routes battery.status, music play/pause/resume/stop/next/previous/volume, call dial/answer/reject/end and contacts.search. Actual handlers determine availability; media and in-call functions include placeholders. Frontend or router registration is not implementation proof.

All sends/deletes/purchases/account changes require explicit confirmation; destructive desktop semantics must not be emulated silently. File reads require granted scope, contact/screen access requires permission, cloud tool selection requires internet. Source tool set remains untouched.


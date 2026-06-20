"""
File access (Phase 3) — STRICTLY READ-ONLY.

There is NO delete, rename, move, write or overwrite anywhere in this module —
by design. Bluye can only:

  * find_file(filename)   — locate files by (partial) name
  * search_files(keyword) — locate files whose name contains a keyword
  * open_file(path)       — open a file with its default app (launch, not edit)
  * open_folder(path)     — reveal a folder in Explorer
  * recent_files()        — list recently modified files

Searches are confined to a configured set of safe roots (the user's home and
its common subfolders by default, see ``config.TOOLS_FILE_ROOTS``) so we never
crawl the whole disk or system directories.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import List, Optional

from assistant import config
from assistant.core.log import get
from assistant.tools.schemas import fail, ok

log = get("tools")

# Folders we never descend into while searching (noise + huge + sensitive).
_SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", "venv", "env", ".venv",
    "site-packages", "AppData", "$Recycle.Bin", "Windows", "Program Files",
    "Program Files (x86)", ".cache", "dist", "build", ".next",
}
# Cap how much we scan so a voice command can't hang on a giant tree.
_MAX_SCAN_ENTRIES = 60000
_MAX_RESULTS = 25


def _safe_roots() -> List[Path]:
    """Resolved, existing search roots (from config; defaults to home folders)."""
    roots: List[Path] = []
    for raw in config.TOOLS_FILE_ROOTS:
        try:
            p = Path(os.path.expandvars(os.path.expanduser(raw))).resolve()
            if p.exists() and p.is_dir():
                roots.append(p)
        except Exception:
            continue
    # De-dup while preserving order.
    seen = set()
    uniq = []
    for p in roots:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def _is_within_roots(path: Path, roots: List[Path]) -> bool:
    """True if ``path`` lives inside one of the allowed roots (no escaping)."""
    try:
        rp = path.resolve()
    except Exception:
        return False
    for root in roots:
        try:
            rp.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def _walk(roots: List[Path]):
    """Yield files under the roots, skipping noisy/system dirs, bounded."""
    scanned = 0
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            # Prune skip-dirs in place so os.walk doesn't descend into them.
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS
                           and not d.startswith(".")]
            for fn in filenames:
                scanned += 1
                if scanned > _MAX_SCAN_ENTRIES:
                    log.info("[FILES] scan cap reached (%d entries)", _MAX_SCAN_ENTRIES)
                    return
                yield Path(dirpath) / fn


def _match(filename: str, needle: str) -> bool:
    return needle in filename.lower()


# --------------------------------------------------------------------------- #
# Public tool handlers.
# --------------------------------------------------------------------------- #
def find_file(filename: str) -> dict:
    """Find files whose name matches ``filename`` (substring, case-insensitive)."""
    needle = (filename or "").strip().lower()
    if not needle:
        return fail("What file should I look for?", error="empty_query")
    roots = _safe_roots()
    if not roots:
        return fail("I have no folders I'm allowed to search.",
                    error="no_roots")
    matches: List[str] = []
    for path in _walk(roots):
        if _match(path.name, needle):
            matches.append(str(path))
            if len(matches) >= _MAX_RESULTS:
                break
    if not matches:
        return fail(f"I couldn't find anything matching '{filename}'.",
                    error="not_found", data=[])
    head = Path(matches[0]).name
    msg = (f"Found {head}." if len(matches) == 1
           else f"Found {len(matches)} files matching '{filename}', "
                f"the first is {head}.")
    return ok(msg, data=matches)


def search_files(keyword: str) -> dict:
    """Search file names for ``keyword`` (alias of find_file, friendlier message)."""
    kw = (keyword or "").strip()
    if not kw:
        return fail("What keyword should I search for?", error="empty_query")
    res = find_file(kw)
    if res["success"]:
        count = len(res.get("data") or [])
        res["message"] = f"Found {count} file(s) matching '{kw}'."
    return res


def open_file(path: str) -> dict:
    """Open a file with its default application (does NOT modify it)."""
    if not path:
        return fail("Which file should I open?", error="empty_path")
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.exists():
        return fail(f"I can't find that file: {path}", error="not_found")
    if not p.is_file():
        return fail(f"That's not a file: {path}", error="not_a_file")
    if not _is_within_roots(p, _safe_roots()):
        return fail("That file is outside the folders I'm allowed to open.",
                    error="outside_roots")
    try:
        # os.startfile is the read-only "open with default app" call on Windows.
        os.startfile(str(p))  # type: ignore[attr-defined]
        log.info("[FILES] opened file %s", p)
        return ok(f"Opening {p.name}.", data={"path": str(p)})
    except Exception as e:
        log.exception("[FILES] open_file failed")
        return fail(f"I couldn't open that file: {e}", error=str(e))


def open_folder(path: str) -> dict:
    """Open a folder in Windows Explorer. Accepts a path or a known folder name."""
    if not path:
        return fail("Which folder should I open?", error="empty_path")

    target = _resolve_folder(path)
    if target is None:
        return fail(f"I couldn't find a folder called '{path}'.",
                    error="not_found")
    try:
        # Use explorer.exe (subprocess, not os.system) to reveal the folder.
        subprocess.Popen(["explorer", str(target)], shell=False)
        log.info("[FILES] opened folder %s", target)
        return ok(f"Opening {target.name or str(target)}.", data={"path": str(target)})
    except Exception as e:
        log.exception("[FILES] open_folder failed")
        return fail(f"I couldn't open that folder: {e}", error=str(e))


def _resolve_folder(path: str) -> Optional[Path]:
    """Resolve a folder path, or a friendly name, to an existing directory."""
    raw = Path(os.path.expandvars(os.path.expanduser(path)))
    if raw.exists() and raw.is_dir():
        return raw

    roots = _safe_roots()
    name = path.strip().lower()
    # Common shortcut names first.
    home = Path.home()
    shortcuts = {
        "documents": home / "Documents",
        "downloads": home / "Downloads",
        "desktop": home / "Desktop",
        "pictures": home / "Pictures",
        "music": home / "Music",
        "videos": home / "Videos",
        "home": home,
    }
    if name in shortcuts and shortcuts[name].exists():
        return shortcuts[name]

    # Otherwise look for a directory whose name matches under the safe roots.
    for root in roots:
        for dirpath, dirnames, _ in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS
                           and not d.startswith(".")]
            for d in dirnames:
                if d.lower() == name or name in d.lower():
                    return Path(dirpath) / d
    return None


def recent_files(limit: int = 10) -> dict:
    """List the most recently modified files within the safe roots."""
    try:
        limit = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        limit = 10
    roots = _safe_roots()
    if not roots:
        return fail("I have no folders I'm allowed to search.", error="no_roots")

    scored: List[tuple] = []
    for path in _walk(roots):
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        scored.append((mtime, str(path)))
    if not scored:
        return ok("I didn't find any recent files.", data=[])
    scored.sort(reverse=True)
    top = [p for _, p in scored[:limit]]
    newest = Path(top[0]).name
    when = time.strftime("%b %d %H:%M", time.localtime(scored[0][0]))
    return ok(f"Your most recent file is {newest}, modified {when}.", data=top)

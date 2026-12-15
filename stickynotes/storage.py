"""Persistent storage shared by every note process.

All notes live in a single JSON file. Each note runs in its own process, so
every write is a read-modify-write cycle under an inter-process file lock and
is committed atomically (temp file + rename) with a one-generation backup.
"""
import contextlib
import json
import os
import shutil
import sys
import tempfile
import time
import uuid

from .colors import normalize_hex
from .constants import DEFAULT_COLOR, DEFAULT_CUSTOM
from .platform_utils import IS_WINDOWS, pid_alive

DATA_NAME = "sticky_notes.json"
SCHEMA_VERSION = 1
LOCK_TIMEOUT = 15.0  # seconds to wait for another process to finish writing


# ------------------------------------------------------------------- paths
def app_dir():
    """Folder of the executable (frozen build) or of the project (source run)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_user_dir():
    """Per-user data folder of the platform."""
    if IS_WINDOWS:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "StickyNotes")


def data_dir():
    """Where notes are stored, in priority order:

    1. $STICKYNOTES_DATA_DIR
    2. portable mode: next to the app if it already holds sticky_notes.json
       or a file named 'portable'
    3. the per-user data folder (%APPDATA%, ~/.local/share, ...)
    """
    forced = os.environ.get("STICKYNOTES_DATA_DIR")
    if forced:
        return os.path.abspath(forced)
    here = app_dir()
    if os.path.exists(os.path.join(here, DATA_NAME)) or os.path.exists(os.path.join(here, "portable")):
        return here
    return default_user_dir()


def data_file():
    return os.path.join(data_dir(), DATA_NAME)


def run_dir():
    """Folder of the small runtime files (pid files, raise requests)."""
    path = os.path.join(data_dir(), "run")
    os.makedirs(path, exist_ok=True)
    return path


# -------------------------------------------------------------- note model
def new_note(color=DEFAULT_COLOR, is_open=True, pos=None, text=""):
    """A fresh note dict with a stable identifier."""
    return {"id": uuid.uuid4().hex, "text": text, "color": normalize_hex(color),
            "tags": {}, "images": [], "open": bool(is_open), "pos": pos}


def clean_images(raw):
    """Validated images: dicts with an integer offset and non-empty base64 data."""
    out = []
    if not isinstance(raw, list):
        return out
    for im in raw:
        if not isinstance(im, dict):
            continue
        try:
            offset = int(im.get("offset", 0))
        except (TypeError, ValueError):
            continue
        data = im.get("data")
        if isinstance(data, str) and data:
            out.append({"offset": offset, "data": data})
    return out


def normalize_note(raw):
    """Validate one note read from disk; unknown or broken fields are repaired."""
    if not isinstance(raw, dict):
        raw = {}
    try:
        color = normalize_hex(raw.get("color", DEFAULT_COLOR))
    except ValueError:
        color = DEFAULT_COLOR
    return {
        "id": str(raw.get("id") or uuid.uuid4().hex),
        "text": str(raw.get("text", "")),
        "color": color,
        "tags": raw.get("tags") if isinstance(raw.get("tags"), dict) else {},
        "images": clean_images(raw.get("images")),
        "open": bool(raw.get("open", False)),
        "pos": raw.get("pos"),
    }


def normalize_data(raw):
    """Whole-file validation: dedupes ids, repairs notes and the custom colour."""
    if not isinstance(raw, dict):
        raw = {}
    try:
        custom = normalize_hex(raw.get("custom_color", DEFAULT_CUSTOM))
    except ValueError:
        custom = DEFAULT_CUSTOM
    notes, seen = [], set()
    for item in raw.get("notes", []) if isinstance(raw.get("notes"), list) else []:
        if not isinstance(item, dict):
            continue
        note = normalize_note(item)
        while note["id"] in seen:
            note["id"] = uuid.uuid4().hex
        seen.add(note["id"])
        notes.append(note)
    return {"version": SCHEMA_VERSION, "custom_color": custom, "notes": notes}


def note_title(note):
    """First non-empty line of the note (max 40 chars), used as window title."""
    for line in str(note.get("text", "")).splitlines():
        if line.strip():
            return line.strip()[:40]
    return "Note"


# ----------------------------------------------------------------- file I/O
def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read():
    """Current data (validated). Falls back to the backup if the file is corrupt."""
    path = data_file()
    for candidate in (path, path + ".bak"):
        try:
            return normalize_data(_load_json(candidate))
        except (OSError, ValueError):
            continue
    return normalize_data({})


@contextlib.contextmanager
def _locked():
    """Exclusive inter-process lock (msvcrt on Windows, flock elsewhere)."""
    os.makedirs(data_dir(), exist_ok=True)
    handle = open(data_file() + ".lock", "a+b")  # noqa: SIM115 (closed in finally)
    try:
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                handle.seek(0)
                if IS_WINDOWS:
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.02)
        try:
            yield
        finally:
            handle.seek(0)
            if IS_WINDOWS:
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()


def _atomic_write(path, data):
    fd, tmp = tempfile.mkstemp(prefix=".sticky_", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        try:  # keep the last *valid* generation as a backup
            _load_json(path)
            shutil.copyfile(path, path + ".bak")
        except (OSError, ValueError):
            pass
        for attempt in range(10):  # a virus scanner may briefly hold the target on Windows
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.05)
    finally:
        if os.path.exists(tmp):
            with contextlib.suppress(OSError):
                os.remove(tmp)


def update(mutator):
    """Read, let `mutator(data)` change the data in place, write; all under the lock.

    Returns the data as written."""
    with _locked():
        data = read()
        mutator(data)
        data = normalize_data(data)
        _atomic_write(data_file(), data)
        return data


# ---------------------------------------------------- per-note process files
def _safe(note_id):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(note_id))


def _pid_path(note_id):
    return os.path.join(run_dir(), _safe(note_id) + ".pid")


def _raise_path(note_id):
    return os.path.join(run_dir(), _safe(note_id) + ".raise")


def register_process(note_id):
    """Record the current process as the one displaying this note."""
    with open(_pid_path(note_id), "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))


def unregister_process(note_id):
    """Forget this process, only if the pid file is still ours."""
    path = _pid_path(note_id)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read().strip() != str(os.getpid()):
                return
        os.remove(path)
    except OSError:
        pass


def running_pid(note_id):
    """Pid of the live process displaying this note, or None."""
    try:
        with open(_pid_path(note_id), encoding="utf-8") as f:
            pid = int(f.read().strip() or 0)
    except (OSError, ValueError):
        return None
    return pid if pid_alive(pid) else None


def request_raise(note_id):
    """Ask the process displaying a note to come to the foreground."""
    try:
        with open(_raise_path(note_id), "w", encoding="utf-8") as f:
            f.write("raise")
    except OSError:
        pass


def consume_raise(note_id):
    """True (once) if a raise was requested for this note."""
    try:
        os.remove(_raise_path(note_id))
        return True
    except OSError:
        return False

"""Application layer: one process per note, shared JSON storage.

Each open note is displayed by its own process. That gives every note its own
taskbar button and preview on Windows, and keeps a crash in one note from
taking the others down. `launch_all` (no arguments) starts or raises one
process per open note; `run_note` is the body of a note process.
"""
import argparse
import logging
import logging.handlers
import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox

from . import storage
from .i18n import tr
from .platform_utils import child_executable, popen_kwargs, set_process_aumid, ui_family
from .window import NoteWindow

log = logging.getLogger("stickynotes")
RAISE_POLL_MS = 400


def setup_logging():
    """Log warnings and crashes to a rotating file (the app has no console)."""
    try:
        handler = logging.handlers.RotatingFileHandler(
            os.path.join(storage.data_dir(), "stickynotes.log"),
            maxBytes=256 * 1024, backupCount=1, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.WARNING)
    sys.excepthook = lambda *exc: log.critical("Uncaught exception", exc_info=exc)


APP_USER_MODEL_ID = "StickyNotes.App"


def app_user_model_id(_note_id=None):
    """Windows taskbar identity shared by every note process: all notes stack
    under one taskbar button, with one preview per note on hover."""
    return APP_USER_MODEL_ID


def spawn_note(note_id, near=None):
    """Start the process that displays one note, detached from the caller."""
    if getattr(sys, "frozen", False):
        cmd = [child_executable()]
    else:
        cmd = [child_executable(), "-m", "stickynotes"]
    cmd += ["--note", str(note_id)]
    if near:
        cmd += ["--near", ",".join(str(int(v)) for v in near)]
    kwargs = popen_kwargs()
    if not getattr(sys, "frozen", False):
        kwargs["cwd"] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    subprocess.Popen(cmd, **kwargs)


def launch_all():
    """Open every note flagged open (the first one if none is), once each.

    Notes that already have a live process are raised instead of duplicated."""
    def ensure_open(data):
        if not data["notes"]:
            data["notes"].append(storage.new_note())
        if not any(n["open"] for n in data["notes"]):
            data["notes"][0]["open"] = True

    data = storage.update(ensure_open)
    for note in data["notes"]:
        if not note["open"]:
            continue
        if storage.running_pid(note["id"]):
            storage.request_raise(note["id"])
        else:
            spawn_note(note["id"])


class NoteApp:
    """The state of one note process; the window talks to storage through it."""

    def __init__(self, root, note_id, near=None):
        self.root = root
        self.note_id = str(note_id)
        self.near = near
        self.win = None
        self._save_job = None
        data = storage.read()
        self.custom_color = data["custom_color"]
        found = next((n for n in data["notes"] if n["id"] == self.note_id), None)
        # Deleted between the launch request and this process starting: recreate it.
        self.note = found or {**storage.new_note(), "id": self.note_id}
        self.note["open"] = True

    # -- the interface used by NoteWindow --------------------------------
    def open_count(self):
        """Number of other notes currently displayed (used to cascade windows)."""
        return sum(1 for n in storage.read()["notes"]
                   if n["id"] != self.note_id and storage.running_pid(n["id"]))

    def list_notes(self):
        """[(id, title, is_open)] of all notes, read fresh from disk."""
        if self.win is not None:
            self.win.sync_to_data()
        out = []
        for n in storage.read()["notes"]:
            if n["id"] == self.note_id:
                out.append((n["id"], storage.note_title(self.note), True))
            else:
                out.append((n["id"], storage.note_title(n), bool(storage.running_pid(n["id"]))))
        return out

    def request_save(self):
        """Debounced save (400 ms after the last change)."""
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(400, self.save_now)

    def save_now(self):
        self._save_job = None
        if self.win is not None:
            self.win.sync_to_data()
        own, custom = dict(self.note), self.custom_color

        def mutate(data):
            data["custom_color"] = custom
            for i, n in enumerate(data["notes"]):
                if n["id"] == self.note_id:
                    data["notes"][i] = own
                    return
            data["notes"].append(own)

        try:
            storage.update(mutate)
        except OSError as exc:
            log.error("Save failed: %s", exc)
            parent = self.win.win if self.win is not None else self.root
            messagebox.showerror(tr("save_error_title"), tr("save_error") % exc, parent=parent)
        if self.win is not None:
            self.win.refresh_title()

    def add_note(self, color, near=None):
        note = storage.new_note(color)
        storage.update(lambda data: data["notes"].append(note))
        spawn_note(note["id"], near)

    def open_note(self, note_id, near=None):
        if note_id == self.note_id:
            self.win.raise_window()
        elif storage.running_pid(note_id):
            storage.request_raise(note_id)
        else:
            def mark_open(data):
                for n in data["notes"]:
                    if n["id"] == note_id:
                        n["open"] = True
            storage.update(mark_open)
            spawn_note(note_id, near)

    def close(self):
        """Close this note's window; the note stays in the list, flagged closed."""
        self.win.sync_to_data()
        self.note["open"] = False
        self.save_now()
        self._quit()

    def delete(self):
        """Delete this note for good (a blank one replaces the last note)."""
        created = []

        def mutate(data):
            data["notes"] = [n for n in data["notes"] if n["id"] != self.note_id]
            if not data["notes"]:
                fresh = storage.new_note()
                data["notes"].append(fresh)
                created.append(fresh["id"])

        storage.update(mutate)
        if created:
            spawn_note(created[0])
        self._quit()

    def _quit(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
            self._save_job = None
        self.win.destroy()
        self.root.after_idle(self.root.destroy)

    def poll_raise(self):
        """Second launches ask us to come forward through a request file."""
        if storage.consume_raise(self.note_id):
            self.win.raise_window()
        self.root.after(RAISE_POLL_MS, self.poll_raise)


def run_note(note_id, near=None):
    """Body of a note process: show one note until it is closed."""
    pid = storage.running_pid(note_id)
    if pid and pid != os.getpid():  # already displayed elsewhere: just raise it
        storage.request_raise(note_id)
        return
    set_process_aumid(app_user_model_id(note_id))  # must precede any window
    storage.register_process(note_id)
    try:
        root = tk.Tk()
        root.withdraw()
        root.report_callback_exception = lambda *exc: log.error("Tk callback", exc_info=exc)
        ui_family(root)  # resolve the font once
        app = NoteApp(root, note_id, near)
        app.win = NoteWindow(app)
        app.win.show()
        app.request_save()  # records the initial position of a brand-new note
        app.root.after(RAISE_POLL_MS, app.poll_raise)
        root.mainloop()
    finally:
        storage.unregister_process(note_id)


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="stickynotes", add_help=False)
    parser.add_argument("--note")
    parser.add_argument("--near")
    args, _unknown = parser.parse_known_args(argv)  # never exits: the exe has no console
    near = None
    if args.near:
        try:
            near = tuple(int(v) for v in args.near.split(","))
            if len(near) != 4:
                near = None
        except ValueError:
            near = None
    return args.note, near


def main(argv=None):
    note_id, near = parse_args(sys.argv[1:] if argv is None else argv)
    os.makedirs(storage.data_dir(), exist_ok=True)
    setup_logging()
    if note_id:
        run_note(note_id, near)
    else:
        launch_all()



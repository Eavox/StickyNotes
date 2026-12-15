"""Headless-friendly GUI tests: real Tk windows, skipped when no display exists."""
import base64
import os
import tempfile
import tkinter as tk
import unittest
from unittest import mock

from stickynotes import app as app_mod
from stickynotes import storage
from stickynotes.platform_utils import ui_family
from stickynotes.window import NoteWindow

# 1x1 transparent PNG
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def _display_available():
    try:
        root = tk.Tk()
        root.destroy()
        return True
    except tk.TclError:
        return False


@unittest.skipUnless(_display_available(), "no display available")
class TestNoteWindow(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("STICKYNOTES_DATA_DIR")
        os.environ["STICKYNOTES_DATA_DIR"] = self._tmp.name
        self.root = tk.Tk()
        self.root.withdraw()
        ui_family(self.root)
        self.spawned = []
        patcher = mock.patch.object(app_mod, "spawn_note",
                                    side_effect=lambda nid, near=None: self.spawned.append(nid))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app, self.win = self.open_note("note-1")

    def open_note(self, note_id, root=None):
        app = app_mod.NoteApp(root or self.root, note_id)
        win = NoteWindow(app)
        app.win = win
        win.win.update_idletasks()
        return app, win

    def tearDown(self):
        try:
            for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                self.root.after_cancel(job)  # no stray callbacks after the test
            self.root.destroy()
        except tk.TclError:
            pass
        if self._old is None:
            os.environ.pop("STICKYNOTES_DATA_DIR", None)
        else:
            os.environ["STICKYNOTES_DATA_DIR"] = self._old
        self._tmp.cleanup()

    def saved(self, note_id="note-1"):
        return next(n for n in storage.read()["notes"] if n["id"] == note_id)

    def test_new_note_defaults(self):
        self.assertEqual(self.app.note["color"], "#EAB308")
        self.assertEqual(self.win.body.get("1.0", "end-1c"), "")
        self.assertTrue(self.win.focused)

    def test_text_is_saved(self):
        self.win.body.insert("1.0", "hello world")
        self.app.save_now()
        self.assertEqual(self.saved()["text"], "hello world")
        self.assertTrue(self.saved()["open"])
        self.assertEqual(len(self.saved()["pos"]), 4)

    def test_color_applies_live_and_persists(self):
        self.win.apply_color("#123456", from_custom=True)
        self.assertEqual(self.win.header_full.cget("bg"), "#123456")
        self.assertEqual(self.win.header_thin.cget("bg"), "#123456")
        self.assertEqual(self.win.body.cget("bg"), "#3C3C3C")  # body stays grey
        self.app.save_now()
        data = storage.read()
        self.assertEqual(self.saved()["color"], "#123456")
        self.assertEqual(data["custom_color"], "#123456")

    def test_color_pane_sync(self):
        self.win.pane.open()
        self.win.pane.top.update_idletasks()
        self.win.apply_color("#FF0000", from_custom=True)
        self.assertEqual(self.win.pane.hex_var.get(), "#FF0000")
        self.assertEqual(int(self.win.pane.sliders["R"][0].get()), 255)
        self.win.pane.hex_var.set("00ff00")
        self.win.pane._hex_apply()
        self.assertEqual(self.win.data["color"], "#00FF00")
        self.win.pane.hex_var.set("garbage")
        self.win.pane._hex_apply()
        self.assertEqual(self.win.pane.hex_var.get(), "#00FF00")  # invalid input reverted
        self.win.pane.close()
        self.assertFalse(self.win.pane.is_open)

    def test_preset_closes_menu(self):
        self.win._toggle_menu()
        self.assertTrue(self.win.menu_open)
        self.win._pick_preset("#7FB539")
        self.assertFalse(self.win.menu_open)
        self.assertEqual(self.win.data["color"], "#7FB539")

    def test_bold_on_selection_roundtrips(self):
        self.win.body.insert("1.0", "bold text here")
        self.win.body.tag_add("sel", "1.0", "1.4")
        self.win._format("b")
        self.assertEqual(self.win._mask_at(0), 1)
        self.win.body.tag_add("sel", "1.0", "1.4")
        self.win._format("i")
        self.assertEqual(self.win._mask_at(0), 3)  # bold + italic stack
        self.win.body.tag_add("sel", "1.0", "1.4")
        self.win._format("s")
        self.app.save_now()
        tags = self.saved()["tags"]
        self.assertEqual(tags["fmt3"], [[0, 4]])
        self.assertEqual(tags["s"], [[0, 4]])
        app2, win2 = self.open_note("note-1")
        self.assertEqual(win2._mask_at(2), 3)
        self.assertTrue(win2._strike_covers(0, 4))
        self.assertEqual(win2._mask_at(8), 0)

    def test_typing_mode_without_selection(self):
        self.win._format("b")
        self.assertEqual(self.win._typing_mask, 1)
        self.win._format("b")
        self.assertEqual(self.win._typing_mask, 0)

    def test_shortcuts_do_not_move_cursor(self):
        self.win.body.insert("1.0", "abc")
        self.win.body.mark_set("insert", "1.2")
        self.win.body.event_generate("<Control-b>")
        self.win.win.update()
        self.assertEqual(self.win.body.index("insert"), "1.2")

    def test_bullets_toggle(self):
        self.win.body.insert("1.0", "one\ntwo")
        self.win._toggle_bullets("1.0", "2.3")
        self.assertEqual(self.win.body.get("1.0", "end-1c"), "• one\n• two")
        self.win._toggle_bullets("1.0", "2.3")
        self.assertEqual(self.win.body.get("1.0", "end-1c"), "one\ntwo")

    def test_links_are_tagged(self):
        self.win.body.insert("1.0", "see https://example.com now")
        self.win._refresh_links()
        self.assertEqual(self.win._ranges("link"), [(4, 23)])

    def test_image_roundtrip(self):
        self.win.body.insert("1.0", "ab")
        self.win._embed_image(PNG, "1.1")
        self.app.save_now()
        images = self.saved()["images"]
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0]["offset"], 1)
        self.assertEqual(base64.b64decode(images[0]["data"]), PNG)
        _app2, win2 = self.open_note("note-1")
        self.assertEqual(len(win2.body.image_names()), 1)
        win2.sync_to_data()
        self.assertEqual(win2.data["images"][0]["offset"], 1)

    def test_corrupt_image_is_skipped(self):
        self.app.note["images"] = [{"offset": 0, "data": "!!!notbase64!!!"}]
        _app2, win2 = self.open_note("note-1")
        self.assertEqual(len(win2.body.image_names()), 0)

    def test_focus_modes(self):
        self.win.show()
        self.win.win.update()
        self.win._set_focused(False)
        self.win.win.update()
        self.assertTrue(self.win.header_thin.winfo_ismapped())
        self.assertFalse(self.win.format_bar.winfo_ismapped())
        self.win._set_focused(True)
        self.win.win.update()
        self.assertTrue(self.win.header_full.winfo_ismapped())

    def test_notes_list_and_open(self):
        self.app.save_now()
        other = storage.new_note(text="Other note", is_open=False)
        storage.update(lambda d: d["notes"].append(other))
        listed = {nid: (title, opened) for nid, title, opened in self.app.list_notes()}
        self.assertEqual(listed["note-1"][1], True)
        self.assertEqual(listed[other["id"]], ("Other note", False))
        self.app.open_note(other["id"])
        self.assertEqual(self.spawned, [other["id"]])
        self.assertTrue(next(n for n in storage.read()["notes"] if n["id"] == other["id"])["open"])

    def test_add_note_spawns_and_saves(self):
        self.app.add_note("#A58BD4", near=(0, 0, 330, 420))
        notes = storage.read()["notes"]
        self.assertEqual(len(self.spawned), 1)
        self.assertEqual(notes[0]["id"], self.spawned[0])
        self.assertEqual(notes[0]["color"], "#A58BD4")

    def test_close_marks_note_closed_and_keeps_it(self):
        self.win.body.insert("1.0", "keep me")
        self.app.close()
        self.root.update()
        note = self.saved()
        self.assertFalse(note["open"])
        self.assertEqual(note["text"], "keep me")

    def test_delete_removes_note(self):
        self.app.save_now()
        keep = storage.new_note(text="stay")
        storage.update(lambda d: d["notes"].append(keep))
        self.app.delete()
        ids = [n["id"] for n in storage.read()["notes"]]
        self.assertEqual(ids, [keep["id"]])

    def test_delete_last_note_creates_blank_one(self):
        self.app.save_now()
        self.app.delete()
        notes = storage.read()["notes"]
        self.assertEqual(len(notes), 1)
        self.assertNotEqual(notes[0]["id"], "note-1")
        self.assertEqual(self.spawned, [notes[0]["id"]])

    def test_resize_math_applied(self):
        self.win.show()
        self.win.win.geometry("330x420+100+100")
        self.win.win.update()

        left, top = self.win.win.winfo_rootx(), self.win.win.winfo_rooty()

        class Ev:
            x_root, y_root = left + 329, top + 419
            widget = self.win.win

        self.win._maybe_start_resize(Ev)
        self.assertIsNotNone(self.win._resize)
        Ev.x_root += 50
        Ev.y_root += 40
        self.win._edge_motion(Ev)
        self.win.win.update()
        self.assertEqual((self.win.win.winfo_width(), self.win.win.winfo_height()), (380, 460))
        self.win._end_resize()
        self.assertIsNone(self.win._resize)

    def test_raise_request(self):
        storage.request_raise("note-1")
        self.root.after(50, self.root.quit)
        with mock.patch.object(self.win, "raise_window") as raised:
            self.app.poll_raise()
            self.assertTrue(raised.called)


class TestArgs(unittest.TestCase):
    def test_parse_args(self):
        self.assertEqual(app_mod.parse_args([]), (None, None))
        self.assertEqual(app_mod.parse_args(["--note", "abc"]), ("abc", None))
        self.assertEqual(app_mod.parse_args(["--note", "abc", "--near", "1,2,3,4"]),
                         ("abc", (1, 2, 3, 4)))
        self.assertEqual(app_mod.parse_args(["--note", "abc", "--near", "x"]), ("abc", None))
        self.assertEqual(app_mod.parse_args(["--note", "abc", "--near", "1,2"]), ("abc", None))
        self.assertEqual(app_mod.parse_args(["--bogus"]), (None, None))  # never exits

    def test_aumid_is_distinct_and_valid(self):
        ids = {app_mod.app_user_model_id(i) for i in ("a" * 32, "b" * 32, "c-d_e")}
        self.assertEqual(len(ids), 3)
        for aumid in ids:
            self.assertTrue(all(c.isalnum() or c == "." for c in aumid))
            self.assertLess(len(aumid), 128)


if __name__ == "__main__":
    unittest.main()

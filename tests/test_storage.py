"""Tests of the JSON storage: validation, atomic writes, locking, process files."""
import json
import multiprocessing
import os
import tempfile
import unittest

from stickynotes import storage


def _worker(data_dir, index, count):
    os.environ["STICKYNOTES_DATA_DIR"] = data_dir
    for i in range(count):
        note = storage.new_note(text="w%d-%d" % (index, i))
        storage.update(lambda d, n=note: d["notes"].append(n))


class StorageCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self._old = os.environ.get("STICKYNOTES_DATA_DIR")
        os.environ["STICKYNOTES_DATA_DIR"] = self.dir

    def tearDown(self):
        if self._old is None:
            os.environ.pop("STICKYNOTES_DATA_DIR", None)
        else:
            os.environ["STICKYNOTES_DATA_DIR"] = self._old
        self._tmp.cleanup()


class TestModel(unittest.TestCase):
    def test_normalize_note_repairs_fields(self):
        n = storage.normalize_note({"color": "nope", "tags": "x", "images": "y", "open": 1})
        self.assertEqual(n["color"], "#EAB308")
        self.assertEqual(n["tags"], {})
        self.assertEqual(n["images"], [])
        self.assertTrue(n["open"])
        self.assertTrue(n["id"])
        self.assertEqual(storage.normalize_note(None)["text"], "")

    def test_clean_images(self):
        raw = [{"offset": 3, "data": "AAA"}, {"offset": "x", "data": "B"},
               {"offset": 1, "data": ""}, "junk", {"data": "CCC"}, None]
        self.assertEqual(storage.clean_images(raw),
                         [{"offset": 3, "data": "AAA"}, {"offset": 0, "data": "CCC"}])
        self.assertEqual(storage.clean_images(None), [])

    def test_normalize_data_dedupes_ids(self):
        data = storage.normalize_data({"notes": [{"id": "a"}, {"id": "a"}, 5, {"text": "t"}],
                                       "custom_color": "zzz"})
        ids = [n["id"] for n in data["notes"]]
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(set(ids)), 3)
        self.assertEqual(data["custom_color"], "#F97316")
        self.assertEqual(storage.normalize_data("junk")["notes"], [])

    def test_note_title(self):
        self.assertEqual(storage.note_title({"text": "\n  hello \nworld"}), "hello")
        self.assertEqual(storage.note_title({"text": ""}), "Note")
        self.assertEqual(len(storage.note_title({"text": "x" * 100})), 40)


class TestPaths(StorageCase):
    def test_env_override(self):
        self.assertEqual(storage.data_dir(), os.path.abspath(self.dir))
        self.assertEqual(os.path.basename(storage.data_file()), "sticky_notes.json")

    def test_default_user_dir_is_per_user(self):
        self.assertTrue(storage.default_user_dir().endswith("StickyNotes"))


class TestFileIO(StorageCase):
    def test_empty_read(self):
        data = storage.read()
        self.assertEqual(data["notes"], [])

    def test_update_roundtrip(self):
        note = storage.new_note("#112233", text="hello")
        storage.update(lambda d: d["notes"].append(note))
        back = storage.read()
        self.assertEqual(back["notes"][0]["text"], "hello")
        self.assertEqual(back["notes"][0]["color"], "#112233")
        with open(storage.data_file(), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["version"], 1)

    def test_no_temp_files_left(self):
        storage.update(lambda d: d["notes"].append(storage.new_note()))
        leftovers = [f for f in os.listdir(self.dir) if f.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_corrupt_file_falls_back_to_backup(self):
        storage.update(lambda d: d["notes"].append(storage.new_note(text="keep")))
        storage.update(lambda d: d["notes"].append(storage.new_note(text="two")))
        with open(storage.data_file(), "w", encoding="utf-8") as f:
            f.write("{not json")
        back = storage.read()
        self.assertGreaterEqual(len(back["notes"]), 1)
        self.assertEqual(back["notes"][0]["text"], "keep")

    def test_corrupt_file_never_overwrites_good_backup(self):
        storage.update(lambda d: d["notes"].append(storage.new_note(text="keep")))
        storage.update(lambda d: None)  # backup now holds a valid generation
        with open(storage.data_file(), "w", encoding="utf-8") as f:
            f.write("{broken")
        storage.update(lambda d: None)
        with open(storage.data_file() + ".bak", encoding="utf-8") as f:
            self.assertEqual(json.load(f)["notes"][0]["text"], "keep")

    def test_concurrent_writers_lose_nothing(self):
        ctx = multiprocessing.get_context("spawn")
        procs = [ctx.Process(target=_worker, args=(self.dir, i, 15)) for i in range(4)]
        for p in procs:
            p.start()
        for p in procs:
            p.join(120)
            self.assertEqual(p.exitcode, 0)
        notes = storage.read()["notes"]
        self.assertEqual(len(notes), 60)
        self.assertEqual(len({n["id"] for n in notes}), 60)


class TestProcessFiles(StorageCase):
    def test_register_and_detect(self):
        self.assertIsNone(storage.running_pid("n1"))
        storage.register_process("n1")
        self.assertEqual(storage.running_pid("n1"), os.getpid())
        storage.unregister_process("n1")
        self.assertIsNone(storage.running_pid("n1"))

    def test_stale_pid_is_ignored(self):
        with open(storage._pid_path("n2"), "w", encoding="utf-8") as f:
            f.write("999999999")
        self.assertIsNone(storage.running_pid("n2"))

    def test_unregister_keeps_foreign_pidfile(self):
        with open(storage._pid_path("n3"), "w", encoding="utf-8") as f:
            f.write(str(os.getpid() + 1))
        storage.unregister_process("n3")
        self.assertTrue(os.path.exists(storage._pid_path("n3")))

    def test_raise_request_is_consumed_once(self):
        self.assertFalse(storage.consume_raise("n4"))
        storage.request_raise("n4")
        self.assertTrue(storage.consume_raise("n4"))
        self.assertFalse(storage.consume_raise("n4"))

    def test_ids_are_sanitised_for_filenames(self):
        self.assertNotIn("/", os.path.basename(storage._pid_path("../evil")))


if __name__ == "__main__":
    unittest.main()

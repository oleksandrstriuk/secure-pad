import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from securepad import storage
from securepad.storage import NoteStore, NotesDirError


class NotesDirTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("SECUREPAD_DIR", None)

    def test_frozen_app_keeps_notes_next_to_exe(self):
        exe = Path(tempfile.gettempdir()) / "SecurePad" / "SecurePad.exe"
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", str(exe)):
            self.assertEqual(storage.default_notes_dir(), exe.resolve().parent / "notes")

    def test_source_run_uses_home_folder(self):
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertEqual(storage.default_notes_dir(), Path.home() / ".securepad" / "notes")

    def test_env_var_overrides_everything(self):
        os.environ["SECUREPAD_DIR"] = "/somewhere/else"
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(storage.default_notes_dir(), Path("/somewhere/else"))

    @unittest.skipIf(sys.platform == "win32", "chmod can't make a folder read-only on Windows")
    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root ignores permissions")
    def test_unwritable_folder_raises(self):
        with tempfile.TemporaryDirectory() as d:
            locked = Path(d) / "locked"
            locked.mkdir()
            os.chmod(locked, 0o500)
            try:
                with self.assertRaises(NotesDirError) as ctx:
                    NoteStore(locked)
                self.assertEqual(ctx.exception.path, locked)
                with self.assertRaises(NotesDirError):
                    NoteStore(locked / "notes")  # can't even create it
            finally:
                os.chmod(locked, 0o700)

    def test_writable_folder_leaves_no_probe_file(self):
        with tempfile.TemporaryDirectory() as d:
            NoteStore(d)
            self.assertEqual(os.listdir(d), [])


class ResourcePathTests(unittest.TestCase):
    def setUp(self):
        try:
            from securepad import app
        except ImportError as exc:  # Python built without Tk
            self.skipTest(f"tkinter unavailable: {exc}")
        self.app = app

    def test_from_source_points_at_repo(self):
        p = self.app.resource_path("assets/securepad.ico")
        self.assertTrue(p.is_file(), p)

    def test_frozen_points_at_bundle(self):
        with mock.patch.object(sys, "_MEIPASS", "/bundle/_internal", create=True):
            self.assertEqual(self.app.resource_path("assets/securepad.ico"), Path("/bundle/_internal/assets/securepad.ico"))


if __name__ == "__main__":
    unittest.main()

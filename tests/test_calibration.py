"""Tests for first-run calibration logic (nova.calibration). Stdlib only."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import calibration as cal


class TmpDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, folder, names):
        d = self.root / folder
        d.mkdir(parents=True, exist_ok=True)
        for n in names:
            (d / n).write_bytes(b"x" * 10)
        return d


class TestScan(TmpDir):
    def test_counts_categories_mess(self):
        dl = self.make("Downloads", ["a.png", "b.jpg", "c.pdf", "d.zip",
                                     "e.mp4", "f.unknownext"])
        (dl / "subfolder").mkdir()
        rep = cal.scan_folder(dl, "Downloads")
        self.assertTrue(rep.exists)
        self.assertEqual(rep.total_files, 6)
        self.assertEqual(rep.total_folders, 1)
        self.assertEqual(rep.categories["Images"], 2)
        self.assertEqual(rep.categories["Documents"], 1)
        self.assertEqual(rep.categories["Other"], 1)
        self.assertEqual(rep.total_bytes, 60)
        self.assertGreater(rep.mess_score, 0)
        self.assertLessEqual(rep.mess_score, 100)

    def test_missing_and_empty_folder(self):
        rep = cal.scan_folder(self.root / "nope")
        self.assertFalse(rep.exists)
        self.assertEqual(rep.mess_score, 0)
        empty = self.make("Desktop", [])
        self.assertEqual(cal.scan_folder(empty).mess_score, 0)

    def test_scan_pc_and_apps_shape(self):
        dl = self.make("Downloads", ["a.png"])
        dt = self.make("Desktop", ["b.txt", "c.py"])
        result = cal.scan_pc({"Downloads": dl, "Desktop": dt})
        self.assertEqual(result["total_files"], 3)
        self.assertIsInstance(result["apps"], list)  # best-effort, any OS
        self.assertEqual(len(result["folders"]), 2)

    def test_category_of(self):
        self.assertEqual(cal.category_of("X.PNG"), "Images")
        self.assertEqual(cal.category_of("setup.exe"), "Installers")
        self.assertEqual(cal.category_of("noext"), "Other")


class TestOrganize(TmpDir):
    def test_preview_touches_nothing(self):
        dl = self.make("Downloads", ["a.png", "b.pdf"])
        moves = cal.organize_preview(dl)
        self.assertEqual(len(moves), 2)
        self.assertTrue((dl / "a.png").exists())
        self.assertFalse((dl / "Images").exists())
        self.assertEqual(cal.preview_summary(moves),
                         {"Images": 1, "Documents": 1})

    def test_apply_refused_without_approval(self):
        dl = self.make("Downloads", ["a.png"])
        with self.assertRaises(PermissionError):
            cal.apply_organize(cal.organize_preview(dl), approved=False)
        self.assertTrue((dl / "a.png").exists())

    def test_apply_and_undo_roundtrip(self):
        dl = self.make("Downloads", ["a.png", "b.pdf", "c.zip"])
        manifest_path = self.root / "undo.json"
        manifest = cal.apply_organize(cal.organize_preview(dl),
                                      approved=True,
                                      manifest_path=manifest_path)
        self.assertEqual(len(manifest["moves"]), 3)
        self.assertTrue((dl / "Images" / "a.png").exists())
        self.assertTrue(manifest_path.is_file())
        result = cal.undo_organize(manifest_path)
        self.assertEqual(len(result["restored"]), 3)
        self.assertEqual(result["errors"], [])
        self.assertTrue((dl / "a.png").exists())

    def test_collision_never_overwrites(self):
        dl = self.make("Downloads", ["a.png"])
        (dl / "Images").mkdir()
        (dl / "Images" / "a.png").write_bytes(b"original")
        moves = cal.organize_preview(dl)
        self.assertTrue(moves[0].destination.endswith("a (2).png"))
        cal.apply_organize(moves, approved=True)
        self.assertEqual((dl / "Images" / "a.png").read_bytes(), b"original")
        self.assertTrue((dl / "Images" / "a (2).png").exists())


class TestChoicesAndPrefs(TmpDir):
    def test_name_and_voice_data(self):
        names = [n["name"] for n in cal.NAME_CHOICES]
        self.assertEqual(names, ["Nova", "Aria", "Atlas", "Echo"])
        piper = {v["piper_voice"] for v in cal.VOICE_CHARACTERS}
        self.assertIn("ur_PK-fasih-medium", piper)
        self.assertIn("ur_PK-aegis_female-medium", piper)
        for v in cal.VOICE_CHARACTERS:
            self.assertTrue(v["gemini_live_voice"])

    def test_spoken_lines_all_steps_both_languages(self):
        for step in ("welcome", "scan", "report", "name", "voice", "reveal"):
            self.assertTrue(cal.spoken_line(step, "ur"))
            self.assertTrue(cal.spoken_line(step, "en"))

    def test_prefs_save_load_and_first_run_flag(self):
        base = self.root / "appdata"
        self.assertTrue(cal.calibration_pending(base))
        cal.save_prefs({"name_id": "aria", "voice_character_id": "nova-male",
                        "organize_approved": True}, base)
        prefs = cal.load_prefs(base)
        self.assertEqual(prefs["assistant_name"], "Aria")
        self.assertEqual(prefs["piper_voice"], "ur_PK-fasih-medium")
        self.assertEqual(prefs["gemini_live_voice"], "Charon")
        on_disk = json.loads(cal.prefs_path(base).read_text())
        self.assertTrue(on_disk["organize_approved"])
        cal.mark_calibration_done(base)
        self.assertFalse(cal.calibration_pending(base))

    def test_demo_data_shape(self):
        scan = cal.demo_scan()
        self.assertEqual(scan["total_files"], 65)
        self.assertTrue(cal.demo_preview())


if __name__ == "__main__":
    unittest.main()

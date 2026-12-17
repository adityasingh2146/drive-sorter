"""Run with: python -m unittest"""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("sort_drive.py")


def run(root, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(root), *args],
                          capture_output=True, text=True)


def snapshot(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))


class SortDriveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def make(self, *names):
        for name in names:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)

    def test_preview_changes_nothing(self):
        self.make("a/x.jpg", "a/y.pdf")
        before = snapshot(self.root)
        self.assertEqual(run(self.root).returncode, 0)
        self.assertEqual(snapshot(self.root), before)

    def test_apply_keeps_duplicates_and_undo_restores(self):
        self.make("a/x.jpg", "b/x.jpg", "a/v.mp4", "a/d.pdf", "a/note.json")
        before = snapshot(self.root)
        run(self.root, "--apply")
        for name in ("All Photos/x.jpg", "All Photos/x (1).jpg", "All Videos/v.mp4",
                     "All Docs/d.pdf", "Everything Else/a/note.json"):
            self.assertTrue((self.root / name).exists(), name)
        run(self.root, "--undo")
        self.assertEqual(snapshot(self.root), before)

    def test_projects_stay_whole(self):
        self.make("proj/package.json", "proj/logo.png")
        run(self.root, "--apply")
        self.assertTrue((self.root / "Everything Else/proj/logo.png").exists())

    def test_skip_leaves_folder_alone(self):
        self.make("keep/x.jpg", "a/y.jpg")
        run(self.root, "--apply", "--skip", "keep")
        self.assertTrue((self.root / "keep/x.jpg").exists())
        self.assertTrue((self.root / "All Photos/y.jpg").exists())

    def test_mistyped_skip_stops_the_run(self):
        self.make("a/y.jpg")
        self.assertNotEqual(run(self.root, "--apply", "--skip", "nope").returncode, 0)
        self.assertTrue((self.root / "a/y.jpg").exists())

    def test_unzip_filters_and_can_be_rerun(self):
        for name in ("takeout-1.zip", "book.zip"):
            with zipfile.ZipFile(self.root / name, "w") as z:
                z.writestr("p.jpg", "x")
        run(self.root, "--unzip", "takeout")
        run(self.root, "--unzip", "takeout")
        self.assertEqual([p.name for p in (self.root / "Unzipped").iterdir()],
                         ["takeout-1"])


if __name__ == "__main__":
    unittest.main()

"""Installation must work outside the checkout without replacing user files."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class InstallTest(unittest.TestCase):
    def test_live_install_is_repeatable_and_works_from_another_directory(self):
        with tempfile.TemporaryDirectory(prefix="designmap install ") as directory:
            work = Path(directory)
            command = [sys.executable, str(ROOT / "install.py"),
                       "--bin-dir", str(work / "bin"), "--codex-home", str(work / "codex"),
                       "--claude-home", str(work / "claude")]
            for _ in range(2):
                result = subprocess.run(command, cwd=work, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(work / "bin/designmap"), "init", "--dir", "state"],
                                    cwd=work, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((work / "state/MAP.md").is_file())
            for host in ("codex", "claude"):
                self.assertEqual((work / host / "skills/design-sync").resolve(), ROOT / "skill")

    def test_conflict_is_reported_before_installing_anything(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            skill = work / "codex/skills/design-sync"
            skill.mkdir(parents=True)
            result = subprocess.run([sys.executable, str(ROOT / "install.py"),
                                     "--bin-dir", str(work / "bin"),
                                     "--codex-home", str(work / "codex"),
                                     "--claude-home", str(work / "claude")],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("destination already exists", result.stderr)
            self.assertFalse((work / "bin").exists())
            self.assertTrue(skill.is_dir())

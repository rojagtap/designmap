"""Snapshot coverage refusals and the explicit override."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from designmap.extract.python import extract
from designmap.schema import read_json, write_json
from designmap.storage import initialize, snapshot


ROOT = Path(__file__).resolve().parents[1]
REFUSAL = ("unexplained changes since v1:\n"
           "  run (api.run): ~ signature () → (value) [unexplained]\n"
           "write stories to explain these changes, or use designmap snapshot --force")


class SnapshotCoverageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="test-snapshot-coverage-")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.design = self.work / "design"
        self.source = self.work / "api.py"
        self.source.write_text("def run(): pass\n", encoding="utf-8")
        initialize(self.design)
        write_json(self.design / "facts.json", extract(self.source))
        self.assertEqual(snapshot(self.design), "v1")
        self.source.write_text("def run(value): pass\n", encoding="utf-8")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "designmap", "--dir", str(self.design), *args],
                              cwd=ROOT, capture_output=True, text=True)

    def story(self, start="v1", claim="api.run", status="approved"):
        path = self.design / "stories" / "argument.md"
        path.write_text(f"from: {start}\nto: current\nstatus: {status}\nclaims: {claim}\n\n"
                        "Accept a value.\n", encoding="utf-8")
        return path

    def test_refuses_unexplained_changes_without_saving(self):
        story = self.story(claim="api")
        original = story.read_bytes()
        proposal = self.design / "proposal" / "api.pyi"
        proposal.write_text("def run(value): ...\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unexplained changes since v1"):
            snapshot(self.design)
        result = self.cli("snapshot")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, f"designmap: {REFUSAL}\n")
        self.assertEqual(result.stdout, "")
        self.assertEqual([p.name for p in (self.design / "snapshots").iterdir()], ["v1"])
        self.assertEqual(story.read_bytes(), original)
        self.assertTrue(proposal.exists())

    def test_force_saves_unexplained_changes(self):
        result = self.cli("snapshot", "--force")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "v2\n")
        saved = read_json(self.design / "snapshots/v2/facts.json")
        self.assertEqual(saved, extract(self.source))
        self.source.write_text("def run(value, other): pass\n", encoding="utf-8")
        self.assertEqual(snapshot(self.design, force=True), "v3")

    def test_refusal_lists_constructor_change_hidden_by_proposal(self):
        self.design = self.work / "constructor-design"
        package = self.work / "pkg"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        source = package / "api.py"
        baseline = "class B: pass\nclass A:\n    def __init__(self): pass\n"
        source.write_text(baseline, encoding="utf-8")
        initialize(self.design)
        write_json(self.design / "facts.json", extract(package))
        self.assertEqual(snapshot(self.design), "v1")
        proposal = self.design / "proposal/pkg/api.pyi"
        proposal.parent.mkdir()
        proposal.write_text(baseline + "def f(): ...\n", encoding="utf-8")
        story = self.story(claim="pkg.api.f")
        source.write_text(baseline.replace("def __init__(self): pass", "def __init__(self): self.b = B()")
                          + "def f(): pass\n", encoding="utf-8")
        verified = self.cli("verify")
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertEqual(verified.stdout, "built as approved\n")
        covered = self.cli("cover", "v1", "current", "--json")
        self.assertEqual(covered.returncode, 0, covered.stderr)
        self.assertEqual(json.loads(covered.stdout)["unexplained"], [])
        result = self.cli("snapshot")
        self.assertEqual(result.returncode, 1)
        self.assertIn("A (pkg.api.A): + calls-constructor pkg.api.B on member __init__ [unexplained]",
                      result.stderr)
        self.assertIn("write stories", result.stderr)
        self.assertIn("designmap snapshot --force", result.stderr)
        self.assertNotIn("designmap cover", result.stderr)
        self.assertFalse((self.design / "snapshots/v2").exists())
        self.assertIn("to: current\n", story.read_text())
        self.assertTrue(proposal.exists())

    def test_refusal_limits_details_to_ten_changes(self):
        self.source.write_text("def run(): pass\n" + "".join(
            f"def added_{i:02}(): pass\n" for i in range(13)), encoding="utf-8")
        result = self.cli("snapshot")
        self.assertEqual(result.returncode, 1)
        for i in range(10):
            self.assertIn(f"added_{i:02} (api.added_{i:02}): + element [unexplained]", result.stderr)
        self.assertNotIn("api.added_10", result.stderr)
        self.assertIn("and 3 more", result.stderr)

    def test_incomplete_latest_snapshot_uses_newest_complete_baseline(self):
        self.story()
        self.assertEqual(snapshot(self.design), "v2")
        (self.design / "snapshots/v5").mkdir()
        self.source.write_text("def run(value, other): pass\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unexplained changes since v2"):
            snapshot(self.design)
        self.story(start="v2")
        self.assertEqual(snapshot(self.design), "v6")

    def test_no_complete_snapshot_skips_coverage(self):
        baseline = self.design / "snapshots/v1"
        for missing in ("facts.json", "notes.json"):
            with self.subTest(missing=missing):
                saved = (baseline / missing).read_bytes()
                (baseline / missing).unlink()
                self.assertEqual(snapshot(self.design), "v2")
                for path in (self.design / "snapshots/v2").iterdir():
                    path.unlink()
                (self.design / "snapshots/v2").rmdir()
                (baseline / missing).write_bytes(saved)

    def test_explained_changes_save_and_retarget_story(self):
        story = self.story()
        result = self.cli("snapshot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "v2\n")
        self.assertIn("to: v2\n", story.read_text())

    def test_story_must_start_at_latest_snapshot(self):
        self.source.write_text("def run(): pass\n", encoding="utf-8")
        self.assertEqual(snapshot(self.design), "v2")
        self.source.write_text("def run(value): pass\n", encoding="utf-8")
        self.story()
        with self.assertRaisesRegex(ValueError, "unexplained changes since v2"):
            snapshot(self.design)

    def test_force_does_not_bypass_existing_refusals(self):
        story = self.story(status="proposed")
        with self.assertRaisesRegex(ValueError, "still proposed"):
            snapshot(self.design, force=True)
        story.unlink()
        (self.design / "proposal/api.pyi").write_text("def run(): ...\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "proposal is not built"):
            snapshot(self.design, force=True)

    def test_unchanged_state_needs_no_stories(self):
        self.source.write_text("def run(): pass\n", encoding="utf-8")
        self.assertEqual(snapshot(self.design), "v2")

    def test_dangling_claims_alone_do_not_refuse_snapshot(self):
        self.source.write_text("def run(): pass\n", encoding="utf-8")
        self.story(claim="missing")
        self.assertEqual(self.cli("cover", "v1", "current").returncode, 2)
        self.assertEqual(snapshot(self.design), "v2")

    def test_unexplained_note_change_also_refuses_snapshot(self):
        self.source.write_text("def run(): pass\n", encoding="utf-8")
        notes = read_json(self.design / "notes.json")
        notes["elements"]["api.run"] = {"tier": 1}
        write_json(self.design / "notes.json", notes)
        with self.assertRaisesRegex(ValueError, "unexplained changes since v1"):
            snapshot(self.design)

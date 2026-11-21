"""Regressions for sparse notes, provenance and readable output."""

import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from designmap.cover import coverage
from designmap.diff import compare, grouped_text
from designmap.extract.python import extract
from designmap.render import build_data, render
from designmap.schema import empty_notes, read_json, write_json
from designmap.storage import initialize, snapshot
from tests.test_phase1 import FIXTURE, ROOT


class PhaseFourTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            reason = "Renderer regression tests require node on PATH"
            print("SKIP: " + reason)
            raise unittest.SkipTest(reason)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="test-phase4-")
        self.addCleanup(self.temp.cleanup)
        self.design = Path(self.temp.name) / "design"
        initialize(self.design)
        self.facts = extract(FIXTURE / "v1" / "notify")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "designmap", "--dir", str(self.design), *args],
                              cwd=ROOT, capture_output=True, text=True)

    def test_missing_notes_informational_but_unexplained_still_fails(self):
        write_json(self.design / "facts.json", self.facts)
        snapshot(self.design)
        result = self.cli("cover", "v1", "current")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("not described:", result.stdout)
        self.assertNotIn("unannotated", result.stdout)
        report = json.loads(self.cli("cover", "v1", "current", "--json").stdout)
        self.assertTrue(report["not_described"])
        changed = copy.deepcopy(self.facts)
        changed["elements"][0]["signature"] = "changed"
        report = coverage(self.facts, empty_notes(), changed, empty_notes(), [], "v1", "current")
        self.assertTrue(report["unexplained"])

    def test_retired_historical_rename_is_not_dangling(self):
        # A historical rename must not become a current dangling reference.
        facts = copy.deepcopy(self.facts)
        notes = empty_notes()
        notes["renames"] = [{"from": "notify.old.parse_times", "to": "notify.core.executor.Executor"}]
        current = empty_notes()
        report = coverage(facts, notes, facts, current, [], "v2", "current")
        self.assertEqual(report["dangling"], [])
        self.assertEqual(report["unexplained"], [])
        # Current declarations and current dangling claims still get checked.
        report = coverage(facts, current, facts, notes, [], "v2", "current")
        self.assertIn("notify.old.parse_times", report["dangling"])
        unrelated = [{"slug": "old", "from": "v1", "to": "v2", "claims": ["gone"]}]
        self.assertEqual(coverage(facts, notes, facts, current, unrelated, "v2", "current")["dangling"], [])
        # Exercise the command path with real immutable v1/v2 snapshots.
        parser = {**self.facts["elements"][0], "id": "pkg.old.parse_times", "kind": "function"}
        history = {"source": "extracted", "elements": [parser], "edges": []}
        write_json(self.design / "facts.json", history)
        snapshot(self.design)
        parser["id"] = "pkg.base.parse_times"
        write_json(self.design / "facts.json", history)
        declared = empty_notes()
        declared["renames"] = [{"from": "pkg.old.parse_times", "to": parser["id"]}]
        write_json(self.design / "notes.json", declared)
        snapshot(self.design)
        before = (self.design / "snapshots" / "v2" / "notes.json").read_bytes()
        write_json(self.design / "notes.json", empty_notes())
        result = self.cli("cover", "v2", "current", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["dangling"], [])
        self.assertEqual(before, (self.design / "snapshots" / "v2" / "notes.json").read_bytes())

    def test_snapshot_diff_hash_includes_index_and_dirty_untracked(self):
        write_json(self.design / "facts.json", self.facts)
        patch_bytes = b"diff --git staged\n+staged change\ndiff --git unstaged\n+working change\n"
        calls = []
        def git(args, **kwargs):
            calls.append(args)
            if "rev-parse" in args:
                return subprocess.CompletedProcess(args, 0, "abc123\n", "")
            if "diff" in args:
                self.assertIn("HEAD", args)
                self.assertNotIn("--cached", args)
                return subprocess.CompletedProcess(args, 0, patch_bytes, b"")
            return subprocess.CompletedProcess(args, 0, b"M staged\n M unstaged\n?? new.py\n", b"")
        with patch("designmap.storage.subprocess.run", side_effect=git):
            snapshot(self.design)
        meta = read_json(self.design / "snapshots" / "v1" / "meta.json")
        self.assertEqual(meta["code_git_commit"], "abc123")
        self.assertEqual(meta["code_git_diff_sha256"], hashlib.sha256(patch_bytes).hexdigest())
        self.assertTrue(meta["code_git_dirty"])
        self.assertEqual(len(calls), 3)
        with patch("designmap.storage.subprocess.run", side_effect=[
                subprocess.CompletedProcess([], 0, "abc123\n", ""),
                subprocess.CompletedProcess([], 0, b"", b""),
                subprocess.CompletedProcess([], 0, b"", b"")]):
            snapshot(self.design)
        clean = read_json(self.design / "snapshots" / "v2" / "meta.json")
        self.assertFalse(clean["code_git_dirty"])
        self.assertEqual(clean["code_git_diff_sha256"], hashlib.sha256(b"").hexdigest())

    def test_imports_compact_and_verify_json_opt_in(self):
        write_json(self.design / "facts.json", self.facts)
        snapshot(self.design)
        proposal = self.design / "proposal" / "notify" / "planned.pyi"
        proposal.parent.mkdir(parents=True)
        proposal.write_text("class Planned: ...\n", encoding="utf-8")
        result = self.cli("verify")
        self.assertEqual(result.returncode, 2)
        self.assertIn("planned but not built:", result.stdout)
        self.assertNotIn('"key"', result.stdout)
        raw = json.loads(self.cli("verify", "--json").stdout)
        self.assertTrue(any(f["id"] == "notify.planned.Planned" for f in raw))
        changed = copy.deepcopy(self.facts)
        changed["edges"] = [e for e in changed["edges"] if e != {"src": "notify.adapters.email", "kind": "imports", "dst": "json"}]
        changed["edges"] += [{"src": "notify.adapters.email", "kind": "imports", "dst": d} for d in ("a", "b", "c")]
        notes = read_json(FIXTURE / "v1" / "notes.json")
        differences = compare(self.facts, notes, changed, notes)
        lines = grouped_text(differences, self.facts, notes, changed, notes)
        self.assertEqual(len(lines), 1)
        self.assertIn("imports: +3, −1", lines[0])
        self.assertIn("Email module", lines[0])
        self.assertEqual(len(differences), 4)

    def test_package_only_notes_have_positive_dense_map_frames(self):
        facts = copy.deepcopy(self.facts)
        facts.pop("source_path")
        write_json(self.design / "facts.json", facts)
        notes = read_json(FIXTURE / "v1" / "notes.json")
        modules = {e["id"] for e in facts["elements"] if e["kind"] == "module" and e["file"].endswith("/__init__.py")}
        notes["elements"] = {i: n for i, n in notes["elements"].items() if i in modules}
        # Package boundaries only, including an empty package
        # with no folded count, and identical component/package display names.
        notes["elements"]["notify"]["component"] = "core"
        notes["elements"]["notify"]["name"] = notes["components"]["core"]["name"]
        write_json(self.design / "notes.json", notes)
        snapshot(self.design)
        site = render(self.design)
        data = json.loads((site.parent / "data.js").read_text().removeprefix("window.DesignData = ").removesuffix(";\n"))
        self.assertTrue(all(e["kind"] == "module" for e in data["versions"]["v1"]["elements"]))
        diagram = data["layout"]["map"]
        self.assertTrue(diagram["frames"])
        self.assertTrue(all(f["w"] > 0 and f["h"] > 0 for f in diagram["frames"]))
        shown = {f.get("moduleId") or f["id"] for f in diagram["frames"]}
        self.assertTrue(set(notes["elements"]) <= shown)
        self.assertGreater(diagram["width"], 0)
        self.assertGreater(diagram["height"], 0)
        self.assertNotIn("tasks", data)

        # A later package-only version must not disappear just because the
        # union layout also contains classes from an earlier version.
        write_json(self.design / "notes.json", read_json(FIXTURE / "v1" / "notes.json"))
        snapshot(self.design)
        write_json(self.design / "notes.json", notes)
        snapshot(self.design)
        site = render(self.design)
        data = json.loads((site.parent / "data.js").read_text().removeprefix("window.DesignData = ").removesuffix(";\n"))
        self.assertTrue(all(data["layout"]["elements"][i]["w"] > 0 and
                            data["layout"]["elements"][i]["h"] > 0 for i in notes["elements"]))

    def test_sparse_800_element_render_under_2mb_and_folded_counts(self):
        element = {"id": "pkg", "kind": "module", "file": "pkg.py", "line": 1,
                   "signature": "", "bases": [], "decorators": [], "abstract": False}
        facts = {"source": "extracted", "elements": [element], "edges": []}
        notes = empty_notes()
        notes["components"] = {"core": {"name": "Core", "role": "Relevant work"}}
        notes["elements"]["pkg"] = {"name": "Package", "component": "core", "tier": 1}
        for index in range(799):
            identifier = f"pkg.Service{index}"
            facts["elements"].append({**element, "id": identifier, "kind": "class", "signature": "x" * 2000})
            facts["edges"].append({"src": "pkg", "kind": "contains", "dst": identifier})
            if index < 12:
                notes["elements"][identifier] = {"name": f"Service {index}", "tier": 1, "component": "core", "owner": "pkg"}
        write_json(self.design / "notes.json", notes)
        for version in range(4):
            facts["elements"][1]["signature"] = f"(self, step={version})"
            write_json(self.design / "facts.json", facts)
            snapshot(self.design)
        site = render(self.design)
        data_path = site.parent / "data.js"
        self.assertLess(data_path.stat().st_size, 2_000_000)
        data = json.loads(data_path.read_text().removeprefix("window.DesignData = ").removesuffix(";\n"))
        self.assertNotIn("snapshots", data)
        self.assertNotIn("pkg.Service798", data_path.read_text())
        self.assertEqual(len(data["versions"]["v4"]["elements"]), 13)
        self.assertEqual(data["versions"]["v4"]["notDescribed"], {"pkg": 787})
        self.assertTrue(all(l["from"] in {e["id"] for e in data["versions"]["v4"]["elements"]}
                            and l["to"] in {e["id"] for e in data["versions"]["v4"]["elements"]}
                            for p in data["pairs"].values() for l in p["links"]))


if __name__ == "__main__":
    unittest.main()

"""Exact proposals, approval gating, verification and a scripted skill walkthrough."""

import ast
import difflib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from designmap.diff import compare
from designmap.extract.python import extract
from designmap.render import build_data, map_diff, render
from designmap.schema import empty_notes, read_json, write_json
from designmap.skeleton import skeleton
from designmap.storage import current_state, initialize, snapshot, verify
from designmap.stories import read_stories
from tests.test_phase1 import FIXTURE, ROOT, TOKEN


def propose_retry(design):
    """Play the agent's edits: propose retries, but not the unrelated token move."""
    fixture_facts = extract(FIXTURE / "v3" / "notify")
    for module in ("notify.core.hooks", "notify.core.executor", "notify.adapters.email", "notify.adapters.chat"):
        source = skeleton(fixture_facts, module)
        if module == "notify.core.executor":
            tree = ast.parse(source)
            tree.body = [n for n in tree.body if not isinstance(n, ast.ClassDef) or n.name != "TokenRefresher"]
            source = ast.unparse(tree) + "\n"
        path = design / "proposal" / (module.replace(".", "/") + ".pyi")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    notes = read_json(FIXTURE / "v3" / "notes.json")
    notes["renames"] = []
    notes["elements"] = {i: n for i, n in notes["elements"].items() if not i.startswith(TOKEN)}
    notes["elements"].update({i: n for i, n in read_json(FIXTURE / "v2" / "notes.json")["elements"].items()
                              if i.startswith("notify.adapters.push.TokenRefresher")})
    write_json(design / "notes.json", notes)
    for path in (FIXTURE / "v3" / "stories").glob("*.md"):
        (design / "stories" / path.name).write_text(path.read_text().replace("to: v3\n", "to: current\n"), encoding="utf-8")


class PhaseThreeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="test-phase3-")
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.src = self.work / "notify"
        self.design = self.work / "design"
        initialize(self.design)
        self.build("v2")
        write_json(self.design / "facts.json", extract(self.src))
        write_json(self.design / "notes.json", read_json(FIXTURE / "v2" / "notes.json"))

    def build(self, version):
        if self.src.exists():
            shutil.rmtree(self.src)
        shutil.copytree(FIXTURE / version / "notify", self.src)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "designmap", "--dir", str(self.design), *args],
                              cwd=ROOT, text=True, capture_output=True)

    def stub(self, module, text):
        path = self.design / "proposal" / (module.replace(".", "/") + ".pyi")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def approve(self):
        for path in (self.design / "stories").glob("*.md"):
            path.write_text(path.read_text().replace("status: proposed", "status: approved"), encoding="utf-8")

    def test_skeleton_preserves_syntax_and_extracted_structure(self):
        path = self.src / "syntax.py"
        path.write_text("from typing import Protocol\nfrom .core.ports import ChannelPort as Port\n"
                        "def mark(cls): return cls\n@mark\nclass Example(Port, Protocol):\n"
                        "    field: Port\n    @staticmethod\n    async def run(x: Port, /, y=1, *, z: str='a') -> Port:\n"
                        "        return x\n", encoding="utf-8")
        facts = extract(self.src)
        source = skeleton(facts, "notify.syntax")
        tree = ast.parse(source)
        self.assertIn("class Example(Port, Protocol):", source)
        self.assertIn("@mark", source)
        self.assertIn("@staticmethod", source)
        self.assertIn("async def run(x: Port, /, y=1, *, z: str='a') -> Port:", source)
        self.assertIn("field: Port", source)
        self.assertTrue(all(isinstance(n.body[-1], ast.Expr) and n.body[-1].value.value is Ellipsis
                            for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))))
        self.stub("notify.syntax", source)
        overlaid = extract(self.src, proposal=self.design / "proposal")
        self.assertEqual(compare(facts, empty_notes(), overlaid, empty_notes()), [])
        result = self.cli("skeleton", "notify.syntax")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, source)

    def test_overlay_whole_module_add_change_remove_and_empty_noop(self):
        plain = extract(self.src)
        self.assertEqual(plain, extract(self.src, proposal=self.design / "proposal"))
        self.stub("notify.core.executor", "class Replacement:\n    field: str\n    def run(self, count: int) -> bool: ...\n")
        self.stub("notify.new", "from .core.executor import Replacement\ndef create(value: Replacement) -> Replacement: ...\n")
        (self.design / "proposal" / "REMOVED").write_text("notify.adapters.chat\n", encoding="utf-8")
        facts, _ = current_state(self.design)
        ids = {e["id"] for e in facts["elements"]}
        self.assertIn("notify.core.executor.Replacement.field", ids)
        self.assertIn("notify.new.create", ids)
        self.assertNotIn("notify.core.executor.Executor", ids)
        self.assertNotIn("notify.adapters.chat", ids)
        self.assertIn({"src": "notify.new.create", "kind": "uses-type", "dst": "notify.core.executor.Replacement"}, facts["edges"])
        result = self.cli("extract", str(self.src), "--lang", "python", "--proposal")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(read_json(self.design / "facts.json"), facts)

    def test_constructor_edges_marked_and_excluded_both_directions(self):
        plain = extract(self.src)
        self.stub("notify.core.dispatcher", skeleton(plain, "notify.core.dispatcher"))
        overlay, _ = current_state(self.design)
        self.assertIn({"module": "notify.core.dispatcher", "kind": "calls-constructor"}, overlay["not_in_proposal"])
        self.assertFalse(any(e["kind"] == "calls-constructor" and e["src"].startswith("notify.core.dispatcher.") for e in overlay["edges"]))
        self.assertEqual(compare(plain, empty_notes(), overlay, empty_notes()), [])
        self.assertEqual(compare(overlay, empty_notes(), plain, empty_notes()), [])

    def test_current_is_recomputed_and_snapshots_are_immutable(self):
        snapshot(self.design)
        original = (self.design / "snapshots" / "v1" / "facts.json").read_bytes()
        (self.src / "new.py").write_text("class New: pass\n", encoding="utf-8")
        result = self.cli("diff", "v1", "current", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("el+:notify.new.New", {f["key"] for f in json.loads(result.stdout)})
        self.assertIn("notify.new.New", self.cli("cover", "v1", "current").stdout)
        data = build_data(self.design)
        self.assertNotIn("notify.new.New", {e["id"] for e in data["versions"]["current"]["elements"]})
        self.assertGreater(data["versions"]["current"]["notDescribedCount"], 0)
        self.assertEqual(original, (self.design / "snapshots" / "v1" / "facts.json").read_bytes())
        self.assertFalse((self.design / "snapshots" / "current").exists())

    def test_initial_stubs_without_code_and_preserved_extraction_options(self):
        source = self.work / "planned"
        self.stub("planned.api", "from typing import Protocol\nclass API(Protocol):\n    def call(self, x: str) -> str: ...\n")
        result = self.cli("extract", str(source), "--lang", "python", "--package-root", str(self.work), "--proposal")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(build_data(self.design)["order"], ["current"])
        unbuilt = self.cli("verify")
        self.assertEqual(unbuilt.returncode, 2, unbuilt.stderr)
        self.assertIn("planned but not built", unbuilt.stdout)
        source.mkdir()
        (source / "api.py").write_text("from typing import Protocol\nclass API(Protocol):\n    def call(self, x: str) -> str: ...\n", encoding="utf-8")
        self.assertEqual(self.cli("verify").returncode, 0)
        (source / "skip.py").write_text("class Skip: pass\n", encoding="utf-8")
        self.cli("extract", str(source), "--lang", "python", "--package-root", str(self.work), "--exclude", "planned/skip.py")
        self.assertNotIn("planned.skip", {e["id"] for e in current_state(self.design)[0]["elements"]})

    def test_package_proposal_does_not_include_submodule_changes(self):
        self.stub("notify/__init__", "...\n")
        (self.src / "adapters" / "push.py").write_text(
            (self.src / "adapters" / "push.py").read_text().replace("self.refresher = TokenRefresher()", "self.refresher = None"), encoding="utf-8")
        self.assertEqual(verify(self.design), [])

    def test_snapshot_refusal_status_rewrite_and_verified_clear(self):
        snapshot(self.design)
        story = self.design / "stories" / "change.md"
        story.write_text("title: Add a class\nfrom: v1\nto: current\nstatus: proposed\nclaims: notify.new.New\n\nKeep this prose exactly.\n", encoding="utf-8")
        self.stub("notify.new", "class New: ...\n")
        self.assertEqual(self.cli("snapshot").returncode, 1)
        self.assertEqual(sorted(p.name for p in (self.design / "snapshots").iterdir()), ["v1"])
        self.assertTrue(build_data(self.design)["proposal"])
        self.approve()
        self.assertEqual(self.cli("snapshot").returncode, 1)
        self.assertEqual(read_stories(self.design)[0]["to"], "current")
        self.assertTrue(any((self.design / "proposal").rglob("*.pyi")))
        (self.src / "new.py").write_text("class New: ...\n", encoding="utf-8")
        self.assertEqual(self.cli("verify").stdout.strip(), "built as approved")
        self.assertEqual(snapshot(self.design), "v2")
        self.assertEqual(read_stories(self.design)[0]["to"], "v2")
        self.assertTrue(story.read_text().endswith("Keep this prose exactly.\n"))
        self.assertEqual(list((self.design / "proposal").iterdir()), [])
        self.assertNotIn("not_in_proposal", read_json(self.design / "snapshots" / "v2" / "facts.json"))

    def test_verify_reports_exact_stub_facts_without_snapshot(self):
        self.stub("notify.planned", "class Planned: ...\n")
        (self.src / "planned.py").write_text("class Extra: pass\n", encoding="utf-8")
        (self.src / "extra.py").write_text("class Unrelated: pass\n", encoding="utf-8")
        result = self.cli("verify")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('planned but not built:', result.stdout)
        self.assertIn('notify.planned.Planned', result.stdout)
        self.assertIn('built but not planned:', result.stdout)
        self.assertIn('notify.planned.Extra', result.stdout)
        self.assertNotIn('Unrelated', result.stdout)
        self.assertEqual({f["key"] for f in verify(self.design)},
                         {"el-:notify.planned.Planned", "el+:notify.planned.Extra"})

    def test_verify_removed_module_and_empty_proposal(self):
        (self.design / "proposal" / "REMOVED").write_text("notify.adapters.chat\n", encoding="utf-8")
        differences = verify(self.design)
        self.assertTrue(differences)
        self.assertTrue(all(f["type"] in {"element-added", "edge-added"} for f in differences))
        self.assertTrue(all(f.get("id", f.get("src")).startswith("notify.adapters.chat") for f in differences))
        (self.src / "adapters" / "chat.py").unlink()
        self.assertEqual(verify(self.design), [])
        snapshot(self.design)
        self.assertEqual(list((self.design / "proposal").iterdir()), [])
        (self.src / "extra.py").write_text("class Extra: pass\n", encoding="utf-8")
        self.assertEqual(verify(self.design), [])

    def test_map_diff_exact_and_initial_render_before_v1(self):
        self.assertEqual(build_data(self.design)["order"], ["current"])
        snapshot(self.design)
        old = (self.design / "MAP.md").read_text()
        new = old + "Keep notify.core.Executor's exact spelling.\n"
        (self.design / "MAP.md").write_text(new, encoding="utf-8")
        data = build_data(self.design)
        self.assertEqual(data["order"], ["v1", "current"])
        expected = "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(), fromfile="v1/MAP.md", tofile="current/MAP.md", lineterm=""))
        self.assertEqual(data["pairs"]["v1:current"]["mapDiff"], expected)
        self.assertEqual(data["pairs"]["v1:v1"]["mapDiff"], "")

    def test_scripted_skill_walkthrough(self):
        self.build("v1")
        write_json(self.design / "notes.json", read_json(FIXTURE / "v1" / "notes.json"))
        self.assertEqual(snapshot(self.design), "v1")
        self.build("v2")
        write_json(self.design / "notes.json", read_json(FIXTURE / "v2" / "notes.json"))
        self.assertEqual(snapshot(self.design), "v2")
        propose_retry(self.design)
        site = render(self.design)
        data = json.loads((site.parent / "data.js").read_text().removeprefix("window.DesignData = ").removesuffix(";\n"))
        self.assertTrue(data["proposal"])
        self.assertEqual(data["latest"], "current")
        self.assertIn("Proposal — not approved yet", site.read_text())
        self.assertEqual(self.cli("cover", "v2", "current").returncode, 0)
        self.approve()
        self.assertTrue(all(s["to"] == "current" and s["status"] == "approved" for s in read_stories(self.design)))
        self.assertEqual(sorted(p.name for p in (self.design / "snapshots").iterdir()), ["v1", "v2"])
        self.build("v3")
        differences = verify(self.design)
        self.assertTrue(differences)
        # Every exact discrepancy belongs to the unplanned Token refresher move.
        self.assertTrue(all("TokenRefresher" in f.get("id", f.get("dst", "")) for f in differences), differences)
        self.assertEqual({f["id"] for f in differences if f["type"] == "element-added"}, {TOKEN, TOKEN + ".refresh"})
        output = self.cli("verify")
        self.assertEqual(output.returncode, 2, output.stderr)
        self.assertIn("built but not planned", output.stdout)
        self.assertIn(TOKEN, output.stdout)
        self.assertNotIn("planned but not built:", output.stdout)
        self.assertEqual({f["key"] for f in differences}, {
            "el+:" + TOKEN, "el+:" + TOKEN + ".refresh"})
        # Present the actual move for final approval, reconcile the stubs, then
        # record one snapshot for the whole task.
        self.stub("notify.core.executor", skeleton(extract(self.src), "notify.core.executor"))
        write_json(self.design / "notes.json", read_json(FIXTURE / "v3" / "notes.json"))
        (self.design / "stories" / "token-move.md").write_text(
            "title: Move Token refresher\nfrom: v2\nto: current\nstatus: proposed\n"
            "claims: notify.core.executor.TokenRefresher, notify.adapters.push.TokenRefresher, "
            "notify.adapters.push.PushAdapter.__init__\n\nThe core now owns refresh.\n", encoding="utf-8")
        self.approve()
        self.assertEqual(verify(self.design), [])
        self.assertEqual(snapshot(self.design), "v3")
        self.assertTrue(all(s["to"] == "v3" for s in read_stories(self.design)))
        self.assertEqual(list((self.design / "proposal").iterdir()), [])
        notes = read_json(self.design / "notes.json")
        notes["renames"] = []
        write_json(self.design / "notes.json", notes)
        self.assertEqual(self.cli("cover", "v3", "current").returncode, 0)

    def test_map_diff_includes_final_newline_change(self):
        difference = map_diff("Agreement", "Agreement\n", "v1", "current")
        self.assertIn("-Agreement\n\\ No newline at end of file", difference)
        self.assertIn("+Agreement", difference)

    def test_merged_same_name_frames_in_map_and_story(self):
        if not shutil.which("node"):
            reason = "Persisted renderer frame layout requires node on PATH"
            print("SKIP: " + reason)
            self.skipTest(reason)
        notes = read_json(self.design / "notes.json")
        notes["components"]["templates"]["name"] = "Template module"
        notes["elements"]["notify.templates.renderer"]["name"] = "Template module"
        write_json(self.design / "notes.json", notes)
        snapshot(self.design)
        self.stub("notify.templates.renderer", "class Replacement: ...\n")
        notes["elements"]["notify.templates.renderer.Replacement"] = {
            "name": "Replacement", "tier": 1, "component": "templates", "owner": "notify.templates.renderer"}
        write_json(self.design / "notes.json", notes)
        site = render(self.design)
        data = json.loads((site.parent / "data.js").read_text().removeprefix("window.DesignData = ").removesuffix(";\n"))
        frames = data["layout"]["map"]["frames"]
        merged = next(f for f in frames if f["id"] == "templates")
        self.assertEqual(merged["moduleId"], "notify.templates.renderer")
        self.assertFalse(any(f["id"] == "notify.templates.renderer" for f in frames))
        for card in data["pairs"]["v1:current"]["cards"]:
            self.assertFalse(any(f["id"] == "notify.templates.renderer" for f in card["diagram"]["frames"]))


if __name__ == "__main__":
    unittest.main()

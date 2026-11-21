"""Renderer checks on real extracted fixture states, without browser dependencies."""

import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from designmap.diff import compare, grouped_text
from designmap.extract.python import extract
from designmap.render import render
from designmap.schema import read_json, write_json
from designmap.storage import initialize, snapshot
from tests.test_phase1 import EXPECTED_TOKEN_FACTS, FIXTURE, ROOT, TOKEN


class PhaseTwoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            reason = "Renderer layout tests require node on PATH"
            print("SKIP: " + reason)
            raise unittest.SkipTest(reason)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="test-phase2-")
        self.addCleanup(self.temp.cleanup)
        self.design = Path(self.temp.name) / "design"
        initialize(self.design)
        self.facts, self.notes = {}, {}
        for v in ("v1", "v2", "v3"):
            self.facts[v] = extract(FIXTURE / v / "notify")
            self.notes[v] = read_json(FIXTURE / v / "notes.json")
            write_json(self.design / "facts.json", self.facts[v])
            write_json(self.design / "notes.json", self.notes[v])
            snapshot(self.design)
        shutil.copytree(FIXTURE / "v3" / "stories", self.design / "stories", dirs_exist_ok=True)

    def data(self, out=None):
        path = render(self.design, out)
        source = (path.parent / "data.js").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("window.DesignData = "))
        return json.loads(source.removeprefix("window.DesignData = ").removesuffix(";\n"))

    def test_compact_exact_diff_and_cover_bound(self):
        changes = compare(self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"])
        self.assertFalse(any(f.get("kind") == "contains" for f in changes))
        self.assertFalse(any(f["type"] == "note-changed" and f["id"] == "notify.core.hooks.RetryHook" for f in changes))
        added = next(f for f in changes if f["key"] == "el+:notify.core.hooks.RetryHook")
        self.assertEqual(added["notes"], self.notes["v3"]["elements"][added["id"]])
        lines = grouped_text(changes, self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"])
        self.assertLessEqual(len(lines), 25)
        executor = next(line for line in lines if line.startswith("Executor ("))
        self.assertIn("+ member execute_with_retry", executor)
        self.assertIn("+ member retry_hook", executor)
        for command in ("diff", "cover"):
            output = subprocess.run([sys.executable, "-m", "designmap", "--dir", str(self.design), command, "v2", "v3"], cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(output.returncode, 2 if command == "cover" else 0, output.stderr)
            self.assertLessEqual(len(output.stdout.splitlines()), 25)

    def test_generated_data_layout_repeatable_and_assets_verbatim(self):
        data = self.data(Path(self.temp.name) / "export")
        layout = (self.design / "layout.json").read_bytes()
        self.assertEqual(data, self.data(Path(self.temp.name) / "export"))
        self.assertEqual(layout, (self.design / "layout.json").read_bytes())
        self.assertEqual(data["order"], ["v1", "v2", "v3"])
        self.assertEqual(data["reviewedAt"], "v3")
        for name in ("tokens.css", "components.css", "base.js"):
            self.assertEqual((Path(self.temp.name) / "export" / "assets" / name).read_bytes(),
                             (ROOT / "designmap" / "render" / "assets" / name).read_bytes())
        self.assertFalse((Path(self.temp.name) / "export" / "features.html").exists())

    def test_new_current_element_rekeys_union_and_keeps_versions_aligned(self):
        before = self.data()
        facts = copy.deepcopy(self.facts["v3"])
        added = copy.deepcopy(next(e for e in facts["elements"] if e["id"] == "notify.core.executor.Executor"))
        added["id"] = "notify.core.executor.NewService"
        source = Path(self.temp.name) / "notify"
        shutil.copytree(FIXTURE / "v3" / "notify", source)
        facts = extract(source)
        write_json(self.design / "facts.json", facts)
        with (source / "core" / "executor.py").open("a", encoding="utf-8") as stream:
            stream.write("\nclass NewService:\n    pass\n")
        notes = copy.deepcopy(self.notes["v3"])
        notes["elements"][added["id"]] = {"name": "New service", "role": "New boundary", "tier": 1, "component": "core"}
        write_json(self.design / "notes.json", notes)
        after = self.data()
        self.assertEqual(after["latest"], "current")
        self.assertNotEqual(before["layout"]["key"], after["layout"]["key"])
        for version in after["versions"].values():
            for e in version["elements"]:
                p = after["layout"]["elements"].get(e["id"])
                if p:
                    self.assertEqual((e["x"], e["y"]), (p["x"], p["y"]))
        self.assertIn("notify.adapters.email.BackoffCalc", after["layout"]["elements"])
        self.assertIn(added["id"], after["layout"]["elements"])
        element = next(e for e in after["versions"]["current"]["elements"] if e["id"] == added["id"])
        self.assertEqual((element["name"], element["role"], element["tier"]), ("New service", "New boundary", 1))

    def test_frame_notes_rekey_union_and_pins_override(self):
        before = self.data()
        notes = copy.deepcopy(self.notes["v3"])
        notes["components"]["extra"] = {"name": "Extra", "role": "New grouping"}
        notes["elements"]["notify.core.executor.Executor"]["layout"] = {"x": 1000, "y": 1100}
        notes["components"]["core"]["layout"] = {"x": 900, "y": 100}
        write_json(self.design / "notes.json", notes)
        after = self.data()
        self.assertNotEqual(before["layout"]["key"], after["layout"]["key"])
        e = next(e for e in after["versions"]["current"]["elements"] if e["id"] == "notify.core.executor.Executor")
        c = next(c for c in after["versions"]["current"]["components"] if c["id"] == "core")
        self.assertEqual((e["x"], e["y"]), (1000, 1100))
        self.assertEqual((c["x"], c["y"]), (900, 100))

    def test_display_strings_no_ids_and_raw_facts_not_embedded(self):
        data = self.data()
        fields = {"name", "role", "signature", "intro", "title", "prose", "tradeoff", "text"}
        def check(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in fields and isinstance(item, str):
                        self.assertNotRegex(item, r"\w+\.\w+\.\w+|(?:el[+~>\-]|ed[+\-]|nt~):")
                    elif key not in {"fact", "snapshots", "notes", "facts", "stories"}:
                        check(item)
            elif isinstance(value, list):
                for item in value:
                    check(item)
        check(data)
        self.assertNotIn("snapshots", data)
        pair = data["pairs"]["v2:v3"]
        self.assertEqual({e["fact"]["key"] for e in pair["entries"] if not e["stories"]}, EXPECTED_TOKEN_FACTS)
        missing = pair["cards"][0]
        self.assertTrue(missing["unexplained"])
        self.assertIn("Token refresher", missing["title"])
        self.assertIn("Push adapter", missing["prose"])
        self.assertIn("Executor", missing["prose"])
        self.assertIn("code location from Push module to Executor module", missing["prose"])
        self.assertEqual(len(missing["entries"]), 4)
        self.assertTrue(any("MissingJob (unresolved)" in e["text"] for e in pair["entries"]))

    def test_picture_rule_and_owners_on_both_sides(self):
        data = self.data()
        cards = data["pairs"]["v2:v3"]["cards"]
        retry = next(c for c in cards if c["slug"] == "retry-contract")
        self.assertNotIn(TOKEN, retry["shown"])
        for c in cards:
            for version in ("v2", "v3"):
                for e in data["versions"][version]["elements"]:
                    if e["id"] in c["shown"] and e["tier"] == 2:
                        self.assertIn(e["owner"], c["shown"])

    def test_elk_vendor_is_copied_byte_for_byte(self):
        self.data()
        vendor = ROOT / "designmap" / "render" / "vendor" / "elk"
        expected = {
            "elk.bundled.js": "b1032b7cfd2a57c54c6f0e8369d7665e19a579954f7cd20a6dae28f1912ea0d7",
            "LICENSE.md": "637e81f4a1b6b4079535c499fca05e238cf7605c1ff5b76d60d7da7ce96700c9",
            "SOURCE.md": "2a391ee5b5e21c86cc04611d99337378fec253e9a8257b56e43a6a36d549ace7",
        }
        # SOURCE records the exact vendored JavaScript hash.
        self.assertIn("SHA256: " + hashlib.sha256((vendor / "elk.bundled.js").read_bytes()).hexdigest(),
                      (vendor / "SOURCE.md").read_text())
        for name, digest in expected.items():
            source = (vendor / name).read_bytes()
            copied = (self.design / "site" / "vendor" / "elk" / name).read_bytes()
            self.assertEqual(source, copied)
            self.assertEqual(hashlib.sha256(copied).hexdigest(), digest)

    def test_elk_compounds_routes_and_author_pins(self):
        data = self.data()
        self.assertEqual(data["layoutRuntime"], "node-and-browser")
        self.assertEqual(data["mapLayout"]["mode"], "elk-union")
        for card in data["pairs"]["v2:v3"]["cards"]:
            diagram = card["diagram"]
            self.assertTrue(diagram["frames"])
            self.assertTrue(diagram["edges"])
            self.assertTrue(all(e["sections"] for e in diagram["edges"].values()))
        notes = copy.deepcopy(self.notes["v3"])
        notes["elements"][TOKEN]["layout"] = {"x": 1000, "y": 1100}
        notes["components"]["core"]["layout"] = {"x": 900, "y": 100}
        write_json(self.design / "notes.json", notes)
        data = self.data()
        card = next(c for c in data["pairs"]["v2:current"]["cards"] if TOKEN in c["shown"])
        node = card["diagram"]["nodes"][TOKEN]
        frame = next(f for f in card["diagram"]["frames"] if f["kind"] == "component" and f["id"] == "core")
        self.assertEqual((node["x"], node["y"]), (1000, 1100))
        self.assertEqual((frame["x"], frame["y"]), (900, 100))
        # A pinned helper's arrows must still end on its box, not its old location.
        for link in card["diagram"]["links"]:
            if link["to"] != TOKEN:
                continue
            endpoint = card["diagram"]["edges"][link["id"]]["sections"][-1][-1]
            self.assertTrue(node["x"] <= endpoint["x"] <= node["x"] + node["w"])
            self.assertTrue(node["y"] <= endpoint["y"] <= node["y"] + node["h"])

    def test_no_node_keeps_browser_layout_fallback(self):
        with patch("designmap.render.shutil.which", return_value=None):
            data = self.data()
        self.assertEqual(data["layoutRuntime"], "browser-only")
        self.assertTrue((self.design / "site" / "layout.js").exists())
        self.assertIn('src="vendor/elk/elk.bundled.js"', (self.design / "site" / "index.html").read_text())

    def test_union_cache_reused_until_snapshot_or_frame_inputs_change(self):
        data = self.data()
        script = """
const fs = require('node:fs'), assert = require('node:assert/strict');
const ELK = require('./designmap/render/vendor/elk/elk.bundled.js');
const layout = require('./designmap/render/layout.js');
const data = JSON.parse(fs.readFileSync(0,'utf8'));
const elk = new ELK(); let calls = 0;
const run = elk.layout.bind(elk); elk.layout = graph => {calls++;return run(graph);};
(async () => {
  const cached = JSON.stringify(data.layout.map);
  await layout.map(elk,data); assert.equal(calls,0);
  assert.equal(JSON.stringify(data.layout.map),cached);
  data.order.push('v4'); data.versions.v4 = structuredClone(data.versions.v3);
  await layout.map(elk,data); assert.equal(calls,1);
  data.versions.v4.elements.find(e=>e.name==='Executor').component = 'adapters';
  await layout.map(elk,data); assert.equal(calls,2);
  await layout.map(elk,data); assert.equal(calls,2);
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
        result = subprocess.run(["node", "-e", script], input=json.dumps(data),
                                cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_compact_module_frames_and_best_story_direction(self):
        data = self.data()
        diagrams = [data["layout"]["map"]]
        for pair in data["pairs"].values():
            for card in pair["cards"]:
                d = card["diagram"]
                self.assertEqual(max(d["width"], d["height"]),
                                 min(max(c["width"], c["height"]) for c in d["candidates"]))
                diagrams.append(d)
        kinds = {e["id"]: e["kind"] for v in data["versions"].values() for e in v["elements"]}
        for d in diagrams:
            self.assertTrue(all(kinds[i] != "module" for i in d["nodes"]))
            self.assertTrue(all(n["h"] < 200 for n in d["nodes"].values()))
            for frame in d["frames"]:
                if frame["kind"] != "module":
                    continue
                leaves = [n for n in d["nodes"].values() if n.get("parent") == frame["id"]]
                nested = [f for f in d["frames"] if f.get("parent") == frame["id"]]
                package_only = d is data["layout"]["map"] and not any(
                    e["kind"] != "module" and e["component"] == frame["component"]
                    for v in data["versions"].values() for e in v["elements"])
                self.assertTrue(leaves or nested or package_only, frame)
                self.assertGreater(frame["w"], 0)
                self.assertGreater(frame["h"], 0)
                for n in leaves + nested:
                    self.assertLessEqual(frame["x"], n["x"])
                    self.assertLessEqual(frame["y"], n["y"])
                    self.assertGreaterEqual(frame["x"] + frame["w"], n["x"] + n["w"])
                    self.assertGreaterEqual(frame["y"] + frame["h"], n["y"] + n["h"])

    def test_merged_labels_clear_boxes_each_other_and_stay_on_own_path(self):
        data = self.data()
        diagrams = [data["layout"]["map"]] + [c["diagram"] for p in data["pairs"].values() for c in p["cards"]]

        def intersects(a, b):
            return (a["x"] < b["x"] + b["w"] - .01 and a["x"] + a["w"] > b["x"] + .01 and
                    a["y"] < b["y"] + b["h"] - .01 and a["y"] + a["h"] > b["y"] + .01)

        for d in diagrams:
            endpoints = [(l["from"], l["to"]) for l in d["links"]]
            self.assertEqual(len(endpoints), len(set(endpoints)))
            labels = []
            for identifier, edge in d["edges"].items():
                self.assertEqual(len(edge["labels"]), 1)
                label = edge["labels"][0]
                for other in labels + list(d["nodes"].values()):
                    self.assertFalse(intersects(label, other), (identifier, label, other))
                labels.append(label)
                cx, cy = label["x"] + label["w"]/2, label["y"] + label["h"]/2
                distances = []
                for points in edge["sections"]:
                    for a, b in zip(points, points[1:]):
                        dx, dy = b["x"] - a["x"], b["y"] - a["y"]
                        t = max(0, min(1, ((cx-a["x"])*dx+(cy-a["y"])*dy)/(dx*dx+dy*dy))) if dx or dy else 0
                        distances.append(math.hypot(cx-a["x"]-t*dx, cy-a["y"]-t*dy))
                self.assertLessEqual(min(distances), 24, identifier)
        self.assertTrue(any(", " in l["label"] for d in diagrams for l in d["links"]), "Fixture exercises merged kinds")

    def test_map_intro_review_and_status_are_author_data(self):
        (self.design / "MAP.md").write_text("---\nreviewed: v2\n---\n# What it does\n\nSends notifications.\n\n# Non-goals\nNot this text.\n", encoding="utf-8")
        story = self.design / "stories" / "retry-contract.md"
        story.write_text(story.read_text().replace("status: proposed", "status: approved"))
        data = self.data()
        self.assertEqual(data["reviewedAt"], "v2")
        self.assertEqual(data["intro"], "Sends notifications.")
        retry = next(c for c in data["pairs"]["v2:v3"]["cards"] if c["slug"] == "retry-contract")
        self.assertEqual(retry["status"], "approved")
        self.assertIn("RetryHook gives", retry["prose"])
        (self.design / "MAP.md").write_text("---\nreviewed: v99\n---\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "reviewed snapshot"):
            render(self.design)


if __name__ == "__main__":
    unittest.main()

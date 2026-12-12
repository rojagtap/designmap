"""Renderer checks on real extracted fixture states, without browser dependencies."""

from base64 import b64encode
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from designmap.diff import compare, grouped_text
from designmap.extract.python import extract
from designmap.render import render
from designmap.schema import read_json, write_json
from designmap.storage import initialize, snapshot
from tests.test_phase1 import EXPECTED_TOKEN_FACTS, FIXTURE, ROOT, TOKEN


class PhaseTwoTest(unittest.TestCase):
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
            snapshot(self.design, force=True)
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

    def test_generated_data_repeatable_and_assets_verbatim(self):
        data = self.data(Path(self.temp.name) / "export")
        self.assertEqual(data, self.data(Path(self.temp.name) / "export"))
        self.assertEqual(data["order"], ["v1", "v2", "v3"])
        self.assertEqual(data["reviewedAt"], "v3")
        for name in ("tokens.css", "components.css", "base.js"):
            self.assertEqual((Path(self.temp.name) / "export" / "assets" / name).read_bytes(),
                             (ROOT / "designmap" / "render" / "assets" / name).read_bytes())
        self.assertFalse((Path(self.temp.name) / "export" / "features.html").exists())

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
        self.assertIn("moved in the code from Push module to Executor module", missing["prose"])
        self.assertEqual(len(missing["entries"]), 4)
        self.assertTrue(any("MissingJob (unresolved)" in e["text"] for e in pair["entries"]))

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


    def test_optional_images_follow_story_and_do_not_survive_source_removal(self):
        design = self.design
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><title>Agent artwork</title></svg>'
        encoded = 'data:image/svg+xml;base64,' + b64encode(svg).decode('ascii')
        (design / 'map.svg').write_bytes(svg)
        story = design / 'stories/retry-contract.svg'
        story.write_bytes(svg)
        data = self.data()
        self.assertEqual(data['mapImage'], encoded)
        cards = data['pairs']['v2:v3']['cards']
        self.assertEqual({c['slug']: c['image'] for c in cards if c['image']}, {'retry-contract': encoded})
        self.assertFalse(any(c['slug'] == 'retry-contract' for c in data['pairs']['v3:v2']['cards']))
        (design / 'map.svg').unlink()
        story.unlink()
        data = self.data()
        self.assertIsNone(data['mapImage'])
        self.assertTrue(all(c['image'] is None for c in data['pairs']['v2:v3']['cards']))
        site = render(design).parent
        self.assertFalse((site / 'layout.js').exists())
        self.assertFalse((design / 'layout.json').exists())
        self.assertNotIn('elk', (site / 'index.html').read_text())


if __name__ == "__main__":
    unittest.main()

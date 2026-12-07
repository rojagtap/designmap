"""Python @overload declarations: one element per function, every signature kept."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from designmap.diff import compare, grouped_text
from designmap.extract.python import extract
from designmap.render import build_data
from designmap.schema import empty_notes, validate_facts, write_json
from designmap.show import card
from designmap.storage import initialize, snapshot


ROOT = Path(__file__).resolve().parents[1]
API = """\
from typing import overload, Protocol
import typing as t
from typing_extensions import overload as ov


class Key: ...


@overload
def read(key: int) -> bytes: ...
@overload
def read(key: str) -> str: ...
def read(key: int | str) -> bytes | str:
    return b""


@t.overload
def write(value: int) -> None: ...
@ov
def write(value: Key) -> None: ...
def write(value):
    pass


class Store:
    @overload
    def __init__(self, path: str) -> None: ...
    @overload
    def __init__(self, path: None = None) -> None: ...
    def __init__(self, path=None) -> None:
        self.path = path

    @staticmethod
    @overload
    def get(key: int) -> bytes: ...
    @staticmethod
    @overload
    def get(key: str) -> str: ...
    @staticmethod
    def get(key):
        return Key()


class Reader(Protocol):
    @overload
    def fetch(self, key: int) -> bytes: ...
    @overload
    def fetch(self, key: str) -> str: ...
"""


class OverloadTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="test-overloads-")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.package = self.work / "pkg"
        self.package.mkdir()
        (self.package / "__init__.py").write_text("", encoding="utf-8")

    def extract(self, files, proposal=None):
        for name, content in files.items():
            (self.package / name).write_text(content, encoding="utf-8")
        return extract(self.package, proposal=proposal)

    @staticmethod
    def elements(facts):
        return {element["id"]: element for element in facts["elements"]}

    def test_one_element_with_overloads_and_implementation(self):
        elements = self.elements(self.extract({"api.py": API}))
        read = elements["pkg.api.read"]
        self.assertEqual(read["kind"], "function")
        self.assertEqual(read["overloads"], ["(key: int) -> bytes", "(key: str) -> str"])
        self.assertEqual(read["signature"], "(key: int | str) -> bytes | str")
        self.assertEqual(read["line"], 10)
        self.assertEqual(read["decorators"], [])
        self.assertEqual(elements["pkg.api.write"]["overloads"], ["(value: int) -> None", "(value: Key) -> None"])
        self.assertEqual(elements["pkg.api.write"]["signature"], "(value)")
        get = elements["pkg.api.Store.get"]
        self.assertEqual(get["kind"], "method")
        self.assertEqual(get["overloads"], ["(key: int) -> bytes", "(key: str) -> str"])
        self.assertEqual(get["decorators"], ["staticmethod"])
        self.assertNotIn("overloads", elements["pkg.api.Key"])

    def test_overload_annotations_and_bodies_give_edges(self):
        facts = self.extract({"api.py": API})
        edges = {(edge["src"], edge["kind"], edge["dst"]) for edge in facts["edges"]}
        self.assertIn(("pkg.api.write", "uses-type", "pkg.api.Key"), edges)
        self.assertIn(("pkg.api.Store.get", "calls-constructor", "pkg.api.Key"), edges)

    def test_protocol_has_only_overload_rows(self):
        fetch = self.elements(self.extract({"api.py": API}))["pkg.api.Reader.fetch"]
        self.assertEqual(fetch["overloads"], ["(self, key: int) -> bytes", "(self, key: str) -> str"])
        self.assertEqual(fetch["signature"], "")

    def test_stub_proposal_has_only_overload_rows(self):
        proposal = self.work / "proposal"
        (proposal / "pkg").mkdir(parents=True)
        (proposal / "pkg" / "stub.pyi").write_text(
            "from typing import overload\n@overload\ndef load(key: int) -> bytes: ...\n"
            "@overload\ndef load(key: str) -> str: ...\n", encoding="utf-8")
        load = self.elements(self.extract({}, proposal))["pkg.stub.load"]
        self.assertEqual(load["overloads"], ["(key: int) -> bytes", "(key: str) -> str"])
        self.assertEqual(load["signature"], "")

    def test_class_card_copies_overloaded_constructor(self):
        store = self.elements(self.extract({"api.py": API}))["pkg.api.Store"]
        self.assertEqual(store["signature"], "(self, path=None) -> None")
        self.assertEqual(store["overloads"], ["(self, path: str) -> None", "(self, path: None=None) -> None"])

    def test_non_overload_repeats_still_raise(self):
        cases = {
            "plain": "def read(): pass\ndef read(): pass\n",
            "local name": "def overload(f):\n    return f\n@overload\ndef read(key: int): ...\ndef read(key): pass\n",
            "implementation first": "from typing import overload\ndef read(key): pass\n"
                                    "@overload\ndef read(key: int): ...\n",
            "class": "from typing import overload\n@overload\ndef read(key: int): ...\nclass read: pass\n",
        }
        for label, source in cases.items():
            with self.subTest(label), self.assertRaisesRegex(ValueError, r"^duplicate definition: pkg\.api\.read$"):
                self.extract({"api.py": source})

    def test_schema_validates_overloads(self):
        facts = self.extract({"api.py": API})
        validate_facts(facts)
        for value, kind in (([], "function"), ("(x)", "function"), ([1], "function"), (["(x)"], "attribute")):
            broken = copy.deepcopy(facts)
            element = next(e for e in broken["elements"] if e["id"] == "pkg.api.read")
            element["overloads"], element["kind"] = value, kind
            with self.subTest(value=value, kind=kind), self.assertRaisesRegex(ValueError, "overloads"):
                validate_facts(broken)

    def test_diff_reports_overload_and_implementation_changes(self):
        before = self.extract({"api.py": API})
        after = self.extract({"api.py": API.replace("def read(key: str) -> str", "def read(key: str) -> bytes")
                                         .replace("def read(key: int | str) -> bytes | str",
                                                  "def read(key: int | str) -> bytes")})
        facts = compare(before, empty_notes(), after, empty_notes())
        keys = {fact["key"] for fact in facts}
        self.assertEqual(keys, {"el~:pkg.api.read:overloads", "el~:pkg.api.read:signature"})
        change = next(f for f in facts if f["field"] == "overloads")
        self.assertEqual(change["after"], ["(key: int) -> bytes", "(key: str) -> bytes"])
        text = "\n".join(grouped_text(facts, before, empty_notes(), after, empty_notes()))
        self.assertIn("~ overloads", text)
        # Facts written before the optional field existed still compare.
        legacy = copy.deepcopy(before)
        for element in legacy["elements"]:
            element.pop("overloads", None)
        self.assertEqual({f["key"] for f in compare(legacy, empty_notes(), legacy, empty_notes())}, set())
        added = compare(legacy, empty_notes(), before, empty_notes())
        self.assertIn("el~:pkg.api.read:overloads", {f["key"] for f in added})

    def test_cli_diff_shows_overload_change(self):
        design = self.work / "design"
        initialize(design)
        write_json(design / "facts.json", self.extract({"api.py": API}))
        write_json(design / "notes.json", empty_notes())
        snapshot(design)
        write_json(design / "facts.json", self.extract({"api.py": API.replace("(key: str) -> str", "(key: bytes) -> str")}))
        result = subprocess.run([sys.executable, "-m", "designmap", "--dir", str(design), "diff", "v1", "current", "--json"],
                                cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("el~:pkg.api.read:overloads", {fact["key"] for fact in json.loads(result.stdout)})

    def test_show_card_lists_overload_rows(self):
        facts = self.extract({"api.py": API})
        read = card("pkg.api.read", facts, empty_notes(), [])
        self.assertIn("Overload        (key: int) -> bytes\n"
                      "  Overload        (key: str) -> str\n"
                      "  Implementation  (key: int | str) -> bytes | str", read)
        self.assertNotIn("Signature: (key", read)
        fetch = card("pkg.api.Reader.fetch", facts, empty_notes(), [])
        self.assertIn("Overload        (self, key: str) -> str", fetch)
        self.assertNotIn("Implementation", fetch)
        store = card("pkg.api.Store", facts, empty_notes(), [])
        self.assertIn("Overload        (self, path: str) -> None", store)
        self.assertIn("Implementation  (self, path=None) -> None", store)
        self.assertIn("get (key) · 2 overloads", store)
        plain = card("pkg.api.Key", facts, empty_notes(), [])
        self.assertIn("Signature: —", plain)

    def test_render_members_carry_overloads(self):
        design = self.work / "design"
        initialize(design)
        write_json(design / "facts.json", self.extract({"api.py": API}))
        notes = empty_notes()
        notes["elements"]["pkg.api.Store"] = {"name": "Store", "role": "Keeps values."}
        write_json(design / "notes.json", notes)
        snapshot(design)
        store = next(e for e in build_data(design)["versions"]["v1"]["elements"] if e["id"] == "pkg.api.Store")
        members = {m["name"]: m for m in store["members"]}
        self.assertEqual(members["get"]["overloads"], ["(key: int) -> bytes", "(key: str) -> str"])
        self.assertEqual(members["__init__"]["overloads"][0], "(self, path: str) -> None")

    def test_diff_text_puts_each_overload_on_its_own_line(self):
        before = self.extract({"api.py": API})
        after = self.extract({"api.py": API.replace("def read(key: str) -> str", "def read(key: str, mode: int = 0) -> str")
                                         .replace("def read(key: int | str) -> bytes | str",
                                                  "def read(key: int | str) -> bytes")})
        facts = compare(before, empty_notes(), after, empty_notes())
        text = "\n".join(grouped_text(facts, before, empty_notes(), after, empty_notes()))
        self.assertIn("~ overloads\n"
                      "  Before:\n"
                      "    Overload        (key: int) -> bytes\n"
                      "    Overload        (key: str) -> str\n"
                      "  After:\n"
                      "    Overload        (key: int) -> bytes\n"
                      "    Overload        (key: str, mode: int=0) -> str", text)
        self.assertIn("~ signature\n"
                      "  Before:\n"
                      "    Implementation  (key: int | str) -> bytes | str\n"
                      "  After:\n"
                      "    Implementation  (key: int | str) -> bytes", text)
        self.assertNotIn("→", text)

    def compare_page(self, before, after):
        design = Path(tempfile.mkdtemp(dir=self.work))
        initialize(design)
        notes = empty_notes()
        for name in ("read", "Reader"):
            notes["elements"]["pkg.api." + name] = {"name": name, "role": "Kept."}
        write_json(design / "notes.json", notes)
        write_json(design / "facts.json", self.extract({"api.py": before}))
        snapshot(design)
        write_json(design / "facts.json", self.extract({"api.py": after}))
        return build_data(design)["pairs"]["v1:current"]["entries"]

    def test_compare_entries_split_changed_overloads(self):
        entries = self.compare_page(API, API.replace("(key: str) -> str", "(key: str, mode: int = 0) -> str"))
        text = next(e["text"] for e in entries if e["fact"]["key"] == "el~:pkg.api.read:overloads")
        self.assertEqual(text, "~ read overloads\n"
                               "  Before:\n"
                               "    Overload        (key: int) -> bytes\n"
                               "    Overload        (key: str) -> str\n"
                               "  After:\n"
                               "    Overload        (key: int) -> bytes\n"
                               "    Overload        (key: str, mode: int=0) -> str")

    def test_compare_shows_every_row_of_added_and_removed_overloads(self):
        plain = API.replace("@overload\ndef read(key: int) -> bytes: ...\n@overload\ndef read(key: str) -> str: ...\n"
                            "def read(key: int | str) -> bytes | str:\n    return b\"\"\n", "")
        self.assertNotEqual(plain, API)
        added = {e["fact"]["key"]: e["text"] for e in self.compare_page(plain, API)}
        self.assertEqual(added["el+:pkg.api.read"], "+ added read\n"
                                                    "  Overload        (key: int) -> bytes\n"
                                                    "  Overload        (key: str) -> str\n"
                                                    "  Implementation  (key: int | str) -> bytes | str")
        removed = {e["fact"]["key"]: e["text"] for e in self.compare_page(API, plain)}
        self.assertTrue(removed["el-:pkg.api.read"].startswith("- removed read\n  Overload        (key: int) -> bytes"))
        # A stub has overload rows only; a member keeps its kind and class name.
        stub = {e["fact"]["key"]: e["text"] for e in self.compare_page(API.replace("Reader", "Other"), API)}
        self.assertEqual(stub["el+:pkg.api.Reader.fetch"], "+ added method Reader · fetch\n"
                                                           "  Overload        (self, key: int) -> bytes\n"
                                                           "  Overload        (self, key: str) -> str")


if __name__ == "__main__":
    unittest.main()

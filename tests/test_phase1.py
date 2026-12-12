"""Behavioral checks for the full phase-one workflow, using only unittest."""

import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from designmap.cover import coverage
from designmap.diff import compare
from designmap.extract.python import extract
from designmap.schema import empty_notes, load_state, read_json, validate_facts, validate_notes, write_json
from designmap.show import card
from designmap.storage import initialize, snapshot
from designmap.stories import read_stories


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "notify"
TOKEN = "notify.core.executor.TokenRefresher"
EXPECTED_TOKEN_FACTS = {
    "el>:notify.adapters.push.TokenRefresher|" + TOKEN,
    "nt~:" + TOKEN + ":owner",
    "nt~:" + TOKEN + ":component",
    "ed+:notify.adapters.push|imports|" + TOKEN,
}


class PhaseOneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = {version: extract(FIXTURE / version / "notify") for version in ("v1", "v2", "v3")}
        cls.notes = {version: validate_notes(read_json(FIXTURE / version / "notes.json"))
                     for version in ("v1", "v2", "v3")}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="test-phase1-")
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.design = self.work / "design"

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "designmap", "--dir", str(self.design), *args],
                              cwd=ROOT, text=True, capture_output=True)

    def populate(self):
        initialize(self.design)
        for version in ("v1", "v2", "v3"):
            write_json(self.design / "facts.json", self.facts[version])
            write_json(self.design / "notes.json", self.notes[version])
            self.assertEqual(snapshot(self.design, force=True), version)
        shutil.copytree(FIXTURE / "v3" / "stories", self.design / "stories", dirs_exist_ok=True)

    def custom_extract(self, files):
        package = self.work / "pkg"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        for name, content in files.items():
            path = package / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        return extract(package)

    def test_extract_byte_determinism_and_notes_preserved(self):
        initialize(self.design)
        original = (self.design / "notes.json").read_bytes()
        args = ("extract", str(FIXTURE / "v3" / "notify"), "--lang", "python")
        first = self.cli(*args)
        self.assertEqual(first.returncode, 0, first.stderr)
        data = (self.design / "facts.json").read_bytes()
        second = self.cli(*args)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(data, (self.design / "facts.json").read_bytes())
        self.assertEqual(original, (self.design / "notes.json").read_bytes())

    def test_expected_ids_edges_and_unresolved(self):
        facts = self.facts["v1"]
        elements = {element["id"]: element for element in facts["elements"]}
        self.assertIn("notify.core.executor.Executor.execute", elements)
        self.assertEqual(elements["notify.core.dispatcher.Dispatcher.executor"]["kind"], "attribute")
        self.assertTrue(elements["notify.core.ports.ChannelPort"]["abstract"])
        self.assertTrue(elements["notify.templates.renderer.TemplateRenderer"]["abstract"])
        edges = {(edge["src"], edge["kind"], edge["dst"]) for edge in facts["edges"]}
        self.assertIn(("notify.core.dispatcher.Dispatcher.__init__", "calls-constructor",
                       "notify.core.executor.Executor"), edges)
        self.assertIn(("notify.adapters.email.EmailAdapter", "extends", "notify.core.ports.ChannelPort"), edges)
        self.assertIn(("notify.adapters.email", "imports", "json"), edges)
        self.assertEqual({edge for edge in edges if edge[2].startswith("?")}, {
            ("notify.core.dispatcher.Dispatcher.dispatch", "uses-type", "?MissingJob"),
            ("notify.core.executor.Executor.execute", "uses-type", "?MissingJob")})
        self.assertFalse(any(edge[1] != "imports" and edge[2].startswith(("json", "typing.", "abc."))
                             for edge in edges))

    def test_exact_alias_relative_nested_and_shadowed_resolution(self):
        facts = self.custom_extract({
            "base.py": "class Base: pass\n",
            "api.py": "from .base import Base as Alias\nfrom typing import Protocol as P\n"
                      "class Outer(Alias):\n    item: Alias\n    class Inner(P): pass\n"
                      "def make() -> Alias:\n    return Alias()\n"
                      "def shadow(Alias):\n    return Alias()\n"
                      "def dynamic(factory):\n    return factory()\n"
                      "def unknown(value: Unknown) -> 'Outer.Inner': pass\n",
        })
        elements = {element["id"]: element for element in facts["elements"]}
        self.assertEqual(elements["pkg.api.Outer"]["bases"], ["pkg.base.Base"])
        self.assertTrue(elements["pkg.api.Outer.Inner"]["abstract"])
        edges = {(edge["src"], edge["kind"], edge["dst"]) for edge in facts["edges"]}
        self.assertIn(("pkg.api.make", "calls-constructor", "pkg.base.Base"), edges)
        self.assertIn(("pkg.api.unknown", "uses-type", "pkg.api.Outer.Inner"), edges)
        self.assertIn(("pkg.api.unknown", "uses-type", "?Unknown"), edges)
        self.assertFalse(any(edge[0] in {"pkg.api.shadow", "pkg.api.dynamic"}
                             and edge[1] == "calls-constructor" for edge in edges))

    def test_default_skips_and_exclude_globs(self):
        facts = self.custom_extract({"keep.py": "class Keep: pass\n", "drop.py": "class Drop: pass\n",
                                     "tests/test_skip.py": "class Skip: pass\n",
                                     ".private/secret.py": "class Secret: pass\n",
                                     "__pycache__/cache.py": "class Cache: pass\n"})
        self.assertEqual({element["id"] for element in facts["elements"] if element["kind"] == "class"},
                         {"pkg.keep.Keep", "pkg.drop.Drop"})
        filtered = extract(self.work / "pkg", excludes=["pkg/drop.py"])
        self.assertNotIn("pkg.drop", {element["id"] for element in filtered["elements"]})

    def test_reexports_missing_internal_imports_and_ambiguous_bindings(self):
        facts = self.custom_extract({
            "base.py": "class Base: pass\n",
            "api.py": "from .base import Base as Public\nfrom . import base as namespace\n",
            "use.py": "from .api import Public, namespace\nfrom .missing import Missing\n"
                      "from .ambiguous import Ambiguous\n"
                      "def make() -> Public:\n    return namespace.Base()\n"
                      "def unknown(x: Missing, y: Ambiguous):\n    return Ambiguous()\n",
            "ambiguous.py": "class Ambiguous: pass\nAmbiguous = factory()\n",
        })
        edges = {(edge["src"], edge["kind"], edge["dst"]) for edge in facts["edges"]}
        self.assertIn(("pkg.use", "imports", "pkg.base.Base"), edges)
        self.assertIn(("pkg.use", "imports", "?pkg.missing.Missing"), edges)
        self.assertIn(("pkg.use", "imports", "?pkg.ambiguous.Ambiguous"), edges)
        self.assertIn(("pkg.use.make", "calls-constructor", "pkg.base.Base"), edges)
        self.assertIn(("pkg.use.unknown", "uses-type", "?Missing"), edges)
        self.assertIn(("pkg.use.unknown", "uses-type", "?Ambiguous"), edges)
        self.assertFalse(any(src == "pkg.use.unknown" and kind == "calls-constructor" for src, kind, dst in edges))

    def test_expression_scopes_do_not_guess_constructor_aliases(self):
        facts = self.custom_extract({"expr.py":
            "class Item: pass\n"
            "def known():\n    return [Item() for value in values]\n"
            "def shadow():\n    return [Item() for Item in values]\n"
            "def deferred():\n    return lambda: Item()\n"
            "def shadow_lambda():\n    return lambda Item: Item()\n"
            "def alias():\n    Factory = Item\n    return Factory()\n"})
        constructors = {edge["src"] for edge in facts["edges"] if edge["kind"] == "calls-constructor"}
        self.assertEqual(constructors, {"pkg.expr.known", "pkg.expr.deferred"})

    def test_generic_protocol_and_literal_annotations_are_exact(self):
        facts = self.custom_extract({"types.py":
            "from abc import abstractmethod as abstract\nfrom typing import Protocol, Literal, Annotated\n"
            "class Item: pass\n"
            "class Contract(Protocol[Item]):\n"
            "    field: Annotated[Item, 'not_a_type']\n"
            "    @abstract\n    def apply(self, mode: Literal['fast']) -> Item: ...\n"})
        elements = {element["id"]: element for element in facts["elements"]}
        self.assertEqual(elements["pkg.types.Contract"]["bases"], ["typing.Protocol"])
        self.assertTrue(elements["pkg.types.Contract"]["abstract"])
        self.assertTrue(elements["pkg.types.Contract.apply"]["abstract"])
        self.assertEqual(elements["pkg.types.Contract.apply"]["decorators"], ["abstract"])
        self.assertFalse(any(edge["dst"].startswith("?") for edge in facts["edges"]))
        self.assertIn({"src": "pkg.types.Contract", "kind": "uses-type", "dst": "pkg.types.Item"}, facts["edges"])

    def test_assignment_contexts_do_not_resolve_shadowed_class_names(self):
        facts = self.custom_extract({"shadow.py":
            "class Item: pass\n"
            "def named():\n    (Item := factory())\n    return Item()\n"
            "def context():\n    with factory() as Item:\n        return Item()\n"
            "def handled():\n    try:\n        run()\n    except Exception as Item:\n        return Item()\n"
            "def matched(value):\n    match value:\n        case {'key': Item}:\n            return Item()\n"})
        self.assertFalse(any(edge["kind"] == "calls-constructor" for edge in facts["edges"]))

    def test_show_fact_key_claims_are_exact(self):
        story = {"slug": "unrelated", "title": "Unrelated", "claims": ["el+:notify.core.executor.ExecutorExtra"]}
        output = card("Executor", self.facts["v3"], self.notes["v3"], [story])
        self.assertIn("Stories: —", output)
        story["claims"] = ["el~:notify.core.executor.Executor:signature"]
        self.assertIn("Stories: Unrelated", card("Executor", self.facts["v3"], self.notes["v3"], [story]))

    def test_no_core_changes_v1_v2(self):
        changes = compare(self.facts["v1"], self.notes["v1"], self.facts["v2"], self.notes["v2"])
        self.assertTrue(any(fact["key"] == "el+:notify.adapters.push.PushAdapter" for fact in changes))
        self.assertFalse(any(fact.get("id", "").startswith("notify.core") for fact in changes))

    def test_v2_v3_contract_and_members(self):
        changes = compare(self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"])
        keys = {fact["key"] for fact in changes}
        self.assertTrue({"el+:notify.core.hooks.RetryHook", "el-:notify.adapters.email.BackoffCalc",
                         "el~:notify.core.executor.Executor:signature",
                         "el~:notify.core.executor.Executor.__init__:signature",
                         "el+:notify.core.executor.Executor.retry_hook",
                         "el+:notify.core.executor.Executor.execute_with_retry",
                         "ed+:notify.adapters.email.EmailAdapter|extends|notify.core.hooks.RetryHook",
                         "ed+:notify.adapters.chat.ChatAdapter|extends|notify.core.hooks.RetryHook",
                         "ed+:notify.core.executor.Executor.retry_hook|uses-type|notify.core.hooks.RetryHook"} <= keys)

    def test_declared_rename_maps_members_and_edges(self):
        changes = compare(self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"])
        self.assertIn("el>:notify.adapters.push.TokenRefresher|" + TOKEN, {fact["key"] for fact in changes})
        self.assertFalse(any(fact["type"] in {"element-added", "element-removed"}
                             and "TokenRefresher" in fact["id"] for fact in changes))
        self.assertFalse(any(fact["type"].startswith("edge") and ".TokenRefresher.refresh" in fact["dst"]
                             for fact in changes))
        without = copy.deepcopy(self.notes["v3"])
        without["renames"] = []
        raw = compare(self.facts["v2"], self.notes["v2"], self.facts["v3"], without)
        self.assertIn("el+:" + TOKEN, {fact["key"] for fact in raw})
        self.assertIn("el-:notify.adapters.push.TokenRefresher", {fact["key"] for fact in raw})

    def test_metadata_ignored_and_fields_exact(self):
        after = copy.deepcopy(self.facts["v1"])
        for element in after["elements"]:
            element["file"] = "moved.py"
            element["line"] += 100
        after["source"] = "planned"
        self.assertEqual(compare(self.facts["v1"], self.notes["v1"], after, self.notes["v1"]), [])
        element = after["elements"][0]
        element["signature"] = "(changed)"
        element["bases"] = ["?Base"]
        element["decorators"] = ["mark"]
        element["abstract"] = True
        element["kind"] = "class"
        changes = compare(self.facts["v1"], self.notes["v1"], after, self.notes["v1"])
        self.assertEqual({fact["field"] for fact in changes},
                         {"kind", "signature", "bases", "decorators", "abstract"})

    def test_cover_unexplained_exactly_token_move_then_success(self):
        self.populate()
        result = self.cli("cover", "v2", "v3", "--json")
        self.assertEqual(result.returncode, 2, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(set(report["unexplained"]), EXPECTED_TOKEN_FACTS)
        self.assertEqual(report["dangling"], [])
        self.assertEqual(report["not_described"], [])
        claims = ", ".join(sorted(EXPECTED_TOKEN_FACTS))
        (self.design / "stories" / "token-move.md").write_text(
            "title: Move token refresh into the executor\nfrom: v2\nto: v3\nstatus: proposed\n"
            f"tradeoff: Core now owns token refresh.\nclaims: {claims}\n\n"
            "TokenRefresher moves without changing its public methods.\n", encoding="utf-8")
        fixed = self.cli("cover", "v2", "v3", "--json")
        self.assertEqual(fixed.returncode, 0, fixed.stderr)
        self.assertEqual(json.loads(fixed.stdout)["unexplained"], [])

    def test_claims_exact_src_only_and_matching_range(self):
        changes = compare(self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"])
        all_keys = [fact["key"] for fact in changes]
        story = {"slug": "wrong-range", "from": "v1", "to": "v3", "claims": all_keys}
        args = (self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"])
        self.assertEqual(len(coverage(*args, [story], "v2", "v3")["unexplained"]), len(changes))
        story.update({"from": "v2", "claims": [TOKEN]})
        report = coverage(*args, [story], "v2", "v3")
        self.assertNotIn("nt~:" + TOKEN + ":owner", report["unexplained"])
        self.assertIn("ed+:notify.adapters.push|imports|" + TOKEN, report["unexplained"])

    def test_dangling_and_unannotated(self):
        notes = copy.deepcopy(self.notes["v3"])
        del notes["elements"]["notify.core.executor.Executor"]
        notes["elements"]["missing"] = {"name": "Dangling"}
        notes["elements"][TOKEN]["owner"] = "absent-owner"
        notes["elements"][TOKEN]["component"] = "absent-component"
        stories = [{"slug": "dangling", "from": "v2", "to": "v3", "claims": ["absent-claim"]}]
        report = coverage(self.facts["v2"], self.notes["v2"], self.facts["v3"], notes, stories, "v2", "v3")
        self.assertEqual(report["not_described"], ["notify.core.executor.Executor"])
        self.assertEqual(set(report["dangling"]), {"missing", "absent-owner", "absent-component", "absent-claim"})

    def test_notes_fields_only(self):
        notes = copy.deepcopy(self.notes["v1"])
        note = notes["elements"]["notify.core.executor.Executor"]
        note.update({"owner": "notify.core", "tier": 2, "component": "adapters", "name": "Runner", "role": "Changed"})
        changes = compare(self.facts["v1"], self.notes["v1"], self.facts["v1"], notes)
        self.assertEqual({fact["field"] for fact in changes}, {"owner", "tier", "component", "name"})

    def test_show_executor_and_ambiguity(self):
        self.populate()
        output = self.cli("show", "Executor", "--at", "v3")
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertLessEqual(len(output.stdout.splitlines()), 25)
        for text in ("Kind: class", "Role: Executes", "Owner: notify.core.executor", "retry_hook", "execute_with_retry",
                     "Add a retry callback contract"):
            self.assertIn(text, output.stdout)
        self.assertEqual(output.stdout, self.cli("show", "notify.core.executor.Executor").stdout)
        notes = copy.deepcopy(self.notes["v3"])
        notes["elements"][TOKEN]["name"] = "Executor"
        ambiguous = card("Executor", self.facts["v3"], notes, [])
        self.assertIn("Ambiguous: Executor", ambiguous)
        self.assertIn(TOKEN, ambiguous)
        self.assertEqual(card("Exec", self.facts["v3"], notes, []), "Not found: Exec")

    def test_init_idempotent_snapshot_numbering_and_meta(self):
        initialize(self.design)
        (self.design / "MAP.md").write_text("User content", encoding="utf-8")
        write_json(self.design / "notes.json", self.notes["v1"])
        initialize(self.design)
        self.assertEqual((self.design / "MAP.md").read_text(), "User content")
        self.assertEqual(read_json(self.design / "notes.json"), self.notes["v1"])
        write_json(self.design / "facts.json", self.facts["v1"])
        with patch("designmap.storage.subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "")):
            self.assertEqual(snapshot(self.design), "v1")
            self.assertEqual(snapshot(self.design), "v2")
        meta = read_json(self.design / "snapshots" / "v2" / "meta.json")
        self.assertEqual(meta["version"], "v2")
        self.assertIsNone(meta["code_git_commit"])
        self.assertTrue(meta["created"].endswith("+00:00"))
        self.assertEqual((self.design / "snapshots" / "v1" / "MAP.md").read_text(), "User content")
        (self.design / "snapshots" / "v5").mkdir()
        with patch("designmap.storage.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "abc123\n", "")) as git:
            self.assertEqual(snapshot(self.design, force=True), "v6")
            self.assertEqual(git.call_args.args[0][2], self.facts["v1"]["source_path"])
        self.assertEqual(read_json(self.design / "snapshots" / "v6" / "meta.json")["code_git_commit"], "abc123")

    def test_planned_validates_and_diffs_against_extracted(self):
        planned = copy.deepcopy(self.facts["v1"])
        planned["source"] = "planned"
        planned.pop("source_path")
        validate_facts(planned)
        initialize(self.design)
        write_json(self.design / "facts.json", planned)
        write_json(self.design / "notes.json", self.notes["v1"])
        self.assertEqual(snapshot(self.design), "v1")
        write_json(self.design / "facts.json", self.facts["v2"])
        write_json(self.design / "notes.json", self.notes["v2"])
        diff = self.cli("diff", "v1", "current", "--json")
        self.assertEqual(diff.returncode, 0, diff.stderr)
        self.assertIn("el+:notify.adapters.push.PushAdapter", {fact["key"] for fact in json.loads(diff.stdout)})

    def test_schema_rejects_invalid_and_rename_collision(self):
        facts = copy.deepcopy(self.facts["v1"])
        facts["elements"].append(facts["elements"][0])
        with self.assertRaisesRegex(ValueError, "duplicate element"):
            validate_facts(facts)
        notes = empty_notes()
        notes["elements"]["x"] = {"tier": True}
        with self.assertRaisesRegex(ValueError, "tier"):
            validate_notes(notes)
        notes = copy.deepcopy(self.notes["v1"])
        notes["renames"] = [{"from": "notify.core.executor.Executor", "to": "notify.core.registry.ChannelRegistry"}]
        with self.assertRaisesRegex(ValueError, "collision"):
            compare(self.facts["v1"], self.notes["v1"], self.facts["v1"], notes)

    def test_cli_errors_wrapper_and_story_header_only(self):
        self.assertEqual(self.cli("diff", "../outside", "current").returncode, 1)
        result = subprocess.run(["sh", str(ROOT / "bin" / "designmap"), "init", "--dir", str(self.design)],
                                cwd=self.work, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        story = self.design / "stories" / "sample.md"
        story.write_text("title: Header\nfrom: v1\nto: v2\nclaims: exact.id\n\nclaims: ignored\n", encoding="utf-8")
        self.assertEqual(read_stories(self.design)[0]["claims"], ["exact.id"])
        self.assertIn("# Non-goals", (self.design / "MAP.md").read_text())


if __name__ == "__main__":
    unittest.main()

"""Java syntax and the unchanged diff/cover/proposal/snapshot workflow."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from designmap.cover import coverage
from designmap.diff import compare
from designmap.extract.java import extract
from designmap.schema import read_json, write_json
from designmap.skeleton import skeleton
from designmap.storage import current_state, initialize, snapshot, verify
from designmap.stories import read_stories


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/notify_java"
TOKEN = "notify.core.TokenRefresher"
TOKEN_FACTS = {
    "el>:notify.adapters.push.TokenRefresher|" + TOKEN,
    "nt~:" + TOKEN + ":owner", "nt~:" + TOKEN + ":component",
    "ed+:notify.adapters.push.push|imports|" + TOKEN,
}


class JavaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("java") or not shutil.which("javac"):
            reason = "Java tests require a JDK (java and javac on PATH)"
            print("SKIP: " + reason)
            raise unittest.SkipTest(reason)
        cls.facts = {v: extract(FIXTURE / v) for v in ("v1", "v2", "v3")}
        cls.notes = {v: read_json(FIXTURE / v / "notes.json") for v in cls.facts}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="test-java-")
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.design = self.work / "design"
        initialize(self.design)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "designmap", "--dir", str(self.design), *args],
                              cwd=ROOT, capture_output=True, text=True)

    def custom(self, files, excludes=()):
        source = self.work / "source"
        for name, content in files.items():
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        return extract(source, excludes=excludes)

    def edges(self, facts):
        return {(e["src"], e["kind"], e["dst"]) for e in facts["edges"]}

    def test_deterministic_cli_and_notes_preserved(self):
        before = (self.design / "notes.json").read_bytes()
        args = ("extract", str(FIXTURE / "v3"), "--lang", "java")
        self.assertEqual(self.cli(*args).returncode, 0)
        first = (self.design / "facts.json").read_bytes()
        self.assertEqual(self.cli(*args).returncode, 0)
        self.assertEqual(first, (self.design / "facts.json").read_bytes())
        self.assertEqual(before, (self.design / "notes.json").read_bytes())

    def test_ids_edges_and_unresolved_are_exact(self):
        facts = self.facts["v1"]
        elements = {e["id"]: e for e in facts["elements"]}
        self.assertTrue(elements["notify.core.ChannelPort"]["abstract"])
        self.assertIn("interface", elements["notify.core.ChannelPort"]["decorators"])
        self.assertTrue(elements["notify.templates.TemplateRenderer"]["abstract"])
        self.assertEqual(elements["notify.core.Executor.execute"]["signature"],
                         "(MissingJob job, ChannelPort channel) -> void")
        edges = self.edges(facts)
        self.assertIn(("notify.core.Dispatcher.<init>", "calls-constructor", "notify.core.Executor"), edges)
        self.assertIn(("notify.adapters.email.EmailAdapter", "extends", "notify.core.ChannelPort"), edges)
        self.assertIn(("notify.core.ChannelRegistry.channels", "uses-type", "notify.core.ChannelPort"), edges)
        self.assertIn(("notify.core.ChannelRegistry.channels", "uses-type", "?java.util.Map"), edges)
        self.assertEqual({e for e in edges if e[2] == "?MissingJob"}, {
            ("notify.core.Dispatcher.dispatch", "uses-type", "?MissingJob"),
            ("notify.core.Executor.execute", "uses-type", "?MissingJob")})

    def test_version_diffs_cover_and_explicit_rename(self):
        facts = self.facts
        changes = compare(facts["v1"], self.notes["v1"], facts["v2"], self.notes["v2"])
        self.assertFalse(any(f.get("id", f.get("src", "")).startswith("notify.core") for f in changes))
        changes = compare(facts["v2"], self.notes["v2"], facts["v3"], self.notes["v3"])
        self.assertIn("el+:notify.core.RetryHook", {f["key"] for f in changes})
        self.assertIn("el-:notify.adapters.email.BackoffCalc", {f["key"] for f in changes})
        self.assertIn("el>:notify.adapters.push.TokenRefresher|" + TOKEN, {f["key"] for f in changes})
        stories = read_stories(FIXTURE / "v3")
        result = coverage(facts["v2"], self.notes["v2"], facts["v3"], self.notes["v3"], stories, "v2", "v3")
        self.assertEqual(set(result["unexplained"]), TOKEN_FACTS)
        self.assertEqual(result["dangling"], [])
        stories.append({"slug": "token", "from": "v2", "to": "v3", "claims": [TOKEN, "notify.adapters.push.push"]})
        self.assertEqual(coverage(facts["v2"], self.notes["v2"], facts["v3"], self.notes["v3"], stories, "v2", "v3")["unexplained"], [])

    def test_source_roots_excludes_and_skipped_directories(self):
        files = {"a/src/main/java/p/A.java": "package p; class A {}",
                 "b/src/main/java/q/B.java": "package q; class B {}"}
        for folder in ("target", "build", "node_modules", ".hidden", "a/src/test/java"):
            files[folder + "/Skip.java"] = "class Skip {}"
        facts = self.custom(files)
        self.assertEqual({e["id"] for e in facts["elements"] if e["kind"] == "class"}, {"p.A", "q.B"})
        facts = extract(self.work / "source", excludes=["b/*"])
        self.assertEqual({e["id"] for e in facts["elements"] if e["kind"] == "class"}, {"p.A"})

    def test_nested_types_overloads_annotations_and_no_classpath(self):
        facts = self.custom({
            "p/Outer.java": "package p; @Flag public class Outer<T> { class Inner {} "
                            "T value; Inner inner; @Inject public Outer() {} "
                            "public static Inner make(Inner i) { return new Inner(); } "
                            "void run(int count) {} void run(String text) {} "
                            "void unknown(Unknown u) { new Unknown(); } }",
            "p/Use.java": "package p; import p.Outer.Inner; import java.util.List; "
                          "class Use { List<Inner> items; Outer.Inner nested; }",
            "p/Shapes.java": "package p; @interface Flag {} enum Color { RED } "
                             "record Pair(int left, Outer.Inner right) {}",
        })
        elements = {e["id"]: e for e in facts["elements"]}
        self.assertIn("p.Outer.java", elements)
        self.assertEqual(elements["p.Outer"]["signature"], "<T>")
        self.assertIn("p.Outer.run(int)", elements)
        self.assertIn("p.Outer.run(String)", elements)
        self.assertEqual(elements["p.Outer.<init>"]["decorators"], ["@Inject", "public"])
        self.assertEqual(elements["p.Outer.make"]["decorators"], ["public", "static"])
        self.assertIn("enum", elements["p.Color"]["decorators"])
        self.assertIn("record", elements["p.Pair"]["decorators"])
        self.assertIn("@interface", elements["p.Flag"]["decorators"])
        edges = self.edges(facts)
        self.assertIn(("p.Outer.make", "calls-constructor", "p.Outer.Inner"), edges)
        self.assertIn(("p.Use.items", "uses-type", "p.Outer.Inner"), edges)
        self.assertIn(("p.Use.items", "uses-type", "?java.util.List"), edges)
        self.assertIn(("p.Outer.unknown", "calls-constructor", "?Unknown"), edges)
        self.assertFalse(any(e[0] == "p.Outer.value" for e in edges if e[1] == "uses-type"))

    def test_field_and_method_can_share_a_java_name(self):
        facts = self.custom({"Builder.java": "class Builder { String sid; Builder sid(String value) { return this; } }"})
        elements = {e["id"]: e for e in facts["elements"]}
        self.assertEqual(elements["Builder.sid"]["kind"], "attribute")
        self.assertEqual(elements["Builder.sid(String)"]["kind"], "method")

    def test_generic_arguments_in_all_nested_type_scopes(self):
        facts = self.custom({"Types.java": "package p; class A<T> { class B<U> { class C<V> {} } } "
                                           "class X {} class Y {} class Z {} "
                                           "class Use { A<X>.B<Y>.C<Z> field; }"})
        self.assertEqual({e[2] for e in self.edges(facts) if e[:2] == ("p.Use.field", "uses-type")},
                         {"p.A.B.C", "p.X", "p.Y", "p.Z"})

    def test_local_type_does_not_create_a_false_global_constructor_edge(self):
        facts = self.custom({"A.java": "class A {} class Use { void run() { class A {} new A(); } }"})
        self.assertIn(("Use.run", "calls-constructor", "?A"), self.edges(facts))
        self.assertNotIn(("Use.run", "calls-constructor", "A"), self.edges(facts))

    def test_proposal_can_remove_the_same_name_top_level_class(self):
        facts = self.custom({"p/A.java": "package p; class A {}"})
        proposal = self.design / "proposal/p/A.java"
        proposal.parent.mkdir(parents=True)
        proposal.write_text("package p; class Replacement {}")
        planned = extract(self.work / "source", proposal=self.design / "proposal")
        self.assertEqual({e["id"] for e in planned["elements"]}, {"p.A", "p.Replacement"})
        write_json(self.design / "facts.json", facts)
        self.assertTrue(verify(self.design))
        (self.work / "source/p/A.java").write_text(proposal.read_text())
        self.assertEqual(verify(self.design), [])

    def test_skeleton_overlay_live_verify_and_snapshot(self):
        source = self.work / "source"
        shutil.copytree(FIXTURE / "v3" / "notify", source / "notify")
        facts = extract(source)
        write_json(self.design / "facts.json", facts)
        stub = skeleton(facts, "notify.core.executor")
        self.assertIn("throw null;", stub)
        self.assertNotIn("return token", stub)
        target = self.design / "proposal/notify/core/executor.java"
        target.parent.mkdir(parents=True)
        target.write_text(stub)
        planned, _ = current_state(self.design)
        self.assertEqual(planned["not_in_proposal"], [{"module": "notify.core.executor", "kind": "calls-constructor"}])
        self.assertEqual(verify(self.design), [])
        result = self.cli("skeleton", "notify.core.executor", "--lang", "java")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, stub)
        target.write_text(stub.replace("void execute_with_retry", "int execute_with_retry"))
        self.assertTrue(any(f.get("field") == "signature" for f in verify(self.design)))
        target.write_text(stub)
        self.assertEqual(snapshot(self.design), "v1")
        self.assertEqual(list((self.design / "proposal").iterdir()), [])
        self.assertEqual(read_json(self.design / "snapshots/v1/facts.json")["lang"], "java")

    def test_proposal_only_removed_and_whole_module_replacement(self):
        source = self.work / "not-yet-built"
        target = self.design / "proposal/p/Plan.java"
        target.parent.mkdir(parents=True)
        target.write_text("package p; class Plan { void run() { throw null; } }")
        facts = extract(source, proposal=self.design / "proposal")
        write_json(self.design / "facts.json", facts)
        self.assertTrue(verify(self.design))
        source.mkdir()
        (source / "Plan.java").write_text(target.read_text())
        self.assertEqual(verify(self.design), [])
        target.unlink()
        (self.design / "proposal/REMOVED").write_text("p.Plan.java\n")
        self.assertTrue(verify(self.design))
        (source / "Plan.java").unlink()
        self.assertEqual(verify(self.design), [])

    def test_errors_are_clear_and_duplicate_ids_are_not_guessed(self):
        with patch("designmap.extract.java.shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "requires a JDK"):
                extract(FIXTURE / "v1")
        with self.assertRaisesRegex(ValueError, "Java extraction failed"):
            self.custom({"Bad.java": "class Bad {"})
        (self.work / "source/Bad.java").unlink()
        with self.assertRaisesRegex(ValueError, "duplicate module"):
            self.custom({"a/A.java": "package p; class A {}", "b/A.java": "package p; class A {}"})


if __name__ == "__main__":
    unittest.main()

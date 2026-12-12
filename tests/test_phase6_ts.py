"""Compiler syntax/resolution and the unchanged design workflow for TS and JS."""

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
from designmap.extract.ts import extract
from designmap.render import render
from designmap.schema import empty_notes, read_json, validate_facts, write_json
from designmap.skeleton import skeleton
from designmap.storage import current_state, initialize, snapshot, verify
from designmap.stories import read_stories


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/notify_ts"
TOKEN = "notify.core.executor.TokenRefresher"
TOKEN_FACTS = {
    "el>:notify.adapters.push.TokenRefresher|" + TOKEN,
    "nt~:" + TOKEN + ":owner", "nt~:" + TOKEN + ":component",
    "ed+:notify.adapters.push|imports|" + TOKEN,
}


class TypeScriptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            reason = "TypeScript tests require node on PATH"
            print("SKIP: " + reason)
            raise unittest.SkipTest(reason)
        cls.facts = {v: extract(FIXTURE / v) for v in ("v1", "v2", "v3")}
        cls.notes = {v: read_json(FIXTURE / v / "notes.json") for v in cls.facts}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="test-ts-")
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.design = self.work / "design"
        initialize(self.design)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "designmap", "--dir", str(self.design), *args],
                              cwd=ROOT, text=True, capture_output=True)

    def custom(self, files, **kwargs):
        src = self.work / "src"
        src.mkdir(exist_ok=True)
        for name, content in files.items():
            file = src / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
        return extract(src, **kwargs)

    @staticmethod
    def edges(facts):
        return {(e["src"], e["kind"], e["dst"]) for e in facts["edges"]}

    def test_cli_determinism_and_alias(self):
        notes = (self.design / "notes.json").read_bytes()
        for lang in ("ts", "js"):
            result = self.cli("extract", str(FIXTURE / "v3"), "--lang", lang)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = (self.design / "facts.json").read_bytes()
            result = self.cli("extract", str(FIXTURE / "v3"), "--lang", lang)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(data, (self.design / "facts.json").read_bytes())
        self.assertEqual(notes, (self.design / "notes.json").read_bytes())
        self.assertEqual(validate_facts(read_json(self.design / "facts.json")), self.facts["v3"])

    def test_ids_edges_and_unresolved(self):
        facts = self.facts["v1"]
        elements = {e["id"]: e for e in facts["elements"]}
        self.assertEqual(elements["notify.core.dispatcher.Dispatcher.executor"]["kind"], "attribute")
        self.assertTrue(elements["notify.core.ports.ChannelPort"]["abstract"])
        self.assertEqual(elements["notify.core.ports.ChannelPort"]["decorators"], ["interface"])
        self.assertTrue(elements["notify.templates.renderer.TemplateRenderer"]["abstract"])
        edges = self.edges(facts)
        self.assertIn(("notify.core.dispatcher.Dispatcher.constructor", "calls-constructor", "notify.core.executor.Executor"), edges)
        self.assertIn(("notify.adapters.email.EmailAdapter", "extends", "notify.core.ports.ChannelPort"), edges)
        self.assertEqual({e for e in edges if e[2].startswith("?")}, {
            ("notify.adapters.email", "imports", "?json"),
            ("notify.core.dispatcher.Dispatcher.dispatch", "uses-type", "?MissingJob"),
            ("notify.core.executor.Executor.execute", "uses-type", "?MissingJob"),
        })

    def test_no_core_change_and_exact_retry_facts(self):
        added = compare(self.facts["v1"], self.notes["v1"], self.facts["v2"], self.notes["v2"])
        self.assertTrue(added)
        self.assertTrue(all(f.get("id", f.get("src", "")).startswith("notify.adapters.push") for f in added))
        changes = compare(self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"])
        keys = {f["key"] for f in changes}
        self.assertIn("el+:notify.core.hooks.RetryHook", keys)
        self.assertIn("el-:notify.adapters.email.BackoffCalc", keys)
        self.assertIn("ed+:notify.adapters.email.EmailAdapter|extends|notify.core.hooks.RetryHook", keys)
        self.assertIn("el>:notify.adapters.push.TokenRefresher|" + TOKEN, keys)
        self.assertFalse(any(f["type"] in {"element-added", "element-removed"} and "TokenRefresher" in f["id"] for f in changes))
        raw = compare(self.facts["v2"], empty_notes(), self.facts["v3"], empty_notes())
        self.assertIn("el+:" + TOKEN, {f["key"] for f in raw})

    def test_cover_exact_token_move(self):
        stories = read_stories(FIXTURE / "v3")
        result = coverage(self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"], stories, "v2", "v3")
        self.assertEqual(set(result["unexplained"]), TOKEN_FACTS)
        self.assertEqual(result["dangling"], [])
        stories.append({"slug": "token-move", "from": "v2", "to": "v3",
                        "claims": [TOKEN, "notify.adapters.push"]})
        result = coverage(self.facts["v2"], self.notes["v2"], self.facts["v3"], self.notes["v3"], stories, "v2", "v3")
        self.assertEqual(result["unexplained"], [])

    def test_alias_reexport_default_namespace_and_shadowing(self):
        facts = self.custom({
            "base.ts": "export default class Base {}\nexport interface Port {}\n",
            "api.ts": "export { default as Public, Port } from './base';\n",
            "use.ts": "import Alias, { Port as P } from './base';\nimport { Public } from './api';\n"
                      "import * as ns from './api';\nexport class Derived extends Alias implements P {}\n"
                      "export function make<T extends P>(p: T): Public { return new ns.Public(); }\n"
                      "export function shadow(Alias: unknown) { return new Alias(); }\n"
                      "export function dynamic(factory: unknown) { return new factory(); }\n",
        })
        edges = self.edges(facts)
        self.assertIn(("use.Derived", "extends", "base.Base"), edges)
        self.assertIn(("use.Derived", "extends", "base.Port"), edges)
        self.assertIn(("use.make", "calls-constructor", "base.Base"), edges)
        self.assertIn(("use.make", "uses-type", "base.Port"), edges)
        self.assertNotIn(("use.make", "uses-type", "?T"), edges)
        self.assertIn(("use.shadow", "calls-constructor", "?Alias"), edges)
        self.assertIn(("use.dynamic", "calls-constructor", "?factory"), edges)
        self.assertIn(("api", "imports", "base.Base"), edges)
        self.assertIn(("use", "imports", "base.Base"), edges)

    def test_require_js_and_dynamic_imports(self):
        facts = self.custom({
            "base.js": "class Base {}\nexports.Base = Base;\n",
            "use.js": "const { Base: Alias } = require('./base');\nconst ns = require('./base');\n"
                      "function make() { new Alias(); new ns.Base(); }\n"
                      "function unknown(name) { require(name); new Unknown(); }\n"
                      "function shadow(require) { require('not-an-import'); }\n",
        })
        edges = self.edges(facts)
        self.assertIn(("use", "imports", "base.Base"), edges)
        self.assertIn(("use", "imports", "base"), edges)
        self.assertIn(("use.make", "calls-constructor", "base.Base"), edges)
        self.assertIn(("use.unknown", "calls-constructor", "?Unknown"), edges)
        self.assertFalse(any(src == "use.shadow" and kind == "imports" for src, kind, dst in edges))
        self.assertFalse(any(dst == "?name" for src, kind, dst in edges))

    def test_default_skips_excludes_and_extensionless_file(self):
        files = {"keep.ts": "export class Keep {}", "drop.js": "class Drop {}",
                 "tests/acp/test.ts": "export function test() {}", "bundle.min.js": "class Min {}",
                 "node_modules/skip.ts": "class Skip {}", "dist/skip.ts": "class Skip {}",
                 "build/skip.ts": "class Skip {}", ".hidden/skip.ts": "class Skip {}",
                 "runner": "#!/usr/bin/env node\nfunction main() {}"}
        facts = self.custom(files, excludes=["drop.js"])
        modules = {e["id"] for e in facts["elements"] if e["kind"] == "module"}
        self.assertEqual(modules, {"keep", "tests.acp.test"})
        facts = extract(self.work / "src/runner")
        self.assertIn("runner.main", {e["id"] for e in facts["elements"]})

    def test_unknown_bindings_and_reassignments_remain_unresolved(self):
        facts = self.custom({
            "base.ts": "export class Base {}\n",
            "api.ts": "import { Base } from './base';\nimport { Missing } from './missing';\n"
                      "const Dynamic = factory();\nBase = factory();\n"
                      "export function make(value: Missing) { new Base(); new Dynamic(); }\n"
                      "export const Local = class { run(): void {} };\n"
                      "export default function Named(): Local { return new Local(); }\n",
        })
        edges = self.edges(facts)
        self.assertIn(("api.make", "calls-constructor", "?Base"), edges)
        self.assertIn(("api.make", "calls-constructor", "?Dynamic"), edges)
        self.assertIn(("api.make", "uses-type", "?Missing"), edges)
        self.assertIn(("api", "imports", "?./missing.Missing"), edges)
        self.assertIn(("api.Named", "calls-constructor", "api.Local"), edges)
        self.assertIn("api.Local.run", {e["id"] for e in facts["elements"]})

    def test_type_alias_fields_overloads_and_skeleton(self):
        facts = self.custom({"api.ts": "export interface Port { run(x?: string): void; }\n"
                            "export type Alias<T> = { value: T; port: Port };\n"
                            "export abstract class Api implements Port {\n"
                            "  readonly port: Port;\n  constructor(port: Port) { this.port = port; }\n"
                            "  abstract run(x?: string): void;\n}\n"
                            "export function make(x: string): Port;\nexport function make(x: number): Port;\n"
                            "export function make(x: unknown): Port { return new Api(null); }\n"
                            "export const factory = (x: Port): Port => x;\n"})
        elements = {e["id"]: e for e in facts["elements"]}
        self.assertTrue(elements["api.Alias"]["abstract"])
        self.assertEqual(elements["api.Alias"]["decorators"], ["type"])
        self.assertEqual(elements["api.Api.port"]["decorators"], ["readonly"])
        self.assertIn(" | ", elements["api.make"]["signature"])
        stub = skeleton(facts, "api", lang="ts")
        self.assertNotIn("this.port", stub)
        self.assertNotIn("new Api", stub)
        self.assertIn("function factory", stub)
        proposal = self.design / "proposal/api.d.ts"
        proposal.write_text(stub)
        planned = extract(self.work / "src", proposal=proposal.parent)
        self.assertEqual(compare(planned, empty_notes(), facts, empty_notes()), [])

    def test_js_skeleton_retains_commonjs_exports(self):
        facts = self.custom({
            "base.js": "class Base { run() {} }\nexports.Base = Base;\n",
            "use.js": "const { Base } = require('./base');\nfunction make() { return new Base(); }\nexports.make = make;\n",
        })
        stub = skeleton(facts, "base", lang="js")
        (self.design / "proposal/base.d.ts").write_text(stub)
        planned = extract(self.work / "src", proposal=self.design / "proposal")
        self.assertEqual(compare(planned, empty_notes(), facts, empty_notes()), [])

    def test_class_expression_skeleton(self):
        facts = self.custom({"api.ts": "export const Local = class { run(): void {} };\n"
                            "export const Outer = class Inner { value: Inner; run(): Inner { return this; } };\n"})
        stub = skeleton(facts, "api")
        (self.design / "proposal/api.d.ts").write_text(stub)
        planned = extract(self.work / "src", proposal=self.design / "proposal")
        self.assertEqual(compare(planned, empty_notes(), facts, empty_notes()), [])

    def test_parameter_properties_private_fields_and_literal_import(self):
        facts = self.custom({
            "base.ts": "export class Base {}\n",
            "api.ts": "import { Base } from './base';\n"
                      "export class Api {\n  #field: Base;\n"
                      "  constructor(public readonly port: Base) {}\n"
                      "}\nexport async function load(path: string) { await import('./base'); await import(path); }\n"
                      "export default class { hidden(): void {} }\n",
        })
        elements = {e["id"]: e for e in facts["elements"]}
        self.assertEqual(elements["api.Api.port"]["kind"], "attribute")
        self.assertEqual(elements["api.Api.port"]["decorators"], ["public", "readonly"])
        self.assertEqual(elements["api.Api.#field"]["signature"], "Base")
        self.assertNotIn("api.hidden", elements)
        edges = self.edges(facts)
        self.assertIn(("api.Api.port", "uses-type", "base.Base"), edges)
        self.assertIn(("api.Api.constructor", "uses-type", "base.Base"), edges)
        self.assertIn(("api.load", "imports", "base"), edges)
        self.assertFalse(any(kind == "imports" and dst == "?path" for src, kind, dst in edges))

    def test_inline_import_type_annotations(self):
        facts = self.custom({"base.ts": "export interface Port {}\n",
                             "use.ts": "export function run(port: import('./base').Port): void {}\n"})
        edges = self.edges(facts)
        self.assertIn(("use.run", "uses-type", "base.Port"), edges)
        self.assertIn(("use.run", "imports", "base"), edges)

    def test_empty_proposal_removal_and_missing_node(self):
        self.assertEqual(extract(FIXTURE / "v1", proposal=self.design / "proposal"), self.facts["v1"])
        (self.design / "proposal/REMOVED").write_text("notify.adapters.chat\n")
        removed = extract(FIXTURE / "v1", proposal=self.design / "proposal")
        self.assertNotIn("notify.adapters.chat", {e["id"] for e in removed["elements"]})
        with patch("designmap.extract.ts.shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "requires node"):
                extract(FIXTURE / "v1")

    def test_proposal_only_and_parse_error(self):
        stub = self.design / "proposal/notify/new.d.ts"
        stub.parent.mkdir()
        stub.write_text("export class New { run(): void; }\n")
        facts = extract(self.work / "not-built", package_root=self.work, proposal=stub.parents[1])
        self.assertIn("notify.new.New", {e["id"] for e in facts["elements"]})
        with self.assertRaisesRegex(ValueError, "bad.ts:1"):
            self.custom({"bad.ts": "export class {"})

    def test_snapshot_proposal_verify_and_render(self):
        source = self.work / "src"
        for v in ("v1", "v2"):
            shutil.copytree(FIXTURE / v, source, dirs_exist_ok=True)
            write_json(self.design / "facts.json", extract(source))
            write_json(self.design / "notes.json", self.notes[v])
            self.assertEqual(snapshot(self.design, force=True), v)
        # Plan retries, excluding the unrelated token move from the executor stub.
        for module in ("notify.core.hooks", "notify.core.executor", "notify.adapters.email", "notify.adapters.chat"):
            stub = skeleton(self.facts["v3"], module)
            if module == "notify.core.executor":
                start = stub.index("export class TokenRefresher")
                end = stub.index("export class Executor")
                stub = stub[:start] + stub[end:]
            target = self.design / "proposal" / (module.replace(".", "/") + ".d.ts")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(stub)
        self.assertTrue(verify(self.design))
        self.assertEqual(self.cli("skeleton", "notify.core.executor", "--lang", "ts").returncode, 0)
        shutil.rmtree(source)
        shutil.copytree(FIXTURE / "v3", source)
        differences = verify(self.design)
        self.assertEqual({f["key"] for f in differences}, {"el+:" + TOKEN, "el+:" + TOKEN + ".refresh"})
        output = self.cli("verify")
        self.assertEqual(output.returncode, 2, output.stderr)
        self.assertIn("built but not planned", output.stdout)
        self.assertNotIn("planned but not built:", output.stdout)
        self.assertEqual(current_state(self.design)[0]["lang"], "ts")
        executor_stub = self.design / "proposal/notify/core/executor.d.ts"
        executor_stub.write_text(skeleton(extract(source), "notify.core.executor"))
        self.assertEqual(verify(self.design), [])
        shutil.copytree(FIXTURE / "v3/stories", self.design / "stories", dirs_exist_ok=True)
        for path in (self.design / "stories").glob("*.md"):
            path.write_text(path.read_text().replace("to: v3", "to: current"))
        write_json(self.design / "notes.json", self.notes["v3"])
        with self.assertRaisesRegex(ValueError, "still proposed"):
            snapshot(self.design)
        for path in (self.design / "stories").glob("*.md"):
            path.write_text(path.read_text().replace("status: proposed", "status: approved"))
        self.assertEqual(snapshot(self.design, force=True), "v3")
        self.assertEqual(list((self.design / "proposal").iterdir()), [])
        site = render(self.design, self.work / "site")
        self.assertTrue((Path(site).parent / "data.js").exists())
        diff = self.cli("diff", "v2", "v3", "--json")
        self.assertEqual(diff.returncode, 0, diff.stderr)
        self.assertIn("el>:notify.adapters.push.TokenRefresher|" + TOKEN, {f["key"] for f in json.loads(diff.stdout)})
        cover = self.cli("cover", "v2", "v3", "--json")
        self.assertEqual(cover.returncode, 2, cover.stderr)
        self.assertEqual(set(json.loads(cover.stdout)["unexplained"]), TOKEN_FACTS)


if __name__ == "__main__":
    unittest.main()

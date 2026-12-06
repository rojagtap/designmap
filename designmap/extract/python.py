"""Python syntax extraction. Resolution uses only explicit static bindings."""

import ast
import builtins
import fnmatch
from pathlib import Path
import tokenize

from designmap.schema import validate_facts


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = dotted(node.value)
        return f"{parent}.{node.attr}" if parent else None
    return None


def function_signature(node):
    signature = f"({ast.unparse(node.args)})"
    return signature + (f" -> {ast.unparse(node.returns)}" if node.returns else "")


def scope_nodes(body):
    """Statements in this lexical scope, excluding nested scope bodies."""
    for node in body:
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for field in ("body", "orelse", "finalbody"):
            yield from scope_nodes(getattr(node, field, []))
        for handler in getattr(node, "handlers", []):
            yield from scope_nodes([handler])
        for case in getattr(node, "cases", []):
            yield from scope_nodes([case])


def binding_names(node):
    """Names explicitly bound here; nested expression scopes stay separate."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return
    if isinstance(node, ast.Lambda):
        for default in node.args.defaults + [item for item in node.args.kw_defaults if item]:
            yield from binding_names(default)
        return
    if isinstance(node, ast.comprehension):
        yield from binding_names(node.iter)
        for condition in node.ifs:
            yield from binding_names(condition)
        return
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        yield node.id
    if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
        yield node.name
    if isinstance(node, ast.MatchMapping) and node.rest:
        yield node.rest
    for child in ast.iter_child_nodes(node):
        yield from binding_names(child)


class Extractor:
    def __init__(self, source, package_root=None, excludes=(), proposal=None):
        self.source = Path(source).resolve()
        default = self.source.parent if self.source.is_file() or (self.source / "__init__.py").exists() else self.source
        self.root = Path(package_root).resolve() if package_root else default
        self.excludes = excludes
        self.proposal = Path(proposal) if proposal else None
        self.modules = {}
        self.elements = {}
        self.edges = set()
        self.scopes = {}
        self.parents = {}
        self.nodes = {}
        # Every def of a function id, in source order; only @overload may repeat.
        self.defs = {}
        self.files = {}
        self.module_roots = set()

    def paths(self):
        candidates = [self.source] if self.source.is_file() else self.source.rglob("*.py")
        for path in sorted(candidates):
            relative = path.relative_to(self.root)
            if any(part in {"tests", "__pycache__"} or part.startswith(".") for part in relative.parts):
                continue
            if any(fnmatch.fnmatch(relative.as_posix(), pattern) or
                   any(fnmatch.fnmatch(parent.as_posix(), pattern) for parent in relative.parents
                       if parent != Path(".")) for pattern in self.excludes):
                continue
            yield path, relative

    def element(self, identifier, kind, node, file, signature=""):
        if identifier in self.elements:
            raise ValueError(f"duplicate definition: {identifier}")
        self.elements[identifier] = {
            "id": identifier, "kind": kind, "file": file,
            "line": getattr(node, "lineno", 1), "signature": signature,
            "bases": [], "decorators": [], "abstract": False,
        }

    def bind(self, scope, name, target):
        self.scopes[scope].setdefault(name, set()).add(target)

    def import_target(self, module, node):
        if not node.level:
            return node.module or ""
        parts = module.split(".") if self.modules[module][1] else module.split(".")[:-1]
        if node.level > len(parts):
            return None
        prefix = parts[:len(parts) - node.level + 1]
        return ".".join(prefix + ([node.module] if node.module else []))

    def collect(self, body, scope, module, file):
        # Repeated defs of one function share its scope, so do not reset it.
        self.scopes.setdefault(scope, {})
        for node in scope_nodes(body):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                identifier = f"{scope}.{node.name}"
                kind = "class" if isinstance(node, ast.ClassDef) else (
                    "method" if self.elements[scope]["kind"] == "class" else "function")
                if kind != "class" and identifier in self.defs:
                    # Checked against typing.overload once every binding is known.
                    self.defs[identifier].append(node)
                else:
                    self.element(identifier, kind, node, file, "" if kind == "class" else function_signature(node))
                    if kind != "class":
                        self.defs[identifier] = [node]
                self.bind(scope, node.name, identifier)
                self.parents[identifier] = scope
                self.nodes[identifier] = (node, module)
                self.edges.add((scope, "contains", identifier))
                self.collect(node.body, identifier, module, file)
                if kind != "class":
                    args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
                    args += [arg for arg in (node.args.vararg, node.args.kwarg) if arg]
                    for arg in args:
                        self.bind(identifier, arg.arg, None)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if self.elements[scope]["kind"] == "class":
                    identifier = f"{scope}.{node.target.id}"
                    self.element(identifier, "attribute", node, file, ast.unparse(node.annotation))
                    self.bind(scope, node.target.id, identifier)
                    self.nodes[identifier] = (node, module)
                    self.parents[identifier] = scope
                    self.edges.add((scope, "contains", identifier))
                else:
                    self.bind(scope, node.target.id, None)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    self.edges.add((module, "imports", alias.name))
                    self.bind(scope, alias.asname or alias.name.split(".")[0],
                              alias.name if alias.asname else alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                target = self.import_target(module, node)
                for alias in node.names:
                    destination = (target if alias.name == "*" else f"{target}.{alias.name}") if target else f"?{ast.unparse(node)}"
                    self.edges.add((module, "imports", destination))
                    if alias.name != "*":
                        self.bind(scope, alias.asname or alias.name, destination)
            else:
                for name in binding_names(node):
                    self.bind(scope, name, None)

    def canonical(self, candidate, unresolved):
        """Follow explicit aliases, including re-exported modules and symbols."""
        seen = set()
        while candidate not in seen:
            if candidate in self.elements:
                parts = candidate.split(".")
                for size in range(len(parts), 1, -1):
                    parent = ".".join(parts[:size - 1])
                    options = self.scopes.get(parent, {}).get(parts[size - 1])
                    if options is not None and (len(options) != 1 or None in options):
                        return "?" + unresolved
                return candidate
            if candidate.startswith("?"):
                return "?" + unresolved
            seen.add(candidate)
            parts = candidate.split(".")
            expanded = False
            for size in range(len(parts), 1, -1):
                prefix = ".".join(parts[:size])
                parent, _, name = prefix.rpartition(".")
                options = self.scopes.get(parent, {}).get(name)
                if options is None:
                    continue
                if len(options) != 1 or None in options:
                    return "?" + unresolved
                target = next(iter(options))
                if target != prefix:
                    candidate = ".".join([target] + parts[size:])
                    expanded = True
                    break
            if not expanded:
                return candidate if candidate.split(".")[0] not in self.module_roots else "?" + unresolved
        return "?" + unresolved

    def resolve(self, text, scope):
        parts = text.split(".")
        current = scope
        while current:
            bindings = self.scopes[current].get(parts[0])
            if bindings is not None:
                if len(bindings) != 1 or None in bindings:
                    return "?" + text
                target = next(iter(bindings))
                candidate = ".".join([target] + parts[1:])
                return self.canonical(candidate, text)
            parent = self.parents.get(current)
            # Function bodies do not lexically inherit the class namespace.
            if parent and self.elements[current]["kind"] in {"function", "method"}:
                while parent and self.elements[parent]["kind"] == "class":
                    parent = self.parents.get(parent)
            current = parent
        return "builtins." + text if parts[0] in vars(builtins) else "?" + text

    def overloads(self):
        """Group a function's defs: every def but the last must be an @overload."""
        for identifier, defs in self.defs.items():
            parent = self.parents[identifier]
            flags = [any(self.resolve(dotted(item) or ast.unparse(item), parent) in
                         {"typing.overload", "typing_extensions.overload"} for item in node.decorator_list)
                     for node in defs]
            if not all(flags[:-1]):
                raise ValueError(f"duplicate definition: {identifier}")
            if any(flags):
                element = self.elements[identifier]
                element["overloads"] = [function_signature(node) for node, flag in zip(defs, flags) if flag]
                element["signature"] = "" if flags[-1] else function_signature(defs[-1])

    def internal_or_unresolved(self, target):
        return target.startswith("?") or target in self.elements

    def annotation(self, node, src, scope):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            try:
                node = ast.parse(node.value, mode="eval").body
            except SyntaxError:
                self.edges.add((src, "uses-type", "?" + node.value))
                return
        name = dotted(node)
        if name:
            target = self.resolve(name, scope)
            if self.internal_or_unresolved(target):
                self.edges.add((src, "uses-type", target))
        elif isinstance(node, ast.Subscript):
            self.annotation(node.value, src, scope)
            # Literal values and Annotated metadata are not type references.
            target = self.resolve(dotted(node.value) or ast.unparse(node.value), scope)
            if target in {"typing.Literal", "typing_extensions.Literal"}:
                return
            if target in {"typing.Annotated", "typing_extensions.Annotated"} and isinstance(node.slice, ast.Tuple):
                self.annotation(node.slice.elts[0], src, scope)
            else:
                self.annotation(node.slice, src, scope)
        elif isinstance(node, ast.Constant):
            return
        else:
            for child in ast.iter_child_nodes(node):
                self.annotation(child, src, scope)

    def scan_expression(self, node, src, scope, blocked=frozenset()):
        if isinstance(node, ast.Lambda):
            args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            args += [arg for arg in (node.args.vararg, node.args.kwarg) if arg]
            for default in node.args.defaults + [item for item in node.args.kw_defaults if item]:
                self.scan_expression(default, src, scope, blocked)
            self.scan_expression(node.body, src, scope, blocked | {arg.arg for arg in args})
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            local = set(blocked)
            for generator in node.generators:
                self.scan_expression(generator.iter, src, scope, local)
                local.update(name.id for name in ast.walk(generator.target) if isinstance(name, ast.Name))
                for condition in generator.ifs:
                    self.scan_expression(condition, src, scope, local)
            if isinstance(node, ast.DictComp):
                self.scan_expression(node.key, src, scope, local)
                self.scan_expression(node.value, src, scope, local)
            else:
                self.scan_expression(node.elt, src, scope, local)
            return
        if isinstance(node, ast.Call):
            name = dotted(node.func)
            if name and name.split(".")[0] not in blocked:
                target = self.resolve(name, scope)
                if target in self.elements and self.elements[target]["kind"] == "class":
                    self.edges.add((src, "calls-constructor", target))
        for child in ast.iter_child_nodes(node):
            self.scan_expression(child, src, scope, blocked)

    def scan_body(self, body, src, scope):
        for node in scope_nodes(body):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if isinstance(node, ast.AnnAssign):
                is_attribute = self.elements[scope]["kind"] == "class" and isinstance(node.target, ast.Name)
                if not is_attribute:
                    self.annotation(node.annotation, src, scope)
                if node.value and not is_attribute:
                    self.scan_expression(node.value, src, scope)
                continue
            # Each compound statement's bodies are scanned by scope_nodes.
            for field, value in ast.iter_fields(node):
                if field in {"body", "orelse", "finalbody", "handlers", "cases"}:
                    continue
                if isinstance(value, ast.AST):
                    self.scan_expression(value, src, scope)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, ast.AST):
                            self.scan_expression(item, src, scope)

    def run(self):
        if not self.source.exists() and not self.proposal:
            raise ValueError(f"source does not exist: {self.source}")
        for path, relative in self.paths():
            parts = list(relative.with_suffix("").parts)
            is_package = parts[-1] == "__init__"
            if is_package:
                parts.pop()
            module = ".".join(parts)
            if not module:
                raise ValueError("package-root must be above the top-level package")
            if module in self.modules:
                raise ValueError(f"duplicate module: {module}")
            with tokenize.open(path) as stream:
                tree = ast.parse(stream.read(), filename=str(path))
            self.modules[module] = (tree, is_package)
            self.files[module] = relative.as_posix()
            self.element(module, "module", tree, relative.as_posix())
        proposal_modules = []
        if self.proposal and self.proposal.exists():
            removed = self.proposal / "REMOVED"
            if removed.exists():
                for module in removed.read_text(encoding="utf-8").splitlines():
                    module = module.strip()
                    if module:
                        self.modules.pop(module, None)
                        self.elements.pop(module, None)
                        self.files.pop(module, None)
            for path in sorted(self.proposal.rglob("*.pyi")):
                relative = path.relative_to(self.proposal)
                parts = list(relative.with_suffix("").parts)
                is_package = parts[-1] == "__init__"
                if is_package:
                    parts.pop()
                module = ".".join(parts)
                if not module:
                    raise ValueError("proposal path needs a module id")
                self.modules[module] = (ast.parse(path.read_text(encoding="utf-8")), is_package)
                self.files[module] = relative.with_suffix(".py").as_posix()
                self.elements.pop(module, None)
                self.element(module, "module", self.modules[module][0], self.files[module])
                proposal_modules.append(module)
        self.module_roots = {module.split(".")[0] for module in self.modules}
        for module, (tree, _) in self.modules.items():
            self.collect(tree.body, module, module, self.files[module])
        self.overloads()
        self.edges = {(src, kind, self.canonical(dst, dst) if kind == "imports" and not dst.startswith("?") else dst)
                      for src, kind, dst in self.edges}
        for identifier, (node, module) in self.nodes.items():
            element = self.elements[identifier]
            parent = self.parents[identifier]
            if isinstance(node, ast.ClassDef):
                constructor = self.elements.get(identifier + ".__init__")
                if constructor and constructor["kind"] == "method":
                    element["signature"] = constructor["signature"]
                    if "overloads" in constructor:
                        element["overloads"] = constructor["overloads"]
                element["bases"] = []
                for base in node.bases:
                    self.scan_expression(base, identifier, parent)
                    reference = base.value if isinstance(base, ast.Subscript) else base
                    element["bases"].append(self.resolve(dotted(reference) or ast.unparse(reference), parent))
                    if isinstance(base, ast.Subscript):
                        self.annotation(base.slice, identifier, parent)
                element["abstract"] = any(base in {"abc.ABC", "typing.Protocol", "typing_extensions.Protocol"}
                                          for base in element["bases"])
                element["abstract"] |= any(
                    self.resolve(dotted(decorator) or ast.unparse(decorator), identifier) == "abc.abstractmethod"
                    for member in scope_nodes(node.body)
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                    for decorator in member.decorator_list)
                for base in element["bases"]:
                    if self.internal_or_unresolved(base):
                        self.edges.add((identifier, "extends", base))
                self.scan_body(node.body, identifier, identifier)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # node is the last def, the one the name is bound to at runtime.
                element["abstract"] = any(
                    self.resolve(dotted(item) or ast.unparse(item), parent) == "abc.abstractmethod"
                    for item in node.decorator_list)
                for item in self.defs[identifier]:
                    for arg in item.args.posonlyargs + item.args.args + item.args.kwonlyargs + [
                        arg for arg in (item.args.vararg, item.args.kwarg) if arg]:
                        if arg.annotation:
                            self.annotation(arg.annotation, identifier, parent)
                            self.scan_expression(arg.annotation, identifier, parent)
                    if item.returns:
                        self.annotation(item.returns, identifier, parent)
                        self.scan_expression(item.returns, identifier, parent)
                    for default in item.args.defaults + [d for d in item.args.kw_defaults if d]:
                        self.scan_expression(default, identifier, parent)
                    self.scan_body(item.body, identifier, identifier)
            else:
                self.annotation(node.annotation, identifier, parent)
                if node.value:
                    self.scan_expression(node.value, identifier, parent)
            if hasattr(node, "decorator_list"):
                element["decorators"] = [ast.unparse(item) for item in node.decorator_list]
                for item in self.defs.get(identifier, [node]):
                    for decorator in item.decorator_list:
                        self.scan_expression(decorator, identifier, parent)
        for module, (tree, _) in self.modules.items():
            self.scan_body(tree.body, module, module)
        if proposal_modules:
            self.edges = {e for e in self.edges if not (e[1] == "calls-constructor" and
                          self.elements[e[0]]["file"] in {self.files[m] for m in proposal_modules})}
        facts = {
            "source": "extracted",
            "source_path": str(self.source),
            "package_root": str(self.root),
            "excludes": list(self.excludes),
            "elements": [self.elements[key] for key in sorted(self.elements)],
            "edges": [{"src": src, "kind": kind, "dst": dst} for src, kind, dst in sorted(self.edges)],
        }
        if proposal_modules:
            facts["not_in_proposal"] = [{"module": m, "kind": "calls-constructor"}
                                        for m in proposal_modules]
        return validate_facts(facts)


def extract(source, package_root=None, excludes=(), proposal=None):
    return Extractor(source, package_root, excludes, proposal).run()

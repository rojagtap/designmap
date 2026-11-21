"""Print source syntax with executable bodies removed, without inventing structure."""

import ast
import tokenize

from designmap.extract.python import Extractor, scope_nodes


def stub_body(body):
    result = []
    for node in scope_nodes(body):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            result.append(node)
        elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            node.body = stub_body(node.body)
            if not isinstance(node, ast.ClassDef) or not node.body:
                node.body.append(ast.Expr(value=ast.Constant(value=Ellipsis)))
            result.append(node)
        elif isinstance(node, ast.AnnAssign):
            node.value = None
            result.append(node)
    return result


def skeleton(facts, module, lang=None):
    if (lang or facts.get("lang", "python")) in {"ts", "js"}:
        from designmap.extract.ts import skeleton as ts_skeleton
        return ts_skeleton(facts, module)
    if (lang or facts.get("lang", "python")) == "java":
        from designmap.extract.java import skeleton as java_skeleton
        return java_skeleton(facts, module)
    extractor = Extractor(facts["source_path"], facts.get("package_root"), facts.get("excludes", ()))
    for path, relative in extractor.paths():
        parts = list(relative.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        if ".".join(parts) == module:
            with tokenize.open(path) as stream:
                tree = ast.parse(stream.read())
            tree.body = stub_body(tree.body)
            return ast.unparse(tree) + "\n"
    raise ValueError(f"module not found: {module}")

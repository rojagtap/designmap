"""TypeScript compiler adapter; Node is the only runtime dependency."""

import fnmatch
import json
import os
from pathlib import Path
import shutil
import subprocess

from designmap.schema import validate_facts


def request(source, package_root=None, excludes=(), proposal=None, module=None):
    node = shutil.which("node")
    if not node:
        raise ValueError("TS/JS extraction requires node on PATH")
    source = Path(source).resolve()
    root = Path(package_root).resolve() if package_root else (source.parent if source.is_file() else source)
    files = []
    if source.exists():
        candidates = [source] if source.is_file() else []
        if source.is_dir():
            for directory, folders, names in os.walk(source):
                folders[:] = sorted(name for name in folders if not name.startswith(".")
                                    and name not in {"node_modules", "dist", "build"})
                candidates.extend(Path(directory) / name for name in sorted(names))
        for path in candidates:
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            if any(part.startswith(".") or part in {"node_modules", "dist", "build"}
                   for part in relative.parts[:-1]):
                continue
            if path.name.startswith(".") or path.name.endswith(".min.js"):
                continue
            if any(fnmatch.fnmatch(p.as_posix(), pattern)
                   for p in [relative, *relative.parents] for pattern in excludes):
                continue
            # Explicit files may be extensionless (for example a Node CLI).
            if source.is_file() or path.suffix in {".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs"}:
                files.append({"path": str(path), "file": relative.as_posix()})
    elif proposal is None:
        raise ValueError(f"source does not exist: {source}")
    payload = {"src": str(source), "root": str(root), "files": files,
               "excludes": list(excludes), "proposal": str(Path(proposal).resolve()) if proposal else None,
               "module": module}
    result = subprocess.run([node, str(Path(__file__).with_suffix("") / "extract.js")],
                            input=json.dumps(payload), text=True, capture_output=True, check=False)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "TypeScript compiler adapter failed")
    return json.loads(result.stdout)


def extract(source, package_root=None, excludes=(), proposal=None):
    facts = request(source, package_root, excludes, proposal)
    facts["lang"] = "ts"
    return validate_facts(facts)


def skeleton(facts, module):
    return request(facts["source_path"], facts.get("package_root"), facts.get("excludes", ()), module=module)

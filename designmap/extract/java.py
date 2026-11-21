"""Offline JavaParser adapter; only extracted source types can resolve."""

import fnmatch
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from designmap.schema import validate_facts


ADAPTER = Path(__file__).with_suffix("")
SKIP = {"target", "build", "node_modules"}


def paths(source, root, excludes):
    candidates = [source] if source.is_file() else []
    if source.is_dir():
        for directory, folders, files in os.walk(source):
            folders[:] = sorted(name for name in folders if name not in SKIP and not name.startswith(".")
                                and not (Path(directory).name == "src" and name == "test"))
            candidates.extend(Path(directory) / name for name in sorted(files) if name.endswith(".java"))
    for path in sorted(candidates):
        relative = path.relative_to(root)
        names = [relative.as_posix(), *(p.as_posix() for p in relative.parents if p != Path("."))]
        if not any(fnmatch.fnmatch(name, pattern) for name in names for pattern in excludes):
            yield path, relative


def invoke(request):
    if not shutil.which("java") or not shutil.which("javac"):
        raise ValueError("Java extraction requires a JDK (java and javac on PATH; JDK 21 recommended)")
    jar = ADAPTER / "vendor" / "javaparser-core-3.27.0.jar"
    source = ADAPTER / "Extract.java"
    build = ADAPTER / "build"
    digest = hashlib.sha256(source.read_bytes() + jar.read_bytes()).hexdigest()
    stamp = build / "source.sha256"
    if not stamp.exists() or stamp.read_text() != digest or not (build / "Extract.class").exists():
        build.mkdir(parents=True, exist_ok=True)
        compiled = subprocess.run(["javac", "-cp", str(jar), "-d", str(build), str(source)],
                                  capture_output=True, text=True)
        if compiled.returncode:
            raise ValueError("Java adapter compilation failed: " + compiled.stderr.strip())
        stamp.write_text(digest)
    result = subprocess.run(["java", "-Xmx2g", "-cp", os.pathsep.join((str(build), str(jar))), "Extract"],
                            input=json.dumps(request), capture_output=True, text=True)
    if result.returncode:
        raise ValueError("Java extraction failed: " + result.stderr.strip())
    return json.loads(result.stdout)


def extract(source, package_root=None, excludes=(), proposal=None):
    source = Path(source).resolve()
    root = Path(package_root).resolve() if package_root else (source.parent if source.is_file() else source)
    if not source.exists() and not proposal:
        raise ValueError(f"source does not exist: {source}")
    files = [{"path": str(path), "file": relative.as_posix(), "proposal": False}
             for path, relative in paths(source, root, excludes)]
    removed = []
    if proposal and Path(proposal).exists():
        proposal = Path(proposal)
        files += [{"path": str(path.resolve()), "file": path.relative_to(proposal).as_posix(), "proposal": True}
                  for path in sorted(proposal.rglob("*.java"))]
        if (proposal / "REMOVED").exists():
            removed = [line.strip() for line in (proposal / "REMOVED").read_text().splitlines() if line.strip()]
    facts = invoke({"files": files, "removed": removed})
    facts.update(source="extracted", source_path=str(source), package_root=str(root), excludes=list(excludes), lang="java")
    return validate_facts(facts)


def skeleton(facts, module):
    result = invoke({"files": [{"path": str(path), "file": relative.as_posix(), "proposal": False}
                               for path, relative in paths(Path(facts["source_path"]),
                                                           Path(facts["package_root"]), facts.get("excludes", ()))],
                     "removed": [], "skeleton": module})
    return result["skeleton"]

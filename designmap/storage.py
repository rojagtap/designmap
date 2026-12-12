"""Design-directory initialization, state lookup, and immutable snapshots."""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import shutil
import subprocess

from designmap.schema import empty_notes, load_state, read_json, validate_notes, write_json
from designmap.extract import extract
from designmap.cover import coverage
from designmap.diff import grouped_text
from designmap.stories import read_stories


def initialize(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name in ("stories", "snapshots", "proposal"):
        (directory / name).mkdir(exist_ok=True)
    if not (directory / "notes.json").exists():
        write_json(directory / "notes.json", empty_notes())
    if not (directory / "MAP.md").exists():
        (directory / "MAP.md").write_text(
            "# What it does\n\n# Non-goals\n\n# Glossary\n\n# Design principles\n", encoding="utf-8")


def state_path(directory, version):
    if version == "current":
        return Path(directory)
    if not re.fullmatch(r"v[1-9][0-9]*", version):
        raise ValueError(f"invalid snapshot name: {version}")
    return Path(directory) / "snapshots" / version


def current_state(directory, proposal=True):
    directory = Path(directory)
    saved = read_json(directory / "facts.json")
    if saved.get("source_path"):
        if not proposal and not Path(saved["source_path"]).exists():
            facts = {"source": "extracted", "source_path": saved["source_path"], "elements": [], "edges": []}
        else:
            facts = extract(saved["source_path"], saved.get("package_root"), saved.get("excludes", ()),
                            directory / "proposal" if proposal else None, lang=saved.get("lang", "python"))
    else:
        facts, _ = load_state(directory)
        if proposal and any((directory / "proposal").rglob("*.pyi")):
            raise ValueError("extract a source path before using proposals")
    return facts, validate_notes(read_json(directory / "notes.json"))


def version_state(directory, version):
    return current_state(directory) if version == "current" else load_state(state_path(directory, version))


def verify(directory):
    from designmap.diff import compare
    directory = Path(directory)
    planned, _ = current_state(directory)
    built, _ = current_state(directory, proposal=False)
    modules = {item["module"] for item in planned.get("not_in_proposal", [])}
    removed = directory / "proposal" / "REMOVED"
    if removed.exists():
        modules.update(line.strip() for line in removed.read_text(encoding="utf-8").splitlines() if line.strip())
    for facts in (planned, built):
        files = {e["file"] for e in facts["elements"] if e["kind"] == "module" and e["id"] in modules}
        facts["elements"] = [e for e in facts["elements"] if e["file"] in files]
        ids = {e["id"] for e in facts["elements"]}
        facts["edges"] = [e for e in facts["edges"] if e["src"] in ids]
    return compare(planned, empty_notes(), built, empty_notes())


def snapshot(directory, force=False):
    directory = Path(directory)
    stories = [s for s in read_stories(directory) if s.get("to") == "current"]
    if any(s.get("status") == "proposed" for s in stories):
        raise ValueError("stories ending at current are still proposed")
    snapshots = directory / "snapshots"
    snapshots.mkdir(parents=True, exist_ok=True)
    numbers = [int(path.name[1:]) for path in snapshots.iterdir()
               if path.is_dir() and re.fullmatch(r"v[1-9][0-9]*", path.name)]
    version = f"v{max(numbers, default=0) + 1}"
    if verify(directory):
        raise ValueError("proposal is not built; build and verify it before snapshotting")
    facts, notes = current_state(directory, proposal=False)
    complete = [number for number in numbers if all(
        (snapshots / f"v{number}" / name).is_file() for name in ("facts.json", "notes.json"))]
    if complete and not force:
        last = f"v{max(complete)}"
        previous_facts, previous_notes = version_state(directory, last)
        report = coverage(previous_facts, previous_notes, facts, notes, stories, last, "current")
        if report["unexplained"]:
            unexplained = [entry["fact"] for entry in report["facts"] if not entry["stories"]]
            lines = grouped_text(unexplained[:10], previous_facts, previous_notes, facts, notes,
                                 {fact["key"]: [] for fact in unexplained[:10]})
            if len(unexplained) > 10:
                lines.append(f"and {len(unexplained) - 10} more")
            details = "\n".join("  " + line for line in lines)
            raise ValueError(f"unexplained changes since {last}:\n{details}\n"
                             "write stories to explain these changes, or use designmap snapshot --force")
    commit = None
    diff_sha256 = None
    dirty = None
    source = facts.get("source_path")
    if source:
        source = Path(source)
        if source.is_file():
            source = source.parent
        try:
            result = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"],
                                    capture_output=True, text=True, check=False)
            if result.returncode == 0:
                commit = result.stdout.strip()
                diff = subprocess.run(["git", "-C", str(source), "diff", "HEAD", "--no-ext-diff"],
                                      capture_output=True, check=True)
                diff_bytes = diff.stdout.encode() if isinstance(diff.stdout, str) else diff.stdout
                diff_sha256 = hashlib.sha256(diff_bytes).hexdigest()
                status = subprocess.run(["git", "-C", str(source), "--no-optional-locks", "status", "--porcelain"],
                                        capture_output=True, check=True)
                dirty = bool(status.stdout)
        except FileNotFoundError:
            pass
    target = snapshots / version
    target.mkdir()
    try:
        write_json(target / "facts.json", facts)
        write_json(target / "notes.json", notes)
        for name in ("MAP.md",):
            if (directory / name).exists():
                shutil.copyfile(directory / name, target / name)
        write_json(target / "meta.json", {
            "version": version, "created": datetime.now(timezone.utc).isoformat(),
            "code_git_commit": commit,
            "code_git_diff_sha256": diff_sha256, "code_git_dirty": dirty,
        })
    except Exception:
        shutil.rmtree(target)
        raise
    for story in stories:
        path = directory / "stories" / (story["slug"] + ".md")
        header, separator, body = path.read_text(encoding="utf-8").partition("\n\n")
        header = "\n".join(f"to: {version}" if line.partition(":")[0].strip() == "to" else line
                           for line in header.splitlines())
        path.write_text(header + separator + body, encoding="utf-8")
    proposal = directory / "proposal"
    if proposal.exists():
        shutil.rmtree(proposal)
        proposal.mkdir()
    return version

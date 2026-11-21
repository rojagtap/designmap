"""Offline presentation of exact facts and author-supplied meaning."""

import json
import difflib
from pathlib import Path
import re
import shutil
import subprocess

from designmap.cover import coverage
from designmap.diff import renamed
from designmap.schema import load_state, read_json, write_json
from designmap.stories import read_stories
from designmap.storage import current_state


ASSETS = Path(__file__).parent
MEMBERS = {"method", "attribute"}


def map_diff(before, after, start, end):
    lines = difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                fromfile=start + "/MAP.md", tofile=end + "/MAP.md")
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                   for line in lines).rstrip("\n")


def map_content(path):
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    reviewed = None
    if text.startswith("---\n"):
        front, separator, text = text[4:].partition("\n---\n")
        if not separator:
            raise ValueError("MAP.md front matter must end with ---")
        for line in front.splitlines():
            if line.startswith("reviewed:"):
                reviewed = line.partition(":")[2].strip()
    section = []
    active = False
    for line in text.splitlines():
        if re.match(r"^#{1,6} ", line):
            if active:
                break
            active = line.lstrip("# ").strip() == "What it does"
        elif active:
            section.append(line)
    return reviewed, "\n".join(section).strip() or "Not described yet."


def build_data(directory):
    directory = Path(directory)
    paths = sorted((directory / "snapshots").glob("v*"),
                   key=lambda p: int(p.name[1:]) if re.fullmatch(r"v[1-9][0-9]*", p.name) else 0)
    paths = [p for p in paths if p.is_dir() and re.fullmatch(r"v[1-9][0-9]*", p.name)]
    states = {p.name: load_state(p) for p in paths}
    order = list(states)
    latest = order[-1] if order else "current"
    snapshot_latest = latest
    maps = {p.name: (p / "MAP.md").read_text(encoding="utf-8") if (p / "MAP.md").exists() else "" for p in paths}
    current_map = (directory / "MAP.md").read_text(encoding="utf-8") if (directory / "MAP.md").exists() else ""
    stories = read_stories(directory)
    proposed = any(s.get("to") == "current" and s.get("status") == "proposed" for s in stories)
    if (directory / "facts.json").exists() and (directory / "notes.json").exists():
        current = current_state(directory)
        if not states or current != states[latest] or current_map != maps[latest] or proposed:
            states["current"] = current
            maps["current"] = current_map
            order.append("current")
            latest = "current"
    if not states:
        raise ValueError("render needs extracted facts; run extract first")
    # All identities are aligned only through explicitly declared rename mappings.
    mappings = {}
    for _, notes in states.values():
        for item in notes["renames"]:
            mappings[item["from"]] = item["to"]
    renames = [{"from": old, "to": new} for old, new in mappings.items()]
    canonical = lambda identifier: renamed(identifier, renames)

    def text(value):
        def reference(match):
            identifier = match.group()
            for _, notes in reversed(list(states.values())):
                if identifier in notes["elements"]:
                    return notes["elements"][identifier].get("name", identifier.rsplit(".", 1)[-1])
            return identifier.rsplit(".", 1)[-1]
        return re.sub(r"\??\b\w+(?:\.\w+)+", reference, value)
    layout_path = directory / "layout.json"
    layout = read_json(layout_path) if layout_path.exists() else {}

    def pin(note):
        override = note.get("layout")
        if override is not None and (not isinstance(override, dict) or
                any(type(override.get(k)) not in (int, float) for k in ("x", "y"))):
            raise ValueError("layout override requires numeric x and y")
        return override

    versions = {}
    for version, (facts, notes) in states.items():
        components = []
        for identifier, note in sorted(notes["components"].items()):
            components.append({"id": identifier, "name": text(note["name"]), "role": text(note["role"]),
                               "layoutOverride": pin(note), "kind": "component"})
        elements = []
        parents = {e["dst"]: e["src"] for e in facts["edges"] if e["kind"] == "contains"}
        not_described = {}
        described = set(notes["elements"])
        by_id = {e["id"]: e for e in facts["elements"]}
        for element in facts["elements"]:
            identifier = element["id"]
            if identifier in described or (element["kind"] in MEMBERS and parents.get(identifier) in described):
                continue
            owner = parents.get(identifier)
            nearest = None
            while owner:
                if owner in described:
                    nearest = nearest or owner
                    if by_id[owner]["kind"] == "module":
                        break
                owner = parents.get(owner)
            frame = owner or notes["elements"].get(nearest, {}).get("component") or "system"
            not_described[canonical(frame)] = not_described.get(canonical(frame), 0) + 1
        for element in sorted(facts["elements"], key=lambda e: e["id"]):
            if element["kind"] in MEMBERS or element["id"] not in described:
                continue
            identifier = element["id"]
            note = notes["elements"].get(identifier, {})
            component = note.get("component")
            kind = note.get("kind", element["kind"])
            if kind not in {"class", "function", "module", "adapter", "interface"}:
                raise ValueError(f"unsupported display kind: {kind}")
            members = [m for m in facts["elements"] if m["kind"] in MEMBERS
                       and m["id"].rsplit(".", 1)[0] == identifier]
            elements.append({"id": canonical(identifier), "name": text(note.get("name", identifier.rsplit(".", 1)[-1])),
                             "role": text(note.get("role", "not described yet")), "kind": kind,
                             "tier": note.get("tier"), "component": component,
                             "owner": canonical(note["owner"]) if note.get("owner") else None,
                             "parent": canonical(parents[identifier]) if identifier in parents else None,
                             "layoutOverride": pin(note),
                             "members": [{"name": m["id"].rsplit(".", 1)[-1], "kind": m["kind"],
                                          "signature": text(m["signature"])} for m in members]})
        _, intro = map_content((directory if version == "current" else directory / "snapshots" / version) / "MAP.md")
        versions[version] = {"elements": elements, "components": components, "intro": text(intro),
                             "notDescribed": not_described, "notDescribedCount": sum(not_described.values())}
    reviewed, intro = map_content(directory / "MAP.md")
    reviewed = reviewed or snapshot_latest
    if reviewed not in states:
        raise ValueError(f"reviewed snapshot does not exist: {reviewed}")
    for story in stories:
        source = (directory / "stories" / (story["slug"] + ".md")).read_text(encoding="utf-8")
        story["prose"] = source.partition("\n\n")[2].strip()
    pairs = {}
    for start, (a, an) in states.items():
        for end, (b, bn) in states.items():
            report = coverage(a, an, b, bn, stories, start, end)
            pairs[start + ":" + end] = pair_data(a, an, b, bn, report, stories, start, end, canonical, versions)
            pairs[start + ":" + end]["mapDiff"] = map_diff(maps[start], maps[end], start, end)
    # Only display strings are shortened; compact ids and fact keys remain exact.
    def clean_display(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in {"name", "role", "signature", "intro", "title", "prose", "tradeoff", "text"} and isinstance(item, str):
                    value[key] = text(item)
                elif key not in {"fact", "snapshots", "notes", "facts"}:
                    clean_display(item)
        elif isinstance(value, list):
            for item in value:
                clean_display(item)
    clean_display(versions)
    clean_display(pairs)
    return {"order": order, "latest": latest, "reviewedAt": reviewed, "intro": text(intro), "proposal": proposed,
            "versions": versions, "pairs": pairs, "layout": layout}


def pair_data(a, an, b, bn, report, stories, start, end, canonical, versions):
    """All prose here is literal formatting, never an inference about purpose."""
    ae = {e["id"]: e for e in a["elements"]}
    be = {e["id"]: e for e in b["elements"]}
    aligned = {renamed(i, bn["renames"]): e for i, e in ae.items()}
    na = {renamed(i, bn["renames"]): n for i, n in an["elements"].items()}
    nb = bn["elements"]

    def name(identifier, notes=None):
        if identifier is None:
            return "not specified"
        if notes is not None and identifier in notes["components"]:
            return notes["components"][identifier]["name"]
        note = (notes["elements"].get(identifier, {}) if notes else
                nb.get(identifier, na.get(identifier, {})))
        return note.get("name", identifier.lstrip("?").rsplit(".", 1)[-1]) + (" (unresolved)" if identifier.startswith("?") else "")

    def display(value):
        if isinstance(value, list):
            return ", ".join(display(v) for v in value) or "none"
        if value is None or value == "":
            return "not specified"
        if isinstance(value, str):
            # Qualified references are exact tokens, not guesses at their semantics.
            return re.sub(r"\??\b\w+(?:\.\w+)+", lambda m: name(m.group()), value)
        return str(value)

    def picture_id(identifier):
        element = be.get(identifier, aligned.get(identifier, {}))
        if element.get("kind") in MEMBERS:
            identifier = identifier.rsplit(".", 1)[0]
        return canonical(identifier)

    def describe(fact):
        identifier = fact.get("id", fact.get("src"))
        label = name(identifier)
        member = (be.get(identifier, aligned.get(identifier, {})).get("kind") in MEMBERS)
        if member:
            label = name(identifier.rsplit(".", 1)[0]) + " · " + identifier.rsplit(".", 1)[-1]
        kind = fact["type"]
        if kind.startswith("edge-"):
            verb = {"imports": "imports", "extends": "extends", "uses-type": "uses type",
                    "calls-constructor": "constructs"}[fact["kind"]]
            return f"{label} {'now' if kind == 'edge-added' else 'no longer'} {verb} {name(fact['dst'])}."
        if kind in {"element-added", "element-removed"}:
            signature = display(fact["element"]["signature"])
            member_kind = "method" if fact["element"]["kind"] == "method" else "attribute"
            return f"{'+' if kind == 'element-added' else '-'} {member_kind if member else 'element'} {label}" + (f" {signature}" if signature != "not specified" else "")
        if kind == "element-renamed":
            before = name(fact["before"].rsplit(".", 1)[0], an)
            after = name(fact["after"].rsplit(".", 1)[0], bn)
            return f"{label} changed code location from {before} to {after}."
        field = fact["field"]
        before, after = display(fact["before"]), display(fact["after"])
        if kind == "note-changed" and field == "owner":
            before, after = name(fact["before"], an), name(fact["after"], bn)
            role = nb.get(identifier, na.get(identifier, {})).get("role")
            return f"{label}" + (f" ({role})" if role else "") + f" moved from {before} to {after}."
        if kind == "note-changed" and field == "component":
            before, after = name(fact["before"], an), name(fact["after"], bn)
        return f"~ {label} {field}: {before} → {after}"

    entries = []
    visible = {e["id"] for v in (versions[start], versions[end]) for e in v["elements"]}
    hidden_unexplained = 0
    for entry in report["facts"]:
        fact = entry["fact"]
        identifier = fact.get("id", fact.get("src"))
        if picture_id(identifier) not in visible:
            hidden_unexplained += not bool(entry["stories"])
            continue
        compact = {k: v for k, v in fact.items() if k not in {"element", "notes"}}
        entries.append({"fact": compact, "element": picture_id(identifier),
                        "member": be.get(identifier, aligned.get(identifier, {})).get("kind") in MEMBERS,
                        "text": describe(fact), "stories": entry["stories"]})
    # An incoming edge into an unexplained element is displayed with that element,
    # but its ownership/coverage still remains exactly source-based.
    missing = [e for e in entries if not e["stories"]]
    targets = {e["element"] for e in missing if "id" in e["fact"]}
    groups = {}
    for entry in missing:
        dst = picture_id(entry["fact"]["dst"]) if "dst" in entry["fact"] else None
        identifier = dst if dst in targets else entry["element"]
        groups.setdefault(identifier, []).append(entry)
    cards = []
    for identifier, group in sorted(groups.items()):
        e = next((e for v in (versions[end], versions[start]) for e in v["elements"] if e["id"] == identifier), None)
        label = e["name"] if e else name(identifier)
        prose_entries = sorted(group, key=lambda e: (e["fact"].get("field") != "owner", e["fact"]["key"]))
        cards.append({"slug": "unexplained-" + re.sub(r"[^a-z0-9]+", "-", identifier.lower()).strip("-"),
                      "title": label + " · unexplained change", "prose": "Nobody explained this change. The code shows: " + " ".join(e["text"].removeprefix("~ ").rstrip(".") + "." for e in prose_entries),
                      "status": "needs-you", "tradeoff": "", "from": start, "to": end,
                      "entries": group, "seeds": [identifier], "unexplained": True})
    for story in stories:
        if story.get("from") != start or story.get("to") != end:
            continue
        group = [e for e in entries if story["slug"] in e["stories"]]
        if group:
            seeds = {e["element"] for e in group}
            for claim in story["claims"]:
                if claim in ae or claim in be:
                    shown_id = picture_id(renamed(claim, bn["renames"]))
                    if shown_id in visible:
                        seeds.add(shown_id)
            cards.append({**story, "entries": group, "seeds": sorted(seeds), "unexplained": False})

    links = {}
    for version, facts, notes in ((start, a, an), (end, b, bn)):
        for edge in facts["edges"]:
            if edge["kind"] == "contains":
                continue
            src, dst = picture_id(renamed(edge["src"], bn["renames"])), picture_id(renamed(edge["dst"], bn["renames"]))
            if src == dst or src not in visible or dst not in visible:
                continue
            key = src + "|" + edge["kind"] + "|" + dst
            link = links.setdefault(key, {"id": key, "from": src, "to": dst, "label": edge["kind"], "versions": [], "keys": []})
            if version not in link["versions"]:
                link["versions"].append(version)
            for entry in entries:
                f = entry["fact"]
                if f.get("kind") == edge["kind"] and picture_id(f["src"]) == src and picture_id(f["dst"]) == dst:
                    if f["key"] not in link["keys"]:
                        link["keys"].append(f["key"])
        for e in versions[version]["elements"]:
            if e["tier"] == 2 and e["owner"]:
                key = "owns|" + e["owner"] + "|" + e["id"]
                link = links.setdefault(key, {"id": key, "from": e["owner"], "to": e["id"], "label": "owns", "versions": [], "keys": [], "ownership": True})
                if version not in link["versions"]:
                    link["versions"].append(version)
    for card in cards:
        seeds = set(card["seeds"])
        shown = set(seeds)
        claimed_keys = {e["fact"]["key"] for e in card["entries"]}
        for link in links.values():
            if link.get("ownership") or not link["keys"]:
                continue
            if claimed_keys.intersection(link["keys"]):
                shown.update((link["from"], link["to"]))
            elif link["from"] in seeds and link["to"] not in targets:
                shown.add(link["to"])
            elif link["to"] in seeds and link["from"] not in targets:
                shown.add(link["from"])
        for v in (versions[start], versions[end]):
            for e in v["elements"]:
                if e["id"] in shown and e["tier"] == 2 and e["owner"]:
                    shown.add(e["owner"])
        card["shown"] = sorted(shown)
        card["links"] = [link for link in links.values() if link["from"] in shown and link["to"] in shown
                         and (link["keys"] or link.get("ownership"))]
    changes = {}
    for entry in entries:
        fact = entry["fact"]
        change = {"element-added": "added", "element-removed": "removed"}.get(fact["type"], "changed")
        changes.setdefault(entry["element"], "changed")
        if fact["type"] in {"element-added", "element-removed"} and fact["id"] in (aligned.keys() | be.keys()):
            if (be.get(fact["id"], aligned.get(fact["id"]))["kind"] not in MEMBERS):
                changes[entry["element"]] = change
    return {"entries": entries, "cards": cards, "links": list(links.values()), "changes": changes,
            "dangling": report["dangling"], "notDescribedUnexplained": hidden_unexplained}


def render(directory, out=None):
    directory = Path(directory)
    data = build_data(directory)
    node = shutil.which("node")
    if node:
        result = subprocess.run([node, str(ASSETS / "layout-node.js")], input=json.dumps(data),
                                text=True, capture_output=True, check=True)
        data = json.loads(result.stdout)
        write_json(directory / "layout.json", data["layout"])
        data["layoutRuntime"] = "node-and-browser"
    else:
        data["layoutRuntime"] = "browser-only"
    target = Path(out) if out else directory / "site"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ASSETS / "assets", target / "assets", dirs_exist_ok=True)
    shutil.copytree(ASSETS / "vendor", target / "vendor", dirs_exist_ok=True)
    for name in ("app.js", "app.css", "layout.js", "index.html", "compare.html"):
        shutil.copyfile(ASSETS / name, target / name)
    (target / "data.js").write_text("window.DesignData = " + json.dumps(data, ensure_ascii=False,
                                 sort_keys=True, separators=(",", ":")) + ";\n", encoding="utf-8")
    return target / "index.html"

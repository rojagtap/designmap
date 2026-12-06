"""Data validation and deterministic JSON I/O."""

import json
from pathlib import Path


ELEMENT_KINDS = {"module", "class", "function", "method", "attribute"}
EDGE_KINDS = {"extends", "imports", "uses-type", "calls-constructor", "contains"}
COMPARE_FIELDS = ("kind", "signature", "bases", "decorators", "abstract", "overloads")
# Optional element fields an adapter may leave out, with the value that means "absent".
OPTIONAL_FIELDS = {"overloads": []}
NOTE_FIELDS = ("owner", "tier", "component", "name")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_facts(data):
    require(isinstance(data, dict), "facts must be an object")
    require(isinstance(data.get("source"), str) and data["source"] in {"extracted", "planned"},
            "invalid facts source")
    require("source_path" not in data or isinstance(data["source_path"], str), "invalid source_path")
    require("package_root" not in data or isinstance(data["package_root"], str), "invalid package_root")
    require("excludes" not in data or (isinstance(data["excludes"], list) and
            all(isinstance(p, str) for p in data["excludes"])), "invalid excludes")
    require(isinstance(data.get("not_in_proposal", []), list) and all(
        isinstance(item, dict) and isinstance(item.get("module"), str) and
        item.get("kind") == "calls-constructor" for item in data.get("not_in_proposal", [])),
        "invalid not_in_proposal")
    require(isinstance(data.get("elements"), list), "elements must be a list")
    require(isinstance(data.get("edges"), list), "edges must be a list")
    ids = set()
    for element in data["elements"]:
        require(isinstance(element, dict), "element must be an object")
        for field in ("id", "kind", "file", "signature"):
            require(isinstance(element.get(field), str), f"element {field} must be text")
        require(element["id"] and not element["id"].startswith("?"), "invalid element id")
        require(element["id"] not in ids, f"duplicate element: {element['id']}")
        ids.add(element["id"])
        require(element["kind"] in ELEMENT_KINDS, "invalid element kind")
        require(type(element.get("line")) is int and element["line"] >= 0, "invalid line")
        for field in ("bases", "decorators"):
            require(isinstance(element.get(field), list) and
                    all(isinstance(item, str) for item in element[field]),
                    f"element {field} must be a list of text")
        require(type(element.get("abstract")) is bool, "abstract must be boolean")
        # Declared overload signatures in source order; "signature" is the implementation's, or "" without one.
        require("overloads" not in element or (
            element["kind"] in {"function", "method", "class"} and isinstance(element["overloads"], list) and
            element["overloads"] and all(isinstance(item, str) for item in element["overloads"])),
            "element overloads must be a non-empty list of text on a function, method or class")
    for edge in data["edges"]:
        require(isinstance(edge, dict), "edge must be an object")
        require(isinstance(edge.get("src"), str) and edge["src"] in ids, "edge source must be an element")
        require(isinstance(edge.get("kind"), str) and edge["kind"] in EDGE_KINDS, "invalid edge kind")
        require(isinstance(edge.get("dst"), str) and edge["dst"], "invalid edge destination")
    return data


def empty_notes():
    return {"elements": {}, "components": {}, "renames": []}


def validate_notes(data):
    require(isinstance(data, dict), "notes must be an object")
    require(isinstance(data.get("elements"), dict), "notes.elements must be an object")
    require(isinstance(data.get("components"), dict), "notes.components must be an object")
    require(isinstance(data.get("renames"), list), "notes.renames must be a list")
    for identifier, note in data["elements"].items():
        require(isinstance(identifier, str) and isinstance(note, dict), "invalid note")
        for field in ("name", "owner", "role", "component", "kind"):
            require(field not in note or isinstance(note[field], str), f"invalid note {field}")
        require("tier" not in note or (type(note["tier"]) is int and note["tier"] in (1, 2)),
                "tier must be 1 or 2")
    for identifier, component in data["components"].items():
        require(isinstance(identifier, str) and isinstance(component, dict), "invalid component")
        require(all(isinstance(component.get(field), str) for field in ("name", "role")),
                "component requires name and role")
    sources = set()
    for rename in data["renames"]:
        require(isinstance(rename, dict) and
                all(isinstance(rename.get(field), str) and rename[field] for field in ("from", "to")),
                "rename requires from and to ids")
        require(rename["from"] not in sources, "duplicate rename source")
        sources.add(rename["from"])
    return data


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                          encoding="utf-8")


def load_state(directory):
    directory = Path(directory)
    return (validate_facts(read_json(directory / "facts.json")),
            validate_notes(read_json(directory / "notes.json")))

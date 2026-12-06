"""Exact comparison, with only explicitly declared id mappings."""

from designmap.schema import COMPARE_FIELDS, NOTE_FIELDS, OPTIONAL_FIELDS


def renamed(identifier, renames):
    for rename in sorted(renames, key=lambda item: (-len(item["from"]), item["from"])):
        old = rename["from"]
        if identifier == old or identifier.startswith(old + "."):
            return rename["to"] + identifier[len(old):]
    return identifier


def keyed(items, renames=()):
    result = {}
    for identifier, value in items.items():
        mapped = renamed(identifier, renames)
        if mapped in result:
            raise ValueError(f"rename collision: {mapped}")
        result[mapped] = value
    return result


def compare(a_facts, a_notes, b_facts, b_notes):
    renames = b_notes["renames"]
    old_ids = {element["id"] for element in a_facts["elements"]}
    a = keyed({element["id"]: element for element in a_facts["elements"]}, renames)
    b = {element["id"]: element for element in b_facts["elements"]}
    facts = []
    for rename in renames:
        if rename["from"] in old_ids and rename["to"] in b:
            facts.append({"key": f"el>:{rename['from']}|{rename['to']}", "type": "element-renamed",
                          "id": rename["to"], "before": rename["from"], "after": rename["to"]})
    for identifier in sorted(a.keys() | b.keys()):
        if identifier not in a:
            facts.append({"key": f"el+:{identifier}", "type": "element-added", "id": identifier,
                          "element": b[identifier], "notes": b_notes["elements"].get(identifier, {})})
        elif identifier not in b:
            facts.append({"key": f"el-:{identifier}", "type": "element-removed", "id": identifier,
                          "element": a[identifier], "notes": keyed(a_notes["elements"], renames).get(identifier, {})})
        else:
            for field in COMPARE_FIELDS:
                before = a[identifier].get(field, OPTIONAL_FIELDS.get(field))
                after = b[identifier].get(field, OPTIONAL_FIELDS.get(field))
                if before != after:
                    facts.append({"key": f"el~:{identifier}:{field}", "type": "element-changed",
                                  "id": identifier, "field": field, "before": before, "after": after})
    unavailable = a_facts.get("not_in_proposal", []) + b_facts.get("not_in_proposal", [])
    def module_sources(state):
        modules = {e["file"]: e["id"] for e in state["elements"] if e["kind"] == "module"}
        return {e["id"]: modules.get(e["file"]) for e in state["elements"]}
    a_modules, b_modules = module_sources(a_facts), module_sources(b_facts)
    def comparable(edge, modules):
        module = modules[edge["src"]]
        return edge["kind"] != "contains" and not any(
            edge["kind"] == item["kind"] and module == item["module"] for item in unavailable)
    a_edges = {(renamed(edge["src"], renames), edge["kind"], renamed(edge["dst"], renames))
               for edge in a_facts["edges"] if comparable(edge, a_modules)}
    b_edges = {(edge["src"], edge["kind"], edge["dst"]) for edge in b_facts["edges"]
               if comparable(edge, b_modules)}
    for sign, edges in (("-", a_edges - b_edges), ("+", b_edges - a_edges)):
        for src, kind, dst in sorted(edges):
            facts.append({"key": f"ed{sign}:{src}|{kind}|{dst}",
                          "type": "edge-added" if sign == "+" else "edge-removed",
                          "src": src, "kind": kind, "dst": dst})
    a_annotations = keyed(a_notes["elements"], renames)
    b_annotations = b_notes["elements"]
    for identifier in sorted(a_annotations.keys() | b_annotations.keys()):
        if identifier not in a or identifier not in b:
            continue
        for field in NOTE_FIELDS:
            before = a_annotations.get(identifier, {}).get(field)
            after = b_annotations.get(identifier, {}).get(field)
            if before != after:
                facts.append({"key": f"nt~:{identifier}:{field}", "type": "note-changed",
                              "id": identifier, "field": field, "before": before, "after": after})
    return sorted(facts, key=lambda fact: fact["key"])


def signature_rows(element, indent="  ", convert=str):
    """One labelled row per overload, then the implementation; None for a plain element."""
    if not element.get("overloads"):
        return None
    rows = [("Overload", signature) for signature in element["overloads"]]
    if element["signature"]:
        rows.append(("Implementation", element["signature"]))
    return [f"{indent}{label:<16}{convert(signature)}" for label, signature in rows]


def change_block(fact, overloaded, convert=str):
    """Before and after on separate lines when signatures change on an overloaded element."""
    field = fact["field"]
    if field == "overloads":
        label, rows = "Overload", lambda value: value
    elif field == "signature" and overloaded:
        label, rows = "Implementation", lambda value: [value] if value else []
    else:
        return None
    lines = []
    for side in ("before", "after"):
        lines.append(f"  {side.capitalize()}:")
        lines += [f"    {label:<16}{convert(signature)}" for signature in rows(fact[side])] or ["    none"]
    return "\n".join(lines)


def format_fact(fact):
    if "before" in fact:
        return f"{fact['key']}: {fact['before']} → {fact['after']}"
    return fact["key"]


def element_groups(facts, a_facts, b_facts, b_notes):
    """Group member facts under their exact containing class, not their note owner."""
    elements = keyed({e["id"]: e for e in a_facts["elements"]}, b_notes["renames"])
    elements.update({e["id"]: e for e in b_facts["elements"]})
    groups = {}
    for fact in facts:
        identifier = fact.get("id", fact.get("src"))
        if elements.get(identifier, {}).get("kind") in {"method", "attribute"}:
            parent = identifier.rsplit(".", 1)[0]
            while parent in elements:
                if elements[parent]["kind"] == "class":
                    identifier = parent
                    break
                parent = parent.rsplit(".", 1)[0] if "." in parent else ""
        groups.setdefault(identifier, []).append(fact)
    return groups


def grouped_text(facts, a_facts, a_notes, b_facts, b_notes, claims=None):
    annotations = keyed(a_notes["elements"], b_notes["renames"])
    annotations.update(b_notes["elements"])
    overloaded = {renamed(e["id"], b_notes["renames"]) for e in a_facts["elements"] if e.get("overloads")}
    overloaded |= {e["id"] for e in b_facts["elements"] if e.get("overloads")}
    lines = []
    for identifier, entries in sorted(element_groups(facts, a_facts, b_facts, b_notes).items()):
        pieces = []
        imports = [f for f in entries if f.get("kind") == "imports"]
        if imports:
            added = sum(f["type"] == "edge-added" for f in imports)
            text = f"imports: +{added}, −{len(imports) - added}"
            if claims is not None:
                labels = sorted({s for f in imports for s in claims[f["key"]]})
                if any(not claims[f["key"]] for f in imports):
                    labels.append("unexplained")
                text += f" [{', '.join(labels)}]"
            pieces.append(text)
        for fact in entries:
            if fact.get("kind") == "imports":
                continue
            subject = fact.get("id", fact.get("src"))
            member = subject != identifier
            name = annotations.get(subject, {}).get("name", subject.rsplit(".", 1)[-1])
            kind = fact["type"]
            if kind.startswith("edge-"):
                sign = "+" if kind == "edge-added" else "-"
                target = annotations.get(fact['dst'], {}).get('name', fact['dst'])
                text = f"{sign} {fact['kind']} {target}" + (f" on member {name}" if member else "")
            elif kind in {"element-added", "element-removed"}:
                sign = "+" if kind == "element-added" else "-"
                text = f"{sign} member {name}" if member else f"{sign} element"
            else:
                field = fact.get("field", "id")
                text = f"~ {field}" + (f" on member {name}" if member else "")
                block = change_block(fact, subject in overloaded) if kind == "element-changed" else None
                text += f"\n{block}" if block else f" {fact['before']} → {fact['after']}"
            if claims is not None:
                text += f" [{', '.join(claims[fact['key']]) or 'unexplained'}]"
            pieces.append(text)
        name = annotations.get(identifier, {}).get("name", identifier.rsplit(".", 1)[-1])
        lines.append(f"{name} ({identifier}): " + "; ".join(pieces))
    return lines

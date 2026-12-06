"""Compact, exact id/name lookups."""


def card(query, facts, notes, stories):
    elements = {element["id"]: element for element in facts["elements"]}
    matches = sorted(identifier for identifier in elements
                     if identifier == query or notes["elements"].get(identifier, {}).get("name") == query)
    if not matches:
        return f"Not found: {query}"
    if len(matches) > 1:
        return "Ambiguous: " + query + "\n" + "\n".join(matches)
    identifier = matches[0]
    element = elements[identifier]
    note = notes["elements"].get(identifier, {})
    lines = [f"{note.get('name', identifier)} ({identifier})", f"Kind: {element['kind']}",
             f"Role: {note.get('role', '—')}", f"Owner: {note.get('owner', '—')}"]
    if element.get("overloads"):
        lines.append("Signature:")
        lines += [f"  {'Overload':<16}{signature}" for signature in element["overloads"]]
        if element["signature"]:
            lines.append(f"  {'Implementation':<16}{element['signature']}")
    else:
        lines.append(f"Signature: {element['signature'] or '—'}")
    if element["bases"]:
        lines.append("Bases: " + ", ".join(element["bases"]))
    members = [elements[edge["dst"]] for edge in facts["edges"]
               if edge["src"] == identifier and edge["kind"] == "contains" and edge["dst"] in elements]
    if members:
        lines.append("Members:")
        for member in sorted(members, key=lambda item: item["id"])[:7]:
            count = len(member.get("overloads", []))
            lines.append(f"  {member['id'].removeprefix(identifier + '.')} {member['signature']}" +
                         (f" · {count} overloads" if count else ""))
        if len(members) > 7:
            lines.append(f"  … {len(members) - 7} more")
    for direction, endpoint, other in (("Out", "src", "dst"), ("In", "dst", "src")):
        groups = {}
        for edge in facts["edges"]:
            if edge[endpoint] == identifier:
                groups.setdefault(edge["kind"], set()).add(edge[other])
        for kind, targets in sorted(groups.items()):
            ordered = sorted(targets)
            summary = ", ".join(ordered[:4])
            if len(ordered) > 4:
                summary += f", … {len(ordered) - 4} more"
            lines.append(f"{direction} {kind}: {summary}")
    claims = []
    for story in stories:
        if any(claim in {identifier, f"el+:{identifier}", f"el-:{identifier}"} or
               claim.startswith((f"el~:{identifier}:", f"nt~:{identifier}:",
                                 f"ed+:{identifier}|", f"ed-:{identifier}|")) or
               (claim.startswith("el>:") and identifier in claim[4:].split("|"))
               for claim in story["claims"]):
            claims.append(story.get("title", story["slug"]))
    lines.append("Stories: " + (", ".join(claims) or "—"))
    if len(lines) > 25:
        lines = lines[:24] + [lines[-1]]
    return "\n".join(lines)

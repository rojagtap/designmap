"""Story claims checked against exact facts. No interpretation of prose."""

from designmap.diff import compare, renamed


def coverage(a_facts, a_notes, b_facts, b_notes, stories, start, end):
    facts = compare(a_facts, a_notes, b_facts, b_notes)
    ids_a = {element["id"] for element in a_facts["elements"]}
    ids_b = {element["id"] for element in b_facts["elements"]}
    ids = ids_a | ids_b
    keys = {fact["key"] for fact in facts}
    relevant = [story for story in stories if story.get("from") == start and story.get("to") == end]
    dangling = set()
    for notes in (a_notes, b_notes):
        dangling.update(set(notes["elements"]) - ids)
        for identifier, note in notes["elements"].items():
            if note.get("owner") and note["owner"] not in ids:
                dangling.add(note["owner"])
            if note.get("component") and note["component"] not in notes["components"]:
                dangling.add(note["component"])
    for rename in b_notes["renames"]:
        dangling.update(value for value in (rename["from"], rename["to"]) if value not in ids)
    for story in relevant:
        dangling.update(claim for claim in story["claims"] if claim not in ids and claim not in keys)
    unannotated = set()
    for state, notes in ((a_facts, a_notes), (b_facts, b_notes)):
        unannotated.update(element["id"] for element in state["elements"]
                           if element["kind"] in {"class", "function", "module"}
                           and element["id"] not in notes["elements"])
    claimed = []
    unexplained = []
    for fact in facts:
        claim_id = fact.get("src", fact.get("id"))
        matches = []
        for story in relevant:
            if any(claim == fact["key"] or
                   (claim in ids and renamed(claim, b_notes["renames"]) == claim_id)
                   for claim in story["claims"]):
                matches.append(story["slug"])
        claimed.append({"fact": fact, "stories": matches})
        if not matches:
            unexplained.append(fact["key"])
    return {"facts": claimed, "unexplained": unexplained,
            "dangling": sorted(dangling), "not_described": sorted(unannotated)}

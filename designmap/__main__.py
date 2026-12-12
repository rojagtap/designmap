"""Command-line interface: python3 -m designmap."""

import argparse
import json
from pathlib import Path
import sys

from designmap.cover import coverage
from designmap.diff import compare, grouped_text
from designmap.extract import extract
from designmap.schema import write_json
from designmap.show import card
from designmap.storage import initialize, snapshot, version_state, current_state, verify
from designmap.skeleton import skeleton
from designmap.stories import read_stories


def parser():
    result = argparse.ArgumentParser(prog="designmap")
    result.add_argument("--dir", default="./progress/design", help="design data directory")
    commands = result.add_subparsers(dest="command", required=True)
    for name in ("init", "extract", "snapshot", "diff", "cover", "show", "render", "skeleton", "verify"):
        command = commands.add_parser(name)
        command.add_argument("--dir", default=argparse.SUPPRESS)
        if name == "extract":
            command.add_argument("src")
            command.add_argument("--lang", required=True, choices=["python", "java", "ts", "js"])
            command.add_argument("--package-root")
            command.add_argument("--exclude", action="append", default=[])
            command.add_argument("--proposal", action="store_true")
        elif name == "snapshot":
            command.add_argument("--force", action="store_true", help="save despite unexplained changes")
        elif name == "skeleton":
            command.add_argument("module")
            command.add_argument("--lang", choices=["python", "java", "ts", "js"])
        elif name in {"diff", "cover"}:
            command.add_argument("A")
            command.add_argument("B")
            command.add_argument("--json", action="store_true")
        elif name == "show":
            command.add_argument("query")
            command.add_argument("--at", default="current")
        elif name == "render":
            command.add_argument("--out")
        elif name == "verify":
            command.add_argument("--json", action="store_true")
    return result


def run(args):
    directory = Path(args.dir)
    if args.command == "init":
        initialize(directory)
        print(f"Initialized {directory}")
    elif args.command == "extract":
        facts = extract(args.src, args.package_root, args.exclude,
                        directory / "proposal" if args.proposal else None, lang=args.lang)
        directory.mkdir(parents=True, exist_ok=True)
        write_json(directory / "facts.json", facts)
        print(f"Extracted {len(facts['elements'])} elements, {len(facts['edges'])} edges")
    elif args.command == "snapshot":
        print(snapshot(directory, force=args.force))
    elif args.command == "skeleton":
        facts, _ = current_state(directory, proposal=False)
        print(skeleton(facts, args.module, lang=args.lang), end="")
    elif args.command == "verify":
        differences = verify(directory)
        if args.json:
            print(json.dumps(differences, indent=2, sort_keys=True))
            return 2 if differences else 0
        if not differences:
            print("built as approved")
        planned, planned_notes = current_state(directory)
        built, built_notes = current_state(directory, proposal=False)
        for label, types in (("planned but not built", {"element-removed", "edge-removed", "element-changed"}),
                             ("built but not planned", {"element-added", "edge-added", "element-changed"})):
            selected = [f for f in differences if f["type"] in types]
            if selected:
                print(label + ":")
                for line in grouped_text(selected, planned, planned_notes, built, built_notes):
                    print("  " + line)
        return 2 if differences else 0
    elif args.command == "render":
        from designmap.render import render
        print(render(directory, args.out))
    elif args.command in {"diff", "cover"}:
        a_facts, a_notes = version_state(directory, args.A)
        b_facts, b_notes = version_state(directory, args.B)
        if args.command == "diff":
            result = compare(a_facts, a_notes, b_facts, b_notes)
            print(json.dumps(result, indent=2, sort_keys=True) if args.json else
                  "\n".join(grouped_text(result, a_facts, a_notes, b_facts, b_notes)) or "No changes.")
        else:
            result = coverage(a_facts, a_notes, b_facts, b_notes, read_stories(directory), args.A, args.B)
            if args.json:
                print(json.dumps(result, indent=2, sort_keys=True))
            else:
                print("\n".join(grouped_text([e['fact'] for e in result['facts']],
                      a_facts, a_notes, b_facts, b_notes,
                      {e['fact']['key']: e['stories'] for e in result['facts']})) or "No changes.")
                print(f"unexplained: {len(result['unexplained'])} facts")
                for label in ("dangling",):
                    print(f"{label}: {', '.join(result[label]) or 'none'}")
                print(f"not described: {len(result['not_described'])} elements (informational)")
            return 2 if any(result[label] for label in ("unexplained", "dangling")) else 0
    else:
        facts, notes = version_state(directory, args.at)
        print(card(args.query, facts, notes, read_stories(directory)))
    return 0


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return run(args)
    except (OSError, ValueError, SyntaxError) as error:
        print(f"designmap: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

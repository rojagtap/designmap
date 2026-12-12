# Command and data reference

[Install and quickstart](../README.md) · [Design review demo](../DEMO.md)

## Commands

`--dir PATH` defaults to `./progress/design` and works before or after a command.

| Command | Purpose |
|---|---|
| `init` | Create missing notes, MAP and state directories without overwriting them |
| `extract SOURCE --lang python\|ts\|js\|java` | Write exact facts; preserve notes |
| `skeleton MODULE [--lang LANGUAGE]` | Print source declarations with stubbed bodies |
| `snapshot [--force]` | Record an immutable vN state after chat approval; refuse unexplained changes unless forced |
| `diff A B [--json]` | Compare two versions, including live `current` |
| `cover A B [--json]` | List story claims, unexplained facts and dangling references |
| `show QUERY [--at VERSION]` | Read a compact element or component card |
| `verify [--json]` | Compare proposal declarations against real code |
| `render [--out PATH]` | Generate the offline Map and Compare pages |

Extraction accepts `--package-root PATH`, repeated `--exclude GLOB`, and
`--proposal`. Unknown references stay unresolved: the tools do not guess.
Python uses `.pyi` proposals, TypeScript/JavaScript `.d.ts`, and Java `.java`.
Each proposal replaces a complete module; `proposal/REMOVED` lists removed
module IDs. Constructor body facts are excluded from stub comparisons.
`verify` checks only proposed modules, not behavior or overall coverage. Test
behavior separately and use `cover` to surface other changes.

`cover` and `verify` exit 2 for gaps or mismatches, 0 for success; invalid input
exits 1. Proposed stories ending at `current` prevent snapshotting. Approving a proposal in chat does not create a snapshot. After implementation, verify and get final approval in chat, then mark the stories approved if needed and snapshot once. Snapshot also refuses a proposal that does not match the code. It records real code, clears proposals, and retargets stories ending at `current` to the new vN. The CLI cannot attest that the conversation or review took place.

Snapshot refuses unexplained changes from the latest snapshot to `current` with
exit code 1. Write stories for that range, then run `designmap cover vN current`
(replace `vN` with the latest snapshot). Use `designmap snapshot --force` to save
despite unexplained changes. This flag does not bypass proposed stories or an
unbuilt proposal. The first snapshot needs no stories. Missing descriptions
and dangling references alone do not trigger this snapshot refusal.

## Design-sync skill

Install [skill/SKILL.md](../skill/SKILL.md) using [skill/README.md](../skill/README.md)
in an agent host that supports skills. It guides the agent through notes, stories,
SVG diagrams, exact coverage, independent review and chat approval. The agent
draws the SVGs as part of its review work. The CLI renders the files it is given.

Ask the agent to draw a system overview in `map.svg` inside your design directory.
For a change story, put an SVG alongside the Markdown file with the same name
(for example, `stories/adapter-retries.svg`). Run `designmap render` again to
embed them as read-only images. The Map shows the current overview and Compare
shows each story's image in that story's version range. Without SVGs, the pages
still show the component, element and change cards.

Existing facts and snapshots work as-is. Use a fresh `--out` directory if you
want a clean export without the old renderer's leftover assets.

## Data layout

Each feature owns a design directory:

| Path | Writer and content |
|---|---|
| `MAP.md` | Human/agent: purpose, non-goals, glossary and design principles |
| `facts.json` | Extractor only: declarations, signatures, edges and provenance |
| `notes.json` | Human/agent: names, roles, components, tiers, owners and explicit renames |
| `proposal/` | Agent: whole-module source stubs and optional `REMOVED` list |
| `stories/*.md` | Agent: exact claims, version range, explanation and approval status |
| `snapshots/vN/` | Tool: immutable facts, notes, MAP and version metadata |
| `map.svg` | Optional agent-drawn system overview for the latest Map |
| `stories/*.svg` | Optional agent-drawn diagram for the story with the same filename stem |
| `site/` | Renderer: read-only offline pages and assets |

Facts use exact qualified IDs; notes supply all grouping and design meaning.
A Python function with `@overload` declarations (decorators that resolve to
`typing.overload` or `typing_extensions.overload`) is one element. Its optional
`overloads` field lists each declared signature in source order, and `signature`
holds the implementation's, or is empty when there is none (stubs, protocols).
A class with an overloaded `__init__` copies both. Other repeated definitions
are still rejected.
Stories claim exact IDs or fact keys for a specific version range. Missing notes
are informational; unexplained changes and dangling references are coverage gaps.
Extraction records local source paths so `current` can be refreshed. Snapshots
also record Git HEAD, tracked-diff hash and dirty state when Git is available;
they do not store a code patch and there is no restore command. Keep user design
state separate from public distributions. The default `progress/design/`, sample
output, environment files and AgentSync backups are gitignored. When choosing a
custom design directory, add it to `.gitignore` before extracting: facts and
snapshots contain local absolute paths, and notes/stories may contain private
project information. Source declarations and rendered pages can also be sensitive.

## Use a different bundled fixture

Work from the checkout or source ZIP. For JavaScript/TypeScript, extract
`tests/fixtures/notify_ts/v1` with `--lang ts`; for Java, extract
`tests/fixtures/notify_java/v1` with `--lang java`. Use a separate design
directory for each language. Python hosts the CLI and renderer; JS/TS
extraction also needs Node.js, and Java needs a JDK with `java` and `javac`
(JDK 21 is the CI target). The parsers are vendored and work offline.

To finish exploring the bundled Python v1 fixture from the README, run:

```sh
python3 -m designmap --dir "$sample/design" show notify.core.dispatcher.Dispatcher --at v1
python3 -m designmap --dir "$sample/design" diff v1 current
python3 -m designmap --dir "$sample/design" cover v1 current
python3 -m designmap --dir "$sample/design" verify
```

The comparison is unchanged; there are no proposed declarations in this fixture's
v1 state, so this `verify` is not evidence of a proposal match. Try the demo for
a before/after with a review story next to its exact change.

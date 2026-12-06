# designmap

Keep a human's understanding of a low-level design (LLD) in sync with coding
agents. designmap extracts exact source declarations, compares approved states,
and renders a read-only Map and Compare view. An agent writes the names, roles,
design principles and change stories, and can draw SVGs for the review. The
human reviews them and approves in chat.

**Tools give exact facts; the LLM gives meaning; approvals happen in chat.**
Coverage is bookkeeping, not a judgment that the design or behavior is correct.

## Install

Clone the repository or extract the release ZIP and enter the `designmap` directory. Python 3.11+ is
required; the Python core uses only the standard library. No package download
or registry access is needed.

```sh
python3 install.py
designmap --help
```

The installer links `~/.local/bin/designmap` and the `design-sync` skill in
both Codex and Claude Code to this checkout. Updates take effect immediately;
keep the checkout in place. Existing unrelated installations are never replaced.
Ensure `~/.local/bin` is on PATH. Restart your agent session to discover the skill.
`CODEX_HOME` and `CLAUDE_CONFIG_DIR` are respected. Use `--dry-run` to preview,
`--skip-skills` for CLI only, or `--bin-dir`, `--codex-home` and `--claude-home`
to choose destinations. Installation uses symlinks and targets macOS/Linux.
To uninstall, remove only the three installed symlinks; project data is retained.

For a temporary session without installation:

```sh
python3 -m designmap --help
chmod +x bin/designmap
export PATH="$PWD/bin:$PATH"
designmap --help
```

Run `python3 -m designmap` from this directory, or use the installed command from another
working directory. The ZIP deliberately normalizes all file permissions to 0644,
so the launcher needs the `chmod` step. TypeScript/JavaScript extraction needs
Node.js; Java extraction needs a JDK (`java` and `javac`, JDK 21 recommended).
Rendering uses Python and works offline. The vendored parsers also work offline.

## Quickstart

From the extracted project directory, run these commands on the bundled Python
notification fixture. No Git repository is needed. Run in a fresh copy to start
at snapshot v1.

```sh
python3 -m designmap --dir sample/design init
python3 -m designmap --dir sample/design extract tests/fixtures/notify/v1/notify --lang python
cp tests/fixtures/notify/v1/notes.json sample/design/notes.json
python3 -m designmap --dir sample/design snapshot
python3 -m designmap --dir sample/design show notify.core.dispatcher.Dispatcher --at v1
python3 -m designmap --dir sample/design diff v1 current
python3 -m designmap --dir sample/design cover v1 current
python3 -m designmap --dir sample/design verify
python3 -m designmap --dir sample/design render
```

Open `sample/design/site/index.html` or `sample/design/site/compare.html` directly
in a browser. No server is needed. Sample output is intentionally not shipped:
these commands generate it on your own machine, including local source provenance.
For another language, extract `tests/fixtures/notify_ts/v1` with `--lang ts`, or
`tests/fixtures/notify_java/v1` with `--lang java`, into a separate design directory.

## Commands

`--dir PATH` defaults to `./progress/design` and works before or after a command.

| Command | Purpose |
|---|---|
| `init` | Create missing notes, MAP and state directories without overwriting them |
| `extract SOURCE --lang python\|ts\|js\|java` | Write exact facts; preserve notes |
| `skeleton MODULE [--lang LANGUAGE]` | Print source declarations with stubbed bodies |
| `snapshot` | Record an immutable vN state after chat approval |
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
exits 1. Proposed stories ending at `current` prevent snapshotting. After approval,
set their status, build and verify, then snapshot once. Snapshot records real code,
clears proposals, and updates stories ending at `current` to the new vN.

## Skill

Install [skill/SKILL.md](skill/SKILL.md) using [skill/README.md](skill/README.md)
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

## Development

```sh
python3 -m unittest
```

GitHub Actions runs the suite on Python 3.11 and 3.14 with Node.js 24 and JDK 21.
Tests use temporary fixture copies, not personal repositories. Adapter test
classes print a reason and skip when their required
tools are absent. See [DEPENDENCIES.md](DEPENDENCIES.md) for upstream licenses
and [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.

Contributor agent instructions live in `.ai/src/AGENTS.md`. Optional AgentSync
(now named Exuno; this project pins version 0.47.0 in `.ai/exuno.yaml`)
generates `AGENTS.md`, `CLAUDE.md` and `.github/copilot-instructions.md`; see
[CONTRIBUTING.md](CONTRIBUTING.md) for the update workflow.

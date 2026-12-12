# Changelog

## Unreleased

- `snapshot` refuses changes that no story explains since the latest complete
  snapshot. Its refusal lists up to 10 unexplained real-code changes, including
  changes hidden by proposals in `cover`, with a count of any remaining changes.
  Write stories, or use `snapshot --force` to save anyway. Incomplete snapshot
  folders are skipped for coverage but still count toward version numbering.
  The first snapshot needs no stories; existing proposal refusals still apply.

- design-sync skill: new writing rules so MAP.md, notes, stories, diagram
  labels and questions use plain words, short sentences and start from the
  basic problem before the change.

- Map and Compare use plain words: change lines say "added", "removed",
  "creates a" and "moved in the code"; headings, status labels, counts and
  the footer drop terms such as "element", "unexplained facts" and
  "«interface»". Fact keys and data are unchanged.

- Python `@overload` support: one element per function, with every declared
  overload signature in the new optional `overloads` field. `show`, `diff` and
  the Map popup display overloads; classes copy an overloaded `__init__`.
  `diff` and Compare show a changed overload list as before/after blocks with
  one `Overload` row per signature, and an added or removed overloaded function
  or method with every overload and its `Implementation` row.

- Replace automatic diagram layout with optional agent-authored SVGs on Map
  and Compare. Keep component cards, change stories and exact details usable
  without diagrams. Rendering no longer requires ELK or Node.js for layout.

- Persistent checkout-based CLI and Codex/Claude skill installation, with conflict
  checks and support for custom user directories.
- Launcher works through symlinks and from other working directories.
- AgentSync/Exuno 0.47 configuration and valid empty MCP configuration; retain
  empty settings and hooks without importing generator-owned skills.
- Ignore local design state, environment files and generator backups for public
  repositories; document privacy of custom output directories.
- GitHub Actions tests on Python 3.11 and 3.14 with Node.js and Java available.

## 0.1.0

- Exact Python, TypeScript/JavaScript and Java declaration extraction.
- Immutable design snapshots, whole-module proposals, exact diffs and story coverage.
- Offline Map and Compare pages with shared layout across versions.
- Optional design-sync skill and bundled notification fixtures.
- Project-owned render assets with no remote diagram loader.
- Shared contributor instructions for Claude, Codex and Copilot via optional AgentSync.

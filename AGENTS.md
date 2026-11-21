# Contributor instructions

Designmap keeps a human's understanding of a low-level design in sync with
coding agents. Tools extract exact source facts; agents supply design meaning;
humans approve changes in chat.

## Layout

- `designmap/`: standard-library Python core, shared schema and CLI.
- `designmap/extract/`: Python, TypeScript/JavaScript and Java adapters.
- `designmap/render/`: offline, read-only Map and Compare pages and layout code.
- `skill/`: optional agent workflow and installation instructions.
- `tests/`: unit tests and synthetic notification fixtures.
- `designmap/**/vendor/`: unchanged upstream parsers and layout code with licenses.

## Tests

Run `python3 -m unittest` from the repository root with Python 3.11+.
Node.js and a JDK exercise the other adapters and persisted layout; tests print
skip reasons when those tools are missing. No package download is needed.

## Core rules

- Tools give exact facts only: no heuristics, guessing or inferred meaning.
- Unresolved references stay `?name`; never invent a target.
- All languages share one schema. Adapters map syntax to existing kinds only.
- Never edit vendored files; preserve their licenses and provenance.
- Keep the Python core standard-library only.
- Render pages are offline and read-only: no network requests or approval actions.

## Change checklist

- Tests pass; check the changed behavior with synthetic fixtures.
- No network access or remote assets are introduced.
- Update README and CHANGELOG for user-facing changes.
- When changing these instructions, run optional `agentsync sync` and
  `agentsync check`; keep the generated contributor files in sync.


## Rules

The following rule files define project constraints. Read them before making changes:


Find all rules in `.ai/src/rules/`.

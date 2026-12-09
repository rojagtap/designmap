# designmap — Low-level design review for coding agents

Review the low-level design your coding agent built by comparing exact code declarations with a saved snapshot.

Your agent gives `send()` a five-second default timeout. In **Compare**, you see the before-and-after signature next to the reason callers needed a time limit.

- Save the design you agreed on as a versioned snapshot.
- Spot changes that don't have a story yet.
- Read the map and review changes in your browser, offline.

<!-- Demo GIF: docs/media/design-review.gif — a change story beside the exact before-and-after declaration. -->

## Try a design map without installing

Use Python 3.11+. The Python core and renderer use only the standard library. Try the bundled project from a checkout or extracted source ZIP.

```sh
git clone https://github.com/rojagtap/designmap-lld
cd designmap-lld
sample=$(mktemp -d)
python3 -m designmap --dir "$sample/design" init
python3 -m designmap --dir "$sample/design" extract tests/fixtures/notify/v1/notify --lang python
cp tests/fixtures/notify/v1/notes.json "$sample/design/notes.json"
python3 -m designmap --dir "$sample/design" snapshot   # v1
python3 -m designmap --dir "$sample/design" render
```

On macOS, run `open "$sample/design/site/index.html"`. On Linux, open that file in your browser.

Open **Map** to see how the sample fits together. This run makes the baseline. For a before-and-after in **Compare**, try the [timeout demo](DEMO.md). Both generate the pages locally without an agent, Git repository, or server.

Try the [JavaScript, TypeScript, or Java fixtures](docs/reference.md#use-a-different-bundled-fixture). JS/TS needs Node.js. Java needs `java` and `javac` (JDK 21 in CI). The parsers ship with the source and work offline.

## Install the CLI and design-sync skill

From the downloaded checkout on macOS or Linux, preview the links:

```sh
python3 install.py --dry-run
```

If the destinations look right, install and check the CLI:

```sh
python3 install.py
export PATH="$HOME/.local/bin:$PATH"
designmap --help
```

The installer links `designmap` in `~/.local/bin` and `design-sync` in Claude Code and Codex. It uses `CLAUDE_CONFIG_DIR` and `CODEX_HOME` when set. Keep the checkout in place; updates are picked up through the links. Restart the agent so it can find the skill.

Use `--skip-skills` for just the CLI. Use `--bin-dir`, `--claude-home`, or `--codex-home` to change where the links go. For manual install, copy `skill/` as `design-sync` into the provider's `skills/` directory and keep `designmap` on PATH. See the [skill setup guide](skill/README.md).

To use the tool from the checkout, run `python3 -m designmap`. Or use the checkout launcher: run `chmod +x bin/designmap` if the source ZIP lost its executable bit, then `export PATH="$PWD/bin:$PATH"`. To uninstall, remove only the CLI and skill links you installed. Your design data stays.

## Review a design change with your agent

1. **Map one feature.** Run `designmap init`, then `designmap extract src --lang python`. Replace `src` with the actual source path. Use `--dir PATH` before or after the command to change the default `./progress/design` directory.
2. **Agree on a baseline.** Ask: “Use `design-sync` to describe the main roles in this feature and show me the Map.” Once you agree, run `designmap snapshot` to save `v1`.
3. **See what changed.** After the code changes, run `designmap diff v1 current`. Ask the agent to write stories that claim the exact changes. Run `designmap cover v1 current` for gaps and `designmap render` to update the offline view.
4. **Review the evidence.** Open **Compare** for the explanation and exact changes. For a proposed design, the agent can use `skeleton` to draft declaration stubs before coding and `verify` to check them against the implementation. After the code is built and checked, give final approval in chat. Mark the stories approved and take one new snapshot.

The source supplies declarations and relationships. The agent writes the design notes, stories, and optional diagrams. The [command and data reference](docs/reference.md) shows where each goes.

## Good to know

- **Coverage isn't a review.** `cover` checks whether stories account for the changes. It doesn't judge their explanations. `verify` checks only proposed declarations. Run behavior tests separately.
- **You approve in chat.** The CLI and offline pages do not approve for you. A snapshot records the design, not a patch. To undo code changes, use Git or edit the files.
- **Design data can be private.** Facts, snapshots, and rendered pages can include local paths and private design details. Add custom design directories to `.gitignore` before extracting, and check exports before sharing.
- **The installer won't replace unrelated files or links.** `install.py` sets up the skill. Running the `designmap` CLI doesn't install it.

## Docs and development

- [Commands, data layout, and rendering](docs/reference.md) · [Design review demo](DEMO.md)
- [design-sync skill](skill/SKILL.md) · [Dependencies and parser licenses](DEPENDENCIES.md) · [MIT license](LICENSE)
- Related: [Local Agent Fleet](https://github.com/rojagtap/local-agent-fleet-cli) can help coordinate an independent review across agent CLIs. The skill doesn't need Fleet.
- Related: [multi-repo-worktree-cli](https://github.com/rojagtap/multi-repo-worktree-cli) puts a feature's Git worktrees and Claude Code handoff in one folder. It installs separately.

Run `python3 -m unittest` from the checkout. Tests use temporary fixtures. Adapter tests skip with a reason if their tools aren't installed. GitHub Actions uses Python 3.11 and 3.14 with Node.js 24 and JDK 21.

Contributor instructions live in `.ai/src/AGENTS.md`. The optional Exuno tool (formerly AgentSync, pinned to 0.47.0 in `.ai/exuno.yaml`) generates `AGENTS.md`, `CLAUDE.md`, and `.github/copilot-instructions.md`. See [Contributing](CONTRIBUTING.md) for the update steps.

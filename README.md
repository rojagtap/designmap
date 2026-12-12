# designmap: stay in control of the design while your agent writes the code

Coding agents work faster than you can follow, and the code evolves faster than the diagrams. designmap makes your agent record every low-level design decision as a versioned map of the code with the reason for each change, and show it to you before you approve. Weeks later you can still answer "how did we get here?"

![A real Claude Code session: turn on design-sync and ask for a change. Claude maps the design, writes the story and draws diagrams, then asks you. Labeled pages show the overview, the story, the before-and-after diagram and the exact code changes. You approve, Claude builds and checks it, asks for final approval, and saves the design as v3. Working time is sped up.](docs/media/designmap.gif)

## The problem: comprehension debt

You start a feature with a design in your head. Then the agent starts building, and the design starts to drift. Some drift is normal: real code forces decisions nobody could foresee. That happened long before AI agents.

What changed is the speed. An agent can make ten design decisions in an afternoon. Each one comes with a choice you approve, sometimes without reading closely, because it sounds right and it's hard to picture. Three days later the code is not what you had in mind, and you can't say which step took it there or why. People call this *comprehension debt* (or cognitive debt): the gap between how fast the code changes and how well you understand it.

designmap targets the part of this debt that hurts most in day-to-day development: the low-level design. Classes, functions, signatures and how they depend on each other.

## How it works

1. **The code is the source of truth.** `designmap extract` reads the source (Python, TypeScript, JavaScript or Java) and records exact declarations and relationships. The agent can't invent or edit these facts.
2. **Every decision gets a story.** Before the agent hands you a design question, the `design-sync` skill makes it write a short story: what changed, why, the tradeoff, and exactly which declarations it covers.
3. **Nothing changes unexplained.** `designmap cover` lists every change in the code that no story explains, so silent drift shows up.
4. **You see it before you approve.** The agent draws diagrams: a class-level overview of the system, and a before-and-after picture for each change. `designmap render` builds offline pages: **Map** shows the overview, **Compare** shows each story with its diagram and the exact before-and-after declarations.
5. **Every approved design is a version.** After you approve in chat, `designmap snapshot` saves `v1`, `v2`, ... The trail of versions and stories is your record of how the design got where it is.

For a design that isn't built yet, the agent can write declaration stubs first (`skeleton`), and `verify` later checks that the real code matches what you approved.

## Install

Use Python 3.11+ on macOS or Linux. The core uses only the standard library. The JavaScript/TypeScript and Java parsers ship with the source and work offline (JS/TS needs Node.js; Java needs a JDK).

```sh
git clone https://github.com/rojagtap/designmap
cd designmap
python3 install.py --dry-run
python3 install.py
export PATH="$HOME/.local/bin:$PATH"
```

The installer links the `designmap` CLI into `~/.local/bin` and the `design-sync` skill into Claude Code and Codex (it uses `CLAUDE_CONFIG_DIR` and `CODEX_HOME` when set). Keep the checkout in place. Restart your agent so it finds the skill. Use `--skip-skills` for the CLI only. For other agents, see the [skill setup guide](skill/README.md).

## Use it with your agent

You don't run designmap by hand. The `design-sync` skill tells your agent when and how to use it. Its rule: whenever the agent is about to hand you a decision (a question, a choice, an approval), it first updates the design map and gives you the links.

**Turn it on once, then work as usual.** Start your request with the skill:

> /design-sync Make every channel retry failed sends the same way, and show me diagrams.

From then on the agent follows it at every step. The first time, it maps the current code (`designmap init`, `extract`), writes `MAP.md` (purpose, non-goals, glossary) and draws an overview. Whenever it reaches a design decision, for example "should retries live in each adapter or in the executor?", it doesn't just ask. It writes a story with the reason and the trade-off, draws a before-and-after diagram, runs `cover` and `render`, and sends you the question with links to **Map** and **Compare**. You decide with the evidence in front of you.

**Approve in chat.** Say "approved, build it". The agent builds the change, checks the code against the design you approved (`verify`), marks the story approved and saves the next version (`v3`, `v4`, ...).

**When you feel lost.** Open a fresh session and ask:

> I thought we were doing X, but the code does Y. Using designmap, walk me through how the design went from v1 to v4. For each step, tell me what changed, why, and what else we could have done.

The agent reads the snapshots, stories and `designmap diff v1 v4`. If a step was a mistake, you can see exactly where, and plan the way back instead of starting over.

## Try it without an agent

From the checkout, build the sample map in a temp folder:

```sh
sample=$(mktemp -d)
python3 -m designmap --dir "$sample/design" init
python3 -m designmap --dir "$sample/design" extract tests/fixtures/notify/v1/notify --lang python
cp tests/fixtures/notify/v1/notes.json "$sample/design/notes.json"
python3 -m designmap --dir "$sample/design" snapshot   # v1
python3 -m designmap --dir "$sample/design" render
open "$sample/design/site/index.html"                   # Linux: open it in your browser
```

For a before-and-after in **Compare**, follow the [timeout walkthrough](DEMO.md). Other languages: [bundled fixtures](docs/reference.md#use-a-different-bundled-fixture).

## Commands

| Command | What it does |
|---|---|
| `init` | Create the design folder (default `./progress/design`) |
| `extract SRC --lang python\|ts\|js\|java` | Record exact declarations and relationships from the code |
| `snapshot [--force]` | Save the approved design; refuse unexplained changes unless forced |
| `diff A B` | Show what changed between two versions, or `current` |
| `cover A B` | List changes that no story explains, and stories that point at nothing |
| `show QUERY` | Print a short card for one element or component |
| `skeleton MODULE` | Print a module's declarations with empty bodies, to draft a proposal |
| `verify` | Check proposed declarations against the real code |
| `render` | Build the offline Map and Compare pages |

All commands take `--dir PATH`. Full details: [command and data reference](docs/reference.md).

`snapshot` refuses to save a version while some change has no story, and lists those changes. Write stories for them, or use `snapshot --force`.

## Good to know

- **Coverage isn't a review.** `cover` checks that every change has a story, not that the story is right. `verify` checks declarations, not behavior. Keep running your tests.
- **You approve in chat.** The CLI and the pages never approve anything. A snapshot records the design, not a patch: to undo code, use Git.
- **Design data can be private.** Facts, snapshots and pages can contain local paths and private design details. Add the design folder to `.gitignore` if needed, and check exports before sharing.

## Docs and development

- [Command and data reference](docs/reference.md) · [Timeout walkthrough](DEMO.md) · [design-sync skill](skill/SKILL.md)
- [Dependencies and parser licenses](DEPENDENCIES.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
- Run `python3 -m unittest` from the checkout. CI uses Python 3.11 and 3.14 with Node.js 24 and JDK 21.

## More tools for working with coding agents

- [Local Agent Fleet](https://github.com/rojagtap/fleet): one command for every coding agent you use. Ask a second vendor's agent to review a design story.
- [agent-context-kit](https://github.com/rojagtap/agent-context-kit): start every session with less context. MCP servers off by default, hidden skills, hooks instead of long instructions.
- [wstool](https://github.com/rojagtap/wstool): one folder per feature, with worktrees across repos and a briefing your agent reads at start.

---
name: design-sync
description: Prepare exact design evidence before handing any decision to the user, with designmap cards and stories.
---

# Design sync

Tools supply exact facts. Supply meaning yourself. Never edit facts.json or
infer tool facts. The user approves in chat, never through the read-only pages.
Use `designmap --dir progress/design` in the feature's working directory.
Keep context lean: use `show`, not raw JSON; read cards for involved components.

## Write so it is easy to follow

This applies to everything the user reads: MAP.md, note roles, stories, SVG
labels and the question you ask.

- Use plain, everyday words and short sentences. One idea per sentence.
  Write the way you would explain it to a teammate at a whiteboard.
- Start from the basics. Say what problem exists and why it matters before
  you say what changed. Build each step on the one before it; do not skip steps.
- Name things concretely. Say "the Executor calls the hook before each retry",
  not "retry orchestration is decoupled via an injected callback".
- Avoid jargon, buzzwords and abstract nouns. If a technical term is needed,
  explain it in a few words the first time, or add it to the MAP.md glossary.
- Prefer the active voice and say who does what.
- Cut filler. Do not trade clarity for brevity: add a sentence when it helps.
- Before sending, reread it as someone new to the code. If a sentence needs
  a second read, rewrite it.

## Boundary: every decision handoff

Design sync is forced whenever you are about to hand a decision to the user:
a question, choice, preference, approval or multiple-choice prompt. Before
asking, prepare the proposal or extract, notes, stories, cover and render.
Then send the question with its card links. When you hand the user the baton,
give them the equipment to decide.

Work you would do without asking needs no forced proposal. At the next handoff,
verify and cover everything since the last approved version, including silent
changes. Unexplained changes must be visible; never hide them with stale stubs.

## Setup

1. Run `init`. Draft MAP.md: what it does, non-goals, glossary, principles.
2. For existing code, `extract <source> --lang python`; do not create redundant
   stubs. For a future design, write complete .pyi modules in proposal/,
   then extract the intended source with `--package-root <working-dir> --proposal`.
3. Notes are required only for elements claimed by stories or in the question: names,
   tiers, owners, roles, components and explicit agreed renames. Missing notes
   mean not design-relevant yet, never an error.
4. Write stories, draw any diagrams that help the review, render and link the
   Map/cards and MAP.md from progress.
5. Proposal approval in chat only sets story status to approved; it creates
   no version. Take one snapshot per task after build, verify and final chat approval.
   Snapshot refuses unexplained changes and lists them in its message: write stories for those changes, or use `snapshot --force` to explicitly save anyway.

## Before asking

1. State expected design impact. `verify` compares proposal stubs directly with
   real code for those modules, without notes or rename differences. Surface
   planned-but-not-built and built-but-not-planned facts; no snapshot is needed.
2. For a future change, start existing modules with `skeleton <module-id>` and
   edit complete stubs at module paths under proposal/. Use __init__.pyi
   for packages; list removed module ids in proposal/REMOVED.
   A stub replaces its whole module. Constructor calls are unavailable in
   stubs: review body/dependency changes using real-code extraction after build.
3. Keep stubs through build and verify. If the build differs, show the actual
   boundaries and differences for the user to decide, then reconcile the stubs.
   Snapshot records real code and clears proposal/; extract real code afterward.
4. Update involved notes and MAP.md if the agreement changed. Write stories
   from the last approved vN to current, status proposed, with exact claims.
   Run `cover vN current`; fix dangling references and explain changes or
   explicitly surface them as unexplained. Missing notes are informational.
5. For decisions involving behavior, write failing tests first as part of the
   proposal (TDD). After build, tests and the fresh reviewer verify behavior.
   Run the project's own tests in its own environment (such as .venv/bin/python).
   If tests cannot run, say so in the question to the user.
6. Check agreement and behavior with a fresh reviewer given only the changed
   files' diff and MAP.md, never stories or summaries. Ask whether scope, intent,
   terms, behavior or principles changed; turn findings into stories/MAP.md edits.
   For unexplained changes or principle conflicts, get a blind second reading
   with the same inputs; include **Reviewer's reading**. Spawn a fresh,
   independent agent with only the changed files' diff and MAP.md, using your
   agent host's supported review mechanism and read-only access. Follow the
   host's permissions. If independent review is unavailable or prohibited,
   disclose that limitation; never claim a pass.
7. Refresh the relevant SVGs, then render. Send each question with
   `site/compare.html?a=vN&b=current#slug`.
8. After build, verify and final chat approval, set statuses, snapshot once and
   render. Only snapshots create versions and rewrite to: current to the new vN.
   After snapshot, clear agreed renames from current notes, not historical notes.
   Green work without a question needs one line.

## Draw diagrams

Draw SVG markup directly from the exact facts, cards and agreed design meaning.
Save a current system overview as `map.svg` in the design directory. For a story
that benefits from a visual, save `stories/<slug>.svg` alongside its Markdown.
Focus on the relationship or change being explained. Use one clear reading
direction, short labels, and a before/after composition when it clarifies the
change. Show only supported relationships and keep review evidence in the cards.

Make each SVG self-contained: include a `viewBox`, readable labels and enough
contrast on its own background. Use SVG shapes and text with no external
fonts or images. Preview the rendered page for clipped labels, overlaps and
readability. If a diagram no longer matches the design, update or remove it.

## Stories

Write 2–4 short, plain sentences, following "Write so it is easy to follow":
what problem existed, what changed, and what it means for the code and its
callers. Use names, not ids, in prose; include a trade-off sentence when one exists.
For example: "Before, a failed send was retried with no way for callers to step
in. Now the Executor calls a RetryHook before each retry. Callers must pass a hook."
Use exact ids or fact keys only in claims. Header ends at the first blank line:

```text
title: Add a retry hook
from: v2
to: current
status: proposed
tradeoff: Callers must supply a hook.
claims: notify.core.hooks.RetryHook
```

## Revert

For a requested return to vN, read its meta.json, facts, notes and MAP.md.
Metadata records HEAD, tracked diff hash and a dirty flag, not a stored patch.
Confirm the revert in chat, then use git/file edits; verify and sync afterward.
Never edit an approved snapshot. There is no restore command.

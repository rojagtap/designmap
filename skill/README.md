# Install design-sync

This directory is the skill bundle. Installation is manual; designmap never
installs it. Keep the `designmap` executable on PATH, or replace that name in
commands with the absolute path to this repository's `bin/designmap`.

For Codex, copy this directory to `~/.codex/skills/design-sync/` (or
`$CODEX_HOME/skills/design-sync/` when configured). For Claude Code, copy it to
`~/.claude/skills/design-sync/`, or the project's `.claude/skills/design-sync/`.

Invoke **design-sync** before every decision handoff to the user. Silent work
is checked at the next handoff, not forced through a pre-build proposal. All design
files stay in the feature's `progress/design/`; approvals happen in chat.
Spawn a fresh, independent agreement or blind-reading agent using your agent
host's supported mechanism, with only changed files' diff and MAP.md and
read-only access. No specific orchestration tool is required. Follow the host's
permissions; disclose unavailable independent review.
Do not substitute the main agent's reading for them. Proposal approval sets story
status only; snapshot once after build, verify and final chat approval. Write
failing behavior tests first as part of the proposal and retire agreed renames
from current notes after snapshotting.

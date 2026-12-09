# Install design-sync

This directory is the skill bundle for Claude Code and Codex. From the root
of the source checkout, run `python3 install.py --dry-run` to preview the links
and `python3 install.py` to create them. The installer links the CLI and this
skill into both providers by default. Keep the checkout in place and make sure
`designmap` is on PATH, or use the absolute path to `bin/designmap`.

For manual installation, copy this directory to `~/.codex/skills/design-sync/`
(or `$CODEX_HOME/skills/design-sync/`) for Codex. For Claude Code, use
`~/.claude/skills/design-sync/` (or `$CLAUDE_CONFIG_DIR/skills/design-sync/`),
or the project's `.claude/skills/design-sync/`. Restart the agent after install.
See [the root README](../README.md#install-the-cli-and-design-sync-skill) for
installer flags and the CLI-only option.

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

# Contributing

Use Python 3.11+ and run `python3 -m unittest`. Install Node.js and a JDK to
exercise all adapters and persisted renderer layout; missing tools are reported
as skipped test classes. No package download is needed to run the tests.

Keep changes small. Add behavior tests using synthetic fixtures or temporary
directories, never personal repositories, machine paths or real project data.
Tools should report exact source facts; design meaning belongs in notes and
stories. Explain what changed and how you checked it.

Edit `.ai/src/AGENTS.md`, then run `agentsync sync` to update contributor agent
instructions, followed by `agentsync check` and `agentsync doctor`.
AgentSync is now Exuno; either CLI name works when installed under that name.
Use version 0.47.0, pinned in `.ai/exuno.yaml`; generated outputs are committed
and contributors do not need the generator just to run the tool or tests.
`base_skills: false` avoids bundling generator-owned skills in this distribution.
Empty settings, hooks and MCP sources prevent bundled-template fallback. Keep
the `.keep` files: they retain empty directories so `agentsync check` also works
in a fresh checkout or extracted release.
The empty MCP source must be `{"mcpServers": {}}`, not `{}`. The Claude tool
override disables the unused generated guard script; no executable hooks are
installed. The installed design-sync skill is a separate, optional user workflow.

Run `python3 install.py` to link this maintained checkout into your user command
and skill directories. Run `python3 install.py --dry-run` to inspect destinations.
The installer refuses to replace existing unrelated files. No Python dependencies
or network downloads are needed. Changes to the checkout are immediately live.

Do not commit caches, generated sites or user design state. Preserve upstream
licenses and keep vendor files unchanged unless a deliberate dependency update
also updates license review, version and SHA256 provenance.

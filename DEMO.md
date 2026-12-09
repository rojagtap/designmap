# Walkthrough: review one design change

This walkthrough shows the whole review loop on a tiny invented Python module.
`send()` gains a per-call timeout. First **Compare** notices a change that no
story explains. Then a story claims it, and the exact before-and-after
declaration appears inside that story.

It needs only Python 3.11+ and a checkout or extracted source ZIP. No agent,
install, Git repository, server or network access. Everything is written to a
temporary directory. Run it from the checkout root:

```sh
design_demo=$(mktemp -d /tmp/design-demo.XXXXXX)
mkdir -p "$design_demo/src"
designmap() { python3 -m designmap --dir "$design_demo/design" "$@"; }

cat > "$design_demo/src/delivery.py" <<'PY'
def send(address: str) -> None:
    pass
PY
designmap init
cat > "$design_demo/design/notes.json" <<'JSON'
{
  "elements": {
    "delivery": {"name": "Delivery module", "role": "Defines message delivery.", "tier": 1},
    "delivery.send": {"name": "send", "role": "Sends a message to one address.", "owner": "delivery", "tier": 1}
  },
  "components": {},
  "renames": []
}
JSON
designmap extract "$design_demo/src" --lang python
designmap snapshot

cat > "$design_demo/src/delivery.py" <<'PY'
def send(address: str, timeout_seconds: int = 5) -> None:
    pass
PY
designmap extract "$design_demo/src" --lang python
designmap diff v1 current
designmap cover v1 current || test "$?" -eq 2
designmap render --out "$design_demo/before"

cat > "$design_demo/design/stories/send-timeout.md" <<'MD'
title: Give each send a timeout
from: v1
to: current
status: proposed
claims: delivery.send

Callers had no way to set a time limit for a send. The proposed interface gives them a timeout with a five-second default.
MD

designmap cover v1 current
designmap render --out "$design_demo/after"
open "$design_demo/before/compare.html"   # Linux: open these two files in your browser
open "$design_demo/after/compare.html"
```

Expected: `snapshot` prints `v1`. The diff shows `(address: str) -> None → (address: str, timeout_seconds: int=5) -> None`. The first `cover` reports `unexplained: 1 facts` (exit 2); the second reports `unexplained: 0 facts` and `dangling: none` (exit 0). The stub bodies do not implement a timeout. The proof is the declaration change and its coverage, not runtime behavior.

## What to look for

In both pages pick **From `v1`** and **To `current`** if they are not already selected.

- `before/compare.html`: 0 changes with a story, 1 with no story yet.
- `after/compare.html`: the story "Give each send a timeout", marked proposed and
  waiting for your approval. Expand **Exact code changes** to see both signatures.

In real use your agent writes the notes and the story, and you approve in chat.

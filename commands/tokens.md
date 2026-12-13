---
description: Print exact context usage, threshold, and headroom for this session
allowed-tools: Bash(node ~/.claude/hooks/context-tokens.js *)
---

Report this session's context usage.

Run: `node ~/.claude/hooks/context-tokens.js --report`

Show the user the script's output verbatim (usage breakdown, threshold, headroom).
Then add one sentence of judgment:
- Under 50% of threshold: "plenty of headroom".
- 50–90%: suggest wrapping up the current task before starting a new large one.
- Over 90% or over threshold: recommend running `/handoff` now and restarting
  with a clean context — quality degrades past this point (forgotten
  constraints, re-introduced bugs).

If the script errors (no transcript found), say so and note that usage tracking
needs at least one completed assistant turn.

---
description: Write a paste-ready continuation prompt so the next fresh session can pick up exactly where this one left off
---

Write (or rewrite — always overwrite, never append) the file `tasks/handoff.md`
in the project root. If `tasks/` doesn't exist, create it.

This file is the ONLY thing the next fresh Claude Code session will have besides
the repo itself. Assume the next session has zero memory of this conversation.
Optimize for it being able to act immediately without re-deriving anything.

Structure of `tasks/handoff.md`:

```markdown
# Session handoff — {YYYY-MM-DD HH:MM}

## Goal
{The overall objective being worked toward, in 1–3 sentences. Not the current
subtask — the mission.}

## Status
{What is DONE (verified how), what is IN PROGRESS (exact state — e.g. "tests
written, implementation half-done, X fails"), what is NOT STARTED. Be literal.}

## Files in play
{Bullet list: path — why it matters / what changed / what still needs to change.
Include files READ for critical context, not just files edited.}

## Constraints & decisions
{Every constraint stated by the user this session, and every decision made with
its reason. These are the things a fresh session re-breaks. Include gotchas
discovered (flaky tests, env quirks, "don't touch X").}

## Verification
{How to prove the work is correct: exact commands, expected output.}

## First message for next session
> {A literal, paste-ready prompt the user can send verbatim. It should tell the
> new session to read this file first, then state the immediate next action in
> imperative form. Example: "Read tasks/handoff.md, then continue task 4:
> implement computeCycle() in src/cycle.ts — tests already exist in
> src/cycle.test.ts and currently fail."}
```

Rules:
- Get the timestamp with `date '+%Y-%m-%d %H:%M'` — never guess it.
- Uncommitted work: run `git status --porcelain` and `git stash list` and record
  the exact dirty state in Status, so nothing silent is lost.
- Do NOT summarize the whole conversation — only what the NEXT session needs.
- If the current task is at a natural boundary, say so ("clean point to stop").
- After writing the file, tell the user it's ready and print the "First message
  for next session" block so they can copy it immediately.

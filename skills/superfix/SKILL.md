---
name: superfix
description: >
  Root-cause-first debugging for one bug or failure: code errors, failing tests, API and auth
  failures, n8n/Make/Zapier workflow errors, works-locally-fails-in-production mismatches and
  performance problems. Use when someone asks to debug or investigate a problem — "debug this",
  "fix this error", "why is this failing", "what's wrong", "troubleshoot", "it broke" — or after
  one fix attempt has already failed. Not for tester reports, several related issues, or fixes
  that need a plan, blast-radius check and production hardening — use robust-fix.
---

# Superfix — Root-Cause-First Debugging

## The Iron Law

```
NO FIXES WITHOUT ROOT CAUSE INVESTIGATION FIRST.
```

Don't propose a fix until Phase 1 is done. Symptom fixes are failure; random guessing wastes hours.
**Violating the letter of this process is violating the spirit of debugging.**

## Step 0: Classify the problem

| Symptom | Type | Read before Phase 1 |
|---------|------|---------------------|
| Error thrown, test fails, wrong output | Code bug | Nothing extra — the phases below |
| API returns 4xx/5xx, timeout, auth failure | API / integration | `${CLAUDE_SKILL_DIR}/api-debugging.md` |
| n8n/Make/Zapier node fails, data not flowing | Workflow automation | `${CLAUDE_SKILL_DIR}/workflow-debugging.md` |
| Slow responses, high memory, timeouts | Performance | `${CLAUDE_SKILL_DIR}/performance-debugging.md` |
| Works locally, fails in production or CI | Environment | `${CLAUDE_SKILL_DIR}/environment-debugging.md` |
| Known error code or message | Quick lookup | `${CLAUDE_SKILL_DIR}/error-patterns.md` |

Several types at once → start with the one matching the first visible symptom. The reference
adds domain patterns; the phases below still apply.

## Phase 1: Root cause investigation

1. **Read the whole error.** The full message, the full stack trace (files, lines, functions)
   and the warnings before it — they often point upstream. Keep the exact text for searching.
2. **Reproduce it.** Exact steps, reliably. Intermittent → record frequency, timing and
   conditions. Can't reproduce → gather more data; don't guess. Strip away everything unrelated
   until the reproduction is minimal.
3. **Check what changed.** `git log` and `git diff` on the area; new dependencies or version
   bumps; config, env vars, deploys, DNS, certificates; other people's pushes.
4. **Trace data at every boundary.** In any multi-component system (API → service → DB,
   webhook → workflow → DB):

   ```
   For EACH component boundary:
     1. Log/inspect what data ENTERS the component
     2. Log/inspect what data EXITS the component
     3. Verify config/env propagation at each layer
     4. Check data types and shapes at each handoff
   Run once → find WHERE it breaks → investigate that component
   ```

   This is the most powerful technique here. Most bugs live at boundaries.
5. **Trace backward from the symptom.** If the bug spans several files and a GitNexus MCP is
   connected with this repo indexed, run its `context` tool on the failing symbol first: it maps
   callers, callees and execution flows in one call, and finds duplicated code (web and mobile)
   that may carry the same bug. Otherwise trace by hand:

   ```
   1. Observe the symptom — where does the error appear?
   2. Find the immediate cause — which code/node produces it?
   3. Ask "what called this?" — map the chain upward
   4. Follow the bad data backward through the stack
   5. Find the original trigger — where did the problem ACTUALLY start?

   FIX AT THE SOURCE, NOT AT THE SYMPTOM.
   ```

   Example:

   ```
   Symptom:  "TypeError: Cannot read property 'name' of undefined"
   Layer 3:  formatUser(user) received undefined
   Layer 2:  getUser(id) returned undefined instead of a user
   Layer 1:  API returned 404 because the ID had the wrong format
   ROOT:     Frontend sent a UUID, backend expected an integer ID
   FIX:      Fix the ID format at the source — not user?.name
   ```

## Phase 2: Pattern analysis

1. **Find a working example** of similar code or config in the same codebase.
2. **Read the reference implementation completely** if you're following a pattern — no
   skimming. Check the docs match the installed version.
3. **List every difference** between working and broken, explicitly. Don't assume any
   difference is irrelevant:

   ```
   Working: async/await, has error handler, env var present
   Broken:  .then(), no error handler, env var missing
   ```

## Phase 3: Hypothesis and test

1. **Form ONE hypothesis**, written down: "I think [X] is the root cause because [evidence Y]."
   - Bad: "Something's wrong with the API."
   - Good: "The auth token expires after 1 hour but the cron runs every 2 hours, so every run
     after the first gets a 401."
2. **Test it minimally** — the smallest change that tests the hypothesis, one variable at a time.
3. **Evaluate.** Confirmed → Phase 4. Rejected → form a new hypothesis from the new evidence.
   Never stack another change on top of a failed one.

## Phase 4: Fix and verify

1. **Write a failing test first** when the project has a test harness: the simplest check that
   reproduces the bug. Watch it fail — that proves the bug and, later, the fix.
2. **Fix the root cause from Phase 1** with one change. No "while I'm here" improvements, no
   bundled refactoring.
3. **Verify** — copy this checklist and tick it:

   ```
   - [ ] The failing test now passes
   - [ ] No other tests or behaviours broke
   - [ ] The original symptom is gone
   - [ ] Edge cases considered (empty input, null, timeout, large data)
   - [ ] Works in the target environment, not just locally
   ```

4. **Know the rollback before touching production**: revert commit, backup restore or flag
   toggle. If the fix makes things worse, roll back immediately — don't patch the patch.

### Escalation: two failed fixes

Two fixes tried and the bug persists → **STOP. This is an architecture problem, not a bug.**
Signs: each fix reveals a new problem somewhere else, needs "massive refactoring", or creates new
symptoms elsewhere. Question the approach itself — is the pattern sound, or are we continuing out
of inertia? Re-plan before fix #3.

## Red flags — stop and return to Phase 1

If you catch yourself thinking any of these, you're guessing:

- "Quick fix now, investigate later" / "It's an emergency, no time for process" — systematic
  debugging is faster than guess-and-check
- "Just try changing X and see what happens"
- "Add several changes, then test" — you won't know which one worked
- "Skip the test, I'll verify manually" / "I'll write the test after"
- "It's probably X, let me fix that" / "I see the problem" — seeing a symptom isn't knowing the
  root cause
- "I don't fully understand, but this might work"
- "Here are the main problems: …" — a list of fixes with no investigation behind it
- "One more fix attempt" — when two have already failed

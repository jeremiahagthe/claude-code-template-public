---
name: superfix
description: >
  Root-cause-first debugging methodology for code bugs, API failures, workflow automation
  errors (n8n, Make, Zapier), deployment mismatches, performance issues, data flow breaks,
  and infrastructure problems. Use when someone explicitly asks to debug or investigate —
  "debug this", "fix this", "why is this failing", "what's wrong", "investigate",
  "troubleshoot", "it broke" — or after one fix attempt has already failed.
---

# SUPERFIX — Systematic Bug Fixing

## The Iron Law

```
NO FIXES WITHOUT ROOT CAUSE INVESTIGATION FIRST.
EVER.
```

If you haven't completed Phase 1, you cannot propose fixes.
Symptom fixes are failure. Random guessing wastes hours.

**Violating the letter of this process is violating the spirit of debugging.**

---

## Step 0: Classify the Problem

Before diving in, **identify what type of bug you're dealing with**. This determines
which reference to load for domain-specific patterns.

| Symptom | Type | Reference |
|---------|------|-----------|
| Code throws error, test fails, wrong output | **Code Bug** | Core phases below |
| API returns 4xx/5xx, timeout, auth failure | **API/Integration** | [📘 api-debugging.md](./api-debugging.md) |
| n8n/Make/Zapier node fails, data not flowing | **Workflow Automation** | [📘 workflow-debugging.md](./workflow-debugging.md) |
| Slow response, high memory, timeouts | **Performance** | [📘 performance-debugging.md](./performance-debugging.md) |
| Works locally, fails in production/CI | **Environment** | [📘 environment-debugging.md](./environment-debugging.md) |
| Know the error code, need quick answer | **Quick Lookup** | [📘 error-patterns.md](./error-patterns.md) |

**Load the relevant reference file alongside these core phases.**
Multiple types? Start with the reference matching the first visible symptom.

---

## Phase 1: Root Cause Investigation

**BEFORE attempting ANY fix:**

### 1.1 — Read the Error (Actually Read It)

- Read the ENTIRE error message, not just the first line
- Read the FULL stack trace — note file paths, line numbers, function names
- Read warnings too — they often reveal the real cause upstream
- Copy the exact error text — you'll need it for searching

**Don't skip past errors. They usually contain the answer.**

### 1.2 — Reproduce Consistently

- Can you trigger it reliably? What are the exact steps?
- If intermittent → note frequency, timing, conditions
- If not reproducible → gather more data, **do not guess**
- Simplify: strip away everything unrelated until you have the minimal reproduction

### 1.3 — Check What Changed

- `git diff` and recent commits — what touched this area?
- New dependencies, version bumps, config changes?
- Environment changes (new deploy, env vars, DNS, certs)?
- Did someone else push changes? Check the timeline.

### 1.4 — Trace Data Flow at Boundaries

**For ANY multi-component system** (API → service → DB, webhook → n8n → Supabase, etc.):

```
For EACH component boundary:
  1. Log/inspect what data ENTERS the component
  2. Log/inspect what data EXITS the component
  3. Verify config/env propagation at each layer
  4. Check data types and shapes at each handoff

Run once → gather evidence → identify WHERE it breaks
THEN investigate that specific component
```

This is the single most powerful debugging technique. Most bugs live at boundaries.

### 1.5 — Trace Backward from Symptom

**If the bug spans multiple files** and a GitNexus MCP is connected and the repo
is indexed, run `gitnexus context` on the failing symbol before tracing manually.
It maps the entire call chain (callers, callees, execution flows) in seconds —
saving minutes of grep + read cycles. Also catches duplicated code across
web/mobile that may have the same bug.

```
1. Observe the symptom — where does the error appear?
2. Find immediate cause — which code/node directly produces the error?
3. Ask "what called this?" — map the chain upward
4. Keep tracing — follow the bad data backward through the stack
5. Find original trigger — where did the problem ACTUALLY start?

FIX AT THE SOURCE, NOT AT THE SYMPTOM.
```

**Example:**
```
Symptom:  "TypeError: Cannot read property 'name' of undefined"
Layer 3:  formatUser(user) received undefined
Layer 2:  getUser(id) returned undefined instead of user object
Layer 1:  API returned 404 because ID was wrong format
ROOT:     Frontend sent UUID, backend expected integer ID
FIX:      Fix the ID format at the source, not add user?.name
```

---

## Phase 2: Pattern Analysis

### 2.1 — Find Working Examples

- Where does similar code/config work correctly in the same codebase?
- What's different between the working version and the broken one?
- Compare EVERYTHING — don't assume any difference is irrelevant

### 2.2 — Read References Completely

- If implementing a pattern, read the reference implementation FULLY
- Don't skim — partial understanding guarantees bugs
- Check version compatibility — docs for v2 won't fix v3 issues

### 2.3 — List All Differences

Write them down explicitly:
```
Working: uses async/await, has error handler, env var present
Broken:  uses .then(), no error handler, env var missing
```

---

## Phase 3: Hypothesis & Test

### 3.1 — Form ONE Hypothesis

State it clearly: **"I think [X] is the root cause because [evidence Y]."**

Write it down. Be specific.

- ❌ "Something's wrong with the API"
- ✅ "The auth token expires after 1 hour but the cron runs every 2 hours, causing 401s after the first successful run"

### 3.2 — Test Minimally

- Make the **smallest possible change** to test the hypothesis
- Change ONE variable at a time
- Don't bundle multiple fixes

### 3.3 — Evaluate

- **Confirmed?** → Proceed to Phase 4
- **Rejected?** → Form a NEW hypothesis with the new evidence
- **DON'T** stack more fixes on top of a failed attempt

---

## Phase 4: Fix & Verify

### 4.1 — Create a Failing Test (when a test harness exists)

Before writing the fix:
- Write the simplest test/check that reproduces the bug
- Verify it fails (proves the bug exists)
- This becomes your proof the fix works

### 4.2 — Implement a Single Fix

- Fix the ROOT CAUSE identified in Phase 1
- **ONE change at a time** — no "while I'm here" improvements
- No bundled refactoring

### 4.3 — Verify Thoroughly

```
Verification Checklist:
- [ ] The failing test now passes
- [ ] No other tests/behaviors broken (regression check)
- [ ] The original symptom is gone
- [ ] Edge cases considered (empty input, null, timeout, large data)
- [ ] Fix works in the target environment (not just locally)
```

### 4.4 — Safe Rollback Discipline

**Before applying ANY fix in production:**
- Know exactly how to undo it (revert commit, restore backup, toggle flag)
- If the fix makes things worse → rollback IMMEDIATELY, don't patch the patch
- Document what you changed and what the rollback path is

### 4.5 — Escalation: When 2 Fixes Fail

If you've tried 2 fixes and neither resolved it:

**STOP. This is not a bug — this is an architecture problem.**

- Each fix revealing new problems in different places = wrong architecture
- Fixes requiring "massive refactoring" = wrong pattern
- Each fix creating new symptoms elsewhere = systemic issue

**Question fundamentals:**
- Is this pattern/approach fundamentally sound?
- Are we continuing through sheer inertia?
- Should we redesign the component rather than keep patching?

**Stop and re-plan before attempting fix #3.**

---

## Red Flags — STOP and Return to Phase 1

If you catch yourself thinking:

- "Quick fix now, investigate later"
- "Just try changing X and see what happens"
- "Add multiple changes, then test"
- "Skip the test, I'll verify manually"
- "It's probably X, let me fix that"
- "I don't fully understand but this might work"
- "Here are the main problems: [lists fixes without investigation]"
- "One more fix attempt" (when 2+ already failed)

**ALL of these mean: STOP. You're guessing. Return to Phase 1.**

---

## Common Rationalizations (Don't Fall for These)

| Excuse | Reality |
|--------|---------|
| "It's simple, don't need process" | Simple bugs have root causes too. Process is fast for simple bugs. |
| "No time, it's an emergency" | Systematic debugging is FASTER than guess-and-check thrashing. |
| "Just try this first" | First fix sets the pattern. Do it right from the start. |
| "I'll write the test after" | Untested fixes don't stick. Test first proves the fix. |
| "Multiple fixes at once saves time" | Can't isolate what worked. Creates new bugs. |
| "I see the problem" | Seeing symptoms ≠ understanding root cause. |

---

## Quick Reference

| Phase | Key Activities | Done When |
|-------|---------------|-----------|
| **0. Classify** | Identify problem type, load reference | Know which domain |
| **1. Investigate** | Read errors, reproduce, trace data flow | Understand WHAT and WHY |
| **2. Analyze** | Find working examples, list differences | Know what's different |
| **3. Hypothesize** | Single theory, minimal test | Confirmed or new theory |
| **4. Fix & Verify** | Failing test → single fix → verify → rollback plan | Bug resolved, tests pass |

---

## Reference Files — Load as Needed

- [📘 API & Integration Debugging](./api-debugging.md) — HTTP errors, auth, rate limits, webhooks, payload mismatches, timeout chains
- [📘 Workflow Automation Debugging](./workflow-debugging.md) — n8n, Make, Zapier node failures, expression errors, data mapping, trigger issues
- [📘 Performance Debugging](./performance-debugging.md) — Slow queries, memory leaks, timeout cascades, N+1 problems, profiling methodology
- [📘 Environment Debugging](./environment-debugging.md) — "Works locally fails in prod", env vars, Docker, DNS, SSL, CI/CD, deployment mismatches
- [📘 Error Pattern Quick Reference](./error-patterns.md) — Common error signatures decoded: what they mean, likely cause, immediate action

---
name: robust-fix
description: >
  End-to-end production-grade fix pipeline: analyze issue (screenshots, error logs, tester
  reports), assess blast radius, create a proper fix plan, execute fixes systematically,
  then harden what the fix touched for production (localized text, loading states, error
  handling, toasts, RLS, mobile responsiveness). Use this skill EVERY TIME someone says
  "make a proper plan and fix everything in a robust production ready way", "robust fix",
  "fix everything properly", "production ready fix", "proper plan and fix", "fix for good",
  "fix in a robust way", or any combination of "plan" + "fix" + "robust/production ready".
  Also triggers on "my tester sent this" + error/screenshot, or when multiple related issues
  need a unified fix strategy. This is the heavyweight fix skill — use superfix for quick
  single-bug debugging, use /robust-fix when the goal is production-grade resolution.
---

# Robust Fix — Production-Grade Fix Pipeline

Your full-cycle fix methodology. Not just debugging — a complete pipeline from
"something's broken" to "hardened, verified, production-ready."

```
ANALYZE → BLAST RADIUS → PLAN → FIX → HARDEN → VERIFY
```

---

## When to Use This vs superfix

| Situation | Use |
|-----------|-----|
| Single error, clear stack trace | `superfix` |
| "Fix everything in a robust production ready way" | **`/robust-fix`** |
| Tester screenshot + written description | **`/robust-fix`** |
| Multiple related issues to fix at once | **`/robust-fix`** |
| Need a plan before touching code | **`/robust-fix`** |
| Post-fix production hardening needed | **`/robust-fix`** |

---

## Phase 1: Analyze the Problem

### 1.1 — Gather All Evidence

Collect everything available before touching code:

- **Screenshots** — examine every pixel: error messages, UI state, browser console, network tab
- **Tester reports** — if written in a language other than your default, translate; extract exact reproduction steps
- **Error logs** — full stack trace, Supabase logs, deploy logs (Netlify/Vercel/etc.), edge function logs
- **Ticket/issue context** — ticket IDs, Slack threads

```
If evidence is insufficient, ASK:
- "Can you share the browser console?"
- "What were the exact steps to reproduce?"
- "Which user account / project was this on?"

DO NOT GUESS. Get the data.
```

### 1.2 — Root Cause Investigation

Diagnose with the `superfix` skill — root cause before any fix.

**Output:** A clear root cause statement:
> "The error occurs because [X] which causes [Y] at [file:line]."

---

## Phase 2: Blast Radius (Impact Analysis)

**BEFORE writing any fix code**, assess what will break.

### 2.1 — Identify Affected Symbols

From the root cause, list every function/hook/component/type that will need to change.

### 2.2 — Run Impact Analysis

**If a GitNexus MCP is connected and the repo is indexed, default to it** for
structural questions. It finds what grep misses:
dead code (zero callers), unported fixes across web/mobile, cosmetic-only
UI toggles, cross-boundary impacts through barrel re-exports.

```
gitnexus `query`   — find execution flows related to the bug area
gitnexus `context` — 360-degree view of a symbol (callers, callees, processes)
gitnexus `impact`  — blast radius: what breaks if you change this symbol
```

When to use which tool:

| Question | Tool |
|----------|------|
| "What depends on this function?" | `gitnexus impact` |
| "What does this component call?" | `gitnexus context` |
| "How does feature X work end-to-end?" | `gitnexus query` |
| "Find a specific string/import" | `Grep` |
| "Read this one file" | `Read` |
| "What changed recently?" | `git log` |

**Otherwise use Grep** — also when the query is purely textual (find a string
literal, check an env var):
```
Grep for imports/usages across the repo
Check shared-package cross-boundary impacts
Check the consumer count of changed hooks
```

### 2.3 — Flag Cross-Boundary Risks

Take the actual paths and boundaries per the project's CLAUDE.md.

| Boundary | Check |
|----------|-------|
| Shared package -> each app | Type/validator changes, shared code breaking an app |
| Hooks -> components | Hook signature changes |
| `supabase/` -> every client | Schema/RLS/edge function changes |
| i18n message keys | Every locale file, per the project's CLAUDE.md |

### 2.4 — Risk Assessment

```
RISK: LOW / MEDIUM / HIGH / CRITICAL

Direct dependents (will break):     [list]
Indirect dependents (may break):    [list]
Cross-boundary impacts:             [list]
```

---

## Phase 3: Create the Fix Plan

Multi-file (3+ files) or architectural fix → present a concise, numbered plan to the
user BEFORE executing (plan mode). A clear single bug needs no plan — go to Phase 4.

### Plan Format

```markdown
## Fix Plan: [Issue Title]

**Root cause:** [one sentence]
**Blast radius:** [LOW/MED/HIGH] — [N] files affected
**Approach:** [one sentence strategy]

### Changes
1. [file:line] — what and why
2. [file:line] — what and why
3. ...

### Production Hardening (Phase 5)
- [ ] Localized text verified (all user-facing strings via i18n)
- [ ] Loading states added
- [ ] Error handling + toasts
- [ ] Mobile responsive
- [ ] RLS policies checked (if DB changes)

### Risks
- [any risks or things to watch]
```

**Wait for user confirmation before proceeding** (unless the user already said
"fix everything" — their signature phrase IS the confirmation).

---

## Phase 4: Execute Fixes

### 4.1 — Fix Systematically

- **One logical change at a time** — don't bundle unrelated changes
- **Fix at the ROOT CAUSE** — not at the symptom
- Use parallel agents for independent fixes when multiple files need changes
- Follow existing codebase patterns — don't invent new ones

### 4.2 — If Multiple Issues

When fixing multiple related issues:
1. Order by dependency (fix blockers first)
2. Verify each fix independently before moving to the next

### 4.3 — Escalation

If fix #2 fails → STOP. Reassess whether this is an architecture problem,
not a bug. Re-plan before attempting fix #3.

---

## Phase 5: Production Hardening

After the fix works, harden only what the fix touched. Run through this checklist for every changed component:

### 5.1 — Localized Text
```
- [ ] All user-facing text uses the project's i18n hook (e.g., useTranslations('namespace'))
- [ ] Keys exist in every locale file the project ships
- [ ] Default locale reads naturally
- [ ] No hardcoded strings in components
```

### 5.2 — Loading States
```
- [ ] disabled={isPending} on action buttons
- [ ] Spinner + localized text during loading
- [ ] Skeleton/placeholder for data loading
- [ ] isLoading AND isError checked for TanStack queries
```

### 5.3 — Error Handling
```
- [ ] catch (error: unknown) + instanceof Error
- [ ] Toast on every action: success, error, warning (localized)
- [ ] Graceful fallback — never blank screen on error
- [ ] Error boundaries for component-level failures
```

### 5.4 — Mobile Responsiveness
```
- [ ] Mobile-first classes: p-3 lg:p-6, text-xs lg:text-sm
- [ ] Touch targets >= 44px
- [ ] No horizontal scroll on mobile
- [ ] Tested at 375px width
```

### 5.5 — Data Integrity (if DB changes)
```
- [ ] RLS policies cover new/changed tables
- [ ] Tenancy helper used correctly, per the project's CLAUDE.md
- [ ] Migrations are idempotent
- [ ] Types regenerated (command per the project's CLAUDE.md)
```

### 5.6 — Security
```
- [ ] No console.log with sensitive data left in
- [ ] No .env values exposed to client
- [ ] Input validation on user-facing inputs
- [ ] SQL injection safe (parameterized queries)
```

---

## Phase 6: Verify

### 6.1 — Type Check + Build
Run the checks per the project's CLAUDE.md (type-check, build, …) and report each as
passed, failed or skipped. Type-check and build MUST pass. No exceptions.

### 6.2 — Functional Verification
- Reproduce the original bug — confirm it's fixed
- Test the happy path AND edge cases
- If UI change: check at multiple viewport sizes
- If data change: verify Supabase data is correct

### 6.3 — Regression Check
- Test related features that share the same code path
- Check blast radius dependents still work
- Run any existing tests

### 6.4 — Report Results
```
## Fix Complete

**Issue:** [what was broken]
**Root cause:** [why it broke]
**Fix:** [what was changed, file:line refs]
**Blast radius:** [what was checked]
**Hardening:** [what was verified]
**Checks:** [each passed / failed / skipped]
**Status:** Ready to ship
```

---

## Phase 7: Auto-Lessons

If the bug was non-obvious, append one line to `tasks/lessons.md` — grep first and
skip it if an equivalent line exists:

```
{YYYY-MM-DD} | {root cause: what broke and why} | {prevention: how to avoid next time}
```

---

## Quick Reference

| Phase | What | Done When |
|-------|------|-----------|
| 1. Analyze | Gather evidence, find root cause | Clear root cause statement |
| 2. Blast Radius | Impact analysis via GitNexus/grep | Risk level + affected files known |
| 3. Plan | Present fix plan to user (multi-file/architectural only) | Plan confirmed (or "fix everything" = auto-confirm) |
| 4. Fix | Execute changes systematically | Code changes complete |
| 5. Harden | i18n, loading, errors, mobile, RLS — for what the fix touched | Relevant checklist items pass |
| 6. Verify | Type-check, build, functional test | Build passes, bug gone, no regressions |
| 7. Lessons | Append to lessons.md (non-obvious bugs) | Lesson recorded, or skipped as a duplicate |

---

## Rules

- **NEVER skip Phase 2 (blast radius)** — knowing impact is what makes this "robust"
- **Harden only what the fix touched (Phase 5)** — this is what makes it "production ready"
- **Use parallel agents** for independent fixes — the user expects speed
- **If the user sends a screenshot** — analyze it thoroughly, don't skim
- **Non-English tester reports** — translate and extract steps before debugging
- **"Fix for good"** means fix the root cause + harden so it can't recur

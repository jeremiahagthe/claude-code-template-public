---
name: robust-fix
description: >
  Plans and executes a production-grade fix: gathers evidence (screenshots, error logs, tester
  reports), finds the root cause, maps the blast radius, presents a fix plan, fixes, then
  hardens what the fix touched (localized text, loading states, error handling and toasts, RLS,
  mobile layout) and verifies. Use when someone asks for a robust or production-ready fix —
  "robust fix", "fix everything properly", "make a proper plan and fix it", "production ready
  fix", "fix for good" — when a tester sent a screenshot or error report, or when several
  related issues need one fix strategy. Not for a single bug with a clear error or stack trace
  that needs no plan — use superfix.
---

# Robust Fix — Production-Grade Fix Pipeline

From "something's broken" to "hardened, verified, production-ready". "Fix for good" means the
root cause is fixed and the code around it is hardened so it can't recur.

```
ANALYZE → BLAST RADIUS → PLAN → FIX → HARDEN → VERIFY → LESSONS
```

- **Never skip Phase 2 (blast radius)** — knowing the impact is what makes the fix robust.
- **Harden only what the fix touched (Phase 5)** — that is what makes it production-ready.
- Project specifics — paths, i18n hook, locales, tenancy helper, type-generation command, the
  checks that define "done" — come from the project's CLAUDE.md. Examples below are defaults.

## Phase 1: Analyze

### 1.1 Gather all evidence before touching code

- **Screenshots** — read every detail: error text, UI state, browser console, network tab.
  Don't skim.
- **Tester reports** — in another language → translate first, then extract the exact
  reproduction steps.
- **Error logs** — full stack trace, database logs, deploy logs (Vercel, Netlify, …), edge
  function logs.
- **Ticket context** — ticket IDs, Slack threads.

Not enough evidence → ask for it ("Can you share the browser console?", "What were the exact
steps?", "Which account or project was this on?"). Don't guess.

### 1.2 Find the root cause

Invoke the superfix skill and follow its Phases 1–3 (investigate, pattern analysis,
hypothesis). Stop there — Phases 2–6 here replace its fix phase. Output one statement per issue:

> "The error occurs because [X], which causes [Y] at [file:line]."

## Phase 2: Blast radius — before writing any fix

1. **List every symbol the fix will change** — functions, hooks, components, types.
2. **Find their dependents.** If a GitNexus MCP is connected and the repo is indexed, use it for
   structural questions — it finds what grep misses: dead code with zero callers, fixes not
   ported between web and mobile, UI toggles that change nothing, impact through barrel
   re-exports.

   | Question | Tool |
   |----------|------|
   | What breaks if I change this symbol? | GitNexus `impact` |
   | What calls it, and what does it call? | GitNexus `context` |
   | How does feature X work end to end? | GitNexus `query` |
   | Where is this string, import or env var? | Grep |
   | What changed here recently? | `git log` |

   Without GitNexus, Grep for imports and usages across the repo, including shared packages,
   and count the consumers of every changed hook.
3. **Check the cross-boundary risks** the project's CLAUDE.md names:

   | Boundary | Check |
   |----------|-------|
   | Shared package → each app | Type or validator changes breaking an app |
   | Hooks → components | Hook signature changes |
   | `supabase/` → every client | Schema, RLS and edge function changes |
   | i18n message keys | Every locale file the project ships |

4. **Write the risk assessment:**

   ```
   RISK: LOW / MEDIUM / HIGH / CRITICAL
   Direct dependents (will break):   [list]
   Indirect dependents (may break):  [list]
   Cross-boundary impacts:           [list]
   ```

## Phase 3: Fix plan

A fix touching 3+ files or the architecture → present this plan BEFORE executing (plan mode).
A clear single bug needs no plan — go to Phase 4.

```markdown
## Fix Plan: [Issue Title]

**Root cause:** [one sentence]
**Blast radius:** [LOW/MED/HIGH] — [N] files affected
**Approach:** [one sentence strategy]

### Changes
1. [file:line] — what and why
2. [file:line] — what and why

### Production hardening (Phase 5)
- [ ] Localized text (all user-facing strings via i18n)
- [ ] Loading states
- [ ] Error handling + toasts
- [ ] Mobile responsive
- [ ] RLS policies checked (if DB changes)

### Risks
- [anything to watch]
```

Wait for the user's confirmation — unless the request already said to fix everything; that
counts as the confirmation.

## Phase 4: Fix

- **One logical change at a time**, at the root cause, not the symptom.
- **Follow existing codebase patterns** — don't invent new ones.
- **Several related issues** → order by dependency (blockers first) and verify each fix before
  starting the next.
- **Independent fixes in different files** → do them in sequence, or as parallel agents when each is sizeable.
- **Fix #2 fails** → STOP. Reassess whether this is an architecture problem, not a bug, and
  re-plan before fix #3.

## Phase 5: Production hardening

After the fix works, run these checklists for every component the fix changed — nothing else.

**Localized text**
```
- [ ] All user-facing text goes through the project's i18n hook (e.g. useTranslations('namespace'))
- [ ] Keys exist in every locale file the project ships
- [ ] The default locale reads naturally
- [ ] No hardcoded strings in components
```

**Loading states**
```
- [ ] disabled={isPending} on action buttons
- [ ] Spinner + localized text while loading
- [ ] Skeleton or placeholder while data loads
- [ ] Data queries handle both isLoading and isError (e.g. TanStack Query)
```

**Error handling**
```
- [ ] catch (error: unknown) + instanceof Error
- [ ] A localized toast on every action: success, error, warning
- [ ] Graceful fallback — never a blank screen on error
- [ ] Error boundaries for component-level failures
```

**Mobile**
```
- [ ] Mobile-first classes (e.g. p-3 lg:p-6, text-xs lg:text-sm)
- [ ] Touch targets ≥ 44px
- [ ] No horizontal scroll on mobile
- [ ] Checked at 375px width
```

**Data integrity (if the database changed)**
```
- [ ] RLS policies cover new and changed tables
- [ ] Tenancy helper used as the project's CLAUDE.md describes
- [ ] Migrations are idempotent
- [ ] Types regenerated (command per the project's CLAUDE.md)
```

**Security**
```
- [ ] No console.log of sensitive data left in
- [ ] No .env values exposed to the client
- [ ] Input validation on user-facing inputs
- [ ] Parameterized queries — no SQL built from strings
```

## Phase 6: Verify

1. **Run the checks** the project's CLAUDE.md lists (type-check, lint, test, build, …). Any
   failure → fix it and rerun all of them. Type-check and build have to pass before the fix counts as done.
2. **Reproduce the original bug** and confirm it's gone. Test the happy path and edge cases. UI
   change → check several viewport widths. Data change → check the rows in the database.
3. **Regression check** — features that share the code path, the dependents from Phase 2, and
   the existing tests.
4. **Report:**

   ```
   ## Fix Complete

   **Issue:** [what was broken]
   **Root cause:** [why it broke]
   **Fix:** [what changed, file:line refs]
   **Blast radius:** [what was checked]
   **Hardening:** [what was verified]
   **Checks:** [each: passed / failed / skipped]
   **Status:** Ready to ship
   ```

## Phase 7: Lessons

If the bug was non-obvious, append one line to `tasks/lessons.md` — grep it first and skip if an
equivalent line exists:

```
YYYY-MM-DD | root cause: what broke and why | prevention: how to avoid it next time
```

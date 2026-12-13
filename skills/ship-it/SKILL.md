---
name: ship-it
description: >
  One-command deploy pipeline: type-check, build, commit, push DB migrations,
  deploy edge functions, and git push to main. Use when someone says "ship it",
  "deploy", "push to main", or "commit and do the pushes".
---

# Ship It — Full Deploy Pipeline

Execute the complete ship pipeline in order. Stop on any failure.

## Pipeline

### Step 1: Pre-flight checks
```bash
npm run type-check
```
If fails → fix type errors first. Do NOT proceed.

### Step 2: Build verification
```bash
npm run build
```
If fails → fix build errors first. Do NOT proceed.

### Step 3: Check what changed
Run these in parallel:
- `git branch --show-current` — if it isn't `main`, stop and ask before going further
- `git status` — see all changes
- `git diff --stat` — summary of changes
- Check if any files in `supabase/migrations/` are new/modified
- Check if any files in `supabase/functions/` are new/modified

### Step 4: Commit
- Stage specific files (never `git add .` blindly — exclude `.env`, credentials)
- Write a descriptive commit message following conventional commits:
  - `feat:` for new features
  - `fix:` for bug fixes
  - `chore:` for maintenance
  - `refactor:` for refactoring
- Include ticket number if available (e.g., `fix: TICK-031 — description`)

### Step 5: Push DB migrations (if needed)
Only if `supabase/migrations/` has new files. Dry-run first:
```bash
supabase db push --dry-run
```
Show the user the pending migrations it lists and ask for confirmation. Only on a yes:
```bash
supabase db push
```
Then regenerate types:
```bash
npm run db:generate-types
```

### Step 6: Deploy Edge Functions (if needed)
Only if `supabase/functions/` has new/modified files. This deploys to production:
list the functions and confirm with the user first.
```bash
supabase functions deploy {function-name}
```
Deploy each changed function individually.

### Step 7: Push
```bash
git push origin HEAD
```
On `main` this pushes main; any other branch was confirmed in Step 3.

### Step 8: Verify
- Confirm git push succeeded
- If DB was pushed, verify with `supabase migration list` or the project's own `supabase` MCP
- Report what was shipped: files changed, migrations applied, functions deployed

## Rules

- **NEVER skip type-check or build** — these are non-negotiable gates
- **NEVER commit .env files or secrets** — warn if detected in staged files
- **Ask before force-push** — never force-push without explicit confirmation
- **Report the commit hash** when done so the user can reference it
- If the user just says "commit" without "push", only do steps 1-4
- "Commit and push" means git only: steps 1-4 and 7 — no DB push, no function deploys
- If the user says "push to main", do all steps
- Always show what you're about to commit before committing (summary of changes)

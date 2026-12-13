---
name: ship-it
description: >
  Ships the current branch in one command: runs the project's checks, commits, applies pending
  Supabase migrations, deploys changed edge functions and pushes to the remote.
disable-model-invocation: true
argument-hint: "[commit | git]"
---

# Ship It — Deploy Pipeline

Run the steps in order. Stop at the first failure, report it, and go no further. If the user
declines a confirmation, stop there too: deploy nothing more, don't push, and report that the
commit is local only.
Never force-push without the user's explicit confirmation. Never commit `.env` files or secrets.

## Scope

Pick the steps from the arguments: $ARGUMENTS

| Arguments | Steps |
|-----------|-------|
| `commit` | 1–4 (commit only, no push) |
| `git` | 1–4, 7, 8 (commit and push; no migrations, no function deploys) |
| none | 1–8 |

## 1. Branch and remote

Run `git branch --show-current`, `git fetch origin` and `git status -sb`.

- Not on `main` → stop and ask before going further.
- Behind or diverged from the remote branch → stop and tell the user. Don't rebase or merge
  unasked: migrations applied now would land before a push that then gets rejected.

## 2. Checks

Run the checks on the "Done =" line of the project's CLAUDE.md (type-check, lint, test,
build, …). No such line → run the `type-check` and `build` scripts from `package.json`. Any
failure → fix it, then rerun every check. Never skip type-check or build.

## 3. Review what changed

Run in parallel: `git status`, `git diff --stat`, and
`git diff --name-only origin/[branch] -- supabase/` (unpushed commits count too; `git status`
shows new untracked files). Show the user a short summary of what will be committed.

## 4. Commit

- Stage files by name — never `git add .` or `git add -A`. Leave out `.env*`, credentials and
  keys; if one is already staged, unstage it and warn the user.
- Conventional commit message: `feat:`, `fix:`, `chore:`, `refactor:`. Include a ticket ID if
  there is one, e.g. `fix: TICK-031 — description`.

## 5. Database migrations (only if step 3 showed changes under `supabase/migrations/`)

On Supabase CLI v3, `db push` and `migration list` target the **local** database by default;
`--remote` targets the linked project. On CLI v2 (check `supabase --version`), use `--linked`
wherever this skill says `--remote`.

1. Preview: `supabase db push --remote --dry-run`. It lists every pending migration, including
   ones committed earlier; nothing pending → skip to step 6.
2. Read the pending migration files. Show the user the list, name any destructive statement
   (`DROP`, `TRUNCATE`, `DELETE`, column type changes), and ask for confirmation.
3. Only after a yes in chat: `supabase db push --remote --yes`. The CLI's own prompt can't be
   answered from an agent run; the user's yes is the confirmation.
4. Regenerate the database types with the project's command (per its CLAUDE.md). If they
   changed, rerun type-check, then commit them: `chore: regenerate database types`.

## 6. Edge functions (only if step 3 showed changes under `supabase/functions/`)

This deploys straight to production. List the functions to deploy and confirm with the user
first. A change under `supabase/functions/_shared/` counts as a change to every function that
imports it. Then:

```bash
supabase functions deploy [function-name] [function-name …]
```

## 7. Push

Show what will go out with `git log --oneline origin/[branch]..HEAD`, then run:

```bash
git push origin HEAD
```

Rejected → stop and report. Don't force-push unless the user explicitly asks for it.

## 8. Verify and report

- `git status -sb` shows the branch is no longer ahead of the remote.
- Migrations applied → `supabase migration list --remote` (v2: `--linked`) shows them under
  Remote, or check with the project's Supabase MCP.
- Report: commit hash(es), files changed, migrations applied, functions deployed, and each check
  as passed, failed or skipped.

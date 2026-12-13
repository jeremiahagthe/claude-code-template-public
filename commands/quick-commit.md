---
description: Stage the relevant changes and commit them with a message that explains why. Never pushes.
disable-model-invocation: true
allowed-tools: Bash(git status *) Bash(git diff *) Bash(git add *) Bash(git commit *) Bash(git log *)
---

Commit the current changes. Do not push.

1. Run `git status` and `git diff` (plus `git diff --staged` if something is already staged) to see what changed.
2. Stage only the files that belong to this change, by path. Never `git add -A` or `git add .`. Never stage `.env*`, credentials, keys, `settings.local.json` or other local-only files; if one shows up as changed, leave it and tell the user.
3. If the changes are really two unrelated changes, say so and commit them separately.
4. Write the message: a short subject in the repo's existing style (check `git log --oneline -10`), then a body line on *why* if the subject doesn't already say it.
5. Commit, then show `git log --oneline -1`. If nothing was staged, say there is nothing to commit.

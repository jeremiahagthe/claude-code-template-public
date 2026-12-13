---
name: new-project
description: Sets up a new project folder from ~/claude-code-template — copies CLAUDE.md, tasks/ and a trimmed .mcp.json, and fills CLAUDE.md in for what's being built. Use when the user runs /new-project, or says they're starting a new project and want the template setup.
argument-hint: <what you're building and the stack>
---

Set up the current directory as a new project from `~/claude-code-template`.

The user's description: $ARGUMENTS
If it is empty, ask in one question what they're building and the stack, then continue.

1. If `~/claude-code-template` doesn't exist, stop and tell the user to clone the template there (README "Quick start"). Otherwise run `git -C ~/claude-code-template pull -q`; if the pull fails, say so and continue with the local copy. Read its README "New project checklist"; if it differs from these steps, follow the README.
2. Never overwrite existing files. If `CLAUDE.md`, `tasks/` or `.mcp.json` already exist here, say so and merge only what's missing.
3. Copy `CLAUDE.md`, `tasks/` and `.mcp.json` from the template. Never copy `skills/`, `commands/`, `hooks/` or `dot-claude-CLAUDE.md`, because those already live in `~/.claude`.
4. Fill in `CLAUDE.md` from the description:
   - Fill in the project table, the commands and the "Done =" line.
   - Leave `TODO` for any value you can't know yet.
   - Delete sections that don't apply.
   - Keep it under ~100 lines.
5. Trim `.mcp.json` to the servers this stack needs. List each removed server in one line, and point to `MCP_SETUP.md` for the env vars of the ones you keep.
6. Recommend plugins for this stack (for example expo, supabase, stripe) for a project `.claude/settings.json`, but don't create that file unless the user says yes.
7. If there is no git repo yet, run `git init`. Don't commit.

End with the list of files created, what still needs filling in, and the env vars to set.

---
name: new-project
description: Sets up a new project folder from ~/claude-code-template — creates the folder, copies CLAUDE.md and tasks/, fills CLAUDE.md in for what's being built, and adds an .mcp.json only when the stack needs an MCP server. Use when the user runs /new-project, or says they're starting a new project and want the template setup.
argument-hint: <what you're building and the stack>
---

Set up a new project in its own folder from `~/claude-code-template`.

The user's description: $ARGUMENTS
If it is empty, ask in one question what they're building and the stack, then continue.

1. If `~/claude-code-template` doesn't exist, stop and tell the user to clone the template there (README "Quick start"). Otherwise run `git -C ~/claude-code-template pull -q`; if the pull fails, say so and continue with the local copy. Read its README "New project checklist"; if it differs from these steps, follow the README.
2. Settle the project folder before writing anything:
   - Use the folder the user named.
   - If they named none, use the current directory only when it is empty or already holds this project's own files.
   - Otherwise (the Desktop, the home folder, a scratch workspace, another project) use `~/Desktop/<short-project-name>`.
   - Say the full path in one line and create the folder if it's missing. Do every step below in that folder, with absolute paths.
3. Never overwrite existing files. If `CLAUDE.md`, `tasks/` or `.mcp.json` already exist in the project folder, say so and merge only what's missing.
4. Copy `CLAUDE.md` and `tasks/` from the template. Never copy `skills/`, `commands/`, `hooks/` or `dot-claude-CLAUDE.md`, because those already live in `~/.claude`.
5. Fill in `CLAUDE.md` from the description:
   - Fill in the project table, the commands and the "Done =" line.
   - Leave `TODO` for any value you can't know yet.
   - Delete sections that don't apply.
   - Keep it under ~100 lines.
6. Clear the placeholders from the `tasks/` files you just copied, and keep the format line at the top of `changelog.md` and `lessons.md`:
   - `todo.md`: replace the `[Task …]` and `[Backlog item …]` lines with the first real tasks: what the description asks for, plus the `TODO`s you left in `CLAUDE.md`. Don't invent features; leave a section empty if nothing belongs in it.
   - `changelog.md`: put today's date on the "Project initialized" line.
   - `lessons.md`: delete the example row, and every gotcha section for technology this stack doesn't use. Shorten the heading above them to "Known gotchas", or delete it if no section is left.
7. Start with no MCP servers. Add one only when the stack can't do without it (for example `supabase` for a Supabase project): create `.mcp.json` with just that server's entry, copied unchanged from the template's `.mcp.json` so the version pin and `${ENV_VAR}` placeholders stay. For `supabase`, also add `--project-ref=<ref>` to its `args`: without it the server can reach every project the token can. If the ref isn't known yet, don't add the server; leave a `TODO` in `CLAUDE.md`. If none is needed, create no `.mcp.json`. Say in one line which servers you added, or that you added none, and point to `~/claude-code-template/MCP_SETUP.md` for their env vars.
8. Recommend plugins for this stack (for example expo, supabase, stripe) for a project `.claude/settings.json`, but don't create that file unless the user says yes.
9. If the project folder isn't in a git repo yet, run `git init` there. Don't commit.

End with the project folder's path, the list of files created, what still needs filling in, and any env vars to set.

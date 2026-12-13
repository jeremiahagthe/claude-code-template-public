# Custom commands

Files in `~/.claude/commands/` (personal) or `.claude/commands/` (project) become `/name` commands. This template ships three:

| Command | Purpose |
|-|-|
| `/handoff` | Write `tasks/handoff.md`: a paste-ready continuation prompt for a fresh session |
| `/tokens` | Print exact context usage, threshold and headroom (runs `~/.claude/hooks/context-tokens.js --report`) |
| `/quick-commit` | Stage the relevant files and commit with a "why" message — never pushes |

This file lives in `docs/`, not `commands/`: every `.md` file in a commands folder becomes a command.

## Context-rot toolkit

`/tokens` + `/handoff` + an optional Stop hook (`node ~/.claude/hooks/context-tokens.js --hook`) that sends one OS notification when context usage crosses `CLAUDE_TOKENS_THRESHOLD` (default 200000). The hook is declared in this template's `settings.json`; to get it in every project, copy that `Stop` block into `~/.claude/settings.json`.

Install: copy `commands/*.md` to `~/.claude/commands/` and `hooks/context-tokens.js` to `~/.claude/hooks/`.

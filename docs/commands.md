# Custom commands

Files in `~/.claude/commands/` (personal) or `.claude/commands/` (project) become `/name` commands. This template ships three:

| Command | Purpose |
|-|-|
| `/handoff` | Write `tasks/handoff.md`: a paste-ready continuation prompt for a fresh session |
| `/tokens` | Print exact context usage, threshold and headroom (runs `~/.claude/hooks/context-tokens.js --report`) |
| `/quick-commit` | Stage the relevant files and commit with a "why" message — never pushes; runs only when you type it |

This file lives in `docs/`, not `commands/`: every `.md` file in a commands folder becomes a command.

## Context-rot toolkit

- Claude Code's built-in `/context` shows what fills the window.
- `/tokens` adds your threshold and the headroom left.
- `/handoff` writes the continuation prompt when it's time to restart.
- An optional Stop hook (`node ~/.claude/hooks/context-tokens.js --hook`) sends one OS notification per session when usage crosses `CLAUDE_TOKENS_THRESHOLD` (default 200000). It's declared in this template's `settings.json`; to get it in every project, copy that `Stop` block into `~/.claude/settings.json`. Set `CLAUDE_CONTEXT_WINDOW` to your model's window so the percentages are right.

Install: copy `commands/*.md` to `~/.claude/commands/` and `hooks/context-tokens.js` to `~/.claude/hooks/`.

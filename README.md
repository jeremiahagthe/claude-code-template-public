# claude-code-template

Starter setup for new projects using Claude Code: a small global rule file, a project CLAUDE.md skeleton, 23 skills, 3 commands, a context-usage hook, and pinned MCP servers.

## What's included

- **`dot-claude-CLAUDE.md`** — the global rules. Copy to `~/.claude/CLAUDE.md` (one time). It holds only rules that change Claude's default behavior: planning, scope, fail-loud code, irreversible-operation guards, dependency policy, verification, web-page reading, big-job fan-out, project memory.
- **`CLAUDE.md`** — project skeleton: project table, commands with one "Done =" definition, conventions, database, gotchas, a 5-line "Now", pointers. Fill it in; keep it under ~100 lines.
- **`skills/`** — 23 skills (below). This folder is the source for `~/.claude/skills/`; change skills here and copy them over, or the old version comes back on the next install.
- **`commands/`** — `/handoff`, `/tokens`, `/quick-commit` (see `docs/commands.md`).
- **`scripts/lint-skills.py`** — checks every skill against the Agent Skills spec (see "Checking skills" below).
- **`hooks/context-tokens.js`** — context-usage report for `/tokens` and an optional Stop-hook notification.
- **`settings.json`** — the Stop hook plus `frontend-design`; enable other plugins (expo, stripe, supabase…) per project. Merge into `~/.claude/settings.json` or a project's `.claude/settings.json`.
- **`.mcp.json`** — 11 MCP servers, npm packages pinned to exact versions, credentials from `${ENV_VAR}` placeholders. See `MCP_SETUP.md`.
- **`CLAUDE.local.md.example`** — personal overrides (copy to `CLAUDE.local.md`, keep it gitignored).
- **`tasks/`** — `lessons.md`, `todo.md`, `changelog.md`.

## New project checklist

Skills, commands, hooks and the global rules already live in `~/.claude` — never copy them into a project. A new project gets its own folder and pulls only:

1. `CLAUDE.md` — fill in the table, commands and "Done ="; delete sections that don't apply.
2. `tasks/` — `lessons.md`, `todo.md`, `changelog.md`; replace the placeholders and delete gotchas for technology the project doesn't use.
3. `.mcp.json` — only if the project needs an MCP server: start with none and copy in just the entries it uses (each costs context every session).
4. Optional: `.claude/settings.json` with project-specific plugins; `CLAUDE.local.md.example`.

## Quick start (new machine)

1. Clone this repo to `~/claude-code-template` — the `/new-project` skill copies from there. (Or click **"Use this template"** and clone your copy to that path.)
2. Fill in `CLAUDE.md`. Delete sections that don't apply.
3. Copy `dot-claude-CLAUDE.md` → `~/.claude/CLAUDE.md` *(one time)*.
4. Copy `skills/*` → `~/.claude/skills/`, `commands/*` → `~/.claude/commands/`, `hooks/context-tokens.js` → `~/.claude/hooks/` *(one time)*.
5. Merge `settings.json` into `~/.claude/settings.json` or the project's `.claude/settings.json`.
6. Set the env vars from `MCP_SETUP.md` for the MCP servers you keep; delete the ones you don't use from `.mcp.json`.

## How Claude Code loads instructions (why the template looks like this)

- `~/.claude/CLAUDE.md` loads in every session; a project's `CLAUDE.md` loads in that project. Everything in them is read every session, so keep them short and free of history — history goes to `tasks/changelog.md`.
- Files in `.claude/rules/` load **every session** unless their frontmatter has a `paths:` list. `globs:`, `alwaysApply:` and `description:` are ignored. This template ships no rules; if you add one, scope it:
  ```yaml
  ---
  paths:
    - "src/**/*.ts"
  ---
  ```
- `AGENTS.md` is read only when a project has no `CLAUDE.md`; otherwise import it with `@AGENTS.md`.
- Skills show their descriptions in a listing with a size budget; too many skills and some are listed by name only, which Claude can't pick from. Keep the set small and move project-specific skills into that project's `.claude/skills/`.

## Skills (23)

| Category | Skills |
|----------|--------|
| **Debug & ship** | `new-project`, `superfix`, `robust-fix`, `ship-it`, `autoresearch`, `mcp-server-builder` |
| **Design & frontend** | `ui-designer`, `app-onboarding-questionnaire`, `vercel-composition-patterns`, `vercel-react-native-skills` |
| **Mobile** | `expo-troubleshoot` |
| **Database** | `rls-policy-generator` (Supabase migrations + RLS) |
| **Business, SEO & outreach** | `pseo-audit`, `cold-email-campaign`, `stripe-dispute-evidence` |
| **Media** | `image-gen`, `slidegen`, `slideshow-pipeline`, `video-edit`, `video-analyze`, `video-animate`, `video-ad`, `video-finalize` (shared settings: `skills/video-config.json`) |

`ship-it` runs only when you type `/ship-it`, because it pushes and deploys. The skills that spend money preview first: `image-gen` spends only with `--apply` (needs `KIE_API_KEY` in `.env`), and the `slideshow-pipeline` scaffold ships with `DRY_RUN=true`.

Built-in and plugin skills (`/code-review`, `/simplify`, `/security-review`, `frontend-design:frontend-design`) come from Claude Code itself or the plugins in `settings.json`; enable others (`vercel`, `stripe`, `supabase`, …) per project.

Recommended but not bundled, because they declare no license: `web-design-guidelines` from [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) (`ui-designer` points to it) and the skills in [slavingia/skills](https://github.com/slavingia/skills) (*The Minimalist Entrepreneur*). Install them from their repos.

## Checking skills

Run `python3 scripts/lint-skills.py` (or name skills: `python3 scripts/lint-skills.py image-gen ui-designer`) before committing a skill change. It needs only Python 3 and exits non-zero on errors:

- `name` must match the folder; `description` must exist, stay under 1,024 characters, avoid `<` and `>`, and say when to use the skill
- `SKILL.md` body under 500 lines (warning past 250); reference files over 100 lines should open with a table of contents
- bundled files referenced as `${CLAUDE_SKILL_DIR}/…`, never `~/.claude/skills/…`, and every referenced file must exist
- `allowed-tools` never pre-approves unrestricted `Bash` — scope it, e.g. `Bash(ffmpeg *)`
- pointers to skills this repo doesn't ship must say "if installed"

After editing `video-edit`, `video-ad`, `video-finalize` or `video-analyze`, also run `python3 scripts/smoke-video-skills.py`; it must pass. It generates test clips and runs every ffmpeg/ffprobe command those skills document, then checks what each one produced: decoded audio and video length, streams, yuv420p H.264, pixels against a reference, loudness, tags and chapters. It also fails when a documented command has no row in its table, or a row's doc line moved: update the row with the doc. Remotion and the venv scripts (transcription, face detection) are skipped. Needs ffmpeg and ffprobe with libx264, libvpx-vp9 and libass; standard library Python only; takes two to three minutes.

Rules come from Anthropic's [skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) and the [Claude Code skills docs](https://code.claude.com/docs/en/skills).

## Commands (3)

| Command | Purpose |
|---------|---------|
| `/handoff` | Write `tasks/handoff.md`, a paste-ready continuation prompt for a fresh session |
| `/tokens` | Print exact context usage, threshold and headroom |
| `/quick-commit` | Stage the relevant files and commit with a "why" message — never pushes |

## MCP servers (11)

`supabase`, `github`, `memory`, `firecrawl`, `ios-simulator`, `react-native-expo`, `rn-debugger`, `app-store-connect`, `android-mcp`, `stripe`, `shopify-dev-mcp`. Every npm package is pinned to an exact version — bump deliberately. Details and credentials: `MCP_SETUP.md`.

## Credits

- `vercel-composition-patterns`, `vercel-react-native-skills` — from [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills); each declares `license: MIT` in its own frontmatter. © Vercel.
- `app-onboarding-questionnaire` — by Adam Lyttle, MIT (see its `LICENSE`).

## License

MIT — see `LICENSE`. Third-party skills keep their own licenses (above).

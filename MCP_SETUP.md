# MCP Setup Guide

MCP (Model Context Protocol) servers extend Claude Code with additional tools.
This project uses `.mcp.json` to configure them. Credentials are read from environment
variables — never hardcode secrets in `.mcp.json`. Delete the servers a project doesn't use.

---

## Required Environment Variables

Set these in your shell profile (`~/.zshrc` or `~/.bashrc`):

```bash
# Supabase (get from: supabase.com → Account → Access Tokens)
export SUPABASE_ACCESS_TOKEN="sbp_..."

# GitHub (get from: github.com → Settings → Developer settings → Personal access tokens)
# Sent as a Bearer token to the official GitHub remote MCP server.
export GITHUB_PERSONAL_ACCESS_TOKEN="ghp_..."

# Firecrawl (get from: firecrawl.dev → Dashboard → API Keys)
export FIRECRAWL_API_KEY="fc-..."

# Stripe (get from: dashboard.stripe.com → Developers → API keys)
export STRIPE_SECRET_KEY="sk_..."

# App Store Connect (get from: appstoreconnect.apple.com → Users → Integrations → Keys)
export APP_STORE_CONNECT_ISSUER_ID="..."
export APP_STORE_CONNECT_KEY_ID="..."
export APP_STORE_CONNECT_PRIVATE_KEY="..."
```

After editing, run: `source ~/.zshrc`

---

## MCP Servers Reference

Every npm package is pinned to an exact version (pinned 2026-09-23). `npx -y` installs without asking, so bump versions deliberately: check the changelog, maintainer count and publish date first.

| Server | Package (pinned) | Purpose |
|--------|------------------|---------|
| `gitnexus` | `gitnexus@1.6.12` | Codebase knowledge graph — impact analysis, dependency tracking (only useful once the repo is indexed) |
| `supabase` | `@supabase/mcp-server-supabase@0.13.0` | DB queries, RLS, migrations, Edge Functions |
| `github` | official remote server (`https://api.githubcopilot.com/mcp/`) | Repos, PRs, issues, code search |
| `memory` | `@modelcontextprotocol/server-memory@2026.8.31` | Persistent knowledge graph across sessions |
| `firecrawl` | `firecrawl-mcp@3.25.3` | Web crawling, content extraction |
| `ios-simulator` | `ios-simulator-mcp@2.1.0` | iOS Simulator control + screenshots |
| `react-native-expo` | `@divagnz/mcp-react-native-expo@0.0.1` | Expo/RN analysis, debugging, builds (single maintainer, last published 2025-11) |
| `rn-debugger` | `@twodoorsdev/react-native-debugger-mcp@1.0.0` | RN console logs, connected apps (single maintainer, last published 2025-03) |
| `app-store-connect` | `@justthecontent/appstore-connect-mcp-server@1.1.1` | ASC API (builds, TestFlight, releases) (single maintainer, last published 2025-07) — the `asc` CLI + its skills is the maintained alternative |
| `android-mcp` | `android-mcp@1.0.0` | Android emulator/device control (single maintainer, last published 2025-09) |
| `stripe` | `@stripe/mcp@0.3.3` | Stripe payments, customers, products |
| `shopify-dev-mcp` | `@shopify/dev-mcp@1.15.4` | Shopify docs search, GraphQL introspection (Admin/Storefront), Polaris — no credentials required |

> **Removed 2026-09-23 — package no longer on npm (HTTP 404):** `xcode-build` (`@cameroncooke/xcode-build-mcp`), `mobile-mcp` (`@mobile-next/mobile-mcp`), `expo-mcp` (`expo-mcp-server`), `metro-logs` (`@igorzheludkov/metro-logs-mcp`). Launching an unpublished name with `npx -y` would run whatever gets published under it later. Re-add only under a verified current package name, pinned.
>
> **Removed earlier (archived upstream):** `@modelcontextprotocol/server-puppeteer` (browser automation is the Playwright plugin), `@modelcontextprotocol/server-postgres` (direct SQL is covered by the `supabase` MCP).

---

## Claude Code Plugins (`settings.json`)

Plugins add skills, agents and commands. Merge `settings.json` into `~/.claude/settings.json` or a project's `.claude/settings.json`, keeping only what the project needs.

| Plugin | Purpose |
|--------|---------|
| `context7` | Up-to-date library docs |
| `frontend-design` | Production UI generation (the `frontend-design:frontend-design` skill) |
| `feature-dev` | Guided feature development |
| `code-review` | PR code review |
| `github` | GitHub issue/PR automation |
| `supabase` | Supabase-specific skills |
| `typescript-lsp` | TypeScript language server integration |
| `playwright` | Browser testing |
| `ralph-loop` | Autonomous dev loop |
| `code-simplifier` | Code simplification |
| `superpowers` | Enhanced planning, reviewing, brainstorming |
| `security-guidance` | Security best practices |
| `commit-commands` | Git commit/push/PR workflows |
| `hookify` | Create hooks to prevent unwanted behaviors |
| `claude-md-management` | CLAUDE.md audit & improvement |
| `stripe` | Stripe integration best practices |
| `expo-deployment` | Expo/EAS deployment |
| `upgrading-expo` | Expo SDK upgrades |
| `expo-app-design` | Expo UI, data fetching, Tailwind, DOM components |
| `shopify-plugin` | Shopify dev toolkit (Admin/Storefront GraphQL, Liquid, Hydrogen, Polaris, Functions, POS UI, Payments, Partner). From the `Shopify/shopify-ai-toolkit` marketplace. |

---

## Rules

This template ships no `.claude/rules/` files — the always-on rules live in `dot-claude-CLAUDE.md` (installed as `~/.claude/CLAUDE.md`). If a project needs a rule that only matters for some files, scope it with a `paths:` list; Claude Code ignores `globs:`, `alwaysApply:` and `description:`, and a rule file without `paths:` loads in every session:

```yaml
---
paths:
  - "src/**/*.ts"
  - "src/**/*.tsx"
---
```

---

## Skills (`skills/`)

25 skills; the table is in `README.md`. Copy them to `~/.claude/skills/` (global) or into one project's `.claude/skills/` when only that project uses them — every globally installed skill costs listing space in every session.

---

## GitNexus Setup (optional)

GitNexus indexes a repo into a knowledge graph. It only helps once the repo is indexed:

```bash
npx -y gitnexus@1.6.12 analyze --index-only   # from the repo root; plain `analyze` also rewrites CLAUDE.md/AGENTS.md
```

Then keep the `gitnexus` server in the project's `.mcp.json`. The template no longer ships GitNexus hooks.

---

## Agents

This template ships no custom agents. Claude Code's built-in Explore, Plan and general-purpose agents cover search, planning and delegation. If a project needs one, add `.claude/agents/<name>.md` with a lowercase-hyphen `name` and the supported frontmatter fields (`name`, `description`, `tools`, `model`, …).

---

## Global Claude Config (`~/.claude/CLAUDE.md`)

The project `CLAUDE.md` is read in addition to the global `~/.claude/CLAUDE.md`. Put rules that apply to every project in the global file (see `dot-claude-CLAUDE.md`); keep project facts in the project file.

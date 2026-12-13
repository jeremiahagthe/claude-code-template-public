---
name: slideshow-pipeline
description: Scaffolds a self-contained Node.js + BullMQ + Redis daily-cron pipeline that auto-produces 2 branded TikTok/Instagram/Facebook slideshows per day using Nano Banana 2 (Gemini 3.1 Flash via Kie.ai or Google) for all reasoning + 1 hook image per slideshow, with the remaining slides composited from a local Pinterest-sourced image library + canvas text overlays, then cross-posted via self-hosted Postiz. Trigger when the user wants to "automate slideshow posting", "build a slideshow pipeline", "daily TikTok/IG/FB automation", "Postiz cross-post slideshows", "viral slideshow daemon", "set up slideshow worker", or any combination of slideshow + automation/cron/daily/Postiz/BullMQ. Different from the `slidegen` skill — that one is one-shot in-session generation; this one scaffolds a 24/7 production daemon.
allowed-tools: Bash, Read, Write, Edit, AskUserQuestion
---

# Slideshow Pipeline Scaffolder

You scaffold a complete, production-ready Node.js project that automatically produces and cross-posts 2 branded slideshows per day to TikTok, Instagram, and Facebook via Postiz.

## Prerequisites (state them plainly before scaffolding)

- **Redis**, running locally (BullMQ queues): `brew install redis && brew services start redis`
- **Docker**, to self-host **Postiz**, and a running Postiz instance with TikTok, Instagram and Facebook connected plus an API key
- Node ≥ 20 and a Kie.ai key (`NB2_API_KEY`)
- An image library you have the rights to (see Image rights)

If the user only wants slideshows posted, not a 24/7 daemon, the **Buffer MCP** is the simpler path: no
Redis, Docker or Postiz. Make the slides with `slidegen` and post them with Buffer's `create_post`.

## Cost model

- **Hook slide (1 per slideshow)**: Nano Banana 2 image via Kie.ai: 8 credits ($0.04) at 1K, $0.06 at 2K, $0.09 at 4K (the image-gen skill's prices)
- **Slides 2–N**: pre-tagged local image library + `@napi-rs/canvas` text overlay (no per-image cost)
- **All reasoning** (topic gen, copywriting, prompt engineering, tag matching, format reverse-engineering): LLM text calls. The template's Kie text path is not a documented Kie endpoint; verify it before relying on it (comment in `src/nanoBanana2Client.js`)
- **Total per slideshow**: ≈ $0.04 for the hook image at 1K, plus the text calls

## Image rights

Pinterest pins belong to their creators; saving one doesn't license it for reposting in branded posts.
Fill `data/library/` with your own photos, images you've licensed, or images whose licence allows
commercial reuse. Reposting other people's pins risks takedowns and copyright claims against the accounts.

## Workflow when invoked

### Step 1 — Confirm scaffold target

Ask the user (use AskUserQuestion):
1. **Target directory**: where to scaffold (default: `./slideshow-pipeline`)
2. **Niche(s)**: comma-separated list (e.g. "productivity, fitness, mindset") — used to seed `data/formats/` and the library structure
3. **Brand name**: short slug used in captions/CTAs
4. **Image gen provider**: Kie.ai (default) or Google Gemini direct or Flux/Ideogram swap

If user says "just scaffold it" — use defaults: `./slideshow-pipeline`, niche "productivity", brand "MyBrand", provider Kie.ai.

### Step 2 — Verify parent dir

```bash
ls -la "${TARGET_DIR%/*}" 2>/dev/null || echo "PARENT_MISSING"
```

If parent missing, ask whether to create it.

### Step 3 — Copy template

The skill ships with a complete template at `<this-skill>/template/`. Copy it to the target dir:

```bash
cp -R "<skill-path>/template/." "$TARGET_DIR/"
```

The skill path can be resolved as the directory of this SKILL.md file. In Claude Code, use:
```bash
SKILL_DIR="$HOME/.claude/skills/slideshow-pipeline"
cp -R "$SKILL_DIR/template/." "$TARGET_DIR/"
```

### Step 4 — Personalize files

Use Edit (not sed) on these files inside the freshly-copied target:
- `package.json` → set `"name"` field to match brand slug
- `.env.example` → leave as is, but echo the file contents to the user
- `data/formats/` → if niches were given, create one starter format file per niche (use `data/formats/example-pov-pain-point.json` as the template)

### Step 5 — Print next steps

Print this exact block to the user (substitute `$TARGET_DIR`):

```
✅ Pipeline scaffolded at $TARGET_DIR

Next steps (in order):
  1.  cd $TARGET_DIR
  2.  cp .env.example .env   ← then fill in NB2_API_KEY, POSTIZ_URL, POSTIZ_API_KEY, REDIS_URL
  3.  npm install
  4.  brew install redis && brew services start redis     (if you don't have it)
  5.  Build your image library: see "Pinterest library" section in README.md
  6.  npm run library:index   ← scans data/library/ and writes manifest.json
  7.  npm run dry-run          ← runs the pipeline ONCE without posting (writes to output/)
  8.  npm run start            ← starts workers + daily cron at 09:00 local time

Cron pattern is in src/cron.js — change CRON_PATTERN env var to override.
First post fires at 09:00, second 5h later (jittered ±30min for naturalness).
```

### Step 6 — Pinterest library guidance (only if asked)

If the user asks how to populate the library, walk them through the workflow described in `template/README.md` § "Building the image library", image-rights note included. Do NOT dump that whole section unprompted — wait for them to ask.

## Critical implementation notes

- **Modularity**: NB2 client is interface-based (`generateText`, `generateImage`) — provider swap via env var
- **Determinism**: format schemas live in `data/formats/*.json` and are versioned — never auto-regenerate, always select-then-fill
- **Dedup**: `data/posted/posted.json` tracks topic hashes for 30 days; orchestrator rejects collisions before queueing
- **Spacing**: BullMQ `delay` ensures 4–8h gap between the 2 daily posts (jittered)
- **Safety**: `src/safety.js` strips banned hashtags, enforces `<=4` hashtags per platform per Postiz best practice
- **Failure modes**: workers retry 3x with exponential backoff; on permanent failure they write a `.failed.json` to `output/` for human review

## What NOT to do

- Don't run `npm install` automatically — let the user do it (avoids surprise installs)
- Don't push test posts to live socials during scaffold — `npm run dry-run` is for that
- Don't replace this skill's templates inline; if user wants modifications, copy first then edit the user's copy
- Don't merge with the `slidegen` skill — different shape, different lifecycle

## When NOT to use this skill

- User wants ONE slideshow right now, not a daemon → use `slidegen` instead
- User wants ad-hoc creative exploration → use `slidegen`
- User wants to extend an existing pipeline → read their code first, don't scaffold over it

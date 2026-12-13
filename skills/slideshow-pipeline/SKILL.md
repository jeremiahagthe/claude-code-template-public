---
name: slideshow-pipeline
description: Scaffolds a self-contained Node.js daemon (BullMQ + Redis + daily cron) that makes 2 branded TikTok, Instagram and Facebook slideshows a day and cross-posts them through self-hosted Postiz. Each slideshow gets one AI hook image from Nano Banana 2 on Kie.ai; the other slides are composited from a local image library the user has rights to, with canvas text overlays, and the copy comes from a Kie chat model. Use when the user wants to automate slideshow posting, build a slideshow pipeline, worker or daemon, set up daily or cron-driven TikTok/Instagram/Facebook slideshow posting, or cross-post slideshows with Postiz or BullMQ. Not for making one slideshow now (use slidegen) or for changing a pipeline that already exists (read its code instead).
allowed-tools: Read, Write, Edit, AskUserQuestion, Bash(ls *), Bash(mkdir -p *), Bash(cp -R "${CLAUDE_SKILL_DIR}/template/." *)
---

# Slideshow pipeline scaffolder

You copy a complete Node.js project into the user's folder and personalise it. Once the user sets it
up, it produces 2 slideshows a day and posts them to TikTok, Instagram and Facebook through Postiz.
You scaffold; the user installs, runs and goes live.

## Rules

- Don't run `npm install`, start the daemon, or call Kie or Postiz. Hand over the next steps instead.
- The scaffold ships with `DRY_RUN=true`: each run only writes slideshow blueprints (text calls), with
  no images and no Postiz calls. Tell the user; images and posting start only when they set it to
  `false`.
- Edit the user's copy, never the files under `${CLAUDE_SKILL_DIR}/template/`.
- Never copy over existing files. If the target folder isn't empty, ask first. If it already holds a
  pipeline, stop and read its code instead of scaffolding.

## Prerequisites (state them before scaffolding)

- **Redis**, running locally, for the BullMQ queues: `brew install redis && brew services start redis`
- **Docker**, to self-host **Postiz**, with TikTok, Instagram and Facebook connected and an API key
- **Node ≥ 20** and a **Kie.ai key** (`NB2_API_KEY`, https://kie.ai/api-key). It pays for the hook
  image and the text calls
- **An image library the user has rights to** (see Image rights)

If the user only wants slideshows posted, not a 24/7 daemon, there's a simpler path with no Redis,
Docker or Postiz: make the slides with `slidegen`, then post them with a scheduling tool such as the
Buffer MCP, if installed.

## Cost

- **Hook slide, 1 per slideshow**: a Nano Banana 2 image via Kie.ai. It costs $0.04 at 1K, $0.06 at
  2K and $0.09 at 4K (https://kie.ai/pricing).
- **Slides 2–N**: a pre-tagged local library plus an `@napi-rs/canvas` text overlay, with no
  per-image cost.
- **Text** (topics, slide copy, image prompt, tag matching): a Kie chat model at `KIE_TEXT_URL`,
  priced per token. Nano Banana 2 only makes images.
- **Total**: about $0.04 per slideshow plus the text calls' token cost, 2 slideshows a day.

## Image rights

Pinterest pins belong to their creators; saving one doesn't license it for reposting in branded posts.
Fill `data/library/` with the user's own photos, licensed images, or images whose licence allows
commercial reuse. Reposting other people's pins risks takedowns and copyright claims against the accounts.

## Workflow

### 1. Ask (AskUserQuestion)

1. **Target directory**. Default: `./slideshow-pipeline`.
2. **Niche(s)**, comma-separated (e.g. "productivity, fitness, mindset"). These seed `NICHES` and
   `data/formats/`.
3. **Brand name**: a short slug, used in captions, CTAs and `package.json`.
4. **Model provider** (`NB2_PROVIDER`): `kie` (default), `google` (Gemini API direct) or
   `openai-compat` (a gateway).

If the user says "just scaffold it", use `./slideshow-pipeline`, niche "productivity", brand
"MyBrand", provider `kie`.

### 2. Check the target

```bash
ls -la "<target>"
```

- **Missing**: create it with `mkdir -p "<target>"`, but ask first if its parent is missing too.
- **Exists and not empty**: ask before going on (see Rules).

### 3. Copy the template

```bash
cp -R "${CLAUDE_SKILL_DIR}/template/." "<target>/"
```

The trailing `/.` also copies the dotfiles, `.env.example` and `.gitignore`.

### 4. Personalise (Edit, not sed)

- `package.json`: set `"name"` to the brand slug.
- `.env.example`: set `BRAND_NAME`, `NICHES` and `NB2_PROVIDER` from the answers. Leave every
  secret as `replace_me`.
- `data/formats/`: write one starter format per niche, modelled on
  `data/formats/example-pov-pain-point.json`.

### 5. Hand over the next steps

Print this block, with the real target path:

```
Pipeline scaffolded at <target>

Next steps, in order:
  1. cd <target>
  2. cp .env.example .env, then fill in NB2_API_KEY, POSTIZ_URL, POSTIZ_API_KEY, POSTIZ_CHANNEL_*
     and REDIS_URL, and check that KIE_TEXT_URL is the Kie chat model you want
  3. npm install
  4. brew install redis && brew services start redis    (if Redis isn't running)
  5. Put Inter-Regular.ttf and Inter-Bold.ttf in assets/fonts/ (see assets/fonts/README.md)
  6. Build the image library: README.md, "Building the image library"
  7. npm run library:index   scans data/library/ and writes manifest.json; review the guessed tags
  8. npm run dry-run         one run: text calls only, writes a blueprint to output/, posts nothing
  9. When the dry run looks right, set DRY_RUN=false in .env
 10. npm run start           workers + the daily cron (CRON_PATTERN, default 09:00 local time)

The second post of the day goes out POST_SPACING_HOURS later (default 5 h, ±30 min, never under 4 h).
```

### 6. Library guidance (only if asked)

If the user asks how to fill the library, walk them through `template/README.md` § "Building the
image library", image-rights note included. Don't paste that section unprompted.

## How the template is built (for questions and changes)

- **Model client** (`src/nanoBanana2Client.js`): one surface (`generateText`, `generateImage`) with
  provider adapters chosen by `NB2_PROVIDER`. Kie's errors arrive as HTTP 200 with a `code` in the
  body, and the client checks it. p-retry doesn't retry a timed-out image task, because that would
  pay for a second one, but the BullMQ job's own attempts still can.
- **Postiz client** (`src/postizClient.js`): it calls `<POSTIZ_URL>/api/public/v1` with the bare API
  key and checks every channel against `GET /integrations` before uploading. Each post carries that
  platform's required `settings`; TikTok defaults to `UPLOAD` (unpublished, in the app inbox); set `TIKTOK_POSTING_METHOD=DIRECT_POST` and `TIKTOK_PRIVACY` in `.env` to publish automatically.
- **Formats** (`data/formats/*.json`): versioned and never auto-regenerated. The orchestrator selects
  one and fills it.
- **Dedup**: `data/posted/posted.json` tracks topic hashes for `DEDUP_WINDOW_DAYS` (30). Collisions
  are rejected before queueing.
- **Safety** (`src/safety.js`): strips banned hashtags and caps them at `MAX_HASHTAGS_PER_POST` (4).
- **Failures**: each queue job gets up to 3 attempts with exponential backoff. A post that still fails writes
  `output/_failed/<jobId>.json`; image and compositor failures are logged.

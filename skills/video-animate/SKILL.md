---
name: video-animate
description: >
  Motion graphics pipeline: detects "show moments" in video transcripts,
  generates Remotion compositions (counters, flowcharts, comparisons, quotes,
  bullet lists, subtitles), and renders transparent WebM overlays.
  Use when someone says "video animate", "add animations", "add overlays",
  "add graphics", "add motion graphics", or "make overlay clips".
allowed-tools:
  - Bash
  - Read
  - Write
  - Glob
  - Grep
  - AskUserQuestion
---

# Video Animate — Motion Graphics Pipeline

Generate animated overlay clips from a video transcript using Remotion.
Each overlay renders as a transparent WebM (VP9, yuva420p) that composites
on top of the edited video in the `/video-finalize` step.

---

## Prerequisites

Before running the pipeline, verify dependencies:

### 1. Node.js
```bash
node --version   # must be >= 18
```
If missing, stop and tell the user to install Node.js.

### 2. Remotion project
Check if `~/.claude/skills/video-animate/remotion/` exists.
If NOT, scaffold it (see "First-Run Scaffold" below).

### 3. Source files
- `./video-work/edited.mp4` — the edited video
- `./video-work/transcript.json` — word-level transcript

If either is missing, tell the user to run `/video-edit` first.

### 4. Brand config
Read `~/.claude/skills/video-config.json`. If missing, use defaults:
```json
{
  "brand": {
    "heading_font": "DM Serif Display",
    "body_font": "DM Sans",
    "primary": "#E8620E",
    "secondary": "#0E5C58",
    "style": "dark"
  }
}
```

---

## Pipeline

Execute these steps in order. Stop on any failure and report the error.

### Step 1: Transcript Freshness Check

```bash
# Get edited video duration
VIDEO_DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 ./video-work/edited.mp4)

# Get transcript duration (last segment end time)
TRANSCRIPT_DUR=$(node -e "
  const t = require('./video-work/transcript.json');
  const last = t.segments[t.segments.length - 1];
  console.log(last.end);
")

# Compare — re-transcribe if delta > 1 second
DELTA=$(node -e "console.log(Math.abs($VIDEO_DUR - $TRANSCRIPT_DUR))")
```

If DELTA > 1.0:
- Warn user: "Transcript is stale (delta: Xs). Re-transcribing..."
- Re-run transcription using faster-whisper or Whisper API
- Overwrite `./video-work/transcript.json`

### Step 2: Probe Source Video

```bash
ffprobe -v error -select_streams v:0 \
  -show_entries stream=width,height,r_frame_rate,codec_name \
  -of json ./video-work/edited.mp4
```

Extract:
- `WIDTH` and `HEIGHT` — for Remotion composition dimensions
- `FPS` — parse r_frame_rate fraction (e.g., "30000/1001" → 29.97, round to nearest int)

### Step 3: Detect "Show Moments"

Read `./video-work/transcript.json` and scan all segments for show moments.
Use the pattern-matching rules in `~/.claude/skills/video-animate/moment-detection.md`.

For each detected moment, produce a record:
```json
{
  "id": 1,
  "type": "counter",
  "start_time": 12.5,
  "end_time": 18.0,
  "duration_s": 5.5,
  "content": {
    "target_number": 47,
    "unit": "%",
    "label": "conversion rate increase"
  },
  "source_text": "We saw a 47% increase in conversion rates"
}
```

Write all detected moments to `./video-work/moments.json`.

**Always generate a SubtitleTrack moment** covering the full video duration.
This is the baseline overlay — keyword-highlighted subtitles throughout.

Present the detected moments to the user for review before proceeding.
Ask: "I found N show moments. Review and approve, or adjust?"

### Step 4: Generate Remotion Compositions

For each approved moment, write a composition entry file at:
`~/.claude/skills/video-animate/remotion/src/compositions/{id}_{type}.tsx`

Each composition file:
1. Imports the matching component from `../components/`
2. Passes the moment's `content` as props
3. Sets `durationInFrames` from `duration_s * FPS`
4. Sets `width` and `height` from source video
5. Uses the brand theme (`dark` or `light` from config)

Then update `~/.claude/skills/video-animate/remotion/src/Root.tsx` to register
all compositions via `<Composition>` elements. `src/index.ts` (the entry point) calls
`registerRoot(RemotionRoot)` and imports `src/fonts.ts`, which loads the brand fonts; if
`video-config.json` names other Google Fonts than DM Serif Display / DM Sans, update the two
imports there (module name = family name without spaces).

### Step 5: Install Dependencies (if needed)

```bash
cd ~/.claude/skills/video-animate/remotion
npm install  # only if node_modules missing or package.json changed
```

### Step 6: Render Overlays

For each composition, render a transparent WebM (VP9 with alpha, which /video-finalize
decodes with `libvpx-vp9`):

```bash
WORK="$(pwd)"   # the user's project folder: capture it before cd
mkdir -p "$WORK/video-work/overlays"
cd ~/.claude/skills/video-animate/remotion
npx remotion render src/index.ts {CompositionId} \
  --codec=vp9 \
  --pixel-format=yuva420p \
  --image-format=png \
  --output="$WORK/video-work/overlays/{NNN}_{type}_{start_time}s.webm"
```

**Output naming convention:** `overlays/001_counter_12.5s.webm`
- 3-digit zero-padded index
- component type (lowercase)
- start timestamp with 1 decimal

`--output` must be absolute: after `cd`, a relative path would land inside the Remotion project.

### Step 7: Verify & Report

After all renders complete:
1. List all files in `./video-work/overlays/`
2. Verify each WebM has the correct resolution and duration via `ffprobe`
3. Report to user:
   - Number of overlays rendered
   - Total render time
   - List of overlay files with timestamps
   - Next step: "Run `/video-finalize` to composite these onto the edited video"

---

## First-Run Scaffold

If `~/.claude/skills/video-animate/remotion/` does not exist, create it.

Refer to `~/.claude/skills/video-animate/remotion-template.md` for the complete
project structure including:
- `package.json` with all Remotion dependencies (exact versions)
- `remotion.config.ts` configuration
- `tsconfig.json`
- `src/index.ts` entry point (`registerRoot(RemotionRoot)`)
- `src/fonts.ts` brand font loading
- `src/Root.tsx` shell
- `src/themes/dark.ts` and `src/themes/light.ts`

Refer to `~/.claude/skills/video-animate/components.md` for the complete source
code of every component:
- `src/components/AnimatedCounter.tsx`
- `src/components/Flowchart.tsx`
- `src/components/Comparison.tsx`
- `src/components/QuoteCard.tsx`
- `src/components/BulletList.tsx`
- `src/components/SubtitleTrack.tsx`

Write all files, then run:
```bash
cd ~/.claude/skills/video-animate/remotion && npm install
```

---

## Rules

- **NEVER render without user approval** of the moments list
- **NEVER overwrite existing overlays** without asking — if `overlays/` exists,
  ask: "Previous overlays found. Overwrite, backup to overlays-{timestamp}/, or cancel?"
- **Always use transparent WebM** — standard MP4/H.264 does NOT support alpha
- **Match source resolution and FPS** — never upscale or change frame rate
- **Brand consistency** — always read video-config.json, never hardcode colors
- **Clean error reporting** — if a render fails, show the Remotion error output
  and suggest fixes (usually missing fonts or dependency issues)
- **SubtitleTrack is always generated** — it's the baseline overlay for every video
- **Report render times** — Remotion rendering is CPU-bound; set expectations

## Flags

- `--theme dark|light` — override brand style (default: from config)
- `--lang en|fi` — force language for moment detection patterns
- `--no-subtitles` — skip SubtitleTrack generation
- `--only-subtitles` — only generate SubtitleTrack, no other overlays
- `--preview` — open Remotion Studio (`npx remotion studio src/index.ts`) instead of rendering (for visual review)

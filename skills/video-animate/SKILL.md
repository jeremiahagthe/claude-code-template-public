---
name: video-animate
description: >
  Generates motion-graphics overlays for an edited video: finds "show moments" in the transcript (stats,
  steps, comparisons, key quotes, lists), builds Remotion compositions for them plus keyword-highlighted
  subtitles in the brand theme, and renders each as a transparent WebM. Use when someone says "video
  animate", "add animations", "add overlays", "add graphics", "add motion graphics", "animated
  subtitles" or "make overlay clips" for a video that /video-edit has processed. Second step of the
  long-form pipeline. Not for cutting or cleaning raw footage (use video-edit), compositing the overlays
  onto the video (video-finalize), ad cuts with burned-in captions (video-ad), or describing a video
  (video-analyze).
allowed-tools: Read, Write, Edit, Glob, Grep, AskUserQuestion, Bash(ffprobe *), Bash(node --version), Bash(npx remotion render *), Bash(npx remotion studio *), Bash(mkdir *)
---

# /video-animate — Motion Graphics Pipeline

Pipeline: video-edit → **video-animate** → video-finalize; video-ad branches off the edit;
video-analyze stands alone.

Each overlay renders as a transparent WebM (VP9, `yuva420p`) that /video-finalize composites on top of
`./video-work/edited.mp4`.

Shell variables don't persist between Bash calls: `$WORK`, `$PY`, `$FPS` below are placeholders for
literal values. `$REMOTION` = `${CLAUDE_SKILL_DIR}/remotion` (the Remotion project; created on first run).

## Reference files

- [moment-detection.md](moment-detection.md): what counts as a show moment, per component, with timing
  and confidence rules (read in Step 3)
- [remotion-template.md](remotion-template.md): project scaffold, themes, Root.tsx pattern, props of
  every component
- [components.md](components.md): full source of the six components (needed only for the scaffold)

## Step 0: Pre-flight

1. `node --version` must be ≥ 18; if not, stop and ask the user to install Node.js.
2. `./video-work/edited.mp4` and `./video-work/transcript.json` must exist; if not, stop: "Run
   /video-edit first." `$WORK` = the absolute path of the current folder.
3. Read `${CLAUDE_SKILL_DIR}/../video-config.json`; use its `brand` block (fonts, `primary`,
   `secondary`, `style`). Never hardcode colours. If the file is missing, use DM Serif Display / DM Sans,
   `#E8620E` / `#0E5C58`, dark.
4. If `$REMOTION` doesn't exist, scaffold it (see [First-run scaffold](#first-run-scaffold)).
5. If `./video-work/overlays/` exists, ask: overwrite, back up to `overlays-{timestamp}/`, or cancel.

## Step 1: Transcript freshness

```bash
ffprobe -v error -show_entries format=duration -of csv=p=0 ./video-work/edited.mp4
node -e "const t=require('./video-work/transcript.json'); console.log(t.segments.at(-1).end)"
```
If the two differ by more than 1 s, warn "Transcript is stale (delta: Xs). Re-transcribing…" and
rebuild it with /video-edit's script, which overwrites `./video-work/transcript.json`:
```bash
"$PY" "${CLAUDE_SKILL_DIR}/../video-edit/scripts/transcribe.py" ./video-work/edited.mp4 auto
```
(`$PY` = the config's `python_venv`, resolved against the config's folder; /video-edit creates it.)

## Step 2: Probe the video

```bash
ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate -of json ./video-work/edited.mp4
```
`WIDTH`, `HEIGHT` → composition size. `FPS` = `r_frame_rate` rounded to the nearest integer
(30000/1001 → 30). Never upscale or change the frame rate.

## Step 3: Detect show moments

Scan every transcript segment with the rules in [moment-detection.md](moment-detection.md). One record
per moment; `content` uses the component's prop names:
```json
{
  "id": 1,
  "type": "counter",
  "confidence": 0.8,
  "start_time": 12.5,
  "end_time": 18.0,
  "duration_s": 5.5,
  "content": {"targetNumber": 47, "unit": "%", "label": "conversion rate increase"},
  "source_text": "We saw a 47% increase in conversion rates"
}
```
Always add one `subtitles` moment covering the whole video (skip with `--no-subtitles`; with
`--only-subtitles` it is the only one). Write all of them to `./video-work/moments.json`.

Show the list (id, type, time range, content, confidence) and ask: "I found N show moments. Approve,
or adjust?" **Never render before the user approves.**

## Step 4: Register compositions

Regenerate `$REMOTION/src/Root.tsx` with one `<Composition>` per approved moment, following the
generated example in [remotion-template.md](remotion-template.md#srcroottsx):

- `id` = `{NNN}-{type}`, e.g. `001-counter`. Remotion ids allow only letters, numbers and `-`; an
  underscore fails the render.
- `component` = the matching component from `./components/` (counter → `AnimatedCounter`, flowchart →
  `Flowchart`, comparison → `Comparison`, quote → `QuoteCard`, bulletlist → `BulletList`, subtitles →
  `SubtitleTrack`)
- `durationInFrames` = `Math.round(duration_s * FPS)`; `fps`, `width`, `height` from Step 2
- `defaultProps` = the moment's `content` plus `theme`: `darkTheme` or `lightTheme` per `brand.style`
  or `--theme`. Copy `brand.primary` / `brand.secondary` / fonts into the theme files if they differ.

Subtitles: don't inline the transcript in Root.tsx. Write `{"segments": [...], "keywords": [...]}` to
`./video-work/subtitle_props.json` and pass it with `--props` in Step 6 (input props override
`defaultProps`).

If `brand.heading_font` / `body_font` name other Google Fonts than DM Serif Display / DM Sans, update
the two imports in `$REMOTION/src/fonts.ts` (module name = family name without spaces).

## Step 5: Install dependencies

Only when `$REMOTION/node_modules` is missing or `package.json` changed:
```bash
cd "${CLAUDE_SKILL_DIR}/remotion" && npm install
```

## Step 6: Render

For each composition (time each render; Remotion is CPU-bound, so tell the user what to expect):
```bash
mkdir -p "$WORK/video-work/overlays"
cd "${CLAUDE_SKILL_DIR}/remotion" && npx remotion render src/index.ts 001-counter \
  --codec=vp9 --pixel-format=yuva420p --image-format=png \
  --output="$WORK/video-work/overlays/001_counter_12.5s.webm"
```
- Subtitles: add `--props="$WORK/video-work/subtitle_props.json"`.
- File name: `{NNN}_{type}_{start_time}s.webm` (3-digit index, lowercase type, start with 1 decimal).
  /video-finalize reads the start time from it.
- `--output` must be absolute: after `cd`, a relative path lands inside the Remotion project.
- MP4/H.264 has no alpha channel; always VP9 + `yuva420p` + PNG frames.

On a render error, show Remotion's output and the likely fix (missing font, missing dependency, bad
composition id), then stop.

## Step 7: Verify and report

For every file in `./video-work/overlays/`:
```bash
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height:stream_tags=alpha_mode:format=duration -of json ./video-work/overlays/001_counter_12.5s.webm
```
Pass: `vp9`, the source `WIDTH`×`HEIGHT`, `alpha_mode` = `1`, duration within one frame of `duration_s`.
Re-render a failing overlay once; if it fails again, report it and leave it out.

Report: overlays rendered (file, start time, duration), total render time, any skipped, and the next
step: "Run /video-finalize to composite these onto the edited video."

## First-run scaffold

Create `$REMOTION` from [remotion-template.md](remotion-template.md) (`package.json` with exact
versions, `tsconfig.json`, `remotion.config.ts`, `src/index.ts`, `src/fonts.ts`, `src/Root.tsx`,
`src/themes/dark.ts`, `src/themes/light.ts`) and [components.md](components.md) (the six files in
`src/components/`). Then run Step 5.

## Flags

| Flag | Effect |
|---|---|
| `--theme dark\|light` | Override `brand.style` |
| `--lang en\|fi` | Force the language for moment patterns |
| `--no-subtitles` | Skip the SubtitleTrack |
| `--only-subtitles` | Render only the SubtitleTrack |
| `--preview` | Open Remotion Studio instead of rendering: `cd "${CLAUDE_SKILL_DIR}/remotion" && npx remotion studio src/index.ts` |

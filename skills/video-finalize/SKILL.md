---
name: video-finalize
description: >
  Assembly pipeline: composites overlay WebMs + optional B-roll onto the edited
  video, verifies loudness, embeds metadata & chapter markers, and outputs the
  final YouTube-ready MP4. Use when someone says "video finalize", "finalize
  video", "assemble final", "put it all together", or "build final video".
allowed-tools:
  - Bash
  - Read
  - Write
  - Glob
  - Grep
  - AskUserQuestion
---

# Video Finalize — Assembly Pipeline

Composites overlays and optional B-roll onto `edited.mp4`, producing a single
`./video-work/final.mp4` ready for upload.

## Prerequisites

### Dependency Check (run first)
```bash
ffmpeg -version
ffprobe -version
```
If either is missing, STOP and tell the user to install ffmpeg.

### Required Inputs
- `./video-work/edited.mp4` — the base video (from /video-edit)
- `./video-work/transcript.json` — word-level transcript with timestamps

### Optional Inputs
- `./video-work/overlays/*.webm` — transparent overlay clips (from /video-animate)
- B-roll library at the path specified in `~/.claude/skills/video-config.json` (default: `~/Videos/broll/`)

---

## Pipeline

Execute these steps in order. Stop on any failure and report the error.

### Step 1: Inventory Check

1. Verify `./video-work/edited.mp4` exists. If not, STOP: "Run /video-edit first."
2. Probe the base video:
   ```bash
   ffprobe -v quiet -print_format json -show_format -show_streams ./video-work/edited.mp4
   ```
   Extract and store: width (`W`), height (`H`), fps, duration, codec, audio channels.
3. Scan `./video-work/overlays/` for `.webm` files. Parse timestamp from filename convention:
   - Pattern: `NNN_name_TIMEs.webm` where TIME is the start time in seconds
   - Example: `001_counter_12.5s.webm` → starts at 12.5s
   - Sort by start time ascending
4. Read `./video-work/transcript.json` for B-roll matching and chapter markers.
5. Check if B-roll library exists:
   ```bash
   BROLL_PATH=$(cat ~/.claude/skills/video-config.json 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('broll_library','~/Videos/broll/'))" 2>/dev/null || echo "~/Videos/broll/")
   BROLL_PATH="${BROLL_PATH/#\~/$HOME}"
   ```
   If the path exists AND contains `broll-index.json`, B-roll matching is available.
6. Report inventory to user:
   - Base video: resolution, duration, codec
   - Overlays found: count + list with timestamps
   - B-roll: available / not available

### Step 2: B-roll Matching (skip if no library)

Only run if `broll-index.json` exists at the B-roll library path.

#### 2a. Identify Insertion Points
Read the transcript and find opportunities:
- **Long talking-head stretches:** >15s without an overlay already placed
- **Topic transitions:** shifts in subject matter between transcript segments
- **Abstract concepts:** words like "growth", "process", "system", "workflow", "strategy" that benefit from visual metaphor

#### 2b. Match Against Index
Read `broll-index.json`:
```json
{
  "tech/coding-screen-01.mp4": ["coding", "programming", "screen"],
  "business/meeting-01.mp4": ["meeting", "team", "office"]
}
```

For each insertion point:
1. Extract 3-5 keywords from the surrounding transcript text
2. Score each B-roll clip by tag overlap with those keywords
3. Pick the best match (highest overlap score, minimum 1 matching tag)
4. Assign a 3-5s window during a natural pause or low-emphasis segment
5. Avoid placing B-roll within 2s of any overlay

#### 2c. Build B-roll List
Store as an ordered list of `(file_path, start_time, duration)` tuples for Step 3.

### Step 3: Build ffmpeg Overlay Command

Generate the ffmpeg command programmatically. See `overlay-assembly.md` for the
complete technical reference on filter_complex construction.

#### 3a. Collect All Visual Layers
Merge overlays and B-roll into a single ordered list by start time:
- Overlays: from `./video-work/overlays/*.webm` (transparent, composited ON TOP)
- B-roll: from B-roll library (opaque, REPLACES base video during its window)

#### 3b. Determine Overlay Durations
For each overlay WebM, probe its duration:
```bash
ffprobe -v quiet -print_format json -show_format overlays/001_counter_12.5s.webm
```
End time = start_time + probed_duration.

#### 3c. Generate the Filter Chain
Build the full command following this structure:

**Input declarations (N+1 inputs):**
```bash
ffmpeg \
  -i ./video-work/edited.mp4 \
  -c:v libvpx-vp9 -i ./video-work/overlays/001_counter_12.5s.webm \
  -c:v libvpx-vp9 -i ./video-work/overlays/002_flowchart_45.2s.webm \
  ...
```
`-c:v libvpx-vp9` before each overlay `-i` is mandatory: ffmpeg's native VP9 decoder
drops the alpha channel, so transparent areas render black. /video-animate renders VP9;
use `-c:v libvpx` for a VP8 file.

**Filter complex — overlay compositing:**
For each overlay input `[K:v]` (K = 1-based input index):
```
[K:v]setpts=PTS-STARTPTS+{START}/TB,scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ovK];
[prevLabel][ovK]overlay=enable='between(t,{START},{END})':eof_action=pass[tmpK];
```
Where `prevLabel` is `[0:v]` for the first overlay, then `[tmpK-1]` for subsequent ones.
`setpts` moves the overlay's first frame to `{START}`. Without it the overlay plays from
t=0 while disabled and has ended before its window opens, so it never shows.

**Filter complex — B-roll insertion (if any):**
B-roll clips are composited as full-frame replacements with crossfade transitions.
Each B-roll clip gets a trim + scale + overlay chain, shifted to its start time like
the overlays (see `overlay-assembly.md`). Use 0.5s crossfade via
the `xfade` filter for smooth transitions in and out.

**Output mapping:**
```
-map "[final_video]" -map 0:a -c:v libx264 -preset medium -crf 18 -c:a copy -movflags +faststart
```
Audio always comes from the base video (`0:a`), stream-copied: /video-edit already mastered it.

#### 3d. Handle Edge Cases
- **Zero overlays + zero B-roll:** Just copy the file:
  ```bash
  cp ./video-work/edited.mp4 ./video-work/final.mp4
  ```
- **Overlapping overlays:** If two overlays share a time range, stack them
  (both get composited; the later one renders on top).
- **B-roll + overlay at same time:** B-roll goes UNDER overlay (B-roll replaces
  base, overlay composites on top of the replaced frame).

#### 3e. Execute
Run the generated command. Use `-y` to overwrite. Pipe stderr to a log file:
```bash
ffmpeg [full command] -y ./video-work/final.mp4 2>&1 | tee ./video-work/ffmpeg-assembly.log
```
If ffmpeg fails, read the log and diagnose. Common issues:
- Resolution mismatch → scale guards should prevent this
- Codec incompatibility → ensure WebM inputs are decoded with `-c:v libvpx-vp9` (alpha)
- Memory issues → suggest reducing concurrent overlay count

### Step 4: Loudness Verification

Targets come from `audio_mastering` in `~/.claude/skills/video-config.json`
(integrated LUFS, true peak dBTP, LRA):
```bash
read LUFS TP LRA < <(python3 -c "import json,os; a=json.load(open(os.path.expanduser('~/.claude/skills/video-config.json')))['audio_mastering']; print(a['target_lufs'], a['true_peak'], a['lra'])")
```

**Measure final loudness:**
```bash
ffmpeg -hide_banner -i ./video-work/final.mp4 -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p' > ./video-work/loudnorm.json
```

Read `input_i` and `input_tp` from the JSON. Accept if `input_i` is within `${LUFS}` ± 0.5 LU
and `input_tp` ≤ `${TP}`.

**If out of range:** apply a corrective pass, feeding the measured `input_*` values back as
`measured_*` and `target_offset` as `offset`:
```bash
read I_IN TP_IN LRA_IN THR_IN OFFSET < <(python3 -c "import json; d=json.load(open('./video-work/loudnorm.json')); print(d['input_i'], d['input_tp'], d['input_lra'], d['input_thresh'], d['target_offset'])")

ffmpeg -i ./video-work/final.mp4 -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${I_IN}:measured_tp=${TP_IN}:measured_lra=${LRA_IN}:measured_thresh=${THR_IN}:offset=${OFFSET}:linear=true" -c:v copy -c:a aac -b:a 192k -y ./video-work/final_corrected.mp4
mv ./video-work/final_corrected.mp4 ./video-work/final.mp4
```
This pass must re-encode the audio (`-c:a aac`): a filtered stream can't be stream-copied.

**Re-verify** after correction. If still out of range, warn user but do not loop.

### Step 5: Metadata Embedding

#### 5a. Basic Metadata
```bash
ffmpeg -i ./video-work/final.mp4 \
  -c copy \
  -metadata title="[VIDEO TITLE — ask user or leave placeholder]" \
  -metadata description="[DESCRIPTION — ask user or leave placeholder]" \
  -metadata date="$(date +%Y-%m-%d)" \
  -metadata encoder="Claude Code Video Pipeline" \
  -y ./video-work/final_meta.mp4
mv ./video-work/final_meta.mp4 ./video-work/final.mp4
```

Ask the user for title and description. If they decline, use placeholders that
remind them to fill in later.

#### 5b. Chapter Markers (videos > 5 minutes only)
Read the transcript and identify major topic shifts. Build an ffmetadata file:

```ini
;FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=45000
title=Introduction

[CHAPTER]
TIMEBASE=1/1000
START=45000
END=120000
title=Main Topic

[CHAPTER]
TIMEBASE=1/1000
START=120000
END=300000
title=Deep Dive
```

Apply:
```bash
ffmpeg -i ./video-work/final.mp4 -i ./video-work/chapters.ffmeta \
  -map_metadata 1 -c copy -y ./video-work/final_chapters.mp4
mv ./video-work/final_chapters.mp4 ./video-work/final.mp4
```

Chapter detection strategy:
1. Scan transcript for long pauses (>1.5s gaps between segments)
2. Look for topic-shift phrases: "now let's talk about", "moving on", "next",
   "siirrytään", "seuraavaksi"
3. Aim for chapters every 2-5 minutes (3-8 chapters for a typical 10-20min video)
4. Name chapters based on the first sentence of each section

### Step 6: Final Report

Print a summary:
```
--- VIDEO FINALIZE COMPLETE ---
Output:    ./video-work/final.mp4
Duration:  {duration}
Resolution: {W}x{H}
Codec:     H.264 + AAC
Loudness:  {input_i} LUFS, {input_tp} dBTP (target: {LUFS} LUFS, TP ≤ {TP} dBTP)
File size: {size_mb} MB
Overlays:  {count} composited
B-roll:    {count} clips inserted
Chapters:  {count} markers embedded
```

---

## B-roll Library Convention

The B-roll library lives at the path from `~/.claude/skills/video-config.json`
(default: `~/Videos/broll/`).

```
~/Videos/broll/
├── broll-index.json       # tag index (REQUIRED for matching)
├── tech/
│   ├── coding-screen-01.mp4
│   └── typing-keyboard-01.mp4
├── business/
│   ├── meeting-01.mp4
│   └── whiteboard-01.mp4
├── product/
│   └── app-demo-01.mp4
└── lifestyle/
    ├── coffee-desk-01.mp4
    └── walking-01.mp4
```

`broll-index.json` format:
```json
{
  "tech/coding-screen-01.mp4": ["coding", "programming", "developer", "screen", "terminal"],
  "tech/typing-keyboard-01.mp4": ["typing", "keyboard", "work", "computer"],
  "business/meeting-01.mp4": ["meeting", "team", "office", "collaboration"],
  "business/whiteboard-01.mp4": ["planning", "strategy", "whiteboard", "ideas"],
  "product/app-demo-01.mp4": ["app", "demo", "product", "software", "ui"],
  "lifestyle/coffee-desk-01.mp4": ["morning", "routine", "workspace", "creative"],
  "lifestyle/walking-01.mp4": ["nature", "thinking", "break", "outdoor"]
}
```

If the library or index does not exist, skip B-roll entirely. Do NOT error.

---

## Rules

- **Copy audio, don't re-encode it** — `-c:a copy` in assembly and metadata steps. The one
  exception is the Step 4 correction pass: loudnorm is a filter, so that pass must re-encode (AAC 192k)
- **NEVER drop frames** — all filter chains must preserve frame count and duration
- **Scale guards are mandatory** — every overlay input gets scaled to match base resolution before compositing
- **eof_action=pass is mandatory** — prevents short overlay streams from terminating the encode
- **Audio always from base** — overlays and B-roll are video-only; base audio track is sacrosanct
- **Log everything** — save ffmpeg output to `./video-work/ffmpeg-assembly.log`
- **Fail loud** — if ffmpeg exits non-zero, read the log, diagnose, and report to user
- **Ask before overwriting** — if `./video-work/final.mp4` already exists, confirm with user
- **Duration sanity** — final duration must be within 1s of base video duration (unless B-roll extends it, which it should NOT — B-roll replaces, never extends)

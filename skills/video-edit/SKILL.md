---
name: video-edit
description: >
  Automated video editing pipeline: probe/analyze, transcribe (faster-whisper local + OpenAI API fallback),
  silence removal, intelligent zoom (mediapipe face detection), color correction, audio mastering (two-pass loudnorm).
  Turns raw camera footage into a clean edit with word-level transcript. Use when someone says "video edit",
  "clean up this video", "edit this footage", "process this video", or any variation of video editing.
  Not for DaVinci Resolve timeline work (use the davinci-resolve MCP).
allowed-tools: Bash, Read, Write, Glob, Grep, AskUserQuestion
---

# /video-edit — Automated Video Editing Pipeline

**Input:** Raw MP4/MOV file(s) in current directory
**Output:** `./video-work/edited.mp4` + `./video-work/transcript.json`

Execute all 7 steps sequentially. Stop on any failure and report the exact error.

---

## Pre-flight: Identify Input File

1. User may specify a filename. If not, scan the current directory for `.mp4` and `.mov` files.
2. If multiple files found, ask the user which one to process.
3. Store the absolute path as `$INPUT_FILE` for all subsequent steps.

## Pre-flight: Parse Flag Overrides

Supported flags (user passes inline or you ask):
| Flag | Default | Description |
|------|---------|-------------|
| `--lang` | `auto` | Force language: `en`, `fi` |
| `--api` | `false` | Force OpenAI Whisper API instead of local |
| `--silence-threshold` | `-30` | dB threshold for silence detection |
| `--min-gap` | `0.5` | Minimum silence duration in seconds |
| `--pause` | `0.15` | Natural pause padding (lead/tail) in seconds |
| `--no-zoom` | `false` | Skip intelligent zoom |
| `--no-color` | `false` | Skip color correction |
| `--no-audio-master` | `false` | Skip audio mastering (normalize only) |

The three silence defaults come from `silence_removal` in `~/.claude/skills/video-config.json`
(`threshold_db`, `min_gap_s`, `natural_pause_s`). Keep `--pause` under half of `--min-gap`: lead + tail
padding wider than the shortest cut silence makes neighbouring segments overlap and repeat audio.

## Pre-flight: Working Directory Setup

1. Check if `./video-work/` exists in the current directory.
2. If it exists, ask the user: "Previous video-work/ found. Overwrite, rename to video-work-{timestamp}/, or cancel?"
   - Default action: rename previous to `video-work-{YYYYMMDD-HHmmss}/` and create fresh `./video-work/`.
3. Create `./video-work/` directory.

## Pre-flight: Dependency Check

Check that ALL required tools are available. Run these checks:

```bash
# Required (hard fail if missing)
ffmpeg -version 2>/dev/null | head -1
ffprobe -version 2>/dev/null | head -1

# Python: the shared venv named by python_venv in video-config.json
PY=$(python3 -c "import json,os; print(os.path.expanduser(json.load(open(os.path.expanduser('~/.claude/skills/video-config.json')))['python_venv']))")
"$PY" -c "import faster_whisper, mediapipe, cv2" && echo "venv OK"
```

If `ffmpeg` or `ffprobe` are not installed, STOP and tell the user to install them (`brew install ffmpeg` on macOS).

If the venv check fails, the venv doesn't exist yet. Don't `pip3 install` into the system Python
(Homebrew's Python refuses it, PEP 668). Create the venv once:
```bash
uv venv --python 3.12 ~/.claude/skills/video-venv && uv pip install --python ~/.claude/skills/video-venv/bin/python3 faster-whisper mediapipe opencv-python
```
All Python below runs as `"$PY"`.

---

## Step 1: Probe & Analyze

Run ffprobe to extract source metadata:

```bash
ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT_FILE"
```

Extract and store these values:
- `WIDTH`, `HEIGHT` — video resolution
- `FPS` — frame rate (as fraction, e.g., 30000/1001)
- `DURATION` — total duration in seconds
- `CODEC_VIDEO` — video codec (h264, hevc, etc.)
- `CODEC_AUDIO` — audio codec (aac, etc.)
- `AUDIO_CHANNELS` — number of audio channels
- `SAMPLE_RATE` — audio sample rate

Report these to the user in a summary table.

### Content Type Detection

Detect the content type to control downstream behavior. The script samples 30 frames evenly and
measures the face ratio (mediapipe) and static ratio (histogram correlation); thresholds are in
`content-detection.md`:

```bash
"$PY" ~/.claude/skills/video-edit/scripts/detect_content.py "$INPUT_FILE"
```

Parse the JSON output. Store `$CONTENT_TYPE`.

Report: "Detected content type: {talking_head|screen_recording|mixed} (face ratio: X, static ratio: Y)"

---

## Step 2: Transcription

### Local (faster-whisper) — default

Word-level timestamps, VAD filter, `medium` model on CPU (int8); writes `./video-work/transcript.json`:

```bash
"$PY" ~/.claude/skills/video-edit/scripts/transcribe.py "$INPUT_FILE" "$LANG_FLAG"
```

The `medium` model is ~1GB and will be downloaded on first run. Warn the user this may take a few minutes.

### Fallback: OpenAI Whisper API

If local fails OR `--api` flag was passed:

1. The key is read from the `OPENAI_API_KEY` environment variable (never stored in the config).
2. If it's unset, ask the user to export it (`export OPENAI_API_KEY=…`, or `set -a && source .env && set +a`).
3. Extract audio first: `ffmpeg -i "$INPUT_FILE" -vn -acodec pcm_s16le -ar 16000 -ac 1 ./video-work/audio.wav`
4. Call the API:
```bash
curl -s https://api.openai.com/v1/audio/transcriptions \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -F file=@./video-work/audio.wav \
  -F model=whisper-1 \
  -F response_format=verbose_json \
  -F 'timestamp_granularities[]=word' \
  -F 'timestamp_granularities[]=segment'
```
5. Transform API response into the same transcript.json format as the local version.

### Verify Transcript

- Read `./video-work/transcript.json` and confirm it has segments.
- Report: "Transcribed {N} segments in {language}, duration: {duration}s"

---

## Step 3: Silence Removal

This is a multi-step scripted process. Execute each sub-step carefully.

### Step 3.1: Detect Silence

```bash
ffmpeg -i "$INPUT_FILE" -af "silencedetect=noise=${SILENCE_THRESHOLD}dB:d=${MIN_GAP}" -f null - 2>&1 | grep "silence_"
```

Default values (config `silence_removal`): `SILENCE_THRESHOLD=-30`, `MIN_GAP=0.5`, `PAUSE_PAD=0.15`.

### Step 3.2: Parse Silence Ranges

Parse the stderr output. Each silence event appears as a pair of lines:
```
[silencedetect @ ...] silence_start: 5.234
[silencedetect @ ...] silence_end: 7.891 | silence_duration: 2.657
```

`scripts/parse_silence.py` pairs them into `(silence_start, silence_end)` ranges, keeps the speech
between them padded by `PAUSE_PAD` at each end, and writes `./video-work/segments.txt` (concat demuxer)
and `./video-work/segment_map.json`. Pipe the silencedetect output into it:
```bash
ffmpeg -i "$INPUT_FILE" -af "silencedetect=noise=${SILENCE_THRESHOLD}dB:d=${MIN_GAP}" -f null - 2>&1 | \
  grep "silence_" | \
  "$PY" ~/.claude/skills/video-edit/scripts/parse_silence.py "$PAUSE_PAD" "$DURATION" "$INPUT_FILE"
```

### Step 3.3: Re-encode via Concat Demuxer

```bash
ffmpeg -f concat -safe 0 -i ./video-work/segments.txt \
  -c:v libx264 -preset medium -crf 18 \
  -c:a aac -b:a 192k \
  -movflags +faststart \
  ./video-work/silence_removed.mp4
```

This preserves A/V sync because the concat demuxer handles both streams together.

### Step 3.4: Update Transcript Timestamps

Remap all timestamps in `transcript.json` to the new post-cut timeline (reads `segment_map.json`):

```bash
"$PY" ~/.claude/skills/video-edit/scripts/remap_timestamps.py
```

Report: "Silence removal: cut {removed_duration}s of silence ({total_silences} gaps). New duration: {new_duration}s"

---

## Step 4: Intelligent Zoom

**SKIP this step entirely if:**
- `$CONTENT_TYPE` is `screen_recording`
- `--no-zoom` flag was passed

### Step 4.1: Face Detection & Coordinate Extraction

Extract face bounding boxes (~4 samples per second, first face with confidence > 0.8 becomes the
reference) into `./video-work/face_data.json`. Run against the silence-removed video:
```bash
"$PY" ~/.claude/skills/video-edit/scripts/detect_faces.py ./video-work/silence_removed.mp4
```

### Step 4.2: Transcript-Driven Zoom Classification

Read `./video-work/transcript.json` and classify each segment into a zoom level:

**Classification rules (applied per transcript segment):**

| Zoom Level | Scale | Trigger Keywords/Patterns |
|---|---|---|
| Normal (100%) | Full frame, chest up | Default for all factual statements |
| Punched-in (130%) | Face + shoulders | "important", "key", "critical", "note that", "remember", "huomaa", "tärkeää", "muista", emphasis markers |
| Tight (150%) | Face only | "!" or a superlative from the keyword list ("best", "worst", "incredible", "amazing", "paras", "huonoin"; full list in `content-detection.md`) |

**Additional rules:**
- Maximum hold at any zoom level: 7 seconds. After 7s, switch to a different level.
- Minimum hold: 1.5 seconds (avoid jarring rapid changes).
- Default to Normal when no keywords match.
- For `mixed` content type, only apply zoom to segments where face is detected.

Write a Python script that:
1. Reads `transcript.json` and `face_data.json`
2. Classifies each segment
3. Outputs `./video-work/zoom_plan.json` with entries like:
```json
[
  {"start": 0.0, "end": 5.2, "zoom": 1.0, "label": "normal"},
  {"start": 5.2, "end": 9.8, "zoom": 1.3, "label": "punched_in"},
  {"start": 9.8, "end": 14.1, "zoom": 1.5, "label": "tight"}
]
```

### Step 4.3: Generate Zoom Filter

Convert the zoom plan into an ffmpeg `zoompan` + `crop` filter chain. Write a Python script that reads `zoom_plan.json` and `face_data.json` to produce the filter string.

The approach:
- Use `crop` filter with expressions that change over time based on the zoom plan
- Center crop on the detected face position (from `face_data.json`)
- Apply 2-frame ease transitions between zoom levels using linear interpolation
- Output resolution must match original (`$WIDTH` x `$HEIGHT`)

Example filter pattern:
```
crop=iw/{zoom}:ih/{zoom}:(iw-iw/{zoom})/2+{x_offset}:(ih-ih/{zoom})/2+{y_offset},scale={WIDTH}:{HEIGHT}
```

The script generates the complete filter string and writes it to `./video-work/zoom_filter.txt`.

Apply the zoom:
```bash
ZOOM_FILTER=$(cat ./video-work/zoom_filter.txt)
ffmpeg -i ./video-work/silence_removed.mp4 \
  -vf "$ZOOM_FILTER" \
  -c:v libx264 -preset medium -crf 18 \
  -c:a copy \
  -movflags +faststart \
  ./video-work/zoomed.mp4
```

If zoom was applied, the current working file is now `./video-work/zoomed.mp4`. If skipped, it remains `./video-work/silence_removed.mp4`. Track this as `$CURRENT_VIDEO`.

---

## Step 5: Color Correction

**SKIP this step entirely if:**
- `$CONTENT_TYPE` is `screen_recording` (preserves UI color accuracy)
- `--no-color` flag was passed

Apply the color correction filter chain:

```bash
ffmpeg -i "$CURRENT_VIDEO" \
  -vf "colorbalance=rs=0.05:bs=-0.05,curves=preset=lighter:master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1',eq=brightness=0.05" \
  -c:v libx264 -preset medium -crf 18 \
  -c:a copy \
  -movflags +faststart \
  ./video-work/color_corrected.mp4
```

**Filter explanation:**
- `colorbalance=rs=0.05:bs=-0.05` — warm shift: slight red shadow boost, slight blue shadow reduction
- `curves=preset=lighter:master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1'` — gentle S-curve contrast
- `eq=brightness=0.05` — subtle brightness lift

Update `$CURRENT_VIDEO` to `./video-work/color_corrected.mp4`.

---

## Step 6: Audio Mastering

Two-pass loudnorm process for broadcast-quality audio.

**For screen recordings:** Skip EQ/compression, only do two-pass loudnorm (normalization).

Targets come from `audio_mastering` in `~/.claude/skills/video-config.json` (integrated LUFS,
true peak dBTP, LRA). Brace the variables in filter strings (`${LUFS}`); zsh reads `$VAR:l…` as a modifier:
```bash
read LUFS TP LRA < <(python3 -c "import json,os; a=json.load(open(os.path.expanduser('~/.claude/skills/video-config.json')))['audio_mastering']; print(a['target_lufs'], a['true_peak'], a['lra'])")
```

### Pass 1: Measure + Process

**Full mastering (talking head / mixed):**
```bash
ffmpeg -i "$CURRENT_VIDEO" -af \
  "highpass=f=80,lowpass=f=14000,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=200:t=q:w=1:g=2,deesser=i=0.4:m=s:f=0.5,acompressor=threshold=0.089:ratio=3:attack=5:release=50,loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1
```

**Normalize only (screen recording):**
```bash
ffmpeg -i "$CURRENT_VIDEO" -af \
  "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1
```

**Parse the JSON output from stderr.** The loudnorm filter prints a JSON block at the end:
```json
{
    "input_i" : "-24.50",
    "input_tp" : "-3.21",
    "input_lra" : "8.34",
    "input_thresh" : "-35.00",
    "output_i" : "-14.00",
    "output_tp" : "-1.00",
    "output_lra" : "8.34",
    "output_thresh" : "-24.50",
    "normalization_type" : "dynamic",
    "target_offset" : "0.00"
}
```

Extract: `input_i`, `input_tp`, `input_lra`, `input_thresh` (these are the measured values) and `target_offset`.

### Pass 2: Apply with Measured Values

**Full mastering:**
```bash
ffmpeg -i "$CURRENT_VIDEO" -af \
  "highpass=f=80,lowpass=f=14000,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=200:t=q:w=1:g=2,deesser=i=0.4:m=s:f=0.5,acompressor=threshold=0.089:ratio=3:attack=5:release=50,loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${input_i}:measured_tp=${input_tp}:measured_lra=${input_lra}:measured_thresh=${input_thresh}:offset=${target_offset}:linear=true" \
  -c:v copy \
  -movflags +faststart \
  ./video-work/edited.mp4
```

**Normalize only:**
```bash
ffmpeg -i "$CURRENT_VIDEO" -af \
  "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${input_i}:measured_tp=${input_tp}:measured_lra=${input_lra}:measured_thresh=${input_thresh}:offset=${target_offset}:linear=true" \
  -c:v copy \
  -movflags +faststart \
  ./video-work/edited.mp4
```

**CRITICAL:** Pass 2 uses `-c:v copy` (no video re-encode) and feeds the measured values into `loudnorm` with `linear=true` for precise linear normalization. This is the final output.

---

## Step 7: Content-Adaptive Behavior Summary

This table governs which steps run based on detected content type:

| Content Type | Zoom | Color | Audio | Silence Cut |
|---|---|---|---|---|
| **Talking head** | Full 3-level | Full chain | Full mastering (EQ + compress + 2-pass loudnorm) | Yes |
| **Screen recording** | None | None (preserve UI colors) | Normalize only (2-pass loudnorm) | Yes |
| **Mixed** | Per-segment (only where face detected) | Per-segment (only talking head segments) | Full mastering | Yes |

For **mixed** content: the zoom and color steps should be applied selectively. In practice, if mixed is detected:
1. Apply zoom only to segments where `face_data.json` shows face detections
2. Apply color correction to the full video (the warm shift is subtle enough not to harm screen content), OR skip if the static_ratio is > 0.5
3. Always apply full audio mastering

---

## Final Verification

After producing `./video-work/edited.mp4`:

1. **Probe the output:**
```bash
ffprobe -v quiet -print_format json -show_format -show_streams ./video-work/edited.mp4
```
2. **Verify duration** — should be shorter than input (silence removed).
3. **Verify loudness:**
```bash
ffmpeg -i ./video-work/edited.mp4 -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" -f null - 2>&1
```
   Check that `input_i` (the file's measured loudness) is within `${LUFS}` ± 0.5 LU and `input_tp` ≤ `${TP}`.
   `output_i` is what loudnorm *would* produce, so it always reads on target.
4. **Verify transcript** — read `./video-work/transcript.json`, confirm it exists and has segments with remapped timestamps.

### Report to User

Print a summary:
```
=== Video Edit Complete ===
Input:    {filename} ({original_duration}s, {resolution})
Output:   ./video-work/edited.mp4 ({new_duration}s)
Content:  {content_type}
Language: {language}
Silence:  Removed {removed_duration}s ({silence_count} gaps)
Loudness: {input_i} LUFS, {input_tp} dBTP
Zoom:     {applied|skipped} ({zoom_changes} changes)
Color:    {applied|skipped}
Audio:    {full_mastering|normalize_only}

Transcript: ./video-work/transcript.json ({segment_count} segments)
```

---

## Cleanup

Remove intermediate files if everything succeeded:
- `./video-work/silence_removed.mp4` (if zoom was applied)
- `./video-work/zoomed.mp4` (if color was applied)
- `./video-work/color_corrected.mp4` (intermediate before audio master)
- `./video-work/audio.wav` (if API fallback was used)
- Keep: `edited.mp4`, `transcript.json`, `face_data.json`, `zoom_plan.json`, `segment_map.json`

Ask user: "Clean up intermediate files? (Y/n)" — default Yes.

---

## Error Recovery

| Error | Action |
|---|---|
| ffmpeg not found | Tell user: `brew install ffmpeg` (macOS) or `apt install ffmpeg` (Linux) |
| faster-whisper download fails | Fall back to OpenAI API; needs `OPENAI_API_KEY` exported |
| mediapipe face detection returns 0 faces | Treat as screen_recording; skip zoom |
| Silence removal produces 0 segments | Skip silence removal; warn user "no silence detected" |
| Audio mastering pass 1 JSON parse fails | Re-run pass 1; if fails again, skip mastering and warn |
| Output file is 0 bytes or missing | Report error with full ffmpeg stderr; do NOT clean up intermediates |
| Disk space insufficient | Check available space before starting; warn if < 3x input file size |

---

## Reference Files

- `~/.claude/skills/video-edit/scripts/` — `detect_content.py`, `transcribe.py`, `parse_silence.py`,
  `remap_timestamps.py`, `detect_faces.py` (run with `"$PY"`; they write into `./video-work/`)
- `~/.claude/skills/video-edit/ffmpeg-chains.md` — exact ffmpeg filter chains
- `~/.claude/skills/video-edit/content-detection.md` — content type detection details
- `~/.claude/skills/video-config.json` — shared config: `python_venv`, silence defaults, loudness targets, brand

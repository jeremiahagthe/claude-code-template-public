# Overlay Assembly — ffmpeg filter_complex Reference

Technical reference for programmatically generating the ffmpeg `filter_complex`
chain used by `/video-finalize`. All commands here are production-tested patterns.

## Contents
- [Concepts](#concepts): input indexing, alpha decoding, timing, labels
- [Scale Guards](#scale-guards)
- [eof_action Usage](#eof_action-usage)
- [Overlay Compositing Chain](#overlay-compositing-chain)
- [B-roll Insertion](#b-roll-insertion): overlay with alpha fades
- [Complete Example: 3 Overlays + 1 B-roll Clip](#complete-example-3-overlays--1-b-roll-clip)
- [B-roll Library](#b-roll-library): folder layout, `broll-index.json`, matching rules
- [Chapter Markers](#chapter-markers)
- [Loudness Verification](#loudness-verification)
- [Troubleshooting](#troubleshooting)

---

## Concepts

### Input Indexing
ffmpeg inputs are zero-indexed:
- `0` = base video (`edited.mp4`)
- `1` = first overlay
- `2` = second overlay
- `N` = Nth overlay or B-roll clip

Stream selectors: `[0:v]` = video stream of input 0, `[0:a]` = audio stream of input 0.

### Decoding Overlays With Alpha
Put `-c:v libvpx-vp9` before every overlay `-i` (`-c:v libvpx` for VP8). ffmpeg's native
VP9 decoder ignores the WebM alpha channel, so every transparent pixel composites as black.
B-roll clips are opaque and need no decoder flag.

### Timing
An overlay stream starts at t=0. `enable='between(t,START,END)'` only switches drawing on
and off; it does not delay the stream. Shift every overlay and B-roll stream to its start
time with `setpts` (`PTS-STARTPTS+{START}/TB`), or it plays out while disabled and never shows.

### Label Convention
- `[ovK]` — scaled overlay K (ready for compositing)
- `[tmpK]` — intermediate result after compositing overlay K
- `[brK]` — scaled B-roll clip K (its composite also outputs `[tmpK]`: one chain, numbered in timeline order)
- `[final_video]` — the last label in the chain, used in `-map`

---

## Scale Guards

Every overlay and B-roll input MUST be scaled to match the base video resolution
before compositing. This prevents dimension mismatch errors.

### Overlay Scale (preserves transparency)
Overlays are transparent WebM files. Scale them to fit within the base frame
while preserving aspect ratio, then pad with transparent pixels to match exactly:

```
[K:v]scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ovK];
```

- `force_original_aspect_ratio=decrease` — scales down to fit, never up-scales beyond base
- `format=yuva420p` — ensures alpha channel is preserved through the scale
- `pad=...color=0x00000000` — transparent padding to fill any letterbox area
- `{W}` and `{H}` are the base video's width and height from ffprobe

### B-roll Scale (opaque)
B-roll clips are opaque. Scale to cover the full frame:

```
[K:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}[brK];
```

- `force_original_aspect_ratio=increase` — scales up to cover (may overshoot)
- `crop={W}:{H}` — center-crops any excess to exact base dimensions

---

## eof_action Usage

When an overlay stream is shorter than the base video (which is always the case
for timed overlays), ffmpeg needs to know what to do when the overlay stream
ends. Without `eof_action=pass`, ffmpeg may freeze or terminate.

```
overlay=enable='between(t,{START},{END})':eof_action=pass
```

- `eof_action=pass` — when the overlay stream ends, pass the main stream through unchanged
- `enable='between(t,START,END)'` — only composite during the specified time window
- Both are required together for timed overlays

Alternative `eof_action` values (for reference, do NOT use for this pipeline):
- `repeat` — repeats the last overlay frame (causes visual glitch)
- `endall` — ends all streams (terminates encoding early)

---

## Overlay Compositing Chain

### Pattern for N Overlays

For each overlay `K` (1 to N), generate two filter lines:

```
[K:v]setpts=PTS-STARTPTS+{START_K}/TB,scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ovK];
[{prev}][ovK]overlay=enable='between(t,{START_K},{END_K})':eof_action=pass[tmpK];
```

Where:
- `{prev}` = `0:v` when K=1, otherwise `tmpK-1`
- `{START_K}` = start time parsed from overlay filename
- `{END_K}` = START_K + overlay duration (from ffprobe)
- The final `[tmpN]` is renamed to `[final_video]` (or just use `[tmpN]` in `-map`)

### Python-style Pseudocode
```python
filters = []
prev_label = "0:v"

for k, overlay in enumerate(overlays, start=1):
    input_idx = k  # overlay inputs start at index 1
    start = overlay["start_time"]
    end = overlay["start_time"] + overlay["duration"]

    # Shift to start time, then scale guard with alpha preservation
    filters.append(
        f"[{input_idx}:v]setpts=PTS-STARTPTS+{start}/TB,"
        f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
        f"format=yuva420p,"
        f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov{k}]"
    )

    # Overlay composite
    out_label = f"tmp{k}" if k < len(overlays) else "final_video"
    filters.append(
        f"[{prev_label}][ov{k}]overlay="
        f"enable='between(t,{start},{end})':"
        f"eof_action=pass[{out_label}]"
    )
    prev_label = out_label

filter_complex = ";\n".join(filters)
```

---

## B-roll Insertion

B-roll replaces the base picture for its window (3–5 s). It is composited like an overlay, at full
opacity with 0.5 s alpha fades in and out, so the base video never has to be split and re-joined and
its duration can't change:

```
[K:v]trim=start=0:end={BROLL_DUR},setpts=PTS-STARTPTS,
  scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},
  format=yuva420p,
  colorchannelmixer=aa=1,
  fade=t=in:st=0:d=0.5:alpha=1,
  fade=t=out:st={BROLL_DUR_MINUS_05}:d=0.5:alpha=1,
  setpts=PTS+{BR_START}/TB[brK];
[{prev}][brK]overlay=enable='between(t,{BR_START},{BR_END})':eof_action=pass[tmpK];
```

- `trim` + `setpts=PTS-STARTPTS`: take the first `{BROLL_DUR}` seconds and restart timestamps at 0
- `force_original_aspect_ratio=increase` + `crop`: cover the frame, centre-crop the excess
- `format=yuva420p` + `colorchannelmixer=aa=1`: add an alpha channel, fully opaque
- `fade=…:alpha=1`: fade the alpha channel, not the picture (`st` counts from the clip's own 0)
- `setpts=PTS+{BR_START}/TB`: last, after the fades, moves the clip to its window
- B-roll clips are opaque: no decoder flag before their `-i`

Not used: `xfade`. It joins two streams end to end, so it needs the base split into segments around
every insertion and re-joined, and each transition shortens the result by its duration unless the
segments are padded.

---

## Complete Example: 3 Overlays + 1 B-roll Clip

### Scenario
- Base video: `edited.mp4` (1920x1080, 30fps, 5 minutes)
- Overlay 1: `001_counter_12.5s.webm` (starts 12.5s, duration 5.5s)
- Overlay 2: `002_flowchart_45.2s.webm` (starts 45.2s, duration 8.0s)
- Overlay 3: `003_quote_120.0s.webm` (starts 120.0s, duration 4.0s)
- B-roll: `tech/coding-screen-01.mp4` (insert at 80.0s, use 4.0s)

### Full Command
```bash
ffmpeg \
  -i ./video-work/edited.mp4 \
  -c:v libvpx-vp9 -i ./video-work/overlays/001_counter_12.5s.webm \
  -c:v libvpx-vp9 -i ./video-work/overlays/002_flowchart_45.2s.webm \
  -c:v libvpx-vp9 -i ./video-work/overlays/003_quote_120.0s.webm \
  -i ~/Videos/broll/tech/coding-screen-01.mp4 \
  -filter_complex "
    [1:v]setpts=PTS-STARTPTS+12.5/TB,scale=1920:1080:force_original_aspect_ratio=decrease,format=yuva420p,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov1];
    [0:v][ov1]overlay=enable='between(t,12.5,18.0)':eof_action=pass[tmp1];

    [2:v]setpts=PTS-STARTPTS+45.2/TB,scale=1920:1080:force_original_aspect_ratio=decrease,format=yuva420p,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov2];
    [tmp1][ov2]overlay=enable='between(t,45.2,53.2)':eof_action=pass[tmp2];

    [4:v]trim=start=0:end=4.0,setpts=PTS-STARTPTS,scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,format=yuva420p,colorchannelmixer=aa=1,fade=t=in:st=0:d=0.5:alpha=1,fade=t=out:st=3.5:d=0.5:alpha=1,setpts=PTS+80.0/TB[br1];
    [tmp2][br1]overlay=enable='between(t,80.0,84.0)':eof_action=pass[tmp3];

    [3:v]setpts=PTS-STARTPTS+120.0/TB,scale=1920:1080:force_original_aspect_ratio=decrease,format=yuva420p,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov3];
    [tmp3][ov3]overlay=enable='between(t,120.0,124.0)':eof_action=pass[final_video]
  " \
  -map "[final_video]" -map 0:a \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p \
  -c:a copy \
  -movflags +faststart \
  -y ./video-work/assembled.mp4 \
  2> ./video-work/ffmpeg-assembly.log
```
Redirecting stderr to the log (no `| tee`) keeps ffmpeg's own exit status as the command's status.

### Key Points in This Example

1. **Input order matters** — inputs are indexed 0-4 in declaration order. B-roll
   is input `[4:v]` because it is the 5th `-i` flag.

2. **Processing order = timeline order** — overlays and B-roll are processed in
   chronological order by start time (12.5s, 45.2s, 80.0s, 120.0s), NOT by
   input index. This ensures the chain labels (`tmp1`, `tmp2`, etc.) flow correctly.

3. **B-roll at input index 4 but processed 3rd** — the B-roll starts at 80.0s,
   which falls between overlay 2 (45.2s) and overlay 3 (120.0s) chronologically.
   So it is composited 3rd in the filter chain even though it is input index 4.

4. **Scale guards on every input** — overlays get `pad` with transparent fill;
   B-roll gets `crop` to fill the frame.

5. **eof_action=pass on every overlay** — prevents premature stream termination.

6. **Audio mapped from base only** — `-map 0:a` ensures only the original audio
   track is included, stream-copied. Overlays and B-roll contribute no audio.

7. **Alpha decoder and start shift on every overlay** — `-c:v libvpx-vp9` before each
   WebM `-i`, `setpts=...+{START}/TB` in each chain (B-roll: after its fades).

8. **-movflags +faststart** — moves the moov atom to the beginning of the file
   for faster web playback (progressive download / streaming).

---

## B-roll Library

The library lives at `broll_library` from `video-config.json` (default `~/Videos/broll/`). B-roll
matching runs only when `broll-index.json` exists there; without it, skip B-roll (it is optional, not
an error).

```
~/Videos/broll/
├── broll-index.json       # tag index (required for matching)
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

`broll-index.json` maps paths relative to the library to tags:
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

### Matching
1. Insertion points: talking-head stretches over 15 s with no overlay; topic shifts between
   transcript segments; abstract concepts ("growth", "process", "system", "workflow", "strategy")
   that benefit from a visual metaphor.
2. Take 3–5 keywords from the transcript text around each point.
3. Score every clip by tag overlap with those keywords; pick the highest, minimum 1 shared tag.
4. Window: 3–5 s during a natural pause or low-emphasis segment, at least 2 s from any overlay.
5. Result: an ordered list of (clip path, start, duration), merged with the overlays by start time.

---

## Chapter Markers

Only for videos over 5 minutes. Detect chapter starts in the transcript:
1. Long pauses: gaps over 1.5 s between segments
2. Topic-shift phrases: "now let's talk about", "moving on", "next", "siirrytään", "seuraavaksi"
3. Aim for a chapter every 2–5 minutes (3–8 for a 10–20 minute video); the first starts at 0
4. Name each chapter after the first sentence of its section

`./video-work/chapters.ffmeta` (times in ms with `TIMEBASE=1/1000`; each chapter ends where the next
starts, the last at the video's duration):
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
```

Embed with `-map_chapters 1` and keep the base's global tags with `-map_metadata 0` (SKILL.md Step 5).
`-map_metadata 1` would replace the global tags (title, description, date) with the chapter file's,
which has none. Don't set `-metadata encoder=`: the MP4 muxer overwrites it with its own version.

YouTube builds chapters from timestamps in the video description: the first must be `00:00`, at
least three in ascending order, each chapter at least 10 s long. Offer the same list as description
lines (`00:00 Introduction`) alongside the embedded markers.

---

## Loudness Verification

After assembly, verify the audio meets the delivery target in `video-config.json` →
`audio_mastering` (`target_lufs` → `LUFS`, `true_peak` → `TP`, `lra` → `LRA`; SKILL.md reads the
config). Write the literal values into the commands. Brace the variables (`${LUFS}`) in filter strings: in zsh an unbraced `$VAR:l…` is read as a
modifier and silently mangles the option.

### Measurement Command (pass 1)
```bash
ffmpeg -hide_banner -i ./video-work/assembled.mp4 \
  -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1 | sed -n '/^{/,/^}/p'
```

### Parsing the Output
The JSON block appears in stderr. The `input_*` fields are the measurement (`measured_*`
are pass-2 *options*, not output fields):
```json
{
  "input_i" : "-16.20",
  "input_tp" : "-2.10",
  "input_lra" : "8.50",
  "input_thresh" : "-26.80",
  "target_offset" : "0.03"
}
```

- `input_i` = integrated loudness (target: `target_lufs`)
- `input_tp` = true peak (must be ≤ `true_peak` dBTP)
- `input_lra` = loudness range
- `input_thresh` = loudness gate threshold
- `target_offset` = offset for pass 2

### Acceptance Criteria
- `input_i` within `target_lufs` ± 0.5 LU
- `input_tp` ≤ `true_peak` dBTP

### Correction (if needed)
If out of range, run pass 2 on the audio only (copy video), mapping the pass-1 fields to the
loudnorm options:
- `input_i` → `measured_i`
- `input_tp` → `measured_tp`
- `input_lra` → `measured_lra`
- `input_thresh` → `measured_thresh`
- `target_offset` → `offset`

**Pass 2 — Linear correction** (pass-1 values written in as literals):
```bash
ffmpeg -i ./video-work/assembled.mp4 \
  -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${I_IN}:measured_tp=${TP_IN}:measured_lra=${LRA_IN}:measured_thresh=${THR_IN}:offset=${OFFSET}:linear=true" \
  -c:v copy -c:a aac -b:a 192k -ar 48000 \
  -y ./video-work/loudness_fixed.mp4
```

The `linear=true` flag ensures the normalization is a simple gain adjustment
rather than dynamic range compression, preserving the character of the audio.
The audio must be re-encoded in this pass: a filtered stream can't be stream-copied.

**Re-verify** after correction:
```bash
ffmpeg -hide_banner -i ./video-work/loudness_fixed.mp4 \
  -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1 | sed -n '/^{/,/^}/p'
```

If still out of range after one correction pass, warn the user but do not loop
indefinitely. The audio may have characteristics (extremely wide dynamic range,
clipping) that prevent simple loudnorm correction.

---

## Troubleshooting

### "Stream specifier ':v' matches no streams"
An input file has no video stream. Check with:
```bash
ffprobe -v quiet -print_format json -show_streams {input_file}
```

### "Filter overlay has an unconnected output"
A label in the filter chain is defined but never consumed. Check that every
`[tmpK]` is used as input to the next filter or as the final `-map` target.

### "Cannot find a matching stream for pad"
The `pad` filter dimensions don't match. Ensure `{W}` and `{H}` are even numbers.
If the base video has odd dimensions, round up:
```python
W = base_width + (base_width % 2)
H = base_height + (base_height % 2)
```

### "Error initializing output stream -- encoder not found"
Missing codec. Ensure libx264 and aac are available:
```bash
ffmpeg -encoders | grep libx264
ffmpeg -encoders | grep aac
```

### Out of memory on many overlays
If compositing >10 overlays causes memory issues, batch them:
1. Composite overlays 1-5 → intermediate_1.mp4
2. Composite overlays 6-10 on intermediate_1.mp4 → intermediate_2.mp4
3. Continue until all overlays are applied

### Duration mismatch after assembly
If the assembled duration differs from the base by more than 1 s:
```bash
ffprobe -v quiet -print_format json -show_format ./video-work/edited.mp4
ffprobe -v quiet -print_format json -show_format ./video-work/assembled.mp4
```
Compare `duration` fields. The overlay pipeline should not change duration.
If it does, check for missing `eof_action=pass` or incorrect `enable` ranges.

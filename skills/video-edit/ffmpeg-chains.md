# ffmpeg Filter Chain Reference — /video-edit

Quick-reference for all ffmpeg commands and filter chains used in the video-edit pipeline.

---

## Silence Detection

```bash
ffmpeg -i "$INPUT" \
  -af "silencedetect=noise=-30dB:d=0.5" \
  -f null - 2>&1 | grep "silence_"
```

**Parameters:**
- `noise=-30dB` — threshold below which audio is "silence" (override: `--silence-threshold`)
- `d=0.5` — minimum silence duration in seconds (override: `--min-gap`)

**Output format (stderr):**
```
[silencedetect @ 0x...] silence_start: 5.234
[silencedetect @ 0x...] silence_end: 7.891 | silence_duration: 2.657
```

---

## Concat Demuxer (Silence Removal)

### Segment File Format (`segments.txt`)

```
file '/absolute/path/to/input.mp4'
inpoint 0.000
outpoint 5.384

file '/absolute/path/to/input.mp4'
inpoint 7.741
outpoint 15.200

file '/absolute/path/to/input.mp4'
inpoint 18.500
outpoint 42.100
```

**Rules:**
- Same file repeated for each segment (we're cutting from one source)
- `inpoint` = segment start time in seconds
- `outpoint` = segment end time in seconds
- Use absolute paths or `-safe 0` flag
- Each segment gets `PAUSE_PAD` (0.15s default) added as lead/tail

### Re-encode Command

```bash
ffmpeg -f concat -safe 0 -i ./video-work/segments.txt \
  -c:v libx264 -preset medium -crf 18 \
  -c:a aac -b:a 192k \
  -movflags +faststart \
  ./video-work/silence_removed.mp4
```

**Why re-encode instead of `-c copy`:**
- Concat demuxer with `inpoint`/`outpoint` on non-keyframe boundaries produces glitches with stream copy
- Re-encode guarantees clean cuts and perfect A/V sync
- `crf 18` is visually lossless for most content
- `movflags +faststart` moves moov atom to beginning for streaming

---

## Color Correction

```bash
ffmpeg -i "$INPUT" \
  -vf "colorbalance=rs=0.05:bs=-0.05,curves=preset=lighter:master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1',eq=brightness=0.05" \
  -c:v libx264 -preset medium -crf 18 \
  -c:a copy \
  -movflags +faststart \
  "$OUTPUT"
```

### Filter Breakdown

| Filter | Parameters | Effect |
|--------|-----------|--------|
| `colorbalance` | `rs=0.05:bs=-0.05` | Warm shift: +5% red shadows, -5% blue shadows |
| `curves` | `preset=lighter:master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1'` | Gentle S-curve contrast (lifts mids, deepens shadows slightly) |
| `eq` | `brightness=0.05` | Subtle brightness lift (+5%) |

**Curve control points explained:**
- `0/0` — pure black stays black
- `0.25/0.20` — shadows pulled down slightly (adds depth)
- `0.5/0.52` — midtones lifted slightly (adds light)
- `0.75/0.82` — highlights pushed up (adds brightness to upper mids)
- `1/1` — pure white stays white

**When to skip:** Screen recordings — preserves UI color accuracy.

---

## Audio Mastering (Two-Pass Loudnorm)

Targets come from `audio_mastering` in `~/.claude/skills/video-config.json`. Brace the variables
(`${LUFS}`) inside filter strings; zsh reads an unbraced `$VAR:l…` as a modifier.

```bash
read LUFS TP LRA < <(python3 -c "import json,os; a=json.load(open(os.path.expanduser('~/.claude/skills/video-config.json')))['audio_mastering']; print(a['target_lufs'], a['true_peak'], a['lra'])")
```

### Pass 1: Measurement (Full Mastering)

```bash
ffmpeg -i "$INPUT" -af \
  "highpass=f=80,lowpass=f=14000,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=200:t=q:w=1:g=2,deesser=i=0.4:m=s:f=0.5,acompressor=threshold=0.089:ratio=3:attack=5:release=50,loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1
```

### Pass 1: Measurement (Normalize Only — Screen Recording)

```bash
ffmpeg -i "$INPUT" -af \
  "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1
```

### Parsing Pass 1 JSON Output

The `loudnorm` filter with `print_format=json` outputs a JSON block at the end of stderr:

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

Extract these five values for pass 2:
- `input_i` — measured integrated loudness
- `input_tp` — measured true peak
- `input_lra` — measured loudness range
- `input_thresh` — measured threshold
- `target_offset` — passed as `offset`

**To extract in bash:**
```bash
# Capture stderr to file
ffmpeg -i "$INPUT" -af "..." -f null - 2> ./video-work/loudnorm_pass1.txt

# Extract JSON block (last 12 lines typically)
python3 -c "
import json, re, sys
text = open('./video-work/loudnorm_pass1.txt').read()
match = re.search(r'\{[^}]*input_i[^}]*\}', text, re.DOTALL)
if match:
    data = json.loads(match.group())
    print(json.dumps(data))
else:
    sys.exit(1)
"
```

### Pass 2: Linear Normalization (Full Mastering)

```bash
ffmpeg -i "$INPUT" -af \
  "highpass=f=80,lowpass=f=14000,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=200:t=q:w=1:g=2,deesser=i=0.4:m=s:f=0.5,acompressor=threshold=0.089:ratio=3:attack=5:release=50,loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${input_i}:measured_tp=${input_tp}:measured_lra=${input_lra}:measured_thresh=${input_thresh}:offset=${target_offset}:linear=true" \
  -c:v copy \
  -movflags +faststart \
  "$OUTPUT"
```

### Pass 2: Linear Normalization (Normalize Only)

```bash
ffmpeg -i "$INPUT" -af \
  "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${input_i}:measured_tp=${input_tp}:measured_lra=${input_lra}:measured_thresh=${input_thresh}:offset=${target_offset}:linear=true" \
  -c:v copy \
  -movflags +faststart \
  "$OUTPUT"
```

### Audio Filter Chain Breakdown

| Filter | Parameters | Purpose |
|--------|-----------|---------|
| `highpass` | `f=80` | Remove rumble/low-frequency noise below 80 Hz |
| `lowpass` | `f=14000` | Remove hiss/high-frequency noise above 14 kHz |
| `equalizer` | `f=3000:t=q:w=1:g=3` | Presence boost: +3 dB at 3 kHz (vocal clarity) |
| `equalizer` | `f=200:t=q:w=1:g=2` | Warmth boost: +2 dB at 200 Hz (body/fullness) |
| `deesser` | `i=0.4:m=s:f=0.5` | Reduce sibilance (s/sh/ch sounds), split mode, 50% frequency |
| `acompressor` | `threshold=0.089:ratio=3:attack=5:release=50` | Dynamic range compression. threshold=0.089 is LINEAR amplitude (~-21 dBFS). NOT a dB string. |
| `loudnorm` | `I=${LUFS}:TP=${TP}:LRA=${LRA}` | Targets from `audio_mastering` in `video-config.json`: integrated LUFS, true peak dBTP, loudness range |

### Critical Notes

1. **`acompressor` threshold is LINEAR amplitude**, not dB. `0.089` = approximately -21 dBFS. Using a dB string here (e.g., `-21dB`) will NOT work correctly in all ffmpeg versions.

2. **`deesser`** is for sibilance reduction. Do NOT confuse with `adeclick` (click/pop remover).

3. **Two-pass is mandatory** for accurate normalization. Single-pass `loudnorm` uses dynamic mode which is imprecise and can sound pumpy. Pass 2 with `linear=true` and measured values gives broadcast-quality results.

4. **Pass 2 uses `-c:v copy`** — no video re-encode needed since we're only processing audio.

5. **Filter order matters:** highpass → lowpass → EQ → deesser → compressor → loudnorm. EQ before compression ensures the compressor responds to the equalized signal. Loudnorm must be last.

---

## Zoom/Crop Filter Examples

### Static Crop (centered on face)

```
crop=iw/1.3:ih/1.3:(iw-iw/1.3)/2+{x_offset}:(ih-ih/1.3)/2+{y_offset},scale={W}:{H}
```

Where:
- `1.3` = zoom factor (130% = punched-in)
- `x_offset`, `y_offset` = pixel offset from center to face position
- `scale={W}:{H}` = restore to original resolution after crop

### Dynamic Zoom (time-based switching)

For time-varying zoom, use ffmpeg expressions with `between(t,start,end)`:

```
crop='if(between(t,0,5.2),iw/1.0,if(between(t,5.2,9.8),iw/1.3,iw/1.5))':'if(between(t,0,5.2),ih/1.0,if(between(t,5.2,9.8),ih/1.3,ih/1.5))':'(iw-out_w)/2+{x_expr}':'(ih-out_h)/2+{y_expr}',scale={W}:{H}
```

### Eased Transitions (2-frame interpolation)

For smooth transitions between zoom levels, interpolate over a small window:

```python
# Generate ffmpeg expression for smooth zoom
def zoom_expr(zoom_plan, fps):
    """Generate crop width expression with 2-frame ease."""
    ease_frames = 2
    ease_duration = ease_frames / fps
    parts = []
    for i, entry in enumerate(zoom_plan):
        start, end, zoom = entry["start"], entry["end"], entry["zoom"]
        # Add ease-in at the start of each segment (except first)
        if i > 0:
            prev_zoom = zoom_plan[i-1]["zoom"]
            ease_start = start
            ease_end = start + ease_duration
            # Linear interpolation between previous and current zoom
            parts.append(
                f"between(t,{ease_start},{ease_end})*"
                f"(iw/({prev_zoom}+(({zoom}-{prev_zoom})*(t-{ease_start})/{ease_duration})))"
            )
            parts.append(f"between(t,{ease_end},{end})*(iw/{zoom})")
        else:
            parts.append(f"between(t,{start},{end})*(iw/{zoom})")
    return "+".join(parts)
```

### Zoompan Alternative (for smooth continuous motion)

```
zoompan=z='if(between(in_time,0,5),1.0,if(between(in_time,5,10),1.3,1.5))':x='iw/2-(iw/zoom/2)+{face_x_offset}':y='ih/2-(ih/zoom/2)+{face_y_offset}':d=1:s={W}x{H}:fps={FPS}
```

**Note:** `zoompan` processes frame-by-frame and is significantly slower than `crop+scale`. Use `crop+scale` for discrete zoom levels; use `zoompan` only when continuous smooth motion is required.

---

## Loudness Verification

After final encode, verify the output meets broadcast standards:

```bash
ffmpeg -i ./video-work/edited.mp4 \
  -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1
```

Check that `input_i` (the file's measured loudness) is within `${LUFS}` ± 0.5 LU and `input_tp` ≤ `${TP}`. If not, the mastering step may need re-running. (`output_i` is what loudnorm would produce, so it always reads on target.)

---

## Useful Probe Commands

### Full stream info
```bash
ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT"
```

### Duration only
```bash
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$INPUT"
```

### Resolution only
```bash
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$INPUT"
```

### FPS only
```bash
ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate -of default=noprint_wrappers=1:nokey=1 "$INPUT"
```

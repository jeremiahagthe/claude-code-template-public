# ffmpeg Filter Chain Reference — /video-edit

Why each ffmpeg command in the pipeline looks the way it does. SKILL.md has the commands to run;
`LUFS`, `TP` and `LRA` are the `audio_mastering` values from `video-config.json`.

## Contents
- [Silence detection](#silence-detection)
- [Concat demuxer (silence removal)](#concat-demuxer-silence-removal)
- [Zoom (zoompan)](#zoom-zoompan)
- [Color correction](#color-correction)
- [Audio mastering (two-pass loudnorm)](#audio-mastering-two-pass-loudnorm)
- [Loudness verification](#loudness-verification)
- [Probe one-liners](#probe-one-liners)

---

## Silence detection

```bash
ffmpeg -i "$INPUT" -af "silencedetect=noise=-30dB:d=0.5" -f null - 2>&1 | grep "silence_"
```

- `noise=-30dB`: level below which audio counts as silence (`--silence-threshold`)
- `d=0.5`: shortest silence reported, seconds (`--min-gap`)

stderr output, one pair per silence (a file that ends in silence gets its `silence_end` at EOF):
```
[silencedetect @ 0x...] silence_start: 5.234
[silencedetect @ 0x...] silence_end: 7.891 | silence_duration: 2.657
```
`parse_silence.py` clamps a negative `silence_start` (audio pre-roll) to 0 and keeps no head segment
when the file opens in silence.

---

## Concat demuxer (silence removal)

`segments.txt`, written by `parse_silence.py`:
```
file '/absolute/path/to/input.mp4'
inpoint 0.000
outpoint 5.384

file '/absolute/path/to/input.mp4'
inpoint 7.741
outpoint 15.200
```

- One source file repeated per kept segment; `-safe 0` allows the absolute path
- Each segment keeps `PAUSE_PAD` (0.15 s default) of the silence on both sides

```bash
ffmpeg -f concat -safe 0 -segment_time_metadata 1 -i ./video-work/segments.txt \
  -vf "select=concatdec_select" -af "aselect=concatdec_select,aresample=async=1" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart \
  ./video-work/silence_removed.mp4
```

Why re-encode instead of `-c copy`: `inpoint`/`outpoint` rarely land on keyframes, and stream copy then
glitches at the cuts. CRF 18 is visually lossless for most content; `+faststart` moves the moov atom to
the front for streaming.

Why `-segment_time_metadata 1` and `concatdec_select`: the demuxer does not cut exactly. It seeks each
segment to the keyframe before `inpoint` and passes every packet from there, and the encoder keeps the
extra audio with crushed timestamps. The file then holds more audio than video (one cut on a test
clip: 8.30 s of video, 9.26 s of decoded audio) and speech lands later after every cut. The option
tags each frame with its segment's window; `select`/`aselect=concatdec_select` drop the frames outside
it, and `aresample=async=1` fills the few-millisecond gaps that leaves in the audio at each cut.

---

## Zoom (zoompan)

`zoom_plan.py` writes the filter to `./video-work/zoom_filter.txt`:
```
fps={FPS},zoompan=z='{zoom(it)}':x='({cx(it)})*iw-iw/zoom/2':y='({cy(it)})*ih-ih/zoom/2':d=1:s={W}x{H}:fps={FPS}
```

- `zoom(it)`, `cx(it)`, `cy(it)` are flat sums of `gte(it,START)*lt(it,END)*VALUE` terms, one per plan
  entry; a zoom change adds a 2-frame linear ramp term. `it` is the input timestamp in seconds.
- `cx`, `cy` are the face centre (0–1) for the entry; zoompan clamps `x`/`y` to the frame, so a face
  near an edge never reveals a border.
- `d=1` emits exactly one output frame per input frame. `fps=` must be the source rate: zoompan's
  default is 25. The leading `fps` filter makes variable-frame-rate input constant first, so the frame
  count stays aligned with the audio.
- `s={W}x{H}` keeps the source resolution.

Why not `crop` with time expressions: crop evaluates `w`/`h` only at configuration (and on a command
or input size change); only `x`/`y` are evaluated per frame. A `w` like
`if(between(t,0,5),iw,iw/1.3)` is computed once with `t` = NAN and applies the last branch to the whole
video. Use crop for a fixed zoom with a moving pan; use zoompan when the zoom level changes over time.

Single static zoom, centred on a face at relative (`cx`, `cy`):
```
crop=iw/1.3:ih/1.3:min(max(cx*iw-iw/1.3/2\,0)\,iw-iw/1.3):min(max(cy*ih-ih/1.3/2\,0)\,ih-ih/1.3),scale={W}:{H}
```

---

## Color correction

```bash
ffmpeg -i "$INPUT" \
  -vf "colorbalance=rs=0.05:bs=-0.05,curves=master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1',eq=brightness=0.05" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart "$OUTPUT"
```

| Filter | Parameters | Effect |
|---|---|---|
| `colorbalance` | `rs=0.05:bs=-0.05` | Warm shift: +5% red, -5% blue in the shadows |
| `curves` | `master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1'` | Gentle S-curve: deeper shadows, lifted mids and highlights |
| `eq` | `brightness=0.05` | Subtle brightness lift |

Curve points: `0/0` and `1/1` keep black and white; `0.25/0.20` pulls shadows down; `0.5/0.52` lifts
mids; `0.75/0.82` brightens upper mids. Don't add `preset=lighter`: `master` overrides it, so the
output is identical.

Skip for screen recordings: UI colours must stay exact.

---

## Audio mastering (two-pass loudnorm)

Full chain (talking head, mixed), in this order:
```
highpass=f=80,lowpass=f=14000,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=200:t=q:w=1:g=2,deesser=i=0.4,acompressor=threshold=0.089:ratio=3:attack=5:release=50,loudnorm=…
```
Normalize only (screen recordings, `--no-audio-master`): `loudnorm=…` alone.

| Filter | Parameters | Purpose |
|---|---|---|
| `highpass` | `f=80` | Remove rumble below 80 Hz |
| `lowpass` | `f=14000` | Remove hiss above 14 kHz |
| `equalizer` | `f=3000:t=q:w=1:g=3` | Presence: +3 dB at 3 kHz (vocal clarity) |
| `equalizer` | `f=200:t=q:w=1:g=2` | Warmth: +2 dB at 200 Hz |
| `deesser` | `i=0.4` | Sibilance reduction at intensity 0.4; `m` (treble ducking) and `f` (original frequency content kept) stay at their 0.5 defaults |
| `acompressor` | `threshold=0.089:ratio=3:attack=5:release=50` | Compression; `threshold` is linear amplitude (0.089 ≈ -21 dBFS) |
| `loudnorm` | `I=${LUFS}:TP=${TP}:LRA=${LRA}` | Integrated loudness, true peak, loudness range targets |

Notes:
1. `deesser` options are numbers from 0 to 1 (`i`, `m`, `f`) plus output mode `s=i|o|e`. A letter in
   `m` (`m=s`) is a parse error that fails the whole command.
2. `deesser` is not `adeclick` (a click and pop remover).
3. Filter order matters: EQ before compression so the compressor reacts to the equalized signal;
   loudnorm last.
4. Two passes: single-pass loudnorm runs in dynamic mode, which is less precise and can pump. Pass 2
   with the measured values and `linear=true` applies one clean gain.
5. Pass 2 stream-copies video (`-c:v copy`) and re-encodes audio with `-c:a aac -b:a 192k -ar 48000`:
   a filtered stream can't be copied, and the explicit rate stops loudnorm's 192 kHz dynamic-mode
   output from reaching the encoder.

### Pass 1 output

The JSON block at the end of stderr:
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
Pass 2 options take: `input_i` → `measured_i`, `input_tp` → `measured_tp`, `input_lra` →
`measured_lra`, `input_thresh` → `measured_thresh`, `target_offset` → `offset`.

Extract it from a saved stderr file:
```bash
python3 -c "
import json, re, sys
m = re.search(r'\{[^}]*input_i[^}]*\}', open('./video-work/loudnorm_pass1.txt').read(), re.S)
print(json.dumps(json.loads(m.group()))) if m else sys.exit('no loudnorm JSON in pass 1 output')
"
```

---

## Loudness verification

```bash
ffmpeg -hide_banner -i ./video-work/edited.mp4 -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p'
```
Pass when `input_i` (the file's measured loudness) is within `${LUFS}` ± 0.5 LU and `input_tp` ≤
`${TP}`. `output_i` is what loudnorm *would* produce, so it always reads on target.

---

## Probe one-liners

```bash
ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT"                                    # everything
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$INPUT"            # duration
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$INPUT"               # resolution
ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate -of default=noprint_wrappers=1:nokey=1 "$INPUT"  # fps
```

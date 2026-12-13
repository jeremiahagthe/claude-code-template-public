---
name: video-edit
description: >
  Edits raw camera or screen footage into a clean cut: word-level transcript (faster-whisper, OpenAI
  API fallback), silence removal, face-tracked zoom on emphasis, warm colour correction and two-pass
  loudness mastering, adapted to talking-head, screen-recording or mixed content. Use when someone says
  "edit this video", "clean up this footage", "cut the silences", "process this recording", "video
  edit", or hands over a raw .mp4/.mov to tidy up. First step of the long-form pipeline. Not for
  describing or summarizing a video (use video-analyze), motion-graphics overlays (video-animate), ad
  cuts (video-ad), compositing the upload-ready file (video-finalize), or DaVinci Resolve timeline work.
allowed-tools: Read, Write, Glob, Grep, AskUserQuestion, Bash(ffmpeg *), Bash(ffprobe *), Bash(mkdir *)
---

# /video-edit — Automated Video Editing Pipeline

Pipeline: **video-edit** → video-animate → video-finalize; video-ad cuts ads from this skill's output;
video-analyze stands alone.

**Input:** a raw MP4/MOV. **Output:** `./video-work/edited.mp4` + `./video-work/transcript.json`
(word-level, on the edited timeline). Run the steps in order; on any failure stop and report the exact
ffmpeg/Python stderr.

Shell variables don't persist between Bash calls. `$INPUT_FILE`, `$PY`, `${LUFS}` and the like below
are placeholders: write the literal values into every command (or re-declare them in the same call).
Brace variables inside filter strings (`${LUFS}`): zsh reads an unbraced `$VAR:l…` as a modifier.

## Reference files

- [ffmpeg-chains.md](ffmpeg-chains.md): every filter chain, parameter by parameter, and why
- [content-detection.md](content-detection.md): content-type thresholds, zoom keyword rules, mixed content
- `${CLAUDE_SKILL_DIR}/scripts/`: `detect_content.py`, `transcribe.py`, `parse_silence.py`,
  `remap_timestamps.py`, `detect_faces.py`, `zoom_plan.py`. Run them with `"$PY"`; they read and
  write `./video-work/`

## Step 0: Pre-flight

1. **Config.** Read `${CLAUDE_SKILL_DIR}/../video-config.json` with the Read tool; `$CFG` = that path.
   `$PY` = its `python_venv` resolved against the config's folder; the default is
   `${CLAUDE_SKILL_DIR}/../video-venv/bin/python3`.
2. **Dependencies.** Run `ffmpeg -version` and `ffprobe -version`; if either is missing, stop:
   `brew install ffmpeg` (macOS) or `apt install ffmpeg` (Linux). Then run
   `"$PY" -c "import faster_whisper, mediapipe, cv2"`. If that fails, create the venv once (needs `uv`;
   never `pip install` into the system Python, which PEP 668 refuses):
   ```bash
   uv venv --python <python_version> "<config folder>/video-venv"
   uv pip install --python "<config folder>/video-venv/bin/python3" <every entry of python_packages>
   ```
   Keep the exact pins from the config. `mediapipe==0.10.21` is the last release whose wheel ships the
   `mp.solutions` face detector the scripts use, and it has no wheels past Python 3.12.
3. **Input.** Use the file the user names; otherwise list `.mp4`/`.mov` in the current directory and ask
   if there are several. Store the absolute path as `$INPUT_FILE`.
4. **Flags** (inline from the user, defaults from the config):

   | Flag | Default | Effect |
   |---|---|---|
   | `--lang en\|fi` | `default_language` (`auto`) | Force the transcription language |
   | `--api` | off | Use the OpenAI Whisper API instead of local |
   | `--silence-threshold` | `silence_removal.threshold_db` (-30) | dB below which audio counts as silence |
   | `--min-gap` | `silence_removal.min_gap_s` (0.5) | Shortest silence that gets cut, seconds |
   | `--pause` | `silence_removal.natural_pause_s` (0.15) | Padding kept at each side of a cut, seconds |
   | `--no-zoom` / `--no-color` | off | Skip Step 4 / Step 5 |
   | `--no-audio-master` | off | Normalize only (no EQ/compression) in Step 6 |

   Keep `--pause` under half of `--min-gap`: padding wider than the shortest cut makes neighbouring
   segments overlap and repeat audio.
5. **Work folder.** If `./video-work/` exists, ask: overwrite, rename to `video-work-{YYYYMMDD-HHmmss}/`
   (default), or cancel. Then `mkdir -p ./video-work`.
6. **Disk space.** Check `df -h .`; warn if free space is under 3× the input file size.

## Step 1: Probe and detect content type

```bash
ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT_FILE"
```
Store `WIDTH`, `HEIGHT`, `FPS` (the `r_frame_rate` fraction, e.g. `30000/1001`), `DURATION`, video and
audio codecs, channels and sample rate; show them as a table. Then:

```bash
"$PY" "${CLAUDE_SKILL_DIR}/scripts/detect_content.py" "$INPUT_FILE"
```
It prints `content_type` (`talking_head` | `screen_recording` | `mixed`), `face_ratio` and
`static_ratio`. Store `$CONTENT_TYPE` and report all three. This decides Steps 4–6:

| Content type | Zoom | Color | Audio |
|---|---|---|---|
| talking_head | 3 levels | Full chain | Full mastering |
| screen_recording | Skip | Skip (keeps UI colours exact) | Normalize only |
| mixed | Only where a face is detected | Full chain; skip if `static_ratio` > 0.5 | Full mastering |

Silence removal always runs.

## Step 2: Transcribe

Local (default): `medium` model, CPU int8, word timestamps, VAD filter. The model (~1.5 GB) downloads on
first run; warn that this takes a few minutes.
```bash
"$PY" "${CLAUDE_SKILL_DIR}/scripts/transcribe.py" "$INPUT_FILE" "$LANG_FLAG"   # auto|en|fi → ./video-work/transcript.json
```

API fallback (local failed, or `--api`). The key comes from `OPENAI_API_KEY` in the environment, never
from the config; if unset, ask the user to export it. This uploads the audio to OpenAI and is billed.
```bash
ffmpeg -i "$INPUT_FILE" -vn -acodec pcm_s16le -ar 16000 -ac 1 ./video-work/audio.wav
curl -s https://api.openai.com/v1/audio/transcriptions \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -F file=@./video-work/audio.wav -F model=whisper-1 -F response_format=verbose_json \
  -F 'timestamp_granularities[]=word' -F 'timestamp_granularities[]=segment' \
  -o ./video-work/api_transcript.json
```
Convert it to the local format: `segments[]` of `{start, end, text, words[]}`, each top-level `words`
entry (`word`, `start`, `end`) placed in the segment whose range contains its start.

Check that `transcript.json` has segments; report "Transcribed {N} segments in {language}".

## Step 3: Remove silences

```bash
ffmpeg -i "$INPUT_FILE" -af "silencedetect=noise=${SILENCE_THRESHOLD}dB:d=${MIN_GAP}" -f null - 2>&1 \
  | grep "silence_" \
  | "$PY" "${CLAUDE_SKILL_DIR}/scripts/parse_silence.py" "$PAUSE_PAD" "$DURATION" "$INPUT_FILE"
```
This writes `segments.txt` (concat demuxer list) and `segment_map.json`; 0 silences gives one segment
spanning the whole file, so warn "no silence detected" and carry on. Re-encode (stream copy glitches
on non-keyframe cut points) and keep the `concatdec_select` filters: without them the audio from the
keyframe before each `inpoint` stays in, and speech drifts later after every cut:
```bash
ffmpeg -f concat -safe 0 -segment_time_metadata 1 -i ./video-work/segments.txt \
  -vf "select=concatdec_select" -af "aselect=concatdec_select,aresample=async=1" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart \
  ./video-work/silence_removed.mp4
"$PY" "${CLAUDE_SKILL_DIR}/scripts/remap_timestamps.py"   # transcript.json → post-cut timeline
```
Report "Cut {removed_duration}s of silence ({total_silences} gaps). New duration: {new}s".
`$CURRENT_VIDEO` = `./video-work/silence_removed.mp4`.

## Step 4: Intelligent zoom

Skip if `$CONTENT_TYPE` is `screen_recording` or `--no-zoom` was passed.

1. Face boxes, ~4 samples/s, on the cut video → `./video-work/face_data.json`:
   ```bash
   "$PY" "${CLAUDE_SKILL_DIR}/scripts/detect_faces.py" ./video-work/silence_removed.mp4
   ```
   0 faces detected: treat the video as `screen_recording`, skip zoom (and Step 5), and say so.
2. Zoom plan + filter. Levels come from the config `zoom` block (normal 1.0, `punched_in_scale` 1.3 for
   emphasis words and questions, `tight_scale` 1.5 for "!" and superlatives); holds stay between 1.5 s
   and `max_hold_s` (7 s); each change eases over 2 frames; mixed content zooms only where a face is
   seen. Rules and keyword lists: [content-detection.md](content-detection.md).
   ```bash
   "$PY" "${CLAUDE_SKILL_DIR}/scripts/zoom_plan.py" "$CFG" "$CONTENT_TYPE" "$FPS"
   ```
   It writes `zoom_plan.json` and `zoom_filter.txt` (`fps` + `zoompan`, face-centred) and prints the
   number of zoom changes.
3. Apply:
   ```bash
   ffmpeg -i ./video-work/silence_removed.mp4 -vf "$(cat ./video-work/zoom_filter.txt)" \
     -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart ./video-work/zoomed.mp4
   ```
   `$CURRENT_VIDEO` = `./video-work/zoomed.mp4`.

## Step 5: Color correction

Skip for `screen_recording`, for `mixed` with `static_ratio` > 0.5, or with `--no-color`.
```bash
ffmpeg -i "$CURRENT_VIDEO" \
  -vf "colorbalance=rs=0.05:bs=-0.05,curves=master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1',eq=brightness=0.05" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart ./video-work/color_corrected.mp4
```
Warm shift, gentle S-curve, small brightness lift. `colorbalance` and `curves` work in RGB, so without
`-pix_fmt yuv420p` libx264 writes 4:4:4 H.264, which QuickTime, phones and many players can't play.
`$CURRENT_VIDEO` = `./video-work/color_corrected.mp4`.

## Step 6: Audio mastering (two-pass loudnorm)

Targets: `audio_mastering` in the config → `LUFS` (`target_lufs`), `TP` (`true_peak`), `LRA` (`lra`).
`$CHAIN` is the processing before loudnorm: empty for normalize-only (screen recordings,
`--no-audio-master`), otherwise:
```
highpass=f=80,lowpass=f=14000,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=200:t=q:w=1:g=2,deesser=i=0.4,acompressor=threshold=0.089:ratio=3:attack=5:release=50,
```

**Pass 1, measure.** Save stderr and pull out the last JSON block:
```bash
ffmpeg -hide_banner -i "$CURRENT_VIDEO" -af "${CHAIN}loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2> ./video-work/loudnorm_pass1.txt
```
Read `input_i`, `input_tp`, `input_lra`, `input_thresh` and `target_offset`. If there is no JSON block,
re-run pass 1 once; if it fails again, skip mastering, copy `$CURRENT_VIDEO` to `edited.mp4`, and warn.

**Pass 2, apply.** Measured values go back in; `linear=true` makes it a clean gain change:
```bash
ffmpeg -i "$CURRENT_VIDEO" -af "${CHAIN}loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${input_i}:measured_tp=${input_tp}:measured_lra=${input_lra}:measured_thresh=${input_thresh}:offset=${target_offset}:linear=true" \
  -c:v copy -c:a aac -b:a 192k -ar 48000 -movflags +faststart ./video-work/edited.mp4
```
Video is stream-copied; audio must be re-encoded (a filtered stream can't be copied).

## Step 7: Verify, fix, report

1. Probe `./video-work/edited.mp4`. It must exist, be non-empty, and be shorter than the input (unless
   no silence was cut). If not: report the ffmpeg stderr and keep every intermediate file.
2. Loudness:
   ```bash
   ffmpeg -hide_banner -i ./video-work/edited.mp4 -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p'
   ```
   Pass: `input_i` within `${LUFS}` ± 0.5 LU and `input_tp` ≤ `${TP}`. (`output_i` is what loudnorm
   *would* produce, so it always reads on target.) Fail: re-run Step 6 once from `$CURRENT_VIDEO`; if
   it still fails, keep the file and report the measured values.
3. `transcript.json` has segments, and the last segment ends within 1 s of the new duration.
4. Report:
   ```
   === Video Edit Complete ===
   Input:    {filename} ({original_duration}s, {resolution})
   Output:   ./video-work/edited.mp4 ({new_duration}s)
   Content:  {content_type}    Language: {language}
   Silence:  removed {removed_duration}s ({silence_count} gaps)
   Loudness: {input_i} LUFS, {input_tp} dBTP
   Zoom:     {applied ({zoom_changes} changes)|skipped}    Color: {applied|skipped}
   Audio:    {full_mastering|normalize_only}
   Transcript: ./video-work/transcript.json ({segment_count} segments)
   Next: /video-animate for overlays, or /video-ad for ad cuts
   ```

## Cleanup

Ask "Clean up intermediate files? (Y/n)", default yes. Remove `silence_removed.mp4`, `zoomed.mp4`,
`color_corrected.mp4`, `audio.wav`, `loudnorm_pass1.txt`. Keep `edited.mp4`, `transcript.json`,
`face_data.json`, `zoom_plan.json`, `segment_map.json`. Never delete anything after a failed step.

## Errors

| Error | Action |
|---|---|
| ffmpeg/ffprobe missing | Stop: `brew install ffmpeg` (macOS) or `apt install ffmpeg` (Linux) |
| `import mediapipe` / `mp.solutions` fails | The venv has a different mediapipe; recreate it with the pinned `python_packages` |
| faster-whisper download or run fails | API fallback; needs `OPENAI_API_KEY` exported |
| 0 faces detected | Treat as `screen_recording`; skip zoom and color |
| 0 silences detected | Continue with the single full-length segment; warn "no silence detected" |
| Loudnorm JSON missing twice | Skip mastering; warn |
| Output missing or 0 bytes | Report full ffmpeg stderr; keep intermediates |

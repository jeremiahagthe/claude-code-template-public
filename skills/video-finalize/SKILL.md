---
name: video-finalize
description: >
  Assembles the upload-ready video: composites the transparent overlay WebMs from video-animate and
  optional tagged B-roll onto the edited video, verifies loudness, embeds title, description and chapter
  markers, and writes a single YouTube-ready MP4 (./video-work/final.mp4). Use when someone says
  "video finalize", "finalize video", "assemble final", "put it all together", "build final video",
  "add the overlays to the video" or "add chapters". Last step of the long-form pipeline. Not for
  cutting or cleaning raw footage (use video-edit), rendering the overlays themselves (video-animate),
  short ad cuts (video-ad), or describing a video (video-analyze).
allowed-tools: Read, Write, Glob, Grep, AskUserQuestion, Bash(ffmpeg *), Bash(ffprobe *)
---

# /video-finalize — Assembly Pipeline

Pipeline: video-edit → video-animate → **video-finalize**; video-ad branches off the edit;
video-analyze stands alone.

Composites overlays and optional B-roll onto `./video-work/edited.mp4` and writes
`./video-work/final.mp4`. Run the steps in order; on any failure stop and report.

Shell variables don't persist between Bash calls: `W`, `H`, `${LUFS}` and the like below are
placeholders. Write literal values into every command. Brace variables inside filter strings.

## Reference

[overlay-assembly.md](overlay-assembly.md): filter_complex construction, alpha decoding, timing, scale
guards, a complete worked example, B-roll library format and matching, chapter detection,
loudness correction, troubleshooting. Read it before Step 3.

## Rules

- **Audio comes from the base video, stream-copied** (`-map 0:a -c:a copy`). /video-edit mastered it.
  Only a loudness correction (Step 4) re-encodes it.
- **Never change duration or drop frames.** B-roll replaces picture for its window; it never extends the
  video.
- **Every overlay input** gets `-c:v libvpx-vp9` before its `-i` (keeps alpha), a `setpts` shift to its
  start time, a scale guard to `W`×`H`, and `eof_action=pass`.
- **Fail loudly.** Non-zero ffmpeg exit: read `./video-work/ffmpeg-assembly.log`, diagnose, report.
- **Ask before overwriting** an existing `./video-work/final.mp4`.

## Step 0: Pre-flight

1. `ffmpeg -version` and `ffprobe -version`; if either is missing, stop and ask the user to install
   ffmpeg.
2. `./video-work/edited.mp4` must exist; if not, stop: "Run /video-edit first."
   `./video-work/transcript.json` is needed for B-roll matching and chapters.
3. Read `${CLAUDE_SKILL_DIR}/../video-config.json` with the Read tool: `broll_library` (default
   `~/Videos/broll/`) and `audio_mastering` → `LUFS` (`target_lufs`), `TP` (`true_peak`), `LRA` (`lra`).
4. If `./video-work/final.mp4` exists, ask: overwrite or cancel.

## Step 1: Inventory

1. Probe the base:
   ```bash
   ffprobe -v quiet -print_format json -show_format -show_streams ./video-work/edited.mp4
   ```
   Store `W`, `H`, fps, duration, codecs.
2. Overlays: every `./video-work/overlays/*.webm`, named `NNN_type_STARTs.webm` (e.g.
   `001_counter_12.5s.webm` starts at 12.5 s). Probe each one's duration;
   `END` = `START` + duration:
   ```bash
   ffprobe -v error -show_entries format=duration -of csv=p=0 ./video-work/overlays/001_counter_12.5s.webm
   ```
3. B-roll is available only if `<broll_library>/broll-index.json` exists. Otherwise skip B-roll
   silently: it is optional.
4. Report: base resolution and duration, overlays (file, start, end), B-roll available or not.

## Step 2: B-roll matching (only with a library)

Find insertion points in the transcript (talking-head stretches over 15 s with no overlay, topic
changes, abstract concepts), score clips by tag overlap with 3–5 keywords from the surrounding text
(at least 1 shared tag), and give each a 3–5 s window at a pause, at least 2 s from any overlay. Rules
and index format: [overlay-assembly.md](overlay-assembly.md#b-roll-library). Show the picks
(time, clip, matched tags) before assembling.

## Step 3: Assemble

Skip when there are no overlays and no B-roll: Step 4 and 5 then read `edited.mp4` directly.

Build one ffmpeg command: base as input 0, then each overlay (with `-c:v libvpx-vp9`) and B-roll clip.
Chain the layers **in timeline order**, each feeding the next:
```
[K:v]setpts=PTS-STARTPTS+{START}/TB,scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ovK];
[{prev}][ovK]overlay=enable='between(t,{START},{END})':eof_action=pass[tmpK];
```
`{prev}` is `0:v` for the first layer; name the last output `[final_video]`. B-roll uses the opaque
scale-and-crop chain with 0.5 s alpha fades, also as an overlay (see
[overlay-assembly.md](overlay-assembly.md#b-roll-insertion)). Overlapping overlays stack (later on top);
B-roll goes under any overlay in the same window.

```bash
ffmpeg -y -i ./video-work/edited.mp4 \
  -c:v libvpx-vp9 -i ./video-work/overlays/001_counter_12.5s.webm \
  -filter_complex "…" \
  -map "[final_video]" -map 0:a -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart \
  ./video-work/assembled.mp4 2> ./video-work/ffmpeg-assembly.log
```
The exit status is ffmpeg's own; the full log is in the file. Then check: `assembled.mp4` duration
within 1 s of the base, `W`×`H` unchanged. Extract a frame from the middle of each overlay window and
look at it with the Read tool: the overlay must be visible and its transparent areas must show the
video, not black.
```bash
ffmpeg -y -ss 15.0 -i ./video-work/assembled.mp4 -frames:v 1 ./video-work/check_001.jpg
```
On a failed check, fix the chain (troubleshooting in overlay-assembly.md) and run Step 3 again once.

## Step 4: Loudness check

On `assembled.mp4` (or `edited.mp4` if Step 3 was skipped):
```bash
ffmpeg -hide_banner -i ./video-work/assembled.mp4 -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p'
```
Pass: `input_i` within `${LUFS}` ± 0.5 LU and `input_tp` ≤ `${TP}`. Since audio is copied from
`edited.mp4`, this normally passes. If it fails, run one linear correction pass into
`./video-work/loudness_fixed.mp4` (command in
[overlay-assembly.md](overlay-assembly.md#loudness-verification)), measure again, and if it still fails
keep the file and warn. Never loop.

## Step 5: Metadata, chapters, final file

1. Ask for title and description. If the user declines, use `[TITLE: fill in before upload]` and
   `[DESCRIPTION: fill in before upload]`.
2. Videos over 5 minutes: write `./video-work/chapters.ffmeta` from the transcript: 3–8 chapters,
   one every 2–5 minutes, the first at 0, named after each section's first sentence. Detection rules and
   file format: [overlay-assembly.md](overlay-assembly.md#chapter-markers).
3. One stream-copy pass writes the final file (input = the latest of `loudness_fixed.mp4`,
   `assembled.mp4`, `edited.mp4`):
   ```bash
   ffmpeg -y -i ./video-work/assembled.mp4 -i ./video-work/chapters.ffmeta \
     -map 0 -map_metadata 0 -map_chapters 1 -c copy \
     -metadata title="…" -metadata description="…" -metadata date="YYYY-MM-DD" \
     -movflags +faststart ./video-work/final.mp4
   ```
   `date` = today. No chapters: drop the second `-i` and `-map_chapters 1`. Use `-map_chapters 1`, never
   `-map_metadata 1`: that replaces the global tags with the chapter file's (empty) ones.
4. Verify:
   ```bash
   ffprobe -v error -show_entries format=duration:format_tags=title,description,date -show_chapters -of json ./video-work/final.mp4
   ```
   Title, description and date present; chapter count as written; duration within 1 s of the base.

## Step 6: Report

```
=== Video Finalize Complete ===
Output:     ./video-work/final.mp4 ({size_mb} MB)
Duration:   {duration}    Resolution: {W}x{H}    Codec: H.264 + AAC
Loudness:   {input_i} LUFS, {input_tp} dBTP (target {LUFS} LUFS, TP ≤ {TP} dBTP)
Overlays:   {count} composited    B-roll: {count} clips    Chapters: {count}
```
Then list any warnings (loudness, placeholders left in title or description). Ask before deleting the
intermediates (`assembled.mp4`, `loudness_fixed.mp4`, `check_*.jpg`); keep the log.

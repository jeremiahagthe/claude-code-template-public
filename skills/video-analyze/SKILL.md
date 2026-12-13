---
name: video-analyze
description: >
  Analyzes a video file by extracting frames and audio, transcribing speech, and reading the frames with
  Claude's vision to describe what happens over time: summaries, scene-by-scene breakdowns, content
  review, accessibility descriptions, tutorial review, film analysis, or a direct answer about a moment.
  Use when someone says "analyze this video", "what happens in this video", "describe this video",
  "review this footage", "summarize this video", "what's in this clip", or asks anything about the
  picture or sound of an mp4, mov, webm, mkv or avi, even without saying "analyze". Read-only: writes
  only ./video-analysis/. Not for editing or cutting footage (use video-edit), overlays (video-animate),
  ad cuts (video-ad) or assembling a final upload (video-finalize).
allowed-tools: Read, Write, Glob, Grep, AskUserQuestion, Bash(ffmpeg *), Bash(ffprobe *), Bash(mkdir *)
---

# /video-analyze — Video Analysis Pipeline

Pipeline: video-edit → video-animate → video-finalize, with video-ad branching off the edit;
**video-analyze** stands alone and changes no footage.

**Input:** a video file (mp4, mov, webm, mkv, avi). **Output:** `./video-analysis/analysis.json` and an
answer in chat. Everything this skill writes goes under `./video-analysis/`; `./video-work/` belongs
to /video-edit.

Shell variables don't persist between Bash calls: `$INPUT_FILE`, `$PY` and `$TS` below are
placeholders for literal values.

## Pre-flight

1. Use the file the user names; otherwise list video files in the current directory and ask if there
   are several. Store the absolute path as `$INPUT_FILE`.
2. `mkdir -p ./video-analysis/frames`. For a *different* video than last time, empty `frames/` first.
3. Dependencies. `ffmpeg -version` must work; if not, stop: `brew install ffmpeg` (macOS) or
   `apt install ffmpeg` (Linux). Read `${CLAUDE_SKILL_DIR}/../video-config.json`; `$PY` = its
   `python_venv` resolved against the config's folder (default
   `${CLAUDE_SKILL_DIR}/../video-venv/bin/python3`). Check `"$PY" -c "import faster_whisper"`. If it
   fails, create the venv once with `uv` (never `pip install` into the system Python):
   `uv venv --python <python_version> "<config folder>/video-venv"`, then
   `uv pip install --python "<config folder>/video-venv/bin/python3" <every entry of python_packages>`.
   Without it, transcription uses the API fallback or is skipped, and you say so.
4. Probe and report ("Found: example.mp4, 1920x1080, 24 fps, 3m42s, H.264 + AAC audio"):
   ```bash
   ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT_FILE" > ./video-analysis/probe.json
   ```

## Analysis modes

Infer the mode from the request or ask. Default: **overview** under 5 minutes, **targeted** for
longer videos.

| Mode | Frame sampling | Best for |
|---|---|---|
| Overview | 1 frame every 5 s + scene changes | Quick summary, short clips |
| Detailed | 1 frame every 2 s + scene changes | Thorough content review |
| Targeted | Scene changes + windows around requested timestamps | Specific moments, long videos |
| Dense | 1 fps | Frame-by-frame, clips under 60 s only |

Over 10 minutes, warn that detailed and dense produce many frames. Over 30 minutes, suggest targeted;
a full analysis then uses overview at 1 frame per 10 s.

## Step 1: Extract frames

**Interval frames** (primary, always):
```bash
ffmpeg -i "$INPUT_FILE" -vf "fps=1/5:round=up" ./video-analysis/frames/interval_%04d.jpg   # overview (1/2 detailed, 1 dense, 1/10 long)
```
`round=up` makes frame N the one at `(N − 1) × interval`; with the default rounding every frame is
half an interval later than its number says.

**Scene changes** (supplementary). Files are numbered in order, matching the lines of `scene_times.txt`:
```bash
ffmpeg -i "$INPUT_FILE" -vf "select='gt(scene,0.3)',showinfo" -fps_mode vfr \
  ./video-analysis/frames/scene_%04d.jpg 2>&1 | grep "pts_time" > ./video-analysis/scene_times.txt
```
Slide decks, screen recordings, concat-built videos and slow fades often give 0 scene frames. Retry at
`0.15`; if still 0, rely on interval frames. That is expected, not an error.

**Targeted:** a ±3 s window at 1 s steps around each requested timestamp `$TS` (whole seconds; round
it), plus 1 frame per 5 s for context:
```bash
for t in $(seq $((TS>3 ? TS-3 : 0)) $((TS+3))); do
  ffmpeg -ss ${t} -i "$INPUT_FILE" -frames:v 1 ./video-analysis/frames/target_${t}s.jpg 2>/dev/null
done
```

Frame times: `interval_NNNN.jpg` = `(N − 1) × interval` seconds; `scene_NNNN.jpg` = the `pts_time` on line
N of `scene_times.txt`; `target_Ns.jpg` = N seconds. Report the count ("Extracted 47 frames: 12 scene
changes + 35 interval samples").

## Step 2: Audio and transcript

```bash
ffmpeg -i "$INPUT_FILE" -vn -acodec pcm_s16le -ar 16000 -ac 1 ./video-analysis/audio.wav 2>/dev/null
```
No audio stream: skip transcription and note "no audio track".

Local transcription (the small `base` model keeps analysis fast):
```bash
"$PY" - <<'PYEOF'
import json
from faster_whisper import WhisperModel

model = WhisperModel("base", device="cpu", compute_type="int8")
segments, info = model.transcribe("./video-analysis/audio.wav", word_timestamps=True)
result = {"language": info.language, "language_probability": round(info.language_probability, 3),
          "duration": info.duration, "segments": []}
for seg in segments:
    d = {"start": round(seg.start, 3), "end": round(seg.end, 3), "text": seg.text.strip()}
    if seg.words:
        d["words"] = [{"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word.strip()} for w in seg.words]
    result["segments"].append(d)
with open("./video-analysis/transcript.json", "w") as f:
    json.dump(result, f, indent=2, ensure_ascii=False)
print(json.dumps({"status": "ok", "language": info.language, "segments": len(result["segments"])}))
PYEOF
```

Fallback when faster-whisper fails and `OPENAI_API_KEY` is set in the environment (uploads the audio to
OpenAI; billed per minute):
```bash
curl -s https://api.openai.com/v1/audio/transcriptions \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -F file=@./video-analysis/audio.wav -F model=whisper-1 -F response_format=verbose_json \
  -F 'timestamp_granularities[]=word' -F 'timestamp_granularities[]=segment' \
  -o ./video-analysis/transcript.json
```
The API returns `segments` and a separate top-level `words` list; read both.

## Step 3: Read the frames

Read frames with the Read tool: all at once under 2 minutes, batches of 15–20 up to 10 minutes, scene
frames first beyond that. Note content, on-screen text, composition, camera, transitions, mood, and how
the picture matches the transcript. Group near-identical frames into one scene with a time range.

## Step 4: Synthesize

Write `./video-analysis/analysis.json`:
```json
{
  "file": "example.mp4",
  "duration": 222.5,
  "resolution": "1920x1080",
  "fps": 24,
  "audio": true,
  "language": "en",
  "mode": "overview",
  "frame_count": 47,
  "transcription_available": true,
  "scenes": [
    {
      "scene_number": 1,
      "start_time": 0.0,
      "end_time": 15.2,
      "description": "Opening shot of a workspace with a laptop and coffee cup. Speaker introduces the topic.",
      "transcript_excerpt": "Hey everyone, today we're going to...",
      "visual_elements": ["workspace", "laptop", "person speaking"],
      "notes": ""
    }
  ],
  "summary": "A 3-minute tutorial video covering...",
  "key_moments": [
    {"time": "0:45", "description": "Key diagram shown explaining the architecture"},
    {"time": "2:10", "description": "Live demo begins"}
  ],
  "targeted_answer": "(only for targeted mode) Direct answer to the user's specific question",
  "transcript_full": "..."
}
```

Before answering, check every scene and key moment against a frame or transcript line you actually
read; drop or mark as uncertain anything you inferred. In targeted mode, lead the reply with
`targeted_answer`. Otherwise match the ask: chronological summary, executive summary, accessibility
description, content review, cinematography notes, key points, or a comparison (run the pipeline on
each video).

## Cleanup

Keep `analysis.json` and `transcript.json`; ask before deleting `frames/`; delete `audio.wav` unless it
is wanted; never delete the source video.

## Errors

Every skip is reported, never silent.

| Failure | Action |
|---|---|
| ffmpeg fails | Stop and report the exact stderr (corrupt file, unsupported codec, disk space) |
| Transcription fails (local and API) | Continue with visuals only; say the transcript is missing |
| More than 100 frames | Read every Nth frame; report what was skipped |
| A frame can't be read | Skip it, continue, note the gap in the analysis |

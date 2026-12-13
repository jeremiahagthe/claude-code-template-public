---
name: video-analyze
description: >
  Analyze video files by extracting frames + audio, transcribing speech, and feeding visuals to Claude's
  vision for temporal understanding. Supports film analysis, content review, accessibility descriptions,
  tutorial review, video summarization, and scene-level breakdowns. Use when someone says "analyze this video",
  "what happens in this video", "describe this video", "review this footage", "summarize this video",
  "what's in this clip", or any request to understand, describe, or extract information from a video file
  (mp4, mov, webm, mkv, avi). Also use when someone provides a video file and asks questions about its
  visual or audio content — even if they don't explicitly say "analyze".
allowed-tools: Bash, Read, Write, Glob, Grep, AskUserQuestion
---

# /video-analyze — Video Analysis Pipeline

**Input:** Video file (mp4, mov, webm, mkv, avi)
**Output:** `./video-analysis/analysis.json` + inline analysis response. Everything this skill writes
goes under `./video-analysis/`; `./video-work/` belongs to /video-edit.

## Pre-flight

1. Use the file the user names; otherwise scan the current directory for video files and ask if there
   are several. Store the absolute path as `$INPUT_FILE`.
2. `mkdir -p ./video-analysis/frames`. For a *different* video than last time, empty `frames/` first.
3. Dependencies (the Python venv is `python_venv` in `~/.claude/skills/video-config.json`):
```bash
ffmpeg -version > /dev/null 2>&1 || { echo "ERROR: ffmpeg not found. Install with: brew install ffmpeg"; exit 1; }
PY=$(python3 -c "import json,os; print(os.path.expanduser(json.load(open(os.path.expanduser('~/.claude/skills/video-config.json')))['python_venv']))")
"$PY" -c "import faster_whisper" || echo "WARNING: no video venv; transcription will use the API fallback or be skipped"
```
   Missing venv: create it with the `uv venv …` command in /video-edit's pre-flight.
4. Probe and report ("Found: example.mp4, 1920x1080, 24fps, 3m42s, H.264 + AAC audio"):
```bash
ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT_FILE" > ./video-analysis/probe.json
```

## Analysis Modes

Infer from the prompt or ask. Default: **overview** under 5 minutes, **targeted** for longer videos.

| Mode | Frame Sampling | Best For |
|------|---------------|----------|
| **Overview** | 1 frame every 5s + scene changes | Quick summary, short clips |
| **Detailed** | 1 frame every 2s + scene changes | Thorough content review |
| **Targeted** | Scene changes only + user-specified timestamps | Specific moments, long videos |
| **Dense** | 1 fps | Frame-by-frame analysis, short clips only (<60s) |

Over 10 minutes, warn that detailed/dense produce many frames. Over 30 minutes, suggest targeted; a full
analysis uses overview at 1 frame per 10s.

## Step 1: Extract Frames

**Scene changes** (supplementary):
```bash
ffmpeg -i "$INPUT_FILE" -vf "select='gt(scene,0.3)',showinfo" -fps_mode vfr -frame_pts 1 \
  ./video-analysis/frames/scene_%04d.jpg 2>&1 | grep "pts_time" > ./video-analysis/scene_times.txt
```
The `scene` filter often finds nothing in slide decks, screen recordings, concat-built videos and slow
fades. If it returns 0 frames, retry at `0.15`; if still 0, rely on interval frames. That is expected,
not an error.

**Interval** (primary, always run):
```bash
ffmpeg -i "$INPUT_FILE" -vf "fps=1/5" ./video-analysis/frames/interval_%04d.jpg   # overview
ffmpeg -i "$INPUT_FILE" -vf "fps=1/2" ./video-analysis/frames/interval_%04d.jpg   # detailed
ffmpeg -i "$INPUT_FILE" -vf "fps=1" ./video-analysis/frames/interval_%04d.jpg     # dense
```

**Targeted:** a ±3s window at 1s steps around each requested timestamp, plus 1 frame per 5s for context:
```bash
for t in $(seq $((TS-3)) $((TS+3))); do
  ffmpeg -ss ${t} -i "$INPUT_FILE" -frames:v 1 ./video-analysis/frames/target_${t}s.jpg 2>/dev/null
done
```

Timestamps come from filenames: `interval_NNNN.jpg` = `(N - 1) * interval_seconds`, `scene_NNNN.jpg` from
`scene_times.txt`, `target_Ns.jpg` in the name. Report the count ("Extracted 47 frames (12 scene changes
+ 35 interval samples)").

## Step 2: Audio and Transcript

```bash
ffmpeg -i "$INPUT_FILE" -vn -acodec pcm_s16le -ar 16000 -ac 1 ./video-analysis/audio.wav 2>/dev/null
```
No audio stream: skip transcription and note "no audio track".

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

Fallback when faster-whisper fails and `OPENAI_API_KEY` is set in the environment:
```bash
curl -s https://api.openai.com/v1/audio/transcriptions \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -F file=@./video-analysis/audio.wav \
  -F model=whisper-1 \
  -F response_format=verbose_json \
  -F 'timestamp_granularities[]=word' \
  -o ./video-analysis/transcript.json
```

## Step 3: Read the Frames

Read frames with the Read tool: all at once under 2 minutes, batches of 15–20 up to 10 minutes, scene
frames first beyond that. Note content, on-screen text, composition, camera, transitions, mood and how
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

In targeted mode, lead the reply with `targeted_answer`. Otherwise match the ask: chronological summary,
executive summary, accessibility description, content review, cinematography, key points, or a comparison
(run the pipeline on each video).

## Cleanup

Keep `analysis.json` and `transcript.json`; ask before deleting `frames/`; delete `audio.wav` unless
wanted; never delete the source video.

## Errors

This table decides what happens; every skip is reported, never silent.

| Failure | Action |
|---|---|
| ffmpeg fails | Stop and report the exact stderr (corrupt file, unsupported codec, disk space) |
| Transcription fails (local and API) | Continue with visuals only; say the transcript is missing |
| More than 100 frames | Read every Nth frame; report what was skipped |
| A frame can't be read | Skip it, continue, note the gap in the analysis |

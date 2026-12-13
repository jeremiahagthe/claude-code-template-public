#!/usr/bin/env python3
"""Transcribe video using faster-whisper with word-level timestamps.

Usage: transcribe.py INPUT [LANG|auto] [OUTPUT_JSON]  (default output: ./video-work/transcript.json)
"""
from faster_whisper import WhisperModel
import json
import sys

video_path = sys.argv[1]
language = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] not in ("", "auto") else None
output_path = sys.argv[3] if len(sys.argv) > 3 else "./video-work/transcript.json"

model = WhisperModel("medium", device="cpu", compute_type="int8")

segments_raw, info = model.transcribe(
    video_path,
    language=language,
    word_timestamps=True,
    vad_filter=True
)

transcript = {
    "language": info.language,
    "language_probability": round(info.language_probability, 3),
    "duration": info.duration,
    "segments": []
}

for seg in segments_raw:
    segment_data = {
        "start": round(seg.start, 3),
        "end": round(seg.end, 3),
        "text": seg.text.strip(),
        "words": []
    }
    if seg.words:
        for w in seg.words:
            segment_data["words"].append({
                "word": w.word.strip(),
                "start": round(w.start, 3),
                "end": round(w.end, 3),
                "probability": round(w.probability, 3)
            })
    transcript["segments"].append(segment_data)

with open(output_path, "w") as f:
    json.dump(transcript, f, indent=2, ensure_ascii=False)

print(json.dumps({"status": "ok", "language": info.language, "segments": len(transcript["segments"]), "output": output_path}))

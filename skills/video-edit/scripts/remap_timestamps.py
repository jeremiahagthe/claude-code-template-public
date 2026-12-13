#!/usr/bin/env python3
"""Remap transcript timestamps to match post-silence-removal timeline."""
import json

with open("./video-work/segment_map.json") as f:
    segments = json.load(f)

with open("./video-work/transcript.json") as f:
    transcript = json.load(f)

# Build a mapping: for any original timestamp, what is the new timestamp?
# Each segment was kept; the new timeline is segments concatenated.
def remap_time(original_t):
    """Map an original timestamp to the post-cut timeline."""
    accumulated = 0.0
    for seg in segments:
        if original_t < seg["start"]:
            # Timestamp falls in a removed silence region before this segment
            return accumulated
        elif original_t <= seg["end"]:
            # Timestamp falls within this kept segment
            return accumulated + (original_t - seg["start"])
        else:
            # Timestamp is after this segment; accumulate its duration
            accumulated += seg["end"] - seg["start"]
    return accumulated  # Past the end

# Remap all segments and words
new_segments = []
for seg in transcript["segments"]:
    new_seg = {
        "start": round(remap_time(seg["start"]), 3),
        "end": round(remap_time(seg["end"]), 3),
        "text": seg["text"],
        "words": []
    }
    for w in seg.get("words", []):
        new_seg["words"].append({
            "word": w["word"],
            "start": round(remap_time(w["start"]), 3),
            "end": round(remap_time(w["end"]), 3),
            "probability": w.get("probability", 1.0)
        })
    # Only keep segments that have positive duration after remapping
    if new_seg["end"] > new_seg["start"]:
        new_segments.append(new_seg)

transcript["segments"] = new_segments
# Update duration
if segments:
    transcript["duration"] = round(sum(s["end"] - s["start"] for s in segments), 3)

with open("./video-work/transcript.json", "w") as f:
    json.dump(transcript, f, indent=2, ensure_ascii=False)

print(f"Remapped {len(new_segments)} segments. New duration: {transcript['duration']}s")

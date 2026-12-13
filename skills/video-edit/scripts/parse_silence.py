#!/usr/bin/env python3
"""Parse silencedetect output (stdin) into a concat-demuxer segment list.

Usage: ffmpeg ... silencedetect ... 2>&1 | grep silence_ | parse_silence.py PAUSE_PAD DURATION INPUT_FILE
Writes ./video-work/segments.txt and ./video-work/segment_map.json.
"""
import re
import json
import sys

PAUSE_PAD = float(sys.argv[1]) if len(sys.argv) > 1 else 0.15
DURATION = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
MIN_SEGMENT_S = 0.1  # drop kept slivers shorter than this

silence_log = sys.stdin.read()
# silencedetect can print a small negative start on files with an audio pre-roll; clamp it to 0
starts = [max(0.0, float(m)) for m in re.findall(r'silence_start:\s*(-?[\d.]+)', silence_log)]
ends = [max(0.0, float(m)) for m in re.findall(r'silence_end:\s*(-?[\d.]+)', silence_log)]

# Pair up silence ranges (a trailing start without an end is ignored: the tail is kept)
silences = list(zip(starts, ends[:len(starts)]))

# Generate non-silent segments with padding
segments = []
prev_end = 0.0
for s_start, s_end in silences:
    if s_start > 0:  # no head segment when the file opens in silence
        seg_end = s_start + PAUSE_PAD  # Keep small tail before silence
        seg_start = prev_end  # Start from end of previous silence (or 0)
        if seg_end > seg_start + MIN_SEGMENT_S:
            segments.append({"start": round(seg_start, 3), "end": round(seg_end, 3)})
    prev_end = max(0.0, s_end - PAUSE_PAD)  # Start next segment with small lead

# Final segment
if prev_end < DURATION:
    segments.append({"start": round(prev_end, 3), "end": round(DURATION, 3)})

# Write concat demuxer file
with open("./video-work/segments.txt", "w") as f:
    for seg in segments:
        f.write(f"file '{sys.argv[3]}'\n")
        f.write(f"inpoint {seg['start']}\n")
        f.write(f"outpoint {seg['end']}\n")

# Write segment map for transcript remapping
with open("./video-work/segment_map.json", "w") as f:
    json.dump(segments, f, indent=2)

kept = sum(s["end"] - s["start"] for s in segments)
print(json.dumps({
    "total_silences": len(silences),
    "total_segments": len(segments),
    "removed_duration": round(max(0.0, DURATION - kept), 2) if DURATION else None
}))

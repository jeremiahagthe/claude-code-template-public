#!/usr/bin/env python3
"""Parse silencedetect output and generate segment list for concat demuxer."""
import re
import json
import sys

PAUSE_PAD = float(sys.argv[1]) if len(sys.argv) > 1 else 0.15
DURATION = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0

silence_log = sys.stdin.read()
starts = [float(m) for m in re.findall(r'silence_start:\s*([\d.]+)', silence_log)]
ends = [float(m) for m in re.findall(r'silence_end:\s*([\d.]+)', silence_log)]

# Pair up silence ranges
silences = list(zip(starts, ends[:len(starts)]))

# Generate non-silent segments with padding
segments = []
prev_end = 0.0
for s_start, s_end in silences:
    seg_end = s_start + PAUSE_PAD  # Keep small tail before silence
    seg_start = prev_end  # Start from end of previous silence (or 0)
    if seg_end > seg_start + 0.1:  # Minimum segment length
        segments.append({"start": round(seg_start, 3), "end": round(seg_end, 3)})
    prev_end = s_end - PAUSE_PAD  # Start next segment with small lead

# Don't forget the final segment
if prev_end < DURATION:
    segments.append({"start": round(max(0, prev_end), 3), "end": round(DURATION, 3)})

# Write concat demuxer file
with open("./video-work/segments.txt", "w") as f:
    for i, seg in enumerate(segments):
        # Concat demuxer format requires file + inpoint/outpoint
        f.write(f"file '{sys.argv[3]}'\n")
        f.write(f"inpoint {seg['start']}\n")
        f.write(f"outpoint {seg['end']}\n")

# Write segment map for transcript remapping
with open("./video-work/segment_map.json", "w") as f:
    json.dump(segments, f, indent=2)

print(json.dumps({
    "total_silences": len(silences),
    "total_segments": len(segments),
    "removed_duration": round(sum(e - s for s, e in silences), 2)
}))

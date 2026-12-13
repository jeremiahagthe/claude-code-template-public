#!/usr/bin/env python3
"""Build the transcript-driven zoom plan and its ffmpeg filter.

Usage: zoom_plan.py CONFIG_JSON CONTENT_TYPE FPS
  CONTENT_TYPE: talking_head | mixed   (screen_recording never zooms: don't call this)
  FPS: the source r_frame_rate from ffprobe, e.g. 30000/1001
Reads  ./video-work/transcript.json (post-cut timeline) and ./video-work/face_data.json
Writes ./video-work/zoom_plan.json and ./video-work/zoom_filter.txt

Rules (content-detection.md): first match wins, Tight > Punched-in > Normal; holds longer than
zoom.max_hold_s alternate with the neighbouring level; holds shorter than MIN_HOLD_S merge into the
previous one; each change eases over EASE_FRAMES. The filter is fps + zoompan: crop's w/h are fixed
at configuration time, so crop cannot change zoom level over time.
"""
import json
import re
import sys
from fractions import Fraction
from statistics import median

MIN_HOLD_S = 1.5        # shorter holds are merged into the previous one
EASE_FRAMES = 2         # linear ease between zoom levels
MIN_FACE_SHARE = 0.5    # mixed content: zoom only where at least this share of samples has a face
UNCERTAIN_LANG_P = 0.8  # below this language probability, check Finnish patterns too
DEFAULT_CENTER = (0.5, 0.4)  # no face anywhere: centre, slightly above middle

TIGHT_EN = [r'!', r'\b(best|worst|most|least|incredible|amazing|insane|unbelievable|game.?changer|mind.?blowing)\b']
TIGHT_FI = [r'\b(paras|huonoin|uskomatonta|mahtava|mielettömän|elämää muuttava)\b']
PUNCHED_EN = [
    r'\b(important|key|critical|crucial|essential)\b',
    r'\b(note that|remember|pay attention|listen)\b',
    r"here'?s the thing|the point is",
    r'\b(step one|step two|first|second|finally|in conclusion)\b',
    r'\?$',
    r'\b(however|on the other hand|now)\b',
]
PUNCHED_FI = [
    r'\b(tärkeää|oleellista|kriittistä)\b',
    r'\b(huomaa|muista|kiinnitä huomiota|kuuntele)\b',
    r'pointti on',
    r'\b(ensimmäinen|toinen|lopuksi|yhteenvetona)\b',
    r'\b(kuitenkin|toisaalta|nyt)\b',
]

cfg_path, content_type, fps_arg = sys.argv[1], sys.argv[2], sys.argv[3]
if content_type not in ("talking_head", "mixed"):
    sys.exit(f"zoom_plan.py: content type {content_type!r} gets no zoom; skip Step 4 instead")
zcfg = json.load(open(cfg_path))["zoom"]
LEVELS = {"normal": 1.0, "punched_in": float(zcfg["punched_in_scale"]), "tight": float(zcfg["tight_scale"])}
ALTERNATE = {"tight": "punched_in", "punched_in": "normal", "normal": "punched_in"}
MAX_HOLD_S = float(zcfg["max_hold_s"])
fps = Fraction(fps_arg)
ease_s = float(EASE_FRAMES / fps)

transcript = json.load(open("./video-work/transcript.json"))
faces = json.load(open("./video-work/face_data.json"))
lang = transcript.get("language", "en")
include_fi = lang == "fi" or transcript.get("language_probability", 1.0) < UNCERTAIN_LANG_P
tight_patterns = TIGHT_EN + (TIGHT_FI if include_fi else [])
punched_patterns = PUNCHED_EN + (PUNCHED_FI if include_fi else [])


def classify(text):
    if any(re.search(p, text, re.IGNORECASE) for p in tight_patterns):
        return "tight"
    if any(re.search(p, text, re.IGNORECASE) for p in punched_patterns):
        return "punched_in"
    return "normal"


segs = [s for s in transcript.get("segments", []) if s["end"] > s["start"]]
end_of_video = max([s["end"] for s in segs] + [f["time"] for f in faces["frames"]] + [0.0])
if not segs:
    plan = [{"start": 0.0, "end": end_of_video, "label": "normal"}]
else:
    plan = [{"start": s["start"], "end": s["end"], "label": classify(s["text"])} for s in segs]
    plan[0]["start"] = 0.0
    for a, b in zip(plan, plan[1:]):  # contiguous timeline: each entry runs until the next starts
        a["end"] = b["start"]


def merge(entries, same_label_too):
    out = []
    for e in entries:
        if out and (e["end"] - e["start"] < MIN_HOLD_S or (same_label_too and e["label"] == out[-1]["label"])):
            out[-1]["end"] = e["end"]
        else:
            out.append(dict(e))
    return out


# min hold first (and join equal neighbours), then split holds longer than max hold by
# alternating with the neighbouring level, then fold any short leftover chunk back in
plan = merge(plan, same_label_too=True)
split = []
for e in plan:
    t, use_own = e["start"], True
    while t < e["end"] - 1e-6:
        chunk_end = min(t + MAX_HOLD_S, e["end"])
        split.append({"start": t, "end": chunk_end, "label": e["label"] if use_own else ALTERNATE[e["label"]]})
        t, use_own = chunk_end, not use_own
plan = merge(split, same_label_too=False)

# face centre per entry (median of detections in the window), mixed content: no face, no zoom
ref = faces.get("reference_face")
ref_c = (ref["x"] + ref["w"] / 2, ref["y"] + ref["h"] / 2) if ref else DEFAULT_CENTER
skipped_no_face = 0
for e in plan:
    window = [f for f in faces["frames"] if e["start"] <= f["time"] < e["end"]]
    hits = [f["face"] for f in window if f["face"]]
    e["cx"] = round(median(h["x"] + h["w"] / 2 for h in hits), 4) if hits else round(ref_c[0], 4)
    e["cy"] = round(median(h["y"] + h["h"] / 2 for h in hits), 4) if hits else round(ref_c[1], 4)
    if content_type == "mixed" and window and len(hits) / len(window) < MIN_FACE_SHARE and e["label"] != "normal":
        e["label"] = "normal"
        skipped_no_face += 1
    e["zoom"] = LEVELS[e["label"]]
    e["start"], e["end"] = round(e["start"], 3), round(e["end"], 3)


def piecewise(values, ease):
    """Sum of gte(it,s)*lt(it,e)*v terms; the last entry stays open-ended."""
    terms, prev = [], None
    for i, e in enumerate(plan):
        v, s = values[i], e["start"]
        end = f"*lt(it,{e['end']})" if i < len(plan) - 1 else ""
        if ease and prev is not None and prev != v and e["end"] - s > ease_s:
            terms.append(f"gte(it,{s})*lt(it,{s + ease_s:.4f})*({prev}+({v}-{prev})*(it-{s})/{ease_s:.4f})")
            terms.append(f"gte(it,{s + ease_s:.4f}){end}*{v}")
        else:
            terms.append(f"gte(it,{s}){end}*{v}")
        prev = v
    return "+".join(terms)


z = piecewise([e["zoom"] for e in plan], ease=True)
cx = piecewise([e["cx"] for e in plan], ease=False)
cy = piecewise([e["cy"] for e in plan], ease=False)
W, H = faces["width"], faces["height"]
# zoompan clamps x/y to the frame, so a face near the edge never shows a border
vf = (f"fps={fps_arg},zoompan=z='{z}':x='({cx})*iw-iw/zoom/2':y='({cy})*ih-ih/zoom/2'"
      f":d=1:s={W}x{H}:fps={fps_arg}")

with open("./video-work/zoom_plan.json", "w") as f:
    json.dump(plan, f, indent=2)
with open("./video-work/zoom_filter.txt", "w") as f:
    f.write(vf)

changes = sum(1 for a, b in zip(plan, plan[1:]) if a["zoom"] != b["zoom"])
print(json.dumps({"entries": len(plan), "zoom_changes": changes,
                  "levels": {k: sum(1 for e in plan if e["label"] == k) for k in LEVELS},
                  "mixed_entries_unzoomed_no_face": skipped_no_face}))

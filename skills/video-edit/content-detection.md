# Content Detection Reference — /video-edit

How to detect content type (talking head vs screen recording vs mixed) and drive downstream zoom classification.

---

## Content Type Detection

The pipeline detects one of three content types which determines which processing steps are applied.

### Detection Method

Sample ~30 frames evenly across the video. For each sampled frame, run two checks:

1. **Face detection** — mediapipe face detection (model_selection=1, confidence >= 0.5)
2. **Static frame detection** — histogram correlation between consecutive sampled frames (> 0.995 = static)

Compute two ratios:
- `face_ratio` = frames with face detected / total sampled frames
- `static_ratio` = frames nearly identical to previous / (total sampled frames - 1)

### Classification Thresholds

| Content Type | Condition | Typical Scenarios |
|---|---|---|
| **talking_head** | `face_ratio > 0.5` AND `static_ratio < 0.5` | Solo presenter, interview, vlog, podcast |
| **screen_recording** | `static_ratio > 0.7` AND `face_ratio < 0.2` | Tutorial, demo, coding walkthrough, presentation slides |
| **mixed** | Everything else | Screen share with webcam overlay, alternating presenter/demo |

### Edge Cases

| Scenario | Expected Detection | Notes |
|---|---|---|
| Multiple faces | talking_head | Uses primary (largest) face only |
| Face in corner overlay (small) | mixed or screen_recording | Small face bbox may fall below confidence threshold |
| Rapid animation/video content | talking_head or mixed | Low static ratio, may or may not have faces |
| Dark/poorly lit face | mixed | Low confidence scores may miss faces |
| Slides with no presenter | screen_recording | High static ratio, no faces |

---

## Mediapipe Face Detection

### Setup

```python
import mediapipe as mp

face_detector = mp.solutions.face_detection.FaceDetection(
    model_selection=1,      # 0 = short range (< 2m), 1 = full range (< 5m)
    min_detection_confidence=0.5
)
```

**model_selection=1** is used because:
- Handles faces at various distances (common in video content)
- model_selection=0 only works for close-up faces

### Processing a Frame

```python
import cv2

frame = cv2.imread("frame.jpg")  # or from VideoCapture
rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)  # mediapipe expects RGB
results = face_detector.process(rgb)

if results.detections:
    for detection in results.detections:
        bb = detection.location_data.relative_bounding_box
        # bb.xmin, bb.ymin = top-left corner (relative, 0-1)
        # bb.width, bb.height = box size (relative, 0-1)
        confidence = detection.score[0]

        # Convert to pixel coordinates:
        x_px = int(bb.xmin * frame.shape[1])
        y_px = int(bb.ymin * frame.shape[0])
        w_px = int(bb.width * frame.shape[1])
        h_px = int(bb.height * frame.shape[0])
```

### Face Center Calculation

For zoom/crop, compute the face center in relative coordinates:

```python
face_center_x = bb.xmin + bb.width / 2   # 0.0 = left edge, 1.0 = right edge
face_center_y = bb.ymin + bb.height / 2   # 0.0 = top edge, 1.0 = bottom edge
```

### Reference Frame Calibration

The first frame with a high-confidence face detection (score > 0.8) becomes the **reference frame**. This provides:
- Default face position for frames where detection fails
- Anchor point for all crop calculations
- Prevents jarring jumps when face detection momentarily drops

```python
reference_face = None
for frame_data in face_data:
    if frame_data["face"] and frame_data["face"]["confidence"] > 0.8:
        reference_face = frame_data["face"]
        break
```

When a frame has no face detection, use `reference_face` coordinates as fallback.

---

## SSIM / Frame Comparison for Screen Recording Detection

### Simplified Method (Histogram Correlation)

Full SSIM is expensive. We use histogram correlation as a fast proxy:

```python
import cv2
import numpy as np

def is_static_frame(prev_gray, curr_gray, threshold=0.995):
    """Check if two grayscale frames are nearly identical."""
    hist_prev = cv2.calcHist([prev_gray], [0], None, [256], [0, 256])
    hist_curr = cv2.calcHist([curr_gray], [0], None, [256], [0, 256])
    score = cv2.compareHist(hist_prev, hist_curr, cv2.HISTCMP_CORREL)
    return score > threshold
```

**Why histogram correlation over SSIM:**
- 10-50x faster than `skimage.metrics.structural_similarity`
- Good enough for detecting screen recordings (which are often 99.9% identical between frames)
- Does not require scikit-image dependency

### Full SSIM Method (Optional, Higher Accuracy)

If histogram correlation gives ambiguous results for edge cases:

```python
from skimage.metrics import structural_similarity as ssim

def ssim_compare(prev_gray, curr_gray, threshold=0.98):
    """True SSIM comparison. More accurate but slower."""
    score = ssim(prev_gray, curr_gray)
    return score > threshold
```

Requires scikit-image in the video venv: `uv pip install --python ~/.claude/skills/video-venv/bin/python3 scikit-image`

### What "Static" Means in Practice

| static_ratio | Interpretation |
|---|---|
| > 0.9 | Almost certainly screen recording (slides, code editor, static UI) |
| 0.7 - 0.9 | Likely screen recording with occasional transitions/scrolling |
| 0.3 - 0.7 | Mixed content or animated presentation |
| < 0.3 | Active video content (talking head, action, B-roll) |

---

## Transcript-Driven Zoom Classification

After content detection determines that zoom should be applied (talking_head or face-detected segments of mixed), the transcript drives which zoom level to use per segment.

### Zoom Levels

| Level | Zoom Factor | Crop Result | Visual Effect |
|---|---|---|---|
| Normal | 1.0 (100%) | Full frame, chest up | Default, factual delivery |
| Punched-in | 1.3 (130%) | Face + shoulders | Emphasis, key points |
| Tight | 1.5 (150%) | Face only | Exclamations, superlatives |

### Classification Rules

Apply these rules per transcript segment. Check in order (first match wins):

#### Tight (150%) — Exclamations / Superlatives

Pattern match ANY of (nothing else triggers Tight):
- Exclamation marks: text contains `!`
- Superlatives (EN): "best", "worst", "most", "least", "incredible", "amazing", "insane", "unbelievable", "game-changer", "mind-blowing"
- Superlatives (FI): "paras", "huonoin", "uskomatonta", "mahtava", "mielettömän", "elämää muuttava"

#### Punched-in (130%) — Emphasis / Key Points

Pattern match ANY of:
- Emphasis words (EN): "important", "key", "critical", "crucial", "essential", "note that", "remember", "pay attention", "listen", "here's the thing", "the point is"
- Emphasis words (FI): "tärkeää", "oleellista", "kriittistä", "huomaa", "muista", "kiinnitä huomiota", "kuuntele", "pointti on"
- Instructional markers (EN): "step one", "step two", "first", "second", "finally", "in conclusion"
- Instructional markers (FI): "ensimmäinen", "toinen", "lopuksi", "yhteenvetona"
- Questions: text ends with `?`
- Transition phrases (EN): "but here's the thing", "however", "on the other hand", "now"
- Transition phrases (FI): "mutta tässä on pointti", "kuitenkin", "toisaalta", "nyt"

#### Normal (100%) — Default / Factual

Everything that doesn't match Tight or Punched-in.

### Implementation

```python
import re

TIGHT_PATTERNS_EN = [
    r'!',
    r'\b(best|worst|most|least|incredible|amazing|insane|unbelievable|game.?changer|mind.?blowing)\b',
]

TIGHT_PATTERNS_FI = [
    r'\b(paras|huonoin|uskomatonta|mahtava|mielettömän|elämää muuttava)\b',
]

PUNCHED_PATTERNS_EN = [
    r'\b(important|key|critical|crucial|essential)\b',
    r'\b(note that|remember|pay attention|listen)\b',
    r"here'?s the thing|the point is",
    r'\b(step one|step two|first|second|finally|in conclusion)\b',
    r'\?$',
    r'\b(but here.?s the thing|however|on the other hand|now)\b',
]

PUNCHED_PATTERNS_FI = [
    r'\b(tärkeää|oleellista|kriittistä)\b',
    r'\b(huomaa|muista|kiinnitä huomiota|kuuntele)\b',
    r'pointti on',
    r'\b(ensimmäinen|toinen|lopuksi|yhteenvetona)\b',
    r'\b(kuitenkin|toisaalta|nyt)\b',
]

def classify_zoom(text, language="en"):
    """Classify a transcript segment into a zoom level."""
    text_lower = text.lower()

    tight_patterns = TIGHT_PATTERNS_EN + (TIGHT_PATTERNS_FI if language == "fi" else [])
    for pattern in tight_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return {"zoom": 1.5, "label": "tight"}

    punched_patterns = PUNCHED_PATTERNS_EN + (PUNCHED_PATTERNS_FI if language == "fi" else [])
    for pattern in punched_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return {"zoom": 1.3, "label": "punched_in"}

    return {"zoom": 1.0, "label": "normal"}
```

### Max Hold Rule (7 Seconds)

After classification, enforce maximum hold time:

```python
def enforce_max_hold(zoom_plan, max_hold=7.0):
    """Break up segments longer than max_hold by alternating zoom levels."""
    result = []
    for entry in zoom_plan:
        duration = entry["end"] - entry["start"]
        if duration <= max_hold:
            result.append(entry)
        else:
            # Split into chunks, alternating between current and one step out
            alternate = {"tight": "punched_in", "punched_in": "normal", "normal": "punched_in"}
            alternate_zoom = {"tight": 1.3, "punched_in": 1.0, "normal": 1.3}
            t = entry["start"]
            use_original = True
            while t < entry["end"]:
                chunk_end = min(t + max_hold, entry["end"])
                if use_original:
                    result.append({"start": t, "end": chunk_end, "zoom": entry["zoom"], "label": entry["label"]})
                else:
                    alt_label = alternate[entry["label"]]
                    result.append({"start": t, "end": chunk_end, "zoom": alternate_zoom[entry["label"]], "label": alt_label})
                t = chunk_end
                use_original = not use_original
    return result
```

### Minimum Hold Rule (1.5 Seconds)

Segments shorter than 1.5 seconds should be merged with the adjacent segment (whichever is longer):

```python
def enforce_min_hold(zoom_plan, min_hold=1.5):
    """Merge segments shorter than min_hold into adjacent segments."""
    if len(zoom_plan) <= 1:
        return zoom_plan

    result = [zoom_plan[0]]
    for entry in zoom_plan[1:]:
        duration = entry["end"] - entry["start"]
        if duration < min_hold:
            # Merge into previous segment
            result[-1]["end"] = entry["end"]
        else:
            result.append(entry)
    return result
```

---

## Per-Segment Classification for Mixed Content

When `content_type == "mixed"`, the video contains both talking head and screen recording segments. The zoom classification must be applied selectively.

### Approach

1. Use `face_data.json` to identify time ranges where faces are detected
2. Group consecutive face-detected frames into "talking head segments"
3. Group consecutive no-face frames into "screen recording segments"
4. Apply zoom classification ONLY to talking head segments
5. Screen recording segments get zoom=1.0 (no zoom) regardless of transcript content

```python
def segment_by_content(face_data, min_segment_duration=2.0):
    """Group face data into talking_head and screen segments."""
    segments = []
    current_type = None
    segment_start = 0.0

    for entry in face_data:
        frame_type = "talking_head" if entry["face"] else "screen"
        if frame_type != current_type:
            if current_type is not None:
                segments.append({
                    "start": segment_start,
                    "end": entry["time"],
                    "type": current_type
                })
            current_type = frame_type
            segment_start = entry["time"]

    # Final segment
    if current_type and face_data:
        segments.append({
            "start": segment_start,
            "end": face_data[-1]["time"],
            "type": current_type
        })

    # Merge short segments into neighbors
    merged = []
    for seg in segments:
        if seg["end"] - seg["start"] < min_segment_duration and merged:
            merged[-1]["end"] = seg["end"]
        else:
            merged.append(seg)

    return merged
```

---

## Bilingual Auto-Detection

The transcription step auto-detects language. The detected language flows into zoom classification:

- `language == "fi"` — Finnish patterns included in keyword matching
- `language == "en"` — English patterns only
- Both pattern sets are always checked if language is uncertain (probability < 0.8)

This ensures zoom classification works correctly regardless of the speaker's language.

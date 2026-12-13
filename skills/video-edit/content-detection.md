# Content Detection Reference — /video-edit

How the pipeline tells talking heads from screen recordings, and how the transcript drives zoom.
`scripts/detect_content.py`, `scripts/detect_faces.py` and `scripts/zoom_plan.py` implement
everything here; change thresholds and keyword lists in those scripts, then update this file.

## Contents
- [Content type detection](#content-type-detection)
- [Face detection (mediapipe)](#face-detection-mediapipe)
- [Static-frame detection](#static-frame-detection)
- [Zoom classification](#zoom-classification)
- [Hold rules](#hold-rules)
- [Mixed content](#mixed-content)
- [Language handling](#language-handling)

---

## Content type detection

`detect_content.py` samples 30 frames evenly across the video and runs two checks on each:

1. **Face**: mediapipe face detection (`model_selection=1`, confidence ≥ 0.5)
2. **Static**: histogram correlation with the previous sample > 0.995

- `face_ratio` = samples with a face / samples
- `static_ratio` = samples nearly identical to the previous one / (samples − 1)

| Content type | Condition | Typical footage |
|---|---|---|
| `talking_head` | `face_ratio > 0.5` and `static_ratio < 0.5` | Solo presenter, interview, vlog, podcast |
| `screen_recording` | `static_ratio > 0.7` and `face_ratio < 0.2` | Tutorial, demo, code walkthrough, slides |
| `mixed` | anything else | Screen share with webcam, alternating presenter and demo |

| Scenario | Expected result | Why |
|---|---|---|
| Several faces | talking_head | Only the first detection is used |
| Small webcam face in a corner | mixed or screen_recording | Small faces often fall under the confidence threshold |
| Fast animation or B-roll | talking_head or mixed | Low static ratio, faces or not |
| Dark, badly lit face | mixed | Low confidence misses faces |
| Slides, no presenter | screen_recording | High static ratio, no faces |

| `static_ratio` | Reading |
|---|---|
| > 0.9 | Almost certainly a screen recording (slides, editor, static UI) |
| 0.7–0.9 | Screen recording with some scrolling or transitions |
| 0.3–0.7 | Mixed content or animated presentation |
| < 0.3 | Moving picture (talking head, action, B-roll) |

---

## Face detection (mediapipe)

Both scripts use the legacy Solutions API, which is why `video-config.json` pins `mediapipe==0.10.21`
(the last wheel that ships `mp.solutions`; Python ≤ 3.12):

```python
face_detector = mp.solutions.face_detection.FaceDetection(
    model_selection=1,           # 0 = short range (< 2 m), 1 = full range (< 5 m)
    min_detection_confidence=0.5,
)
results = face_detector.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))  # mediapipe expects RGB
bb = results.detections[0].location_data.relative_bounding_box          # xmin, ymin, width, height in 0–1
```

`model_selection=1` handles faces at the varied distances of real footage; 0 only works close up.

`detect_faces.py` samples ~4 frames per second and writes `face_data.json`: `width`, `height`, `fps`,
`reference_face` and `frames[]` of `{frame, time, face: {x, y, w, h, confidence} | null}`. The first
detection with confidence > 0.8 is the **reference face**: the fallback position when a window has no
detection, so the crop doesn't jump when detection drops for a moment. Face centre = `x + w/2`,
`y + h/2` (relative, 0 = left/top).

---

## Static-frame detection

Histogram correlation is a cheap stand-in for SSIM: 10–50× faster, no scikit-image dependency, and good
enough for screen recordings, which are often 99.9% identical frame to frame.

```python
hist = lambda g: cv2.calcHist([g], [0], None, [256], [0, 256])
static = cv2.compareHist(hist(prev_gray), hist(curr_gray), cv2.HISTCMP_CORREL) > 0.995
```

For ambiguous footage, true SSIM (`skimage.metrics.structural_similarity`, threshold 0.98) is more
accurate but slower. It needs scikit-image in the venv: `uv pip install --python "$PY" scikit-image`
(pin the exact version you install).

---

## Zoom classification

Zoom runs for `talking_head`, and for the face-detected parts of `mixed`. Each transcript segment gets
a level; first match wins:

| Level | Scale (config `zoom`) | Framing | Triggers |
|---|---|---|---|
| Tight | `tight_scale` (1.5) | Face only | `!`, or a superlative |
| Punched-in | `punched_in_scale` (1.3) | Face + shoulders | Emphasis word, step marker, question (`?` at the end), transition word |
| Normal | 1.0 | Full frame | Everything else |

Keyword lists (whole words, case-insensitive):

| Group | English | Finnish |
|---|---|---|
| Superlatives (Tight) | best, worst, most, least, incredible, amazing, insane, unbelievable, game-changer, mind-blowing | paras, huonoin, uskomatonta, mahtava, mielettömän, elämää muuttava |
| Emphasis | important, key, critical, crucial, essential, note that, remember, pay attention, listen, here's the thing, the point is | tärkeää, oleellista, kriittistä, huomaa, muista, kiinnitä huomiota, kuuntele, pointti on |
| Steps | step one, step two, first, second, finally, in conclusion | ensimmäinen, toinen, lopuksi, yhteenvetona |
| Transitions | however, on the other hand, now | kuitenkin, toisaalta, nyt |

---

## Hold rules

Applied by `zoom_plan.py` after classification, in this order:

1. The plan is made contiguous: each entry runs until the next segment starts; the first starts at 0.
2. **Minimum hold 1.5 s:** a shorter entry merges into the previous one; equal neighbours merge.
3. **Maximum hold `max_hold_s` (7 s):** a longer entry is split into 7 s chunks that alternate with the
   neighbouring level (tight ↔ punched-in, punched-in ↔ normal, normal ↔ punched-in), so the frame
   never sits still too long. A short leftover chunk folds back into the previous one.
4. **Ease:** each zoom change ramps linearly over 2 frames.
5. **Position:** each entry is centred on the median face centre of the detections in its window,
   else the reference face, else (0.5, 0.4).

---

## Mixed content

For `mixed`, an entry keeps its zoom only when at least half of the face samples in its window have a
face; otherwise it drops to Normal (screen content is never zoomed). The script reports how many
entries it dropped. Color correction runs on the whole video for mixed content (the warm shift is
subtle enough for screen content) unless `static_ratio` > 0.5.

---

## Language handling

Transcription detects the language and `zoom_plan.py` reads it from `transcript.json`:

- English patterns are always checked
- Finnish patterns are added when `language == "fi"` or `language_probability` < 0.8

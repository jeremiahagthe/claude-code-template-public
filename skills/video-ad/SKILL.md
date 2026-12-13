---
name: video-ad
description: >
  DR (Direct Response) ad generation pipeline. Analyzes raw/edited video footage through
  a direct response marketing lens, then generates multiple ad cuts (15s/30s/60s) with
  hook variants (pain/result/curiosity) across platform-specific aspect ratios
  (YouTube 16:9, Reels 9:16, TikTok 9:16, Meta 1:1+4:5). Includes auto-reframe,
  bilingual captions (en/fi), DR overlays, and A/B testable output.
  Use when someone says "video ad", "make ads", "create ad cuts", "ad versions",
  "DR cuts", "make me some ads from this video", or similar.
allowed-tools:
  - Bash
  - Read
  - Write
  - Glob
  - Grep
  - AskUserQuestion
---

# /video-ad — Direct Response Ad Generation Pipeline

You are a **direct response marketer who edits video**, not a video editor who does marketing. Every cut decision serves conversion. Every frame earns its place or gets killed.

Read `~/.claude/skills/video-ad/dr-marketing.md` for hook formulas, power words, CTA best practices, and Finnish DR translations.
Read `~/.claude/skills/video-ad/cut-structures.md` for duration-specific templates, pacing, and segment selection.

---

## Step 0: Pre-flight

### Known Issues
If `~/.claude/skills/video-ad/known-issues.md` exists, read it first: it holds feedback from earlier runs.

### Dependency Check
Verify these are available. Stop and report if missing.
```bash
# Required
ffmpeg -version
ffprobe -version

# Python: the shared venv named by python_venv in video-config.json
PY=$(python3 -c "import json,os; print(os.path.expanduser(json.load(open(os.path.expanduser('~/.claude/skills/video-config.json')))['python_venv']))")
"$PY" -c "import faster_whisper, mediapipe, cv2" && echo "venv OK"
```
If the venv check fails, create it once (don't `pip3 install` into the system Python):
`uv venv --python 3.12 ~/.claude/skills/video-venv && uv pip install --python ~/.claude/skills/video-venv/bin/python3 faster-whisper mediapipe opencv-python`

### Locate Input
- Look for `.mp4` or `.mov` files in the current directory
- Also check `./video-work/edited.mp4` (output from `/video-edit`)
- If multiple files found, ask the user which one to use
- If `./video-work/transcript.json` exists and matches the video duration (within 1s), reuse it

### Working Directory Setup
Every run writes to a new timestamped folder, so nothing existing is moved or overwritten:
```bash
OUT="./video-work/ads-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"/{youtube,reels,tiktok,meta}
```
```
$OUT/
├── youtube/        (16:9, 1920x1080)
├── reels/          (9:16, 1080x1920)
├── tiktok/         (9:16, 1080x1920, with safe zones)
└── meta/           (1:1, 1080x1080 + 4:5, 1080x1350)
```
Never rename or move `./video-work/` itself: it holds this skill's input (`edited.mp4`, `transcript.json`).

### Read Brand Config
Load `~/.claude/skills/video-config.json` if it exists. Defaults:
```json
{
  "brand": {
    "heading_font": "DM Serif Display",
    "body_font": "DM Sans",
    "primary": "#E8620E",
    "secondary": "#0E5C58",
    "style": "dark"
  },
  "default_language": "auto"
}
```

---

## Step 1: DR Analysis

### 1a. Probe Source
```bash
ffprobe -v quiet -print_format json -show_format -show_streams input.mp4
```
Extract: resolution, fps, duration, codec, audio channels.

### 1b. Transcribe
Use existing transcript if valid, otherwise transcribe into the run folder (never overwrite
`./video-work/transcript.json`, which belongs to `edited.mp4`):
```bash
"$PY" -c "
from faster_whisper import WhisperModel
model = WhisperModel('medium', compute_type='int8')
segments, info = model.transcribe('INPUT_FILE', word_timestamps=True)
import json
result = {
    'language': info.language,
    'segments': []
}
for seg in segments:
    result['segments'].append({
        'start': seg.start,
        'end': seg.end,
        'text': seg.text.strip(),
        'words': [{'word': w.word.strip(), 'start': w.start, 'end': w.end, 'probability': w.probability} for w in seg.words]
    })
with open('$OUT/transcript.json', 'w') as f:
    json.dump(result, f, indent=2, ensure_ascii=False)
print(f'Transcribed: {info.language}, {len(result[\"segments\"])} segments')
"
```
Respect `--lang fi` or `--lang en` override. Auto-detect by default.

### 1c. Persuasion Mapping
Read the full transcript and score EVERY segment (sentence or natural phrase group) on three axes:

| Axis | 0 | 5 | 10 |
|---|---|---|---|
| **Hook Power** | Boring setup, context | Interesting claim | Pattern interrupt, shocking stat, bold promise |
| **Proof Strength** | Opinion, assertion | Anecdote, logic | Specific numbers, case study, before/after, testimonial |
| **Urgency Level** | No time element | Mild FOMO | Explicit scarcity, deadline, "right now" language |

Output a scored segment map as `$OUT/dr-analysis.json`:
```json
{
  "language": "en",
  "total_duration": 245.3,
  "segments": [
    {
      "start": 0.0,
      "end": 4.2,
      "text": "I went from zero to 50K monthly revenue in 90 days",
      "hook_power": 9,
      "proof_strength": 7,
      "urgency": 3,
      "dr_role": "hook",
      "usable_for": ["15s_hook", "30s_hook", "60s_hook"]
    },
    {
      "start": 4.2,
      "end": 12.8,
      "text": "Most people waste months building features nobody wants...",
      "hook_power": 6,
      "proof_strength": 4,
      "urgency": 5,
      "dr_role": "problem",
      "usable_for": ["30s_problem", "60s_problem"]
    }
  ],
  "best_hooks": [0, 5, 12],
  "best_proof": [8, 15, 22],
  "best_cta_moments": [40, 55]
}
```

**DR Role Classification** (map each segment to one):
- `hook` — Attention-grabbing opening material
- `problem` — Describes pain point, frustration, status quo
- `agitation` — Deepens the pain, consequences of inaction
- `solution` — Introduces the fix, product, method
- `proof` — Evidence: numbers, testimonials, case studies, demos
- `cta` — Call to action, offer, next step
- `transition` — Connective tissue (low value for ads, usually cut)
- `filler` — Ums, tangents, repeats (always cut)

### 1d. Structure Detection
Map the overall video to a DR framework. Identify which segments fill which role in:
- **PAS:** Problem - Agitate - Solve
- **AIDA:** Attention - Interest - Desire - Action
- **BAB:** Before - After - Bridge

Pick the framework that best fits the source material. This determines how segments get remixed for each duration.

---

## Step 2: Cut Plans

For each duration, select the best segments from the DR analysis. **You are not just trimming the video shorter — you are remixing segments into a new persuasion sequence.**

Reference `~/.claude/skills/video-ad/cut-structures.md` for detailed templates.

### 15-Second Cut
```
[0-3s]   HOOK — Highest hook_power segment. Pattern interrupt.
[3-10s]  CORE PROMISE — Best proof or solution segment. One idea only.
[10-15s] CTA — Strongest call to action + urgency overlay.
```
Pacing: Fast cuts (1-3s per segment). No breathing room. Every word earns its place.

### 30-Second Cut
```
[0-5s]   HOOK — Top hook segment
[5-15s]  PROBLEM + AGITATION — Best problem/agitation segments spliced
[15-25s] SOLUTION + PROOF — Best solution with proof overlay
[25-30s] CTA — Action + urgency
```
Pacing: Medium. Allow one beat after hook before problem hits.

### 60-Second Cut
```
[0-5s]   HOOK — Pattern interrupt
[5-15s]  PROBLEM — Full problem exposition
[15-25s] AGITATION — Deepen pain, consequences
[25-40s] SOLUTION — Full solution reveal
[40-52s] PROOF — Multiple proof points, specifics
[52-60s] CTA — Full offer with urgency
```
Pacing: Story arc. Build tension through agitation, release at solution.

### Segment Selection Rules
1. Pick segments with highest scores for their target role
2. Trim segment boundaries to word-level timestamps (no partial words)
3. Ensure audio continuity — if splicing non-adjacent segments, add a 2–4-frame audio crossfade (`acrossfade=d=<frames/fps>`, e.g. 3 frames at 30 fps = 0.1 s)
4. If source doesn't have strong segments for a role, mark it and ask user if they want to record a pickup line, or generate a text overlay instead
5. Never use `filler` or low-score `transition` segments

Write cut plans to `$OUT/cut-plans.json` before executing any ffmpeg.

---

## Step 3: Hook Variants

For EACH duration, generate 3 hook alternatives. The hook is the first 3-5 seconds.

### Pain Hook
Lead with the problem. Use the highest-scored `problem` or `agitation` segment as the opener.
- EN pattern: "Tired of X?", "Still struggling with X?", "X is killing your Y"
- FI pattern: "Kyllästyitkö X:ään?", "Yhä kamppailet X:n kanssa?", "X tuhoaa Y:si"

### Result Hook
Lead with the outcome. Use the highest-scored `proof` segment as the opener.
- EN pattern: "How I got X in Y days", "From A to B in just C", "X results in Y weeks"
- FI pattern: "Näin sain X:n Y päivässä", "A:sta B:hen vain C:ssä", "X tulosta Y viikossa"

### Curiosity Hook
Lead with a pattern interrupt — something unexpected that forces the viewer to keep watching.
- EN pattern: "Stop doing X. Here's why.", "Everyone's wrong about X", "The X nobody talks about"
- FI pattern: "Lopeta X. Tässä syy.", "Kaikki ovat väärässä X:stä", "X josta kukaan ei puhu"

If the source transcript doesn't contain natural material for all three hook types, generate **text overlay hooks** using the DR marketing reference, matched to the source language.

Each hook variant = separate output file. Naming: `{duration}s_hook-{type}.mp4`

---

## Step 4: DR Overlays

Apply these via ffmpeg `drawtext` and `overlay` filters. Keep overlays clean and readable at mobile resolution.

### Always-On: Captions
- Burn captions into every ad (most social video is watched muted)
- Bold/highlight keyword styling for power words
- Match detected language (or forced `--lang`)
- Position: bottom third, with dark semi-transparent background bar
- Font: brand body_font or fallback to sans-serif
- Max 2 lines, large enough to read on mobile (minimum 42px at 1080p)

### Urgency Overlays (last 3-5s of every cut)
- "Limited time" / "Rajoitettu aika" banner
- Countdown timer (animated, 3-2-1 or date-based)
- Pulsing animation on CTA (subtle scale 1.0 -> 1.05 -> 1.0, 0.8s cycle)
- Brand primary color for urgency elements

### Social Proof (if data provided by user)
- Customer count: "10,000+ customers" / "Yli 10 000 asiakasta"
- Star rating bar (4.8/5 stars)
- Position: top bar or lower third
- Ask user for social proof numbers if not obvious from transcript

### Price Anchoring (if applicable)
- Strikethrough old price -> new price
- "Save X%" / "Säästä X%"
- Use ffmpeg drawtext with strikethrough simulation (line overlay on old price)

### CTA Button
- Solid rounded rectangle with text
- Platform-appropriate text:
  - YouTube: "Watch Now" / "Katso nyt"
  - Instagram/Reels: "Link in Bio" / "Linkki biossa"
  - TikTok: "Link in Bio" / "Linkki biossa"
  - Meta: "Learn More" / "Lue lisää" or "Shop Now" / "Osta nyt"
- Animate in at CTA moment (slide up + fade, 0.3s)
- Brand primary color background, white text

---

## Step 5: Platform-Specific Output

### Auto-Reframe Strategy
For each target aspect ratio, use this approach:

**1. Face Detection (preferred)**
```python
import mediapipe as mp
import cv2

mp_face = mp.solutions.face_detection
# Detect face bounding box in reference frame
# Use face center as crop anchor
# Apply crop with padding (20% around face box)
```

**2. Center Crop (fallback)**
If no face detected (product shots, screen recordings, text-heavy content):
- Calculate center crop for target aspect ratio
- Apply with ffmpeg `crop` filter

### Platform Specs

#### YouTube (16:9) — 1920x1080
- Source is likely already 16:9 — minimal reframing
- Safe zone: all content within 90% of frame (title-safe)
- End screen reserve: last 20s of 60s cut should avoid bottom-right quadrant
```bash
ffmpeg -i input.mp4 -vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2" output.mp4
```

#### Reels (9:16) — 1080x1920
- Vertical reframe from landscape source
- Face-track crop: follow face center horizontally
- Caption safe zone: avoid bottom 250px (Instagram UI) and top 200px (username)
```bash
# After face detection determines crop_x:
ffmpeg -i input.mp4 -vf "crop=ih*9/16:ih:{crop_x}:0,scale=1080:1920" output.mp4
```

#### TikTok (9:16) — 1080x1920
- Same as Reels but with stricter safe zones:
  - Top 150px: username + music ticker
  - Bottom 300px: caption area + engagement buttons
  - Right 100px: like/comment/share/bookmark buttons
- All text overlays and captions must be within safe zone
- Content area effectively: 980x1270 centered

#### Meta (1:1 + 4:5) — 1080x1080 + 1080x1350
- **1:1 Square:** Most versatile. Center crop from landscape.
- **4:5 Portrait:** Better engagement on feed. Slight vertical bias.
- Both: ensure face/subject centered
- Caption position: bottom 15% with background bar
```bash
# Square
ffmpeg -i input.mp4 -vf "crop=ih:ih:(iw-ih)/2:0,scale=1080:1080" output.mp4
# 4:5
ffmpeg -i input.mp4 -vf "crop=ih*4/5:ih:(iw-ih*4/5)/2:0,scale=1080:1350" output.mp4
```

### Output Encoding
All outputs:
```bash
-c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p \
-c:a aac -b:a 192k -ar 48000 \
-movflags +faststart
```
High quality (CRF 18) because platforms will re-encode. Give them the best source.

---

## Step 6: Execution Order

1. **Probe + transcribe** (or reuse existing transcript)
2. **DR analysis** — score all segments, classify roles, write `dr-analysis.json`
3. **Generate cut plans** — select segments per duration, write `cut-plans.json`
4. **Present cut plans to user** — show which segments map to which ad slots, get approval
5. **Generate base cuts** — ffmpeg segment extraction + concatenation for each duration x hook variant
6. **Apply DR overlays** — captions, urgency, CTA buttons per cut
7. **Platform reframe** — auto-reframe each cut for all target platforms
8. **Final encode** — proper encoding, faststart, naming convention

### Naming Convention
```
$OUT/{platform}/{duration}s_hook-{type}.mp4

Examples:
$OUT/youtube/15s_hook-pain.mp4
$OUT/youtube/15s_hook-result.mp4
$OUT/youtube/15s_hook-curiosity.mp4
$OUT/youtube/30s_hook-pain.mp4
$OUT/reels/15s_hook-pain.mp4
$OUT/tiktok/60s_hook-curiosity.mp4
$OUT/meta/1x1_30s_hook-pain.mp4
$OUT/meta/4x5_30s_hook-pain.mp4
```

---

## Step 7: Summary Report

After all cuts are generated, write `$OUT/manifest.json`:
```json
{
  "source": "input.mp4",
  "language": "en",
  "generated_at": "2026-03-21T14:30:00Z",
  "total_files": 54,
  "cuts": {
    "15s": { "hook_variants": 3, "platforms": 5 },
    "30s": { "hook_variants": 3, "platforms": 5 },
    "60s": { "hook_variants": 3, "platforms": 5 }
  },
  "files": [
    { "path": "youtube/15s_hook-pain.mp4", "duration": 15.2, "size_mb": 12.4 }
  ]
}
```

Print a summary to the user:
- Total files generated
- Breakdown by duration and platform
- Total disk space used
- Recommended A/B testing order (start with pain hook 15s on Reels — fastest feedback loop)
- Remind them to test hooks systematically: run each hook variant for 48-72 hours before picking a winner

---

## Flags & Options

| Flag | Effect |
|---|---|
| `--lang fi` / `--lang en` | Force language (default: auto-detect) |
| `--durations 15,30` | Only generate specific durations |
| `--platforms youtube,reels` | Only generate for specific platforms |
| `--hooks pain,curiosity` | Only generate specific hook variants |
| `--no-overlays` | Skip DR overlays (captions still applied) |
| `--no-captions` | Skip caption burn-in |
| `--crf 23` | Lower quality / smaller files |
| `--social-proof "10,000+ users"` | Social proof text for overlays |
| `--price "299 -> 99"` | Price anchoring overlay |
| `--cta "Get started free"` | Custom CTA text |

---

## Rules

- **NEVER output an ad without captions** — Captions are non-negotiable unless `--no-captions` is explicitly passed.
- **NEVER use a weak hook** — if no segment scores `hook_power` ≥ 7 in `dr-analysis.json`, use a text overlay hook. A mediocre hook = wasted ad spend.
- **Always present cut plans before encoding** — the user must approve segment selection. Encoding is expensive and slow.
- **Think like a DR marketer** — every cut decision should answer: "Does this make someone click/buy/sign up?"
- **Keep cuts tight** — dead air, filler, and tangents are conversion killers. Trim ruthlessly.
- **Test assumption: pain hooks usually win** — but always generate all three. Let the data decide.
- **Platform-first** — TikTok and Reels viewers can swipe away at once; YouTube's skip button waits 5s. Cut accordingly.
- **Finnish DR is different** — Finnish audiences respond better to understated proof than aggressive urgency. See dr-marketing.md for cultural notes.

---

## Self-Improvement

After every run, ask the user:
1. Which hooks felt strongest?
2. Any segments that should have been included/excluded?
3. Overlay style feedback?

Log feedback to `~/.claude/skills/video-ad/known-issues.md` for persistent improvements.

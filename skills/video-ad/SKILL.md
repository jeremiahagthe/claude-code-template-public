---
name: video-ad
description: >
  Turns raw or edited footage into direct-response video ads: scores every transcript segment for hook
  power, proof and urgency, remixes the best ones into 15/30/60-second cuts with pain, result and
  curiosity hook variants, burns in captions and DR overlays (urgency, social proof, price anchor, CTA),
  and reframes each cut for YouTube 16:9, Reels and TikTok 9:16, and Meta 1:1 and 4:5, in English or
  Finnish. Use when someone says "video ad", "make ads", "create ad cuts", "ad versions", "DR cuts",
  "hook variants", or "make me some ads from this video". Branches off the long-form pipeline after
  video-edit. Not for cleaning up the full-length video (use video-edit), overlays on the long video
  (video-animate), assembling the long-form upload (video-finalize), or describing a video
  (video-analyze).
allowed-tools: Read, Write, Glob, Grep, AskUserQuestion, Bash(ffmpeg *), Bash(ffprobe *), Bash(mkdir *)
---

# /video-ad — Direct Response Ad Generation Pipeline

You are a **direct response marketer who edits video**, not a video editor who does marketing. Every
cut decision serves conversion. Every frame earns its place or gets killed.

Pipeline: video-edit → video-animate → video-finalize for the long version; **video-ad** branches off
video-edit's output (or takes raw footage); video-analyze stands alone.

Shell variables don't persist between Bash calls: `$OUT`, `$PY`, `$SRC` below are placeholders for
literal values.

## Reference files

- [cut-structures.md](cut-structures.md): slot timings, slot scoring weights, trimming and rejection
  rules, pacing, music and transitions per platform (read before Step 2)
- [dr-marketing.md](dr-marketing.md): hook formulas and variant patterns (EN/FI), power words, CTA per
  platform, Finnish cultural notes, overlay specs, platform safe zones and reframe commands (read before
  Steps 3–5)

## Rules

- **Never output an ad without captions** unless `--no-captions` is passed: most social video plays muted.
- **Never use a weak hook.** If no segment scores `hook_power` ≥ 7, use a text-overlay hook. A
  mediocre hook is wasted ad spend.
- **Always present cut plans before encoding.** The user approves segment selection; encoding is slow.
- **Keep cuts tight.** Dead air, filler and tangents kill conversion.
- **Generate all three hooks.** Pain hooks usually win, but the data decides.
- **Platform-first.** TikTok and Reels viewers swipe away at once; YouTube's skip button waits 5 s.
- **Finnish DR is different:** understated proof beats aggressive urgency (dr-marketing.md).

## Step 0: Pre-flight

1. Read `${CLAUDE_SKILL_DIR}/known-issues.md`: feedback from earlier runs.
2. `ffmpeg -version` and `ffprobe -version`; missing → stop. Read
   `${CLAUDE_SKILL_DIR}/../video-config.json`: `brand`, `default_language`, `ad_durations`,
   `ad_platforms`. `$PY` = its `python_venv` resolved against the config's folder; check
   `"$PY" -c "import faster_whisper, mediapipe, cv2"`. If that fails, create the venv once with `uv`
   (never `pip install` into the system Python): `uv venv --python <python_version>
   "<config folder>/video-venv"`, then `uv pip install --python "<config folder>/video-venv/bin/python3"
   <every entry of python_packages>`.
3. Input `$SRC`: prefer `./video-work/edited.mp4` (from /video-edit), else `.mp4`/`.mov` files in the
   current folder; ask if there are several. Reuse `./video-work/transcript.json` only when it belongs to
   `edited.mp4` and its last segment ends within 1 s of the video's duration.
4. Output folder `$OUT`, new per run so nothing is moved or overwritten: run `date +%Y%m%d-%H%M%S`
   once, then use the literal path from then on:
   ```bash
   mkdir -p ./video-work/ads-20261213-143000/{base,captions,youtube,reels,tiktok,meta}
   ```
   Never rename or move `./video-work/` itself: it holds this skill's input.

## Step 1: DR analysis

1. **Probe:** `ffprobe -v quiet -print_format json -show_format -show_streams "$SRC"` → resolution,
   fps, duration, codecs, audio channels.
2. **Transcribe** if there is no valid transcript, into the run folder (never overwrite
   `./video-work/transcript.json`, which belongs to `edited.mp4`). Pass `--lang` if given, else `auto`:
   ```bash
   "$PY" "${CLAUDE_SKILL_DIR}/../video-edit/scripts/transcribe.py" "$SRC" auto "$OUT/transcript.json"
   ```
3. **Persuasion mapping.** Score every sentence or phrase group 0–10 on three axes:

   | Axis | 0 | 5 | 10 |
   |---|---|---|---|
   | Hook power | Boring setup, context | Interesting claim | Pattern interrupt, shocking stat, bold promise |
   | Proof strength | Opinion, assertion | Anecdote, logic | Specific numbers, case study, before/after, testimonial |
   | Urgency | No time element | Mild FOMO | Explicit scarcity, deadline, "right now" |

   Give each segment one `dr_role`: `hook`, `problem`, `agitation`, `solution`, `proof`, `cta`,
   `transition` (connective, usually cut) or `filler` (ums, tangents, repeats; always cut).
4. **Structure.** Map the video to the framework that fits best: PAS (problem, agitate, solve), AIDA
   (attention, interest, desire, action) or BAB (before, after, bridge). It decides how segments are
   remixed.
5. Write `$OUT/dr-analysis.json`:
   ```json
   {
     "language": "en",
     "total_duration": 245.3,
     "framework": "PAS",
     "segments": [
       {"start": 0.0, "end": 4.2, "text": "I went from zero to 50K monthly revenue in 90 days",
        "hook_power": 9, "proof_strength": 7, "urgency": 3, "dr_role": "hook",
        "usable_for": ["15s_hook", "30s_hook", "60s_hook"]}
     ],
     "best_hooks": [0, 5, 12],
     "best_proof": [8, 15, 22],
     "best_cta_moments": [40, 55]
   }
   ```

## Step 2: Cut plans

You are remixing segments into a new persuasion sequence, not trimming the video shorter. Durations
come from `--durations`, else `ad_durations` (15, 30, 60):

| Cut | Slots | Pacing |
|---|---|---|
| 15 s | Hook 0–3 · Core promise 3–10 · CTA 10–15 | Fast, 1–3 s per segment, hard cuts |
| 30 s | Hook 0–5 · Problem + agitation 5–15 · Solution + proof 15–25 · CTA 25–30 | Medium, one beat after the hook |
| 60 s | Hook 0–5 · Problem 5–15 · Agitation 15–25 · Solution 25–40 · Proof 40–52 · CTA 52–60 | Story arc |

Fill each slot with the highest slot score (weights in cut-structures.md). Cut on word timestamps with
80 ms lead and 120 ms tail; never mid-word. Never use `filler` or low-score `transition` segments. If a
role has no strong segment, mark it and ask whether to record a pickup line or use a text overlay.

Write `$OUT/cut-plans.json` (per cut: slot, source start/end, text, score), then **show the plans and
wait for approval** before any encoding.

## Step 3: Hook variants

For each duration, three openers (first 3–5 s), each a separate file `{duration}s_hook-{type}.mp4`:

- **Pain:** the highest-scored `problem` or `agitation` segment
- **Result:** the highest-scored `proof` segment
- **Curiosity:** a pattern interrupt: something unexpected that forces the viewer to keep watching

When the transcript has no natural material for a type, use a text-overlay hook from the EN/FI patterns
in dr-marketing.md, in the source language.

## Step 4: Build each ad

**Base cut**: one ffmpeg pass per duration × hook, segments joined with the concat filter. Give each
segment's audio a 2-frame fade in and out (0.067 s at 30 fps) so splices don't click; unlike
`acrossfade`, this keeps audio and video the same length:
```bash
ffmpeg -i "$SRC" -filter_complex "
[0:v]trim=start=0.5:end=2.0,setpts=PTS-STARTPTS[v0];
[0:a]atrim=start=0.5:end=2.0,asetpts=PTS-STARTPTS,afade=t=in:d=0.067,afade=t=out:st=1.433:d=0.067[a0];
[0:v]trim=start=4.2:end=6.0,setpts=PTS-STARTPTS[v1];
[0:a]atrim=start=4.2:end=6.0,asetpts=PTS-STARTPTS,afade=t=in:d=0.067,afade=t=out:st=1.733:d=0.067[a1];
[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]" -map "[v]" -map "[a]" \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 "$OUT/base/30s_hook-pain.mp4"
```
(`afade=t=out` starts at segment length − fade.)

**Platform outputs**: for each platform in `--platforms` or `ad_platforms`, one more pass per base
cut: reframe first, then captions and DR overlays placed inside that platform's safe zone (overlaying
before the crop would cut them off), then encode:
```bash
ffmpeg -i "$OUT/base/30s_hook-pain.mp4" \
  -vf "crop=ih*9/16:ih:min(max(0.62*iw-ih*9/32\,0)\,iw-ih*9/16):0,scale=1080:1920,ass=$OUT/captions/reels_30s_hook-pain.ass,drawtext=…" \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 -movflags +faststart \
  "$OUT/reels/30s_hook-pain.mp4"
```
- Reframe: face-anchored crop (`0.62` above = the face centre `CX`), else centre crop (`CX` = 0.5). Face centre per base cut:
  `"$PY" "${CLAUDE_SKILL_DIR}/../video-edit/scripts/detect_faces.py" "$OUT/base/30s_hook-pain.mp4" "$OUT/base/30s_hook-pain.faces.json"`.
  Crop formula and size per platform: dr-marketing.md → Reframe Commands; safe zones: Aspect Ratio Details.
- Captions: an ASS file per output built from the word timestamps (max 2 lines, bottom third, brand
  `body_font`, power words in `brand.primary`, ≥ 42 px at 1080p), burned with the `ass` filter. Style
  line and colour format: dr-marketing.md → DR Overlays. The transcript is on the source timeline;
  convert every word to the ad's: `word.start − segment's source start + segment's start in the base
  cut` (the source start includes the 80 ms lead), and keep only words inside the kept segments.
- DR overlays (`drawtext`/`drawbox`): urgency in the last 3–5 s, social proof (`--social-proof`, or ask
  for numbers), price anchor (`--price`), CTA button with platform text. Specs: dr-marketing.md.
- Encoding: CRF 18 on purpose; platforms re-encode, so give them the best source.

Names:
```
$OUT/{platform}/{duration}s_hook-{type}.mp4        e.g. youtube/15s_hook-pain.mp4, tiktok/60s_hook-curiosity.mp4
$OUT/meta/{1x1|4x5}_{duration}s_hook-{type}.mp4    e.g. meta/4x5_30s_hook-pain.mp4
```

## Step 5: Verify every file

For each output, `ffprobe` resolution, duration and streams:
- Resolution matches the platform spec; duration within 0.5 s of the cut length; audio present.
- Extract one frame from the middle of a caption and one from the CTA, and look at them with the Read
  tool: captions readable and inside the safe zone, CTA visible for at least the last 2 s.

Fix and re-encode any failing file once; report anything still failing instead of shipping it.

## Step 6: Manifest and report

Write `$OUT/manifest.json` (5 outputs per cut by default: YouTube, Reels, TikTok, Meta 1:1, Meta 4:5;
so 3 durations × 3 hooks × 5 = 45 files):
```json
{
  "source": "edited.mp4",
  "language": "en",
  "generated_at": "2026-03-21T14:30:00Z",
  "total_files": 45,
  "cuts": {"15s": {"hook_variants": 3, "outputs": 5}, "30s": {"hook_variants": 3, "outputs": 5}, "60s": {"hook_variants": 3, "outputs": 5}},
  "files": [{"path": "youtube/15s_hook-pain.mp4", "duration": 15.2, "size_mb": 12.4}]
}
```
Tell the user: total files, breakdown by duration and platform, disk space used, the recommended first
test (pain hook, 15 s, Reels: the fastest feedback loop), and to run each hook variant 48–72 hours
before picking a winner.

## Flags

| Flag | Effect |
|---|---|
| `--lang fi` / `--lang en` | Force the language (default: `default_language`, auto-detect) |
| `--durations 15,30` | Only these durations (default: `ad_durations`) |
| `--platforms youtube,reels` | Only these platforms (default: `ad_platforms`) |
| `--hooks pain,curiosity` | Only these hook variants |
| `--no-overlays` | Skip DR overlays (captions still burned in) |
| `--no-captions` | Skip caption burn-in |
| `--crf 23` | Smaller files, lower quality |
| `--social-proof "10,000+ users"` | Social proof text |
| `--price "299 to 99"` | Price anchoring overlay |
| `--cta "Get started free"` | Custom CTA text |

## Self-improvement

After every run, ask: which hooks felt strongest, which segments should have been in or out, and any
overlay style feedback. Append the answers to `${CLAUDE_SKILL_DIR}/known-issues.md` in its line format;
Step 0 reads it next time.

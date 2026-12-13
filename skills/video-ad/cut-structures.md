# Cut Structure Templates — Video Ad Skill

Duration-specific templates for DR ad cuts. Each template maps transcript segments to time slots based on their DR role scores.

## Contents
- [15-Second Cut — "The Punch"](#15-second-cut--the-punch)
- [30-Second Cut — "The Story Punch"](#30-second-cut--the-story-punch)
- [60-Second Cut — "The Full Story"](#60-second-cut--the-full-story)
- [Identifying Best Segments From Transcript](#identifying-best-segments-from-transcript): slot score weights, trimming and rejection rules
- [Transition Types by Platform](#transition-types-by-platform)
- [Duration Selection Guide](#duration-selection-guide)

---

## 15-Second Cut — "The Punch"

The hardest format. Every frame is life or death. 15 seconds is the minimum viable ad on most platforms and the default for non-skippable pre-roll.

### Structure

```
[0.0 - 3.0s]  HOOK
[3.0 - 10.0s] CORE PROMISE
[10.0 - 15.0s] CTA + URGENCY
```

### Segment Selection

**HOOK (0-3s):**
- Pick the single highest `hook_power` scored segment from DR analysis
- If segment is longer than 3s, trim to the strongest phrase (use word-level timestamps)
- Must be self-contained — no "as I was saying" or context-dependent openers
- If no segment scores `hook_power` ≥ 7, generate a text overlay hook instead
- Text overlay hooks: use power words from dr-marketing.md, brand colors, slam animation

**CORE PROMISE (3-10s):**
- Pick the highest `proof_strength` segment that can be cut to 7s
- Prefer segments with specific numbers, before/after, or demo footage
- If the best proof segment is too long, extract the "money line" — the single sentence with the strongest claim
- This section should answer: "Why should I care?" in one breath

**CTA + URGENCY (10-15s):**
- If source has a natural CTA moment (scored in DR analysis), use it
- Otherwise, generate CTA overlay: brand-colored button + urgency text
- Layer urgency overlay on top of final footage (countdown, "limited", pulsing CTA)
- Verbal + visual CTA if source has one. Visual-only if not.

### Pacing Guidelines
- **Cut rate:** 2-3 cuts in 15 seconds. Max 4.
- **No transitions.** Hard cuts only. Dissolves waste frames.
- **Text on screen within 0.5s** of start. Don't wait for verbal hook to begin.
- **Audio:** Start hot. No fade-in. Music (if any) starts at full volume, beds under voice.
- **Last frame:** CTA must be visible for minimum 2s. Viewer needs time to read and act.

### Music/Sound
- **No music** is often best for 15s — voice is the entire audio budget
- If music: high-energy, starts mid-bar (no intro), beds under at -18dB relative to voice
- Sound effect on hook hit: whoosh, impact, notification chime (0.3s max)
- End with clean voice on CTA — no competing audio

---

## 30-Second Cut — "The Story Punch"

The sweet spot. Enough time to build a mini narrative arc, short enough to hold attention. Default for most paid social.

### Structure

```
[0.0 - 5.0s]   HOOK
[5.0 - 15.0s]  PROBLEM + AGITATION
[15.0 - 25.0s] SOLUTION + PROOF
[25.0 - 30.0s] CTA + URGENCY
```

### Segment Selection

**HOOK (0-5s):**
- Same selection logic as 15s, but you have 5s instead of 3s
- Can use a longer opening statement, a question + pause, or a two-sentence hook
- First 2s are still critical — the scroll decision happens here
- Layer text overlay on the opening frame even before speech starts (pre-verbal hook)

**PROBLEM + AGITATION (5-15s):**
- Select 1-2 segments with highest `hook_power` that are classified as `problem` or `agitation`
- Build tension: start with the problem statement, then deepen with consequence/agitation
- If only one strong problem segment exists, extend with agitation overlay text
- Pacing: slightly slower than hook. Let the viewer feel the pain. One beat of silence (0.3s) between problem and agitation.

**SOLUTION + PROOF (15-25s):**
- Select the best `solution` segment (the "here's what I did" or "here's how it works" moment)
- Immediately follow with the highest `proof_strength` segment
- If proof is a number/stat, overlay it as animated text (larger, brand color) while voice delivers it
- This is the "aha" moment — the viewer should feel relief after the agitation build-up
- If source has a demo or screen recording, this is where it goes

**CTA + URGENCY (25-30s):**
- Same 5s as the 15s CTA, but the viewer has more context by now, so it can open with a one-line urgency setup
- Can include a brief urgency setup + CTA: "Only available this week. Click the link below."
- Stack overlays: CTA button + urgency text + social proof (if available)
- End frame holds for full 2s minimum with all CTA elements visible

### Pacing Guidelines
- **Cut rate:** 4-6 cuts in 30 seconds
- **Rhythm:** Fast (hook) -> Medium (problem) -> Slow beat (agitation peak) -> Medium (solution) -> Fast (proof) -> Hold (CTA)
- **One transition allowed:** Between agitation and solution (a beat of black, a whoosh, a zoom shift). This marks the turning point.
- **Text overlays:** Max 3 distinct text elements across the full 30s. Too many = visual clutter.

### Music/Sound
- Tension build under problem/agitation (rising tone, subtle percussion)
- Release/resolve at solution moment (key change, beat drop, or silence -> new energy)
- Music beds at -15dB under voice, rises to -10dB during transitions
- CTA section: music fades to nothing or drops to -20dB. Voice is king.
- Sound effect budget: 2-3 total. One on hook, one on transition, one on CTA button appear.

---

## 60-Second Cut — "The Full Story"

Full narrative arc. You have time to build a real story. This is the format for complex offers, high-ticket products, and audiences who need convincing.

### Structure

```
[0.0 - 5.0s]    HOOK
[5.0 - 15.0s]   PROBLEM
[15.0 - 25.0s]  AGITATION
[25.0 - 40.0s]  SOLUTION
[40.0 - 52.0s]  PROOF
[52.0 - 60.0s]  CTA + URGENCY
```

### Segment Selection

**HOOK (0-5s):**
- Best hook_power segment, same as 30s
- 60s ads often work well with a "cold open" — jump straight into a provocative statement, then context
- Alternative: future-pace hook ("By the end of this video, you'll know exactly how to X")
- Pattern interrupt is critical — 60s ads are competing against the viewer's impatience

**PROBLEM (5-15s):**
- Full problem exposition. Select the best `problem` segments (may use 2-3 spliced together)
- Paint the situation: what's broken, what's frustrating, what's costing them
- Specificity wins: "You're spending 4 hours a week on X" > "X takes too long"
- This should feel like you're reading the viewer's mind — they should nod along

**AGITATION (15-25s):**
- Deepen the pain. Select `agitation` segments or extend `problem` segments with consequence framing
- "And it gets worse..." / "Ja se pahenee..."
- Show what happens if they do nothing: lost money, wasted time, competitors winning
- This is emotional territory — select segments with strongest emotional language
- Pacing slows here. Let gravity sink in. Longer shots, fewer cuts.
- If source lacks agitation content, use text overlays with statistics about the cost of inaction

**SOLUTION (25-40s):**
- 15 seconds for the solution reveal — the longest section
- Start with the bridge: "Here's what I found" / "Tässä mitä löysin"
- Explain the what and the how (not just the what)
- If source has a demo, walkthrough, or screen recording, this is the primary placement
- Break into sub-segments if needed: (1) what it is, (2) how it works, (3) why it's different
- Pacing picks up here — energy should rise as relief from agitation kicks in

**PROOF (40-52s):**
- Stack proof points. 12 seconds = room for 2-3 proof elements
- Priority order for proof types:
  1. Specific results with numbers ("347% increase in 90 days")
  2. Customer testimonial clips (if available in source)
  3. Before/after comparison
  4. Authority markers ("Featured in X", "Used by Y companies")
  5. Social proof overlays (customer count, ratings)
- Each proof point gets 3-4 seconds. Quick succession builds credibility through volume.
- Overlay stats as animated text synchronized with verbal delivery

**CTA + URGENCY (52-60s):**
- Full 8 seconds for the close. This is generous — use it well.
- Structure: (1) Restate the promise in one sentence (2s), (2) Urgency/scarcity (2s), (3) Clear instruction (2s), (4) CTA hold (2s)
- "So if you want X without Y, click the link below. But hurry — this offer ends Friday."
- Stack all overlay elements: CTA button + urgency banner + social proof line
- Final frame: clean, brand-colored end card with CTA. Hold minimum 2.5s.

### Pacing Guidelines
- **Cut rate:** 8-14 cuts in 60 seconds
- **Emotional arc:** Curiosity (hook) -> Concern (problem) -> Anxiety (agitation) -> Relief (solution) -> Confidence (proof) -> Urgency (CTA)
- **Breathing room:** Unlike 15s and 30s, 60s ads need micro-pauses. 0.3-0.5s beats between sections.
- **Two transition points:** (1) Between agitation and solution (the turning point), (2) Between proof and CTA (the pivot to action)
- **Zoom/framing shifts:** Use at least 2-3 zoom level changes to maintain visual interest over 60s
- **B-roll windows:** If available, insert 2-3s B-roll cutaways during the solution and proof sections

### Music/Sound
- **Full soundtrack arc:**
  - Hook: energetic or dramatic hit
  - Problem: minor key, tension building, sparse arrangement
  - Agitation: tension peak, percussion builds, rising pitch
  - Solution: key change to major, full arrangement enters, "the sun comes out"
  - Proof: confident, driving rhythm
  - CTA: music strips back, voice dominates, final hit on end frame
- Music level: -15dB under voice throughout, rises to -8dB during transitions and non-verbal moments
- Sound effect budget: 4-6 total. Allocate across section transitions and key overlay moments.
- **Do not use music with lyrics** — competes with the voice track and captions

---

## Identifying Best Segments From Transcript

### The Scoring Algorithm

When selecting segments for each slot, use a weighted composite score:

**For HOOK slots:**
```
score = (hook_power * 0.6) + (proof_strength * 0.2) + (urgency * 0.2)
```
Hooks need attention-grabbing power above all, but hooks with built-in proof or urgency outperform pure shock value.

**For PROBLEM/AGITATION slots:**
```
score = (hook_power * 0.4) + (proof_strength * 0.1) + (urgency * 0.5)
```
Problem segments should feel urgent. The viewer needs to feel "this applies to me RIGHT NOW."

**For SOLUTION slots:**
```
score = (proof_strength * 0.5) + (hook_power * 0.3) + (urgency * 0.2)
```
Solutions need credibility. Vague solutions kill conversion. Specific, provable solutions win.

**For PROOF slots:**
```
score = (proof_strength * 0.7) + (urgency * 0.2) + (hook_power * 0.1)
```
Proof is about hard evidence. Numbers, results, demonstrations. The more specific, the higher the score.

**For CTA slots:**
```
score = (urgency * 0.6) + (proof_strength * 0.2) + (hook_power * 0.2)
```
CTAs need urgency to drive action. A proof-backed, attention-grabbing CTA is ideal.

### Segment Trimming Rules

1. **Word-level precision:** Always cut at word boundaries using word timestamps from the transcript. Never cut mid-word.
2. **Lead padding:** Add 80ms before the first word of a segment (avoids clipping the attack of the first consonant).
3. **Tail padding:** Add 120ms after the last word (avoids cutting off natural word endings and room reverb).
4. **Cross-segment splicing:** When joining non-adjacent segments, give each segment's audio a 2-frame fade in and out (`afade`, 0.067 s at 30 fps) to prevent audible clicks. Avoid `acrossfade` here: it overlaps the two clips, so the audio ends up shorter than the video and drifts out of sync over several splices.
5. **Video crossfade:** For non-adjacent video splices, use a 2-frame dissolve (at 30fps = 66ms) if cuts feel jarring. Hard cut is preferred if the visual context is similar.
6. **Sentence integrity:** Prefer complete sentences. If a segment must be trimmed mid-sentence, cut at a clause boundary (after a comma, dash, or natural pause).
7. **Context independence:** Every segment in the ad must make sense without the segments that came before it in the original video. If a segment starts with "So as I mentioned..." or "Building on that...", it needs the intro trimmed or replaced.

### Segment Rejection Criteria

Skip these segments regardless of score:
- Filler words dominate (>30% of segment is "um", "uh", "like", "you know")
- Self-referential ("as I said earlier", "like I mentioned", "in the last video")
- Inside jokes or audience-specific references that don't translate to cold audience
- Technical jargon without explanation (unless the ad targets that specific technical audience)
- Negative framing of the product ("it's not perfect, but..." — fine for organic, kills ads)
- Long pauses (>0.8s silence within a segment)

---

## Transition Types by Platform

### YouTube (16:9)
- **Hard cuts:** Default. Professional, fast.
- **J-cut:** Audio from next segment starts 0.3s before the visual cut. Creates forward momentum. Use at section transitions (agitation->solution).
- **L-cut:** Visual cuts before audio finishes. Good for B-roll cutaways over continuous voice.
- **Zoom shift:** Change zoom level on the cut. Simulates a multi-camera edit. Use every 5-8s.
- **Avoid:** Swipes, star wipes, anything that screams "template." Cross-dissolves only at the agitation->solution turning point.

### Instagram Reels (9:16)
- **Hard cuts:** Primary. Match TikTok-native editing style.
- **Jump cuts:** Acceptable and even expected. Quick cuts within the same frame (talking head with jump cuts = authentic).
- **Text transitions:** Text overlay slams in as the visual cuts. Creates rhythm.
- **Speed ramps:** 1.5x speed on setup, 1.0x on key moments. Creates dynamic pacing.
- **Avoid:** Slow dissolves (feel like slideshows). Fancy transitions (feel corporate).

### TikTok (9:16)
- **Jump cuts:** The native TikTok editing style. Fast, authentic, slightly rough.
- **Speed changes:** 0.5x slow-mo on impact moments, 2x on transitions/setup.
- **Freeze frame:** Pause on a key moment, add text overlay, resume. Very TikTok-native.
- **Beat sync:** If using music, cut on the beat. TikTok's algorithm may favor beat-synced content.
- **Green screen style:** Speaker over relevant imagery/footage. Easy to do with overlay.
- **Avoid:** Professional-looking transitions. Over-production signals "ad" and triggers skip behavior. Keep it raw.

### Meta Feed (1:1, 4:5)
- **Hard cuts:** Clean, professional.
- **Cross-dissolve:** 0.3-0.5s dissolves are acceptable here (feed scrolling is slower than Reels/TikTok).
- **Slide-in text:** Text elements slide in from edges (branded feel).
- **Split screen:** Before/after or comparison layouts work well in square format.
- **Ken Burns:** Subtle zoom/pan on static images (product shots, testimonials).
- **Avoid:** Rapid TikTok-style cuts in feed ads — the context is different. Feed viewers expect slightly more polish.

---

## Duration Selection Guide

Help the user choose which durations to prioritize:

| Scenario | Best Duration | Why |
|---|---|---|
| First ad for cold audience | 15s | Minimize commitment, test hooks fast |
| Retargeting warm audience | 30s | They know you — give them the story |
| High-ticket product (>$500) | 60s | Need time to build trust and handle objections |
| Simple product / impulse buy | 15s | Don't over-explain. Hook + offer + go. |
| Complex service / B2B | 60s | Multiple decision makers, need proof stacking |
| Brand awareness | 30s | Long enough for story, short enough for reach |
| TikTok-first | 15s | Platform attention span is brutal |
| YouTube pre-roll | 15s or 30s | 15s for non-skippable, 30s for skippable (hook in 5s) |
| Meta feed | 15s or 30s | Square/portrait, autoplay muted — captions are everything |
| Testing budget < $500 | 15s | More variants per dollar, faster statistical significance |

### Diminishing Returns
- 15s ads: ROI peaks around 3-5 variants per campaign
- 30s ads: ROI peaks around 2-3 variants
- 60s ads: ROI peaks at 1-2 variants (expensive to test)
- Always start with 15s to find winning hooks, then extend winners to 30s/60s

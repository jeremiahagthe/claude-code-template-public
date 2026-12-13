# Moment Detection Reference

Rules for detecting "show moments" in transcripts and mapping them to
Remotion overlay components.

## Contents
- [Overview](#overview)
- [Pattern matching rules](#pattern-matching-rules): stats → AnimatedCounter, process → Flowchart,
  comparison → Comparison, quote → QuoteCard, list → BulletList, generic verbal cues, SubtitleTrack
- [Detection algorithm](#detection-algorithm): overlap, gap and density limits
- [Confidence scoring](#confidence-scoring): threshold 0.4
- [Output format (moments.json)](#output-format-momentsjson): one example per type

---

## Overview

A "show moment" is a point in the transcript where visual reinforcement
would improve comprehension or engagement. Detection runs on the full
transcript text and produces a list of typed moments with timestamps,
content, and component assignments.

---

## Pattern Matching Rules

### 1. Stats / Numbers → `AnimatedCounter`

**What to detect:**
- Percentages: `47%`, `three percent`, `kolme prosenttia`
- Currency: `$1,000`, `€500`, `1000 dollaria`, `500 euroa`
- Multipliers: `3x`, `10x faster`, `kolminkertainen`
- Large quantities: `10,000 users`, `a million`, `miljoona`
- Comparisons with numbers: `from 5 to 50`, `doubled`, `kaksinkertaistui`
- Time metrics: `in 3 days`, `30 seconds`, `kolmessa päivässä`

**Verbal cues (English):**
- "percent", "percentage"
- "times faster", "times more", "times better"
- "increased by", "decreased by", "grew by", "dropped by"
- "from X to Y"
- "dollars", "euros", "revenue", "cost", "price"
- "users", "customers", "subscribers", "downloads"

**Verbal cues (Finnish):**
- "prosenttia", "prosenttiyksikköä"
- "kertaa nopeammin", "kertaa enemmän", "kertaa parempi"
- "kasvoi", "laski", "nousi", "putosi", "lisääntyi"
- "dollaria", "euroa", "liikevaihto", "hinta", "kustannus"
- "käyttäjää", "asiakasta", "tilaajaa", "latausta"

**Content extraction:**
- Parse the numeric value (target number for counter)
- Detect unit: %, $, €, x, k, M, etc.
- Extract label from surrounding context
- If prefix makes sense (e.g., "+", "-", ">"), include it

**Timing rules:**
- Duration: 4–6 seconds
- Start: 0.3s before the number is spoken
- End: 2–3s after the number, or at next sentence boundary

---

### 2. Process / Steps / Flow → `Flowchart`

**What to detect:**
- Explicit sequences: "first... then... finally"
- Numbered steps: "step one", "step two"
- Process descriptions: "the workflow is...", "the pipeline goes..."
- Cause-and-effect chains: "which leads to... which causes..."

**Verbal cues (English):**
- "first", "second", "third", "then", "next", "after that", "finally"
- "step one", "step two", "step three"
- "the process is", "the workflow is", "the pipeline"
- "which leads to", "which causes", "resulting in"
- "start with", "begin by", "end with"
- "phase one", "stage one"

**Verbal cues (Finnish):**
- "ensimmäiseksi", "toiseksi", "kolmanneksi", "sitten", "seuraavaksi", "lopuksi"
- "vaihe yksi", "vaihe kaksi", "vaihe kolme"
- "prosessi on", "työnkulku on", "putki"
- "joka johtaa", "joka aiheuttaa", "jolloin"
- "aloita", "aloitetaan", "lopetetaan"

**Content extraction:**
- Each step/phase becomes a `FlowchartNode`
- Label: short phrase for the step
- Icon: infer emoji from context (coding → code symbol, etc.)
- Description: optional detail from the transcript
- Limit to 2–8 nodes; if more, group into phases

**Timing rules:**
- Duration: 5–10 seconds (depends on node count)
- ~1.5s per node for reveal animation
- Start: when first step word is spoken
- End: 2s after last step is mentioned

---

### 3. Comparison (A vs B) → `Comparison`

**What to detect:**
- Explicit comparisons: "A versus B", "compared to", "on the other hand"
- Before/after: "before... after", "old way... new way"
- Pros/cons: "the advantage is... but the downside..."
- Alternative evaluations: "option A... option B..."

**Verbal cues (English):**
- "versus", "vs", "compared to", "in comparison"
- "on one hand... on the other hand"
- "before and after", "old way vs new way"
- "pros and cons", "advantages and disadvantages"
- "the difference is", "unlike", "whereas"
- "option A", "option B", "alternative"
- "better than", "worse than", "faster than", "slower than"

**Verbal cues (Finnish):**
- "verrattuna", "vertailu", "vastaan"
- "toisaalta... toisaalta"
- "ennen ja jälkeen", "vanha tapa vs uusi tapa"
- "hyödyt ja haitat", "edut ja haitat"
- "ero on", "toisin kuin", "kun taas"
- "vaihtoehto A", "vaihtoehto B"
- "parempi kuin", "huonompi kuin", "nopeampi kuin"

**Content extraction:**
- Identify the two sides (left and right)
- Extract title for each side
- Extract bullet points from described attributes
- Set `highlight: true` on the favored side if tone indicates preference

**Timing rules:**
- Duration: 6–10 seconds
- Start: when first side is introduced
- End: 2s after conclusion of comparison

---

### 4. Quote / Emphasis / Key Statement → `QuoteCard`

**What to detect:**
- Speaker repeats a phrase for emphasis
- Superlatives: "the most important", "the biggest"
- Direct quotes or attributions
- Emotional declarations or bold claims
- Key takeaways

**Verbal cues (English):**
- "this is important", "this is key", "this is critical"
- "the most important thing", "the number one rule"
- "remember this", "don't forget"
- "as [someone] said", "to quote"
- "the takeaway is", "the bottom line"
- "let me repeat that", "I'll say it again"
- "game changer", "breakthrough", "revolutionary"

**Verbal cues (Finnish):**
- "tämä on tärkeää", "tämä on avain", "tämä on kriittistä"
- "tärkein asia", "ykkössääntö"
- "muista tämä", "älä unohda"
- "kuten [joku] sanoi", "lainaan"
- "johtopäätös on", "loppupäätelmä"
- "toistan vielä", "sanon sen uudelleen"
- "käänteentekevä", "läpimurto", "mullistava"

**Content extraction:**
- The quoted or emphasized sentence as `quote`
- Speaker name or context as `attribution` (if applicable)
- Key words from the emphasis as `emphasizeWords` array

**Timing rules:**
- Duration: 4–7 seconds
- Start: at the beginning of the emphasized statement
- End: 2s after the statement concludes

---

### 5. List / Enumeration → `BulletList`

**What to detect:**
- Explicit enumeration: "there are three things..."
- Listed items without process/sequence: "we need X, Y, and Z"
- Feature lists, benefit lists, requirement lists
- "Reasons why...", "things to consider..."

**Verbal cues (English):**
- "there are N things", "here are the reasons"
- "number one", "number two" (when NOT describing a process)
- "the first reason", "another reason"
- "things like", "such as", "including"
- "features include", "benefits are"
- "to summarize", "in summary", "to recap"
- "let me list", "here's a list"

**Verbal cues (Finnish):**
- "on N asiaa", "tässä ovat syyt"
- "numero yksi", "numero kaksi"
- "ensimmäinen syy", "toinen syy"
- "esimerkiksi", "kuten", "mukaan lukien"
- "ominaisuuksiin kuuluu", "hyödyt ovat"
- "yhteenvetona", "tiivistettynä", "kertauksena"
- "luettelen", "tässä lista"

**Distinguishing from Flowchart:**
- Flowchart = ordered process where steps depend on each other
- BulletList = unordered or loosely ordered items (reasons, features, benefits)
- Heuristic: if "then"/"next"/"after" connect items → Flowchart. If items are
  independent facts → BulletList.

**Content extraction:**
- Optional title from the introductory phrase
- Each mentioned item as a string in the `items` array
- `ordered: true` if the speaker uses explicit numbers
- Limit to 2–8 items

**Timing rules:**
- Duration: 4–8 seconds (depends on item count)
- ~1s per item for staggered reveal
- Start: when the list is introduced
- End: 2s after the last item

---

### 6. Verbal Cue Triggers → Multiple Types

These are generic "show something" signals that indicate the speaker
expects a visual aid. Use surrounding context to determine the component type.

**English triggers:**
- "let me show you" → context determines type
- "check this out" → context determines type
- "here's what happens" → likely Flowchart
- "for example" → likely BulletList or AnimatedCounter
- "take a look" → context determines type
- "as you can see" → likely already visible; may skip
- "watch this" → likely process/Flowchart
- "here's the thing" → likely QuoteCard

**Finnish triggers:**
- "katso tätä" → context determines type
- "näytän teille" → context determines type
- "näin se toimii" → likely Flowchart
- "esimerkiksi" → likely BulletList or AnimatedCounter
- "katsokaa" → context determines type
- "kuten näette" → may skip
- "asia on niin" → likely QuoteCard

**Resolution rules:**
1. Look at the 10 seconds of transcript AFTER the trigger
2. If numbers/stats follow → AnimatedCounter
3. If sequential steps follow → Flowchart
4. If comparison follows → Comparison
5. If a single strong statement follows → QuoteCard
6. If listed items follow → BulletList
7. If ambiguous → QuoteCard (safest default)

---

### 7. SubtitleTrack (Always Generated)

The SubtitleTrack is always created for the full video duration. It is not
detected from patterns — it is a baseline overlay.

**Keyword extraction for highlighting:**
- All words that appear in AnimatedCounter labels
- All words that appear in Flowchart node labels
- All words that appear in QuoteCard `emphasizeWords`
- Technical terms, proper nouns, brand names
- Action verbs from CTAs

**Timing rules:**
- Duration: full video length
- Segments: directly from transcript.json

---

## Detection Algorithm

```
1. Load transcript.json
2. For each segment:
   a. Run all pattern matchers (stats, process, comparison, quote, list, trigger)
   b. Collect all matches with confidence scores
3. Resolve overlaps:
   - If two moments overlap in time, keep the higher-confidence one
   - Minimum gap between moments: 2 seconds
   - Maximum moment density: 1 per 15 seconds of video (avoid visual overload)
4. Merge adjacent moments of the same type if gap < 3s
5. Generate SubtitleTrack (always)
6. Sort by start_time
7. Output moments.json
```

---

## Confidence Scoring

Each pattern match gets a confidence score 0.0–1.0:

| Signal | Score Boost |
|---|---|
| Exact verbal cue match | +0.4 |
| Number/stat detected | +0.3 |
| Multiple sequential cues (e.g., "first... second...") | +0.3 |
| Speaker emphasis (repeated phrase) | +0.2 |
| Context after generic trigger matches a type | +0.2 |
| Single weak cue (e.g., just "for example") | +0.1 |

Threshold: only create a moment if confidence >= 0.4.

---

## Output Format (moments.json)

```json
[
  {
    "id": 1,
    "type": "counter",
    "confidence": 0.8,
    "start_time": 12.5,
    "end_time": 18.0,
    "duration_s": 5.5,
    "content": {
      "targetNumber": 47,
      "unit": "%",
      "label": "conversion rate increase",
      "prefix": "+"
    },
    "source_text": "We saw a 47 percent increase in conversion rates",
    "segment_index": 5
  },
  {
    "id": 2,
    "type": "flowchart",
    "confidence": 0.7,
    "start_time": 45.2,
    "end_time": 55.0,
    "duration_s": 9.8,
    "content": {
      "nodes": [
        { "label": "Research", "icon": "🔍" },
        { "label": "Design", "icon": "🎨" },
        { "label": "Build", "icon": "🔨" },
        { "label": "Ship", "icon": "🚀" }
      ],
      "direction": "horizontal"
    },
    "source_text": "First we research the problem, then we design a solution, build it, and ship it",
    "segment_index": 12
  },
  {
    "id": 3,
    "type": "comparison",
    "confidence": 0.75,
    "start_time": 78.0,
    "end_time": 88.0,
    "duration_s": 10.0,
    "content": {
      "left": {
        "title": "Manual Process",
        "items": ["2 hours per task", "Error-prone", "Not scalable"]
      },
      "right": {
        "title": "Automated",
        "items": ["30 seconds", "Consistent", "Scales infinitely"],
        "highlight": true
      },
      "vsLabel": "VS"
    },
    "source_text": "The manual process takes 2 hours and is error-prone. But with automation, it takes 30 seconds and scales infinitely.",
    "segment_index": 20
  },
  {
    "id": 4,
    "type": "quote",
    "confidence": 0.6,
    "start_time": 102.0,
    "end_time": 108.0,
    "duration_s": 6.0,
    "content": {
      "quote": "The best code is the code you never have to write",
      "emphasizeWords": ["best", "never"]
    },
    "source_text": "Remember this: the best code is the code you never have to write. That's the key takeaway.",
    "segment_index": 28
  },
  {
    "id": 5,
    "type": "bulletlist",
    "confidence": 0.65,
    "start_time": 130.0,
    "end_time": 138.0,
    "duration_s": 8.0,
    "content": {
      "title": "Key Benefits",
      "items": [
        "Faster development cycles",
        "Fewer bugs in production",
        "Better developer experience",
        "Lower maintenance cost"
      ],
      "ordered": false
    },
    "source_text": "There are four key benefits: faster development cycles, fewer bugs, better DX, and lower maintenance cost.",
    "segment_index": 35
  },
  {
    "id": 6,
    "type": "subtitles",
    "confidence": 1.0,
    "start_time": 0.0,
    "end_time": 180.0,
    "duration_s": 180.0,
    "content": {
      "segments": "<<from transcript.json>>",
      "keywords": ["conversion", "automated", "best", "never", "benefits"]
    },
    "source_text": "(full transcript)",
    "segment_index": -1
  }
]
```

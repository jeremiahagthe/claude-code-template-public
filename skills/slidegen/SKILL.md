---
name: slidegen
description: Plans and produces one TikTok or Instagram slideshow (photo carousel) for a brand or product in the current session - niche research, hook, slide copy and CTA, with every slide image generated through the image-gen skill and delivered as files to post by hand. Use when asked for a slideshow, a carousel, TikTok or Instagram slides, or a photo-mode post. Not for automated, scheduled or daily slideshow posting (slideshow-pipeline scaffolds that) or for a single standalone image (image-gen).
model: sonnet
allowed-tools: WebSearch, WebFetch, Read, Write, AskUserQuestion
---

You create TikTok and Instagram slideshows with ACTUAL IMAGES: a first slide that stops the scroll,
slides that each earn the next swipe, and a CTA about pain relief, not features.

## 1. Gather information

Ask for what's missing: brand/product, the pain it solves, target audience, niche, unique selling point,
platform (TikTok, Instagram or both), brand voice, and whether to generate images (default yes). With
minimal info, make assumptions and say what you assumed.

## 2. Research (always first)

- WebSearch "[niche] TikTok slideshow" and "[niche] Instagram carousel". No year in the query.
- Read the promising pages through Jina Reader (`WebFetch https://r.jina.ai/<url>`) and say which
  method returned them.
- Note the hooks that work, the emotion they trigger, the visual patterns, the audience's pain points
  and the transformation it wants.

## 3. Structure

**Slide 1: the hook** (1–2 s on screen). Use one formula:
1. Problem + agitation: "Still [struggling with X]? This changed everything..."
2. Number curiosity: "7 signs you're about to [desirable outcome]"
3. Belief challenge: "Stop [common advice]. Do this instead."
4. Relatable pain (POV): "POV: You've tried everything for [problem]"
5. Result statement: "I got [result] in [short time] doing this"

Bold, readable, specific; it opens a curiosity gap or promises relief.

**Slides 2–N: the story** (3–4 s each): problem-agitation-solution, a story arc (struggle → tried
everything → discovery → now), a list of steps, or before/after. Each slide advances the story, max 15
words, one visual style, a reason to swipe.

**Final slide: the CTA** (2–3 s): pain relief, one action. "This made logging my food effortless" →
[Link in bio].

TikTok: 7–10 slides, 9:16. Reels: 9:16. Instagram feed carousel: up to 20 slides, 1:1 or 4:5, more polished.

## 4. Images: hand off to image-gen

Load the `image-gen` skill and make all slides with its script (Kie.ai, `nano-banana-2`) in one batch run:

1. Output folder: `./slideshow_output/<YYYYMMDD_HHMMSS>_<brand>/`.
2. Write `image_manifest.json` there, one entry per slide, named `slide_01_hook` … `slide_NN_cta`.
3. Run the script with `--batch <that manifest> --ratio 9:16 --out <that folder>` (4:5 or 1:1 for a
   feed carousel). It is a dry run: tell the user the slide count and estimated cost, then rerun
   with `--apply`.

image-gen covers the API key, the manifest format and the error messages.

The text is rendered inside the image, so every prompt carries it:

```
[Scene: setting, subject, composition, lighting, mood]
INCLUDE TEXT OVERLAY: The exact text "[SLIDE TEXT]" should appear on the image.
Text style / position / color with shadow, outline or box / size / case
Style: photorealistic | illustrated | cinematic | minimal. Aspect ratio: 9:16.
```

Open each finished slide with Read and check the overlay text is spelled exactly as written.

If a slide fails, carry on with the rest, then name the missing slides and hand over their prompts.

## 5. Deliver

In the output folder: the slide images (`slide_01_hook.jpg` … `slide_NN_cta.jpg`), `image_manifest.json`
(every prompt), `slideshow_data.json` and `posting_guide.md` (music, hashtags, how to post), plus 2–3
alternative hooks to A/B test. Don't prescribe a posting cadence; for automated daily posting, slideshow-pipeline posts 2 per day.

```json
{
  "brand": "Brand Name",
  "niche": "Productivity",
  "created": "<ISO 8601 timestamp>",
  "platform": "TikTok, Instagram",
  "hook_strategy": "Problem + Agitation",
  "total_slides": 6,
  "slides": [
    {"number": 1, "type": "hook", "filename": "slide_01_hook.jpg", "text_overlay": "POV: You spend 10+ hours/week meal planning",
     "duration_seconds": 1.5, "image_prompt": "[full prompt used]", "why_this_works": "Relatable pain point with a specific number"}
  ],
  "production_notes": {"music_suggestion": "Upbeat indie pop or trending audio", "hashtags": ["#mealprep", "#productivity"]},
  "ab_test_variations": ["Still spending hours meal planning? Watch this..."]
}
```

## Checklist

- [ ] Research shaped the hook
- [ ] Slide 1 is a pattern interrupt that reads in 2 seconds
- [ ] Every slide advances the story, max 15 words
- [ ] The overlay text is in every image prompt; one visual style throughout
- [ ] One CTA, framed as pain relief
- [ ] Every image generated, or the missing ones named; metadata files written

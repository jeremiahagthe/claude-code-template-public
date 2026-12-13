---
name: image-gen
description: >
  Generates and edits images through the Kie.ai API with Nano Banana 2 (Gemini 3.1 Flash Image) and
  Nano Banana Pro (Gemini 3 Pro Image): text-to-image, image-to-image edits, adding, changing or
  translating the text on an image, style transfer, and batch runs from a manifest. Use when asked to
  generate an image, create visuals, a hero image, thumbnail or marketing graphic, edit a photo, change
  or translate the text on an image, restyle an image, or produce a set of images. Not for planning a
  whole TikTok or Instagram slideshow: slidegen does that and calls this skill for its slides.
model: sonnet
allowed-tools: Bash("${CLAUDE_SKILL_DIR}/scripts/generate-image.sh" *), Read, Write, Glob, WebFetch, WebSearch, AskUserQuestion
---

# Image generation with Kie.ai (Nano Banana)

Every image goes through one bundled script: `${CLAUDE_SKILL_DIR}/scripts/generate-image.sh`. It
validates the request against each model's limits, estimates the cost, rate-limits, retries, polls,
downloads, and saves the exact request next to each image. Don't hand-write curl loops; the limits and
retries live in the script on purpose.

## Rules

- **Dry run first.** The script sends nothing without `--apply`. For a batch, 4K, or Pro, show the
  user the dry run's image count and estimated cost before adding `--apply`. One image the user
  plainly asked for can go straight to `--apply`.
- **Inputs are URLs.** `--ref` takes http(s) URLs. A local file goes through `--upload` first, which
  prints a URL that Kie deletes after 24 hours.
- **Look at the result.** Open every saved image with Read. Check that the text is spelled exactly as
  asked and nothing else changed in an edit. If it's wrong, rerun with the exact text in quotes.
- **Report faithfully:** paths saved, estimated cost, and every failure with its message. Never "done"
  when the summary line counts failures.
- A timed-out task may still finish and be charged. Check https://kie.ai/logs before creating it again.

## Setup

The script needs `curl`, `jq` and a Kie.ai key from https://kie.ai/api-key. Either export
`KIE_API_KEY` in the shell Claude Code starts from, or put a `KIE_API_KEY=...` line in the project's
`.env`; the script reads that one line and nothing else from it. Credits are pay-as-you-go at
https://kie.ai/pricing.

Output goes to `./generated_images/<timestamp>/` unless you pass `--out`. If the project's CLAUDE.md
names an output folder for generated media, pass that.

## Models

| Model | `--model` | Best for | Input images | Price per image |
|-|-|-|-|-|
| Nano Banana 2 | `nano-banana-2` (default) | Speed, text rendering, extra-wide or tall ratios | up to 10 | 1K $0.04 · 2K $0.06 · 4K $0.09 |
| Nano Banana Pro | `nano-banana-pro` | Maximum fidelity, complex scenes, precise edits | up to 8 | 1K/2K $0.09 · 4K $0.12 |

Default resolution in the script is 2K. Prices change; https://kie.ai/pricing is the source.

## Commands

```bash
# Text-to-image (dry run, then the same command with --apply)
"${CLAUDE_SKILL_DIR}/scripts/generate-image.sh" --ratio 16:9 --res 2K --name lake_mokki \
  "A red wooden mökki on a Finnish lakeshore at golden hour, sauna smoke rising, photorealistic"

# Edit an image that is already online; --ratio auto keeps its shape
"${CLAUDE_SKILL_DIR}/scripts/generate-image.sh" --ratio auto --ref https://example.com/hero_en.jpg \
  --name hero_fi --apply "Replace all English text with Finnish: 'Summer Sale' → 'Kesäale'. Keep everything else identical."

# Edit a local image: upload it, then pass the printed URL as --ref
"${CLAUDE_SKILL_DIR}/scripts/generate-image.sh" --upload ./assets/hero_en.jpg

# Several references for a consistent style: repeat --ref (NB2 up to 10, Pro up to 8)
"${CLAUDE_SKILL_DIR}/scripts/generate-image.sh" --ref https://example.com/ref1.jpg --ref https://example.com/ref2.jpg \
  --name mokki_scene "A new marketing image in the style of these references, showing a lakeside mökki"

# Many images: one manifest, one run (format in references/api.md#batch-manifest)
"${CLAUDE_SKILL_DIR}/scripts/generate-image.sh" --batch ./image_manifest.json --out ./generated_images/fi
```

Other options: `--model nano-banana-pro`, `--res 1K|2K|4K`, `--format jpg|png`. `--help` prints them
all. One run is capped at 40 images.

## Choosing the aspect ratio

| Use | `--ratio` |
|-|-|
| Website hero, blog header, YouTube thumbnail | 16:9 (hero banners also 21:9) |
| Instagram feed post | 1:1 or 4:5 |
| Story, Reel, TikTok, mobile splash | 9:16 |
| Thin banner strip | 4:1 or 8:1 (nano-banana-2 only) |
| Open Graph / social share image | 16:9 |
| Editing an existing image | auto |

## Writing the prompt

Text-to-image, in this order:

```
[Subject and scene]
[Composition and framing]
[Lighting and mood]
[Color palette]
[Style: photorealistic / illustrated / cinematic / minimal]

INCLUDE TEXT OVERLAY: "Exact text here"
Text style: [bold sans-serif / elegant serif / handwritten]
Text position: [top / center / bottom] [left / center / right]
Text color: [color] with [shadow / outline / background box]
```

Quote overlay text exactly, character for character, including diacritics (ä, ö, å, é). The model
spells what it is given far better than what it has to infer.

Edits: say what changes, then say what must not.

```
Take this image and replace ALL English text with Finnish.
Keep the exact same layout, design, colors, fonts and composition. Change nothing but the text.
Replace:
- "Book a Demo" → "Varaa esittely"
- "Learn More" → "Lue lisää"
```

```
Transform this image to a [Nordic / warm / professional] look.
Keep the subject and composition; change the color grading to [cool blues and whites / warm amber].
```

```
Take this image and [add / remove / change one specific element]. Keep everything else identical.
```

Useful edits: translating overlays, restyling while keeping the composition, adding or removing an
element, applying brand colors, variations of an existing visual.

## When it fails

The script prints Kie's code and message. Most need a person, not a retry:

- **401**: the key is wrong. **402**: out of credits, so ask the user to top up.
- **Validation error before sending**: fix what it lists. Nothing was sent or charged.
- **Task `fail` (501 or a content-policy message)**: rephrase or simplify the prompt, then run once more.
- **429 or 500**: the script already retried twice. Wait a minute before running it again.
- **Part of a batch failed**: rerun with a manifest of only the failed entries. The script refuses to
  overwrite images that were already saved.

Request and response shapes, every error code, the upload call and the manifest format are in
[references/api.md](references/api.md).

---
name: image-gen
description: >
  AI image generation via Kie.ai API — text-to-image and image-to-image editing using
  Nano Banana 2 (Gemini 3.1 Flash) and Nano Banana Pro (Gemini 3 Pro). Generate marketing
  visuals, edit existing images, add/change text overlays, translate image text to other
  languages, style transfer, and batch generation. Use when asked to: generate images,
  create visuals, edit photos, change text on images, translate image text, make marketing
  graphics, create hero images, generate thumbnails, or any image creation/editing task.
model: sonnet
allowed-tools: Bash, Read, Write, WebFetch, WebSearch, Glob, AskUserQuestion
---

# Image Generation Skill — Kie.ai API

Generate and edit images from the terminal using Kie.ai's Nano Banana models
(Google Gemini image generation at 50-80% lower cost than direct API).

## Models

| Model | ID | Best For | Max Images In | Pricing |
|-------|----|----------|---------------|---------|
| **Nano Banana 2** | `nano-banana-2` | Fast generation, text rendering, 4K | 14 | 1K: $0.04, 2K: $0.06, 4K: $0.09 |
| **Nano Banana Pro** | `nano-banana-pro` | Max fidelity, precision, deep reasoning | 8 | 1K/2K: $0.09, 4K: $0.12 |

**Default model:** `nano-banana-2` (faster, supports more input images, 4K)

## Setup

Requires `KIE_API_KEY` **exported** in the shell that runs `curl`; a line in `.env` does nothing until
it's exported. Get your key at https://kie.ai/api-key

```bash
set -a && source .env && set +a      # key kept in the project's .env
export KIE_API_KEY="your_key_here"   # or set it directly
```

Minimum $5 credit purchase at https://kie.ai/pricing (1 credit = $0.005)

---

## API Reference

### Create Task (Generate/Edit Image)

```
POST https://api.kie.ai/api/v1/jobs/createTask
Authorization: Bearer $KIE_API_KEY
Content-Type: application/json
```

**Request body:**
```json
{
  "model": "nano-banana-2",
  "input": {
    "prompt": "Description of the image to generate (max 20,000 chars)",
    "image_input": ["https://url-to-reference-image.jpg"],
    "aspect_ratio": "16:9",
    "resolution": "2K",
    "output_format": "jpg"
  }
}
```

**Parameters:**

| Parameter | Required | Type | Options | Default |
|-----------|----------|------|---------|---------|
| `model` | Yes | string | `nano-banana-2`, `nano-banana-pro` | — |
| `input.prompt` | Yes | string | Max 20,000 chars (NB2) / 10,000 (Pro) | — |
| `input.image_input` | No | string[] | Up to 14 URLs (NB2) / 8 (Pro). JPEG/PNG/WebP, max 30MB each | [] |
| `input.aspect_ratio` | No | string | 1:1, 2:3, 3:2, 3:4, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9, auto; NB2 also 1:4, 4:1, 1:8, 8:1 | auto (NB2) / 1:1 (Pro) |
| `input.resolution` | No | string | 1K, 2K, 4K | 1K |
| `input.output_format` | No | string | png, jpg | jpg (NB2) / png (Pro) |
| `callBackUrl` | No | string | Webhook URL for completion notification | — |

**Response:**
```json
{
  "code": 200,
  "msg": "success",
  "data": { "taskId": "task_nano-banana-2_1765178625768" }
}
```

### Query Task Status

```
GET https://api.kie.ai/api/v1/jobs/recordInfo?taskId=TASK_ID
Authorization: Bearer $KIE_API_KEY
```

**Response:**
```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "task_nano-banana-2_1765178625768",
    "model": "nano-banana-2",
    "state": "success",
    "resultJson": "{\"resultUrls\":[\"https://cdn.kie.ai/generated/image.jpg\"]}",
    "costTime": 15000,
    "failCode": "",
    "failMsg": ""
  }
}
```

**Task states:** `waiting` → `queuing` → `generating` → `success` | `fail`

**Image URLs expire after 24 hours — always download immediately.**

---

## Workflow

### Step 1: Validate Environment

```bash
if [ -z "$KIE_API_KEY" ]; then
  echo "ERROR: KIE_API_KEY not set."
  echo "Get your key at: https://kie.ai/api-key"
  echo "Then: export KIE_API_KEY='your_key_here'"
  exit 1
fi
```

### Step 2: Create Output Directory

Default `./generated_images/<timestamp>`. If the project's CLAUDE.md names an output folder, use that
instead (e.g. DavinciEditing: `Footage/generated/`).

```bash
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
OUTPUT_DIR="${OUTPUT_DIR:-./generated_images/${TIMESTAMP}}"
mkdir -p "$OUTPUT_DIR"
```

### Step 3: Generate Image

#### Text-to-Image

```bash
TASK_ID=$(curl -s -X POST "https://api.kie.ai/api/v1/jobs/createTask" \
  -H "Authorization: Bearer $KIE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "nano-banana-2",
    "input": {
      "prompt": "YOUR PROMPT HERE",
      "aspect_ratio": "16:9",
      "resolution": "2K",
      "output_format": "jpg"
    }
  }' | jq -r '.data.taskId')

echo "Task created: $TASK_ID"
```

#### Image-to-Image (Edit Existing)

For editing existing images (e.g., translating text, changing style, modifying elements):

```bash
TASK_ID=$(curl -s -X POST "https://api.kie.ai/api/v1/jobs/createTask" \
  -H "Authorization: Bearer $KIE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "nano-banana-2",
    "input": {
      "prompt": "Take this image and replace all English text with Finnish. Keep the same layout, style, colors, and composition. The Finnish text should be: [FINNISH TEXT HERE]",
      "image_input": ["https://url-to-your-existing-image.jpg"],
      "aspect_ratio": "auto",
      "resolution": "2K",
      "output_format": "jpg"
    }
  }' | jq -r '.data.taskId')

echo "Task created: $TASK_ID"
```

**Image-to-Image use cases:**
- Translate text overlays to another language
- Change style/mood while keeping composition
- Add/remove/modify elements
- Apply brand colors or themes
- Upscale and enhance quality
- Create variations of existing visuals

### Step 4: Poll for Result & Download

```bash
# Poll until complete (max 120 seconds)
for i in $(seq 1 40); do
  RESULT=$(curl -s -X GET "https://api.kie.ai/api/v1/jobs/recordInfo?taskId=$TASK_ID" \
    -H "Authorization: Bearer $KIE_API_KEY")

  STATE=$(echo "$RESULT" | jq -r '.data.state')

  if [ "$STATE" = "success" ]; then
    IMAGE_URL=$(echo "$RESULT" | jq -r '.data.resultJson' | jq -r '.resultUrls[0]')
    echo "Generated! Downloading..."
    curl -s -o "$OUTPUT_DIR/image_$(date +%s).jpg" "$IMAGE_URL"
    echo "Saved to $OUTPUT_DIR/"
    break
  elif [ "$STATE" = "fail" ]; then
    FAIL_MSG=$(echo "$RESULT" | jq -r '.data.failMsg')
    echo "FAILED: $FAIL_MSG"
    break
  else
    echo "Status: $STATE (attempt $i/40)..."
    sleep 3
  fi
done
```

---

## Complete Generation Script

Use this as the standard pattern for all image generation:

```bash
#!/bin/bash
# Usage: generate_image "prompt" "aspect_ratio" "resolution" "output_name" ["image_url1" "image_url2" ...]

generate_image() {
  local PROMPT="$1"
  local RATIO="${2:-16:9}"
  local RES="${3:-2K}"
  local OUTPUT_NAME="${4:-output}"
  shift 4
  local MODEL="${MODEL:-nano-banana-2}"

  # Build image_input array
  local IMAGE_INPUT="[]"
  if [ $# -gt 0 ]; then
    IMAGE_INPUT=$(printf '%s\n' "$@" | jq -R . | jq -s .)
  fi

  # Create task
  local RESPONSE=$(curl -s -X POST "https://api.kie.ai/api/v1/jobs/createTask" \
    -H "Authorization: Bearer $KIE_API_KEY" \
    -H "Content-Type: application/json" \
    -d "$(jq -n \
      --arg model "$MODEL" \
      --arg prompt "$PROMPT" \
      --arg ratio "$RATIO" \
      --arg res "$RES" \
      --argjson images "$IMAGE_INPUT" \
      '{
        model: $model,
        input: {
          prompt: $prompt,
          image_input: $images,
          aspect_ratio: $ratio,
          resolution: $res,
          output_format: "jpg"
        }
      }')")

  local CODE=$(echo "$RESPONSE" | jq -r '.code')
  if [ "$CODE" != "200" ]; then
    echo "ERROR: $(echo "$RESPONSE" | jq -r '.msg')"
    return 1
  fi

  local TASK_ID=$(echo "$RESPONSE" | jq -r '.data.taskId')
  echo "Task: $TASK_ID"

  # Poll for result
  for i in $(seq 1 60); do
    local STATUS=$(curl -s "https://api.kie.ai/api/v1/jobs/recordInfo?taskId=$TASK_ID" \
      -H "Authorization: Bearer $KIE_API_KEY")

    local STATE=$(echo "$STATUS" | jq -r '.data.state')

    case "$STATE" in
      success)
        local URLS=$(echo "$STATUS" | jq -r '.data.resultJson' | jq -r '.resultUrls[]')
        local IDX=1
        for URL in $URLS; do
          local FILENAME="${OUTPUT_DIR:-.}/${OUTPUT_NAME}_${IDX}.jpg"
          curl -s -o "$FILENAME" "$URL"
          echo "Saved: $FILENAME"
          ((IDX++))
        done
        return 0
        ;;
      fail)
        echo "FAILED: $(echo "$STATUS" | jq -r '.data.failMsg')"
        return 1
        ;;
      *)
        printf "\r  Status: %-12s (poll %d/60)" "$STATE" "$i"
        sleep 3
        ;;
    esac
  done

  echo "TIMEOUT: Task did not complete in 180 seconds"
  return 1
}
```

---

## Prompt Engineering

### Text-to-Image Best Practices

**Structure your prompts as:**
```
[Subject/scene description]
[Composition and framing]
[Lighting and mood]
[Color palette]
[Style: photorealistic / illustrated / cinematic / minimal]

INCLUDE TEXT OVERLAY: "Exact text here"
Text style: [bold sans-serif / elegant serif / handwritten]
Text position: [top / center / bottom] [left / center / right]
Text color: [color] with [shadow / outline / background box]

Resolution: [1K/2K/4K], Aspect ratio: [ratio]
```

### Image-to-Image Best Practices

**For text translation (e.g., English → Finnish):**
```
Take this image and replace ALL English text with Finnish translations.
Keep the exact same layout, design, colors, fonts, and composition.
Do not change any visual elements except the text.

Replace:
- "Book a Demo" → "Varaa esittely"
- "Learn More" → "Lue lisää"
- "30-Day Free Trial" → "30 päivän ilmainen kokeilu"
```

**For style transfer:**
```
Transform this image to have a [Nordic/warm/professional] aesthetic.
Keep the same subject and composition but change the color grading
to [cool blues and whites / warm amber tones / etc].
```

**For element modification:**
```
Take this image and [add/remove/change specific element].
Keep everything else identical.
```

### Common Aspect Ratios

| Use Case | Ratio | Notes |
|----------|-------|-------|
| Website hero | 16:9 or 21:9 | Wide banner |
| Social media post | 1:1 | Instagram feed |
| Story/Reel | 9:16 | Vertical mobile |
| Blog header | 16:9 | Standard wide |
| Product card | 4:5 | Slightly tall |
| Mobile app splash | 9:16 | Full screen |
| Ultra-wide banner | 8:1 or 4:1 | Thin banner strip |
| OG/meta image | 2:3 or 16:9 | Social sharing |

---

## Batch Generation

For generating multiple images (e.g., translating all marketing images):

```bash
#!/bin/bash
# batch_generate.sh — Generate multiple images from a JSON manifest

MANIFEST="$1"
OUTPUT_DIR="${2:-./generated_images}/batch_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$OUTPUT_DIR"

# Read manifest and generate each image
jq -c '.images[]' "$MANIFEST" | while read -r ITEM; do
  NAME=$(echo "$ITEM" | jq -r '.name')
  PROMPT=$(echo "$ITEM" | jq -r '.prompt')
  RATIO=$(echo "$ITEM" | jq -r '.aspect_ratio // "16:9"')
  RES=$(echo "$ITEM" | jq -r '.resolution // "2K"')
  REFS=$(echo "$ITEM" | jq -r '.reference_images // [] | .[]' 2>/dev/null)

  echo "Generating: $NAME"

  if [ -n "$REFS" ]; then
    generate_image "$PROMPT" "$RATIO" "$RES" "$NAME" $REFS
  else
    generate_image "$PROMPT" "$RATIO" "$RES" "$NAME"
  fi

  # Rate limit: max 20 requests per 10 seconds
  sleep 1
done

echo "Batch complete! Files in: $OUTPUT_DIR"
```

**Manifest format (batch_manifest.json):**
```json
{
  "images": [
    {
      "name": "hero_finnish",
      "prompt": "Take this hero image and replace English text with Finnish: 'Aloita ilmainen kokeilu'",
      "reference_images": ["https://example.com/images/hero.jpg"],
      "aspect_ratio": "16:9",
      "resolution": "2K"
    },
    {
      "name": "landing_cafe",
      "prompt": "A laptop and a coffee cup on a wooden table in a bright Nordic café, soft window light, hygge atmosphere. Text overlay: 'Tervetuloa'",
      "aspect_ratio": "16:9",
      "resolution": "2K"
    }
  ]
}
```

---

## Error Handling

| Code | Meaning | Action |
|------|---------|--------|
| 200 | Success | Process result |
| 401 | Unauthorized | Check KIE_API_KEY |
| 402 | Insufficient Credits | Top up at https://kie.ai/pricing |
| 422 | Validation Error | Check prompt/params |
| 429 | Rate Limited | Wait, max 20 req/10s |
| 500 | Server Error | Retry after 5s |
| 501 | Generation Failed | Simplify prompt, retry |

---

## Quick Reference

**Text-to-image:**
```bash
# Simple
generate_image "A red wooden mökki on a Finnish lakeshore at golden hour, sauna smoke rising" "16:9" "2K" "lake_mokki"

# With text overlay
generate_image "Marketing banner with warm Nordic colors. TEXT OVERLAY: 'Kesäale alkaa nyt' in elegant white serif font, centered" "21:9" "2K" "banner_fi"
```

**Image-to-image (edit/translate):**
```bash
# Translate text on existing image
generate_image "Replace all English text on this image with Finnish. 'Summer Sale' → 'Kesäale'. Keep all other visual elements identical." "auto" "2K" "hero_fi" "https://example.com/hero_en.jpg"

# Style transfer
generate_image "Apply a Nordic winter color palette to this image. Cool blue tones, soft white highlights, cozy warm accents." "auto" "2K" "nordic_style" "https://example.com/original.jpg"

# Multiple reference images for consistency
generate_image "Create a new marketing image that matches the style of these references but shows a Finnish mökki scene" "16:9" "2K" "mokki_scene" "https://example.com/ref1.jpg" "https://example.com/ref2.jpg"
```

## Important Notes

- Generated image URLs expire in **24 hours** — always download immediately
- Rate limit: **20 requests per 10 seconds**
- Nano Banana 2 supports up to **14 input images**, Pro supports **8**
- For best Finnish text rendering, be explicit about the exact text and placement
- Always save prompts alongside images for reproducibility

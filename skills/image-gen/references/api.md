# Kie.ai image API: what `generate-image.sh` sends and gets back

Sources: https://docs.kie.ai (Nano Banana 2, Nano Banana Pro, Get Task Details, File Upload API,
Getting Started) and https://kie.ai/pricing. The script already does everything on this page; read it
to debug a failure, to write a batch manifest, or to call the API from code of your own.

## Contents

- [Models and prices](#models-and-prices)
- [Create a task](#create-a-task)
- [Query a task](#query-a-task)
- [Error codes](#error-codes)
- [Upload a local image](#upload-a-local-image)
- [Batch manifest](#batch-manifest)
- [Limits and retention](#limits-and-retention)

## Models and prices

| | `nano-banana-2` | `nano-banana-pro` |
|-|-|-|
| Underlying model | Gemini 3.1 Flash Image | Gemini 3 Pro Image |
| Price per image (1 credit = $0.005) | 1K $0.04 · 2K $0.06 · 4K $0.09 | 1K/2K $0.09 · 4K $0.12 |
| `input.prompt` | max 20,000 chars | max 20,000 chars |
| `input.image_input` | up to 10 URLs | up to 8 URLs |
| `input.aspect_ratio` | 1:1 2:3 3:2 3:4 4:3 4:5 5:4 9:16 16:9 21:9 1:4 4:1 1:8 8:1 auto (default auto) | 1:1 2:3 3:2 3:4 4:3 4:5 5:4 9:16 16:9 21:9 auto (default 1:1) |
| `input.resolution` | 1K 2K 4K (default 1K) | 1K 2K 4K (default 1K) |
| `input.output_format` | jpg, png (default jpg) | jpg, png (no default; always send it) |

Input images: JPEG, PNG or WebP, each up to 30 MB, given as URLs (not file content). Failed tasks are
not charged. Prices change; https://kie.ai/pricing is the source. Kie also lists other Nano Banana
versions on https://docs.kie.ai; they use the same createTask flow with their own `model` id and limits.

## Create a task

```
POST https://api.kie.ai/api/v1/jobs/createTask
Authorization: Bearer $KIE_API_KEY
Content-Type: application/json

{
  "model": "nano-banana-2",
  "callBackUrl": "https://your-domain.com/api/callback",   // optional; POSTs the result when done
  "input": {
    "prompt": "…",
    "image_input": ["https://…/reference.jpg"],
    "aspect_ratio": "16:9",
    "resolution": "2K",
    "output_format": "jpg"
  }
}
```

Response: `{"code": 200, "msg": "success", "data": {"taskId": "…"}}`. A 200 means the task was
created, not that the image exists.

## Query a task

```
GET https://api.kie.ai/api/v1/jobs/recordInfo?taskId=<taskId>
Authorization: Bearer $KIE_API_KEY
```

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "taskId": "…",
    "model": "nano-banana-2",
    "state": "success",
    "resultJson": "{\"resultUrls\":[\"https://…/image.jpg\"]}",
    "failCode": "",
    "failMsg": "",
    "costTime": 15,
    "creditsConsumed": 12
  }
}
```

- `state`: `waiting` → `queuing` → `generating` → `success` | `fail`.
- `resultJson` is a JSON string inside the JSON: parse it a second time. Empty or null on failure.
- `failCode` / `failMsg` are set when `state` is `fail`. `costTime` is in seconds.

## Error codes

Kie returns HTTP 200 for errors too; the `code` field in the body is what counts.

| `code` | Meaning | What the script does / what to do |
|-|-|-|
| 401 | Missing or invalid key | Stops. Check `KIE_API_KEY`. |
| 402 | Not enough credits | Stops. Top up at https://kie.ai/pricing. |
| 404 | Unknown endpoint or resource | Stops. |
| 408 | No result for over 10 minutes | Reported as a failure. |
| 422 | Parameters failed validation (or unknown `taskId` on recordInfo) | Stops; read `msg`. |
| 429 | More than 20 new requests in 10 s | Retries createTask after 5 s, then 10 s; keeps polling. |
| 455 | Maintenance | Stops; try later. |
| 500 | Server error | Retries createTask after 5 s, then 10 s. |
| 501 | Generation failed | Reported; rephrase or simplify the prompt. |
| 505 | Feature disabled | Stops. |

## Upload a local image

`image_input` takes URLs only. `generate-image.sh --upload FILE` does this call and prints `data.downloadUrl`:

```
POST https://kieai.redpandaai.co/api/file-stream-upload
Authorization: Bearer $KIE_API_KEY
multipart form: file=@local.jpg, uploadPath=image-gen
→ {"success": true, "code": 200, "data": {"downloadUrl": "https://tempfile.redpandaai.co/…", …}}
```

Uploads are free and are deleted 24 hours after upload, so upload right before generating.

## Batch manifest

`generate-image.sh --batch manifest.json` reads `images[]`. Per entry, only `name` and `prompt` are
required; the rest fall back to the command-line options (`--model`, `--ratio`, `--res`, `--format`).

```json
{
  "images": [
    {
      "name": "hero_fi",
      "prompt": "Replace all English text on this image with Finnish: 'Start free trial' → 'Aloita ilmainen kokeilu'. Keep everything else identical.",
      "reference_images": ["https://example.com/images/hero.jpg"],
      "aspect_ratio": "auto",
      "resolution": "2K"
    },
    {
      "name": "landing_cafe",
      "prompt": "A laptop and a coffee cup on a wooden table in a bright Nordic café, soft window light. Text overlay: 'Tervetuloa' in white serif, centered.",
      "aspect_ratio": "16:9",
      "model": "nano-banana-pro"
    }
  ]
}
```

`name` becomes the file stem (letters, digits, `.`, `_`, `-`; unique within the manifest). The script
validates every entry and estimates the total before creating any task, creates the tasks at most
~17 per 10 s, then polls and downloads each one.

## Limits and retention

- Rate limit: 20 new generation requests per 10 s per account; over that, `code` 429 and the request
  is not queued. recordInfo can answer 429 too; the script then simply polls again.
- Generated files are kept on Kie for 14 days; uploaded input files for 24 hours. The script downloads
  results as soon as a task succeeds.
- Logs of every task, with inputs, status and credits used: https://kie.ai/logs.

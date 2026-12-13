# slideshow-pipeline (skill)

Scaffolds a 24/7 Node.js daemon that auto-posts 2 branded slideshows per day to TikTok + Instagram + Facebook via self-hosted Postiz, using Nano Banana 2 for all LLM/image work and a local Pinterest-sourced image library for cost optimization.

## How to invoke

From any project, in Claude Code:

```
/slideshow-pipeline
```

Or just: *"build me a slideshow automation pipeline in ./bot"* — the skill auto-triggers.

## Output

A complete Node.js project at the target dir you choose, including:

```
slideshow-pipeline/
├── package.json
├── .env.example
├── .gitignore
├── README.md
├── src/
│   ├── index.js              ← entry: starts workers + cron
│   ├── orchestrator.js       ← daily job: picks niche, generates 2 slideshows
│   ├── nanoBanana2Client.js  ← LLM + image-gen wrapper (modular)
│   ├── compositor.js         ← @napi-rs/canvas text overlay
│   ├── pinterestLibrary.js   ← tag-based image lookup
│   ├── formatLibrary.js      ← JSON format schema CRUD
│   ├── postizClient.js       ← Postiz multi-platform poster
│   ├── dedupe.js             ← 30-day topic dedup
│   ├── safety.js             ← banned hashtags, spacing
│   ├── queue.js              ← BullMQ setup
│   ├── cron.js               ← node-cron daily trigger
│   └── workers/
│       ├── imageWorker.js    ← AI hook image
│       ├── compositorWorker.js ← slide rendering
│       └── postizWorker.js   ← Postiz posting
├── data/
│   ├── formats/              ← reusable format schemas (JSON)
│   ├── library/              ← your Pinterest image library
│   └── posted/               ← dedup history
├── assets/fonts/             ← drop Inter.ttf + InterBold.ttf here
└── output/                   ← finished slideshows + dry-run results
```

## Cost per slideshow

- 1 NB2 image (hook): $0.04 at 1K ($0.06 at 2K, $0.09 at 4K; image-gen's prices)
- 5–10 LLM text calls
- N library lookups + canvas overlays: free
- **Total: ≈ $0.04 per slideshow plus the text calls**

## Differences from `/slidegen`

| | `/slidegen` | `/slideshow-pipeline` |
|---|---|---|
| Use case | Ad-hoc, one-off creative | 24/7 production pipeline |
| Trigger | Manual `/slidegen` | Daily cron |
| Image strategy | All AI (via image-gen) | 1 AI + library composites |
| Output | Local files, you upload manually | Auto-posted via Postiz |
| Cost/slideshow | One image per slide ($0.04–0.06 each) | One hook image ($0.04 at 1K) + text calls |
| Lifespan | Single conversation | Long-running daemon |

Use both — they don't conflict.

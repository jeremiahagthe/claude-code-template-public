/**
 * Orchestrator — the daily-job brain.
 *
 * Workflow:
 *   1. Pick a niche from NICHES (round-robin)
 *   2. Load a format schema for that niche
 *   3. Ask NB2 to generate 2 fresh topics (skip ones in dedupe window)
 *   4. For each topic:
 *      - Ask NB2 to fill the format schema with copy
 *      - Ask NB2 to engineer the hook image prompt
 *      - Queue imageWorker which cascades to compositorWorker → postizWorker
 *   5. Apply 4-8h jittered delay to the 2nd slideshow
 *
 * The orchestrator does NOT block on the queue — it returns once both jobs are
 * enqueued. Workers run them in the background.
 */
import 'dotenv/config';
import path from 'node:path';
import fs from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { generateText } from './nanoBanana2Client.js';
import { pickFormat } from './formatLibrary.js';
import { isTopicSeen } from './dedupe.js';
import { sanitizeHashtags, secondPostDelayMs } from './safety.js';
import { imageQ } from './queue.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const env = process.env;
const NICHES = (env.NICHES || 'productivity').split(',').map((s) => s.trim()).filter(Boolean);
const BRAND = {
  name: env.BRAND_NAME || 'MyBrand',
  handle: env.BRAND_HANDLE || '@mybrand',
  ctaUrl: env.BRAND_CTA_URL || '',
};
const OUTPUT_DIR = path.resolve(__dirname, '..', env.OUTPUT_DIR || './output');
const DRY = process.argv.includes('--dry-run') || env.DRY_RUN === 'true';

/* -------------------------------------------------------------------------- */
/*  Niche rotation                                                            */
/* -------------------------------------------------------------------------- */

const ROTATION_FILE = path.resolve(__dirname, '../data/posted/rotation.json');

async function nextNiche() {
  let state = { idx: 0 };
  try {
    state = JSON.parse(await fs.readFile(ROTATION_FILE, 'utf8'));
  } catch {}
  const niche = NICHES[state.idx % NICHES.length];
  state.idx = (state.idx + 1) % NICHES.length;
  await fs.mkdir(path.dirname(ROTATION_FILE), { recursive: true });
  await fs.writeFile(ROTATION_FILE, JSON.stringify(state));
  return niche;
}

/* -------------------------------------------------------------------------- */
/*  Topic generation (deduped)                                                */
/* -------------------------------------------------------------------------- */

async function generateTopics(niche, count = 2, attempts = 3) {
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    const overshoot = count + 3; // ask for more, filter dedupes after
    const result = await generateText({
      system: `You generate slideshow topics for the ${BRAND.name} brand. Always concrete, specific, time-bound or numbered. No generic advice.`,
      prompt: [
        `Generate ${overshoot} fresh slideshow topics for niche "${niche}".`,
        `Each topic should be a single short headline (5-12 words) that could be the slideshow's premise.`,
        `Avoid repeating themes; make them distinct.`,
        `Output JSON: {"topics":["...","...",...]}`,
      ].join('\n'),
      jsonSchema: true,
      temperature: 0.9,
    });
    const candidates = Array.isArray(result?.topics) ? result.topics : [];
    const fresh = [];
    for (const t of candidates) {
      if (await isTopicSeen(t)) continue;
      fresh.push(t);
      if (fresh.length >= count) break;
    }
    if (fresh.length >= count) return fresh.slice(0, count);
    console.warn(`[orchestrator] only ${fresh.length}/${count} fresh topics on attempt ${attempt + 1}, retrying`);
  }
  throw new Error(`Could not generate ${count} fresh topics after ${attempts} attempts — dedup window may be too tight`);
}

/* -------------------------------------------------------------------------- */
/*  Slideshow blueprint                                                       */
/* -------------------------------------------------------------------------- */

async function buildSlideshow({ niche, topic, format, scheduleAt, delayMs }) {
  // 1. Ask NB2 to fill the format schema with concrete copy for this topic.
  const fillPrompt = [
    `You are filling a slideshow format schema with copy.`,
    `Brand: ${BRAND.name} (${BRAND.handle})`,
    `Topic: "${topic}"`,
    `Niche: ${niche}`,
    `CTA URL (mention indirectly via "link in bio"): ${BRAND.ctaUrl}`,
    ``,
    `Format schema:`,
    JSON.stringify(format.schema, null, 2),
    ``,
    `Fill in each slide's "text" field. Honor maxWords. Match the slide's intent and tone.`,
    `Output JSON matching this exact shape:`,
    `{"slides":[{"text":"...","intent":"...","mood":"...","position":"...","style":{...}},...],`,
    ` "captionHook":"...","captionBody":"...","cta":"...","hashtags":["..."]}`,
    ``,
    `Caption pieces:`,
    `- captionHook: 1 line that mirrors the hook slide`,
    `- captionBody: 1-2 lines expanding the value`,
    `- cta: 1 line ending with "Link in bio →"`,
    `- hashtags: 4 niche-relevant hashtags WITHOUT the # symbol, lowercase`,
  ].join('\n');

  const filled = await generateText({
    prompt: fillPrompt,
    jsonSchema: true,
    temperature: 0.7,
  });

  if (filled?._parseError || !Array.isArray(filled.slides)) {
    throw new Error('NB2 returned invalid filled-format JSON');
  }

  // 2. Ask NB2 to engineer the hook image prompt — separate call so it gets full focus.
  const hookSlide = filled.slides[0];
  const hookImagePrompt = await generateText({
    prompt: [
      `Write an image generation prompt for the HOOK slide of a 9:16 TikTok slideshow.`,
      `Slide text overlay (must be rendered IN the image): "${hookSlide.text}"`,
      `Topic: ${topic} | Niche: ${niche} | Mood: ${hookSlide.mood || 'pattern-interrupt'}`,
      `Style: photo-realistic, iPhone-aesthetic, social-media-friendly. Aspect 9:16.`,
      `The text must be perfectly legible (large bold sans-serif, white with black stroke or shadow).`,
      `Return ONLY the prompt text, no preamble.`,
    ].join('\n'),
    temperature: 0.8,
  });

  // 3. Assemble the slideshow blueprint.
  const slideshow = {
    id: `${Date.now()}_${niche}_${slug(topic)}`,
    topic,
    niche,
    format: format.id,
    slides: filled.slides,
    captionHook: filled.captionHook,
    captionBody: filled.captionBody,
    cta: filled.cta || `Link in bio →`,
    hashtags: sanitizeHashtags(filled.hashtags),
    imagePrompt: typeof hookImagePrompt === 'string' ? hookImagePrompt.trim() : '',
    scheduleAt: scheduleAt || null,
    delayMs: delayMs || 0,
    createdAt: new Date().toISOString(),
    libraryImages: [], // populated by compositorWorker after pick
  };

  return slideshow;
}

function slug(s) {
  return String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 30);
}

/* -------------------------------------------------------------------------- */
/*  Main entry — runDaily()                                                   */
/* -------------------------------------------------------------------------- */

export async function runDaily() {
  console.log(`[orchestrator] start ${new Date().toISOString()} | DRY=${DRY}`);
  const niche = await nextNiche();
  const format = await pickFormat(niche);
  console.log(`[orchestrator] niche=${niche} format=${format.id}`);

  const topics = await generateTopics(niche, 2);
  console.log(`[orchestrator] topics: ${topics.map((t) => `"${t}"`).join(', ')}`);

  const enqueued = [];
  for (let i = 0; i < topics.length; i += 1) {
    const topic = topics[i];
    const delayMs = i === 0 ? 0 : secondPostDelayMs();
    const slideshow = await buildSlideshow({ niche, topic, format, delayMs });

    const outDir = path.join(OUTPUT_DIR, slideshow.id);
    await fs.mkdir(outDir, { recursive: true });
    await fs.writeFile(path.join(outDir, 'blueprint.json'), JSON.stringify(slideshow, null, 2));

    if (DRY) {
      console.log(`[orchestrator] DRY_RUN — wrote blueprint to ${outDir}, skipping queue`);
      enqueued.push({ id: slideshow.id, dryRun: true, outDir });
      continue;
    }

    const job = await imageQ.add(
      'generate-hook',
      { slideshow, imagePrompt: slideshow.imagePrompt, outDir },
      delayMs ? { delay: delayMs } : {},
    );
    console.log(`[orchestrator] queued slideshow ${slideshow.id} (job=${job.id}, delay=${delayMs}ms)`);
    enqueued.push({ id: slideshow.id, jobId: job.id, delayMs });
  }

  console.log(`[orchestrator] done — ${enqueued.length} slideshows queued`);
  return enqueued;
}

/* -------------------------------------------------------------------------- */
/*  CLI                                                                       */
/* -------------------------------------------------------------------------- */

if (import.meta.url === `file://${process.argv[1]}`) {
  try {
    const result = await runDaily();
    console.log(JSON.stringify(result, null, 2));
    if (DRY) process.exit(0);
  } catch (e) {
    console.error('[orchestrator] FATAL:', e);
    process.exit(1);
  }
}

export default { runDaily };

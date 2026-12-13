/**
 * Model client: one wrapper for text and image generation.
 *
 * Images: Nano Banana 2 (Gemini 3.1 Flash Image). Text: a chat model. Default provider is Kie.ai,
 * where the two are separate endpoints. Swap via env.
 * Surface stays stable across providers: { generateText, generateImage }.
 */
import axios from 'axios';
import pRetry, { AbortError } from 'p-retry';
import fs from 'node:fs/promises';
import path from 'node:path';

const env = process.env;
const PROVIDER = env.NB2_PROVIDER || 'kie';
const BASE_URL = env.NB2_BASE_URL || 'https://api.kie.ai/api/v1';
const API_KEY = env.NB2_API_KEY;
const TEXT_MODEL = env.NB2_TEXT_MODEL; // google / openai-compat only; kie uses KIE_TEXT_URL
function textModel() {
  if (!TEXT_MODEL) throw new AbortError(`NB2_TEXT_MODEL is not set (needed for NB2_PROVIDER=${PROVIDER})`);
  return TEXT_MODEL;
}
const IMAGE_MODEL = env.NB2_IMAGE_MODEL || 'nano-banana-2';
// Kie serves each chat model at its own URL; copy it from the model's page on https://docs.kie.ai.
const KIE_TEXT_URL = env.KIE_TEXT_URL;

if (!API_KEY) {
  console.warn('[nb2] NB2_API_KEY not set — calls will fail until configured');
}

const http = axios.create({
  baseURL: BASE_URL,
  headers: {
    Authorization: `Bearer ${API_KEY}`,
    'Content-Type': 'application/json',
  },
  timeout: 60_000,
});

/* -------------------------------------------------------------------------- */
/*  Provider-specific endpoint shapes                                         */
/* -------------------------------------------------------------------------- */

const KIE_POLL_INTERVAL_MS = 3_000;
const KIE_POLL_TIMEOUT_MS = 180_000;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const adapters = {
  // Kie.ai. Errors come back as HTTP 200 with a non-200 `code` in the body, so check it.
  // Image: createTask -> recordInfo, the same flow the image-gen skill uses
  //   https://docs.kie.ai/market/google/nanobanana2 · https://docs.kie.ai/market/common/get-task-detail
  // Text: nano-banana-2 is an image model with no text endpoint. Kie's chat models are synchronous,
  //   one URL per model: https://api.kie.ai/<model-slug>/v1/chat/completions (KIE_TEXT_URL), e.g.
  //   https://docs.kie.ai/market/gemini/gemini-3-8-flash-openai. Their documented body is messages
  //   (content as text parts) and stream; no temperature or response_format, so JSON comes from the prompt.
  kie: {
    text: async ({ prompt, system, jsonSchema }) => {
      if (!KIE_TEXT_URL) {
        throw new AbortError('KIE_TEXT_URL is not set: copy a chat-completions URL from a chat model page on https://docs.kie.ai');
      }
      const part = (text) => [{ type: 'text', text }];
      const body = {
        messages: [
          ...(system ? [{ role: 'system', content: part(system) }] : []),
          { role: 'user', content: part(prompt) },
        ],
        stream: false,
      };
      const { data } = await http.post(KIE_TEXT_URL, body); // absolute URL: axios ignores baseURL
      if (data?.code !== undefined && data.code !== 200) {
        throw new Error(`kie chat failed: ${data.code} ${data.msg}`);
      }
      const txt = data?.choices?.[0]?.message?.content;
      if (typeof txt !== 'string') {
        throw new Error(`kie chat returned no message content: ${JSON.stringify(data).slice(0, 300)}`);
      }
      return jsonSchema ? safeParseJSON(txt) : txt;
    },
    image: async ({ prompt, aspectRatio = '9:16', resolution = '1K' }) => {
      // 1) Create the task. 1K = 8 credits ($0.04), 2K = $0.06, 4K = $0.09 (image-gen skill).
      const { data: created } = await http.post('/jobs/createTask', {
        model: IMAGE_MODEL,
        input: { prompt, aspect_ratio: aspectRatio, resolution, output_format: 'jpg' },
      });
      const taskId = created?.data?.taskId;
      if (created?.code !== 200 || !taskId) {
        const msg = `kie createTask failed: ${created?.code} ${created?.msg}`;
        // 429 and 500 are worth a retry; a bad key, no credits or bad params are not.
        throw [429, 500].includes(created?.code) ? new Error(msg) : new AbortError(msg);
      }

      // 2) Poll until success | fail. Kie keeps results 14 days; saveImage() downloads at once.
      const deadline = Date.now() + KIE_POLL_TIMEOUT_MS;
      while (Date.now() < deadline) {
        await sleep(KIE_POLL_INTERVAL_MS);
        let rec;
        try {
          ({ data: rec } = await http.get('/jobs/recordInfo', { params: { taskId } }));
        } catch {
          continue; // network blip: poll again rather than retry and pay for a second task
        }
        if (rec?.code === 429 || rec?.code === 500) continue; // transient: poll again
        if (rec?.code !== 200) throw new AbortError(`kie recordInfo ${taskId}: ${rec?.code} ${rec?.msg}`);
        const state = rec?.data?.state;
        if (state === 'success') {
          const url = JSON.parse(rec.data.resultJson || '{}')?.resultUrls?.[0];
          if (!url) throw new AbortError(`kie task ${taskId} succeeded without resultUrls`);
          return { b64: null, url };
        }
        if (state === 'fail') {
          throw new Error(`kie task ${taskId} failed: ${rec.data.failCode} ${rec.data.failMsg}`);
        }
        // waiting | queuing | generating
      }
      // Not retried by p-retry: the task may still finish and be charged, and a retry would create (and pay
      // for) another. The BullMQ job's own attempts (queue.js) still re-run it.
      throw new AbortError(`kie task ${taskId} timed out after ${KIE_POLL_TIMEOUT_MS / 1000}s; see https://kie.ai/logs`);
    },
  },

  // Direct Google Gemini API. Use NB2_BASE_URL=https://generativelanguage.googleapis.com/v1beta
  google: {
    text: async ({ prompt, system, jsonSchema, temperature }) => {
      const url = `/models/${textModel()}:generateContent?key=${API_KEY}`;
      const body = {
        contents: [{ role: 'user', parts: [{ text: prompt }] }],
        ...(system ? { systemInstruction: { parts: [{ text: system }] } } : {}),
        generationConfig: {
          temperature: temperature ?? 0.7,
          ...(jsonSchema ? { responseMimeType: 'application/json' } : {}),
        },
      };
      const { data } = await http.post(url, body);
      const txt = data?.candidates?.[0]?.content?.parts?.[0]?.text ?? '';
      return jsonSchema ? safeParseJSON(txt) : txt;
    },
    image: async ({ prompt, aspectRatio = '9:16' }) => {
      const url = `/models/${IMAGE_MODEL}:generateContent?key=${API_KEY}`;
      const body = {
        contents: [{ role: 'user', parts: [{ text: prompt }] }],
        generationConfig: { responseModalities: ['IMAGE'], imageConfig: { aspectRatio } },
      };
      const { data } = await http.post(url, body);
      const part = data?.candidates?.[0]?.content?.parts?.find((p) => p.inlineData);
      return { b64: part?.inlineData?.data, url: null };
    },
  },

  // Generic OpenAI-compatible endpoint (e.g. self-hosted gateway).
  'openai-compat': {
    text: async ({ prompt, system, jsonSchema, temperature }) => {
      const body = {
        model: textModel(),
        messages: [
          ...(system ? [{ role: 'system', content: system }] : []),
          { role: 'user', content: prompt },
        ],
        temperature: temperature ?? 0.7,
        ...(jsonSchema ? { response_format: { type: 'json_object' } } : {}),
      };
      const { data } = await http.post('/chat/completions', body);
      const txt = data?.choices?.[0]?.message?.content ?? '';
      return jsonSchema ? safeParseJSON(txt) : txt;
    },
    image: async ({ prompt, size = '1024x1792' }) => {
      const { data } = await http.post('/images/generations', {
        model: IMAGE_MODEL,
        prompt,
        size,
        n: 1,
        response_format: 'b64_json',
      });
      return { b64: data?.data?.[0]?.b64_json, url: data?.data?.[0]?.url };
    },
  },
};

function safeParseJSON(s) {
  try {
    // Strip markdown fencing if present
    const cleaned = s.replace(/^```json\s*/i, '').replace(/```\s*$/, '').trim();
    return JSON.parse(cleaned);
  } catch {
    return { _raw: s, _parseError: true };
  }
}

/* -------------------------------------------------------------------------- */
/*  Public API                                                                */
/* -------------------------------------------------------------------------- */

/**
 * generateText({ prompt, system?, jsonSchema?, temperature? }) → string | object
 * If jsonSchema is provided, response is parsed as JSON (best-effort).
 */
export async function generateText(opts) {
  return retry(() => adapters[PROVIDER].text(opts), 'nb2.text');
}

/**
 * generateImage({ prompt, aspectRatio?, resolution? | size? }) → { b64?, url? }
 * (kie takes `resolution` 1K/2K/4K; openai-compat takes `size`)
 * Always returns at least one of b64 or url. Caller handles persistence.
 */
export async function generateImage(opts) {
  const result = await retry(() => adapters[PROVIDER].image(opts), 'nb2.image');
  if (!result?.b64 && !result?.url) {
    // Try fallback provider if configured
    if (env.IMAGE_FALLBACK_PROVIDER && env.IMAGE_FALLBACK_PROVIDER !== 'none') {
      return imageFallback(opts);
    }
    throw new Error('NB2 returned empty image response and no fallback configured');
  }
  return result;
}

/**
 * Save an image result to disk. Returns absolute path.
 */
export async function saveImage(result, outPath) {
  await fs.mkdir(path.dirname(outPath), { recursive: true });
  if (result.b64) {
    await fs.writeFile(outPath, Buffer.from(result.b64, 'base64'));
  } else if (result.url) {
    const { data } = await axios.get(result.url, { responseType: 'arraybuffer' });
    await fs.writeFile(outPath, Buffer.from(data));
  } else {
    throw new Error('saveImage: result has neither b64 nor url');
  }
  return outPath;
}

/* -------------------------------------------------------------------------- */
/*  Fallback image provider (Flux / Ideogram)                                 */
/* -------------------------------------------------------------------------- */

async function imageFallback({ prompt, aspectRatio = '9:16' }) {
  const provider = env.IMAGE_FALLBACK_PROVIDER;
  if (provider === 'flux') {
    const { data } = await axios.post(
      'https://api.bfl.ml/v1/flux-pro-1.1',
      { prompt, aspect_ratio: aspectRatio, output_format: 'jpeg' },
      { headers: { 'x-key': env.FLUX_API_KEY } },
    );
    // BFL returns { id }; you must poll. Simplified: return URL if returned synchronously.
    return { url: data?.result?.sample, b64: null };
  }
  if (provider === 'ideogram') {
    const { data } = await axios.post(
      'https://api.ideogram.ai/generate',
      { image_request: { prompt, aspect_ratio: 'ASPECT_9_16' } },
      { headers: { 'Api-Key': env.IDEOGRAM_API_KEY } },
    );
    return { url: data?.data?.[0]?.url, b64: null };
  }
  throw new Error(`Unknown IMAGE_FALLBACK_PROVIDER: ${provider}`);
}

/* -------------------------------------------------------------------------- */
/*  Retry wrapper                                                             */
/* -------------------------------------------------------------------------- */

async function retry(fn, label) {
  return pRetry(fn, {
    retries: 3,
    minTimeout: 1500,
    factor: 2,
    onFailedAttempt: (e) => {
      console.warn(`[${label}] attempt ${e.attemptNumber} failed: ${e.message}`);
    },
  });
}

export default { generateText, generateImage, saveImage };

/**
 * Postiz client — push the same media + caption to multiple channels at once.
 *
 * Postiz API surface (v1):
 *   POST /api/v1/posts             → schedule post(s) across channels
 *   POST /api/v1/upload            → upload media, returns { id, url }
 *
 * We upload each slide once, then submit one Post object per platform with the
 * shared media list and caption. Postiz handles platform-specific publishing.
 *
 * Docs: https://docs.postiz.com (verify the exact field names — Postiz versions
 * the API). The shape below matches Postiz 1.6+.
 */
import axios from 'axios';
import fs from 'node:fs';
import FormData from 'form-data';
import pRetry from 'p-retry';

const env = process.env;
const BASE = env.POSTIZ_URL?.replace(/\/$/, '') || 'http://localhost:3000';
const KEY = env.POSTIZ_API_KEY;

const http = axios.create({
  baseURL: `${BASE}/api/v1`,
  headers: { Authorization: `Bearer ${KEY}` },
  timeout: 120_000,
});

function channelMap() {
  return {
    tiktok: env.POSTIZ_CHANNEL_TIKTOK,
    instagram: env.POSTIZ_CHANNEL_INSTAGRAM,
    facebook: env.POSTIZ_CHANNEL_FACEBOOK,
  };
}

/* -------------------------------------------------------------------------- */
/*  Media upload                                                              */
/* -------------------------------------------------------------------------- */

async function uploadOne(absPath) {
  const form = new FormData();
  form.append('file', fs.createReadStream(absPath));
  const { data } = await http.post('/upload', form, {
    headers: form.getHeaders(),
    maxBodyLength: 50 * 1024 * 1024,
  });
  return data?.id || data?.url || data?.media?.id;
}

async function uploadAll(absPaths) {
  const results = [];
  for (const p of absPaths) {
    const id = await pRetry(() => uploadOne(p), { retries: 2, minTimeout: 1000 });
    results.push(id);
  }
  return results;
}

/* -------------------------------------------------------------------------- */
/*  Post                                                                      */
/* -------------------------------------------------------------------------- */

/**
 * post({ slidePaths, caption, scheduleAt? }) → { results, errors }
 *
 *   slidePaths: ordered array of absolute paths to slide JPEGs
 *   caption:    full caption (already includes hashtags via safety.buildCaption)
 *   scheduleAt: optional ISO timestamp; if absent, posts now
 */
export async function post({ slidePaths, caption, scheduleAt }) {
  if (env.DRY_RUN === 'true') {
    return { dryRun: true, slides: slidePaths.length, caption };
  }

  if (!KEY || !BASE) {
    throw new Error('POSTIZ_URL and POSTIZ_API_KEY must be set');
  }

  const channels = channelMap();
  const enabledChannels = Object.entries(channels).filter(([, v]) => v);
  if (!enabledChannels.length) {
    throw new Error('No POSTIZ_CHANNEL_* env vars set — connect at least one platform in Postiz first');
  }

  // 1) Upload each slide once. Postiz keeps the media items pool-wide.
  const mediaIds = await uploadAll(slidePaths);

  // 2) Build one post payload per enabled platform — same media, same caption.
  const posts = enabledChannels.map(([platform, channelId]) => ({
    integration: { id: channelId },
    value: [
      {
        content: caption,
        // Postiz uses a list of {id} for media references on most platforms;
        // some integrations want {path}. The server resolves both.
        image: mediaIds.map((id) => ({ id })),
      },
    ],
    settings: {
      // Carousel/slideshow mode — Postiz auto-detects when image[] has >1 item.
      // Per-platform tweaks can be added here (e.g. `tiktok: { privacy_level: 'PUBLIC' }`).
    },
  }));

  const payload = {
    type: scheduleAt ? 'schedule' : 'now',
    date: scheduleAt || new Date().toISOString(),
    posts,
  };

  const { data } = await http.post('/posts', payload);
  return { ok: true, postizResponse: data, channels: enabledChannels.map(([p]) => p) };
}

/**
 * Health check — confirms credentials are valid before scheduling.
 */
export async function ping() {
  try {
    const { data } = await http.get('/integrations');
    return { ok: true, integrations: data?.length ?? 0 };
  } catch (e) {
    return { ok: false, error: e.response?.data || e.message };
  }
}

export default { post, ping };

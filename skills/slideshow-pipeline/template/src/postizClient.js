/**
 * Postiz client: push the same media + caption to several channels in one request.
 *
 * Postiz public API (https://docs.postiz.com/public-api/introduction):
 *   base     <POSTIZ_URL>/api/public/v1 when self-hosted (Postiz Cloud: https://api.postiz.com/public/v1)
 *   auth     header `Authorization: <api key>`, the bare key with no "Bearer"
 *   GET  /integrations  connected channels: [{ id, identifier, disabled, ... }]
 *   POST /upload        multipart `file` -> { id, path }
 *   POST /posts         { type, date, shortLink, tags, posts: [{ integration: { id }, value, settings }] }
 *   Create-post calls are rate-limited per instance (API_LIMIT env on self-hosted Postiz).
 *
 * We upload each slide once, then submit one post item per channel with the shared media list,
 * caption and that platform's required `settings` (keyed by `__type`).
 */
import axios from 'axios';
import fs from 'node:fs';
import FormData from 'form-data';
import pRetry from 'p-retry';

const env = process.env;
const BASE = (env.POSTIZ_URL || '').replace(/\/$/, '');
const KEY = env.POSTIZ_API_KEY;

const http = axios.create({
  baseURL: `${BASE}/api/public/v1`,
  headers: { Authorization: KEY },
  timeout: 120_000,
});
http.interceptors.response.use(undefined, (e) => {
  const detail = e.response ? `${e.response.status} ${JSON.stringify(e.response.data).slice(0, 500)}` : e.message;
  return Promise.reject(new Error(`Postiz ${e.config?.method?.toUpperCase()} ${e.config?.url} failed: ${detail}`));
});

function channelMap() {
  return {
    tiktok: env.POSTIZ_CHANNEL_TIKTOK,
    instagram: env.POSTIZ_CHANNEL_INSTAGRAM,
    facebook: env.POSTIZ_CHANNEL_FACEBOOK,
  };
}

/* -------------------------------------------------------------------------- */
/*  Per-platform settings (required by POST /posts)                          */
/* -------------------------------------------------------------------------- */

// https://docs.postiz.com/public-api/providers/tiktok — every field below is required by the API.
// Default UPLOAD: the post lands in the TikTok app inbox unpublished, for a human to publish.
// Set TIKTOK_POSTING_METHOD=DIRECT_POST to publish automatically; privacy applies only then.
const TIKTOK_METHODS = ['UPLOAD', 'DIRECT_POST'];
const TIKTOK_PRIVACY = ['PUBLIC_TO_EVERYONE', 'MUTUAL_FOLLOW_FRIENDS', 'FOLLOWER_OF_CREATOR', 'SELF_ONLY'];
const tiktokMethod = env.TIKTOK_POSTING_METHOD || 'UPLOAD';
const tiktokPrivacy = env.TIKTOK_PRIVACY || 'PUBLIC_TO_EVERYONE';
if (!TIKTOK_METHODS.includes(tiktokMethod)) {
  throw new Error(`TIKTOK_POSTING_METHOD must be one of ${TIKTOK_METHODS.join(', ')}; got "${tiktokMethod}"`);
}
if (!TIKTOK_PRIVACY.includes(tiktokPrivacy)) {
  throw new Error(`TIKTOK_PRIVACY must be one of ${TIKTOK_PRIVACY.join(', ')}; got "${tiktokPrivacy}"`);
}
const TIKTOK_SETTINGS = {
  privacy_level: tiktokPrivacy,
  duet: false, // video posts only
  stitch: false, // video posts only
  comment: true,
  autoAddMusic: 'no', // photo posts only; 'yes' lets TikTok add music
  brand_content_toggle: false,
  brand_organic_toggle: false,
  content_posting_method: tiktokMethod,
};

function settingsFor(identifier) {
  switch (identifier) {
    case 'tiktok':
      return { __type: 'tiktok', ...TIKTOK_SETTINGS };
    case 'instagram':
    case 'instagram-standalone':
      return { __type: identifier, post_type: 'post' }; // several images = carousel
    case 'facebook':
      return { __type: 'facebook' };
    default:
      throw new Error(
        `No settings for Postiz provider "${identifier}"; add them to settingsFor() (https://docs.postiz.com/public-api/providers)`,
      );
  }
}

/** Map channel id -> provider identifier, from the channels connected in Postiz. */
async function connectedChannels() {
  const { data } = await http.get('/integrations');
  if (!Array.isArray(data)) {
    throw new Error(`Postiz GET /integrations returned no list: ${JSON.stringify(data).slice(0, 200)}`);
  }
  return new Map(data.map((i) => [i.id, i]));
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
  if (!data?.id || !data?.path) {
    throw new Error(`Postiz upload of ${absPath} returned no id/path: ${JSON.stringify(data)}`);
  }
  return { id: data.id, path: data.path }; // a post's image[] needs both
}

async function uploadAll(absPaths) {
  const results = [];
  for (const p of absPaths) {
    results.push(await pRetry(() => uploadOne(p), { retries: 2, minTimeout: 1000 }));
  }
  return results;
}

/* -------------------------------------------------------------------------- */
/*  Post                                                                      */
/* -------------------------------------------------------------------------- */

/**
 * post({ slidePaths, caption, scheduleAt? }) → { ok, postizResponse, channels }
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

  const enabledChannels = Object.entries(channelMap()).filter(([, v]) => v);
  if (!enabledChannels.length) {
    throw new Error('No POSTIZ_CHANNEL_* env vars set — connect at least one platform in Postiz first');
  }

  // 1) Check every configured channel is connected and enabled before uploading anything.
  const connected = await connectedChannels();
  const targets = enabledChannels.map(([platform, channelId]) => {
    const channel = connected.get(channelId);
    if (!channel) throw new Error(`POSTIZ_CHANNEL_${platform.toUpperCase()}=${channelId} is not a connected Postiz channel`);
    if (channel.disabled) throw new Error(`Postiz channel ${channelId} (${platform}) is disabled`);
    return { platform, channelId, settings: settingsFor(channel.identifier) };
  });

  // 2) Upload each slide once; every channel reuses the same media.
  const media = await uploadAll(slidePaths);

  // 3) One post item per channel: same media, same caption, that platform's settings.
  const posts = targets.map(({ channelId, settings }) => ({
    integration: { id: channelId },
    value: [{ content: caption, image: media }],
    settings,
  }));

  const payload = {
    type: scheduleAt ? 'schedule' : 'now',
    date: scheduleAt || new Date().toISOString(), // required; ignored when type is 'now'
    shortLink: false,
    tags: [],
    posts,
  };

  const { data } = await http.post('/posts', payload);
  return { ok: true, postizResponse: data, channels: targets.map((c) => c.platform) };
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

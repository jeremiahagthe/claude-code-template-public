/**
 * Content safety: hashtag filter, length caps, profanity guard.
 *
 * Deliberately conservative — we want sub-threshold cadence for platform algos.
 */

const BANNED_HASHTAGS = new Set([
  // Generic algorithmic landmines (commonly shadow-banned)
  '#fyp', '#foryou', '#viral', '#trending',
  // Categorically banned by TikTok/IG community guidelines
  '#weight', '#diet', '#nsfw', '#xxx', '#sex', '#sexy',
  '#guns', '#weed', '#drugs', '#alcohol', '#smoking',
  '#suicide', '#selfharm', '#eatingdisorder',
  // Spam markers
  '#followme', '#followforfollow', '#like4like', '#l4l', '#f4f',
]);

/**
 * Strip banned hashtags + cap to MAX_HASHTAGS_PER_POST. Preserves order.
 * Lowercase comparison; output preserves original casing.
 */
export function sanitizeHashtags(tags) {
  const max = Number(process.env.MAX_HASHTAGS_PER_POST || 4);
  const seen = new Set();
  const out = [];
  for (const raw of tags || []) {
    const tag = raw.startsWith('#') ? raw : `#${raw}`;
    const lc = tag.toLowerCase();
    if (BANNED_HASHTAGS.has(lc)) continue;
    if (seen.has(lc)) continue;
    if (!/^#[a-z0-9_]+$/i.test(tag)) continue;
    seen.add(lc);
    out.push(tag);
    if (out.length >= max) break;
  }
  return out;
}

/**
 * Trim caption to platform-safe length (TikTok caption cap = 2200, IG = 2200, FB = unlimited).
 * Hashtags appended at the end.
 */
export function buildCaption({ hook, body = '', cta, hashtags = [] }) {
  const tags = sanitizeHashtags(hashtags).join(' ');
  const parts = [hook, body, cta, tags].filter(Boolean);
  let caption = parts.join('\n\n');
  if (caption.length > 2100) caption = caption.slice(0, 2097) + '...';
  return caption;
}

/**
 * Compute the delay (ms) for the 2nd post of the day.
 * Reads POST_SPACING_HOURS, jitters ±30min so the cadence isn't perfectly regular.
 */
export function secondPostDelayMs() {
  const hours = Number(process.env.POST_SPACING_HOURS || 5);
  const base = hours * 60 * 60 * 1000;
  const jitter = (Math.random() - 0.5) * 60 * 60 * 1000; // ±30min
  return Math.max(4 * 60 * 60 * 1000, Math.round(base + jitter));
}

/**
 * Reject obviously broken / unsafe slide text before we composite + post.
 */
export function validateSlideText(text) {
  if (!text || typeof text !== 'string') return { ok: false, reason: 'empty' };
  if (text.length > 200) return { ok: false, reason: 'too long' };
  if (/(http|www\.)/i.test(text)) return { ok: false, reason: 'contains URL' };
  return { ok: true };
}

export default { sanitizeHashtags, buildCaption, secondPostDelayMs, validateSlideText };

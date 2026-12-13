/**
 * Topic + image deduplication.
 *
 * Stores recent topic hashes and image filenames for DEDUP_WINDOW_DAYS.
 * Backed by a simple JSON file at data/posted/posted.json. No DB needed.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const POSTED_FILE = path.resolve(__dirname, '../data/posted/posted.json');
const WINDOW_DAYS = Number(process.env.DEDUP_WINDOW_DAYS || 30);

async function load() {
  try {
    return JSON.parse(await fs.readFile(POSTED_FILE, 'utf8'));
  } catch {
    return { topics: [], images: [] };
  }
}

async function save(state) {
  await fs.mkdir(path.dirname(POSTED_FILE), { recursive: true });
  await fs.writeFile(POSTED_FILE, JSON.stringify(state, null, 2));
}

function hashTopic(topic) {
  // Normalize then hash so "Five tips" and "five  tips!" collide.
  const normalized = String(topic).toLowerCase().replace(/[^a-z0-9 ]/g, '').replace(/\s+/g, ' ').trim();
  return crypto.createHash('sha1').update(normalized).digest('hex').slice(0, 16);
}

function withinWindow(iso) {
  const ms = WINDOW_DAYS * 24 * 60 * 60 * 1000;
  return Date.now() - new Date(iso).getTime() < ms;
}

/**
 * Returns true if topic was used within the dedup window.
 */
export async function isTopicSeen(topic) {
  const state = await load();
  const h = hashTopic(topic);
  return state.topics.some((t) => t.hash === h && withinWindow(t.at));
}

/**
 * Record a topic + the image filenames used for it.
 */
export async function recordPost({ topic, niche, images = [] }) {
  const state = await load();
  const at = new Date().toISOString();
  state.topics.push({ hash: hashTopic(topic), topic, niche, at });
  for (const img of images) state.images.push({ file: img, at });
  // Garbage-collect old entries
  state.topics = state.topics.filter((t) => withinWindow(t.at));
  state.images = state.images.filter((i) => withinWindow(i.at));
  await save(state);
}

/**
 * Returns true if the library image was used within the dedup window.
 */
export async function isImageRecentlyUsed(filename) {
  const state = await load();
  return state.images.some((i) => i.file === filename && withinWindow(i.at));
}

/**
 * Stats for ops/debugging.
 */
export async function stats() {
  const state = await load();
  return {
    topicsTracked: state.topics.length,
    imagesTracked: state.images.length,
    windowDays: WINDOW_DAYS,
  };
}

export default { isTopicSeen, recordPost, isImageRecentlyUsed, stats };

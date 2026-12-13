/**
 * BullMQ queue setup. Three queues, low concurrency, retry with backoff.
 *
 *   imageQ      — generates the AI hook image
 *   compositorQ — composites slides 2..N + finalizes hook
 *   postizQ     — uploads to Postiz with multi-platform fan-out
 *
 * Concurrency is intentionally low (1-2) since the daily volume is only 2 posts
 * and we want to stay well under any provider rate limits.
 */
import { Queue, Worker } from 'bullmq';
import IORedis from 'ioredis';

const REDIS_URL = process.env.REDIS_URL || 'redis://127.0.0.1:6379';

export const connection = new IORedis(REDIS_URL, {
  maxRetriesPerRequest: null,
  enableReadyCheck: false,
});

const defaultJobOptions = {
  attempts: 3,
  backoff: { type: 'exponential', delay: 5000 },
  removeOnComplete: { age: 24 * 60 * 60, count: 100 },
  removeOnFail: { age: 7 * 24 * 60 * 60 },
};

export const imageQ = new Queue('image', { connection, defaultJobOptions });
export const compositorQ = new Queue('compositor', { connection, defaultJobOptions });
export const postizQ = new Queue('postiz', { connection, defaultJobOptions });

export const queues = { imageQ, compositorQ, postizQ };

export function makeWorker(name, processor, opts = {}) {
  return new Worker(name, processor, {
    connection,
    concurrency: opts.concurrency ?? 1,
    ...opts,
  });
}

export async function shutdown() {
  await Promise.all([
    imageQ.close(),
    compositorQ.close(),
    postizQ.close(),
    connection.quit(),
  ]);
}

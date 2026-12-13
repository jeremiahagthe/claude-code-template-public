/**
 * postizWorker — uploads the finished slideshow to Postiz, which fans out to
 * TikTok + Instagram + Facebook simultaneously.
 *
 * Honors DRY_RUN=true → logs payload but doesn't call Postiz. Records the
 * topic in dedupe so it doesn't repeat for DEDUP_WINDOW_DAYS.
 */
import path from 'node:path';
import fs from 'node:fs/promises';
import { makeWorker } from '../queue.js';
import { post as postizPost } from '../postizClient.js';
import { recordPost } from '../dedupe.js';

const OUTPUT_DIR = process.env.OUTPUT_DIR || './output';

export const postizWorker = makeWorker(
  'postiz',
  async (job) => {
    const { slidePaths, caption, scheduleAt, slideshow } = job.data;

    const result = await postizPost({ slidePaths, caption, scheduleAt });

    // Record successful post for dedup
    if (result.ok || result.dryRun) {
      await recordPost({
        topic: slideshow.topic,
        niche: slideshow.niche,
        images: slideshow.libraryImages || [],
      });
    }

    // Persist a record of this run for ops review
    const runDir = path.dirname(slidePaths[0]);
    await fs.writeFile(
      path.join(runDir, 'result.json'),
      JSON.stringify({ at: new Date().toISOString(), result, caption }, null, 2),
    );

    console.log(
      `[postizWorker] ${result.dryRun ? 'DRY_RUN' : 'POSTED'} — ${slidePaths.length} slides → ${result.channels?.join(', ') || 'n/a'}`,
    );

    return result;
  },
  { concurrency: 1 },
);

postizWorker.on('failed', async (job, err) => {
  console.error(`[postizWorker] job ${job?.id} failed:`, err.message);
  if (job) {
    const runDir = path.join(OUTPUT_DIR, '_failed');
    await fs.mkdir(runDir, { recursive: true });
    await fs.writeFile(
      path.join(runDir, `${job.id}.json`),
      JSON.stringify({ data: job.data, error: err.message, at: new Date().toISOString() }, null, 2),
    );
  }
});

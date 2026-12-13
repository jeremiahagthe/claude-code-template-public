/**
 * imageWorker — generates the AI hook image for a slideshow.
 *
 * Job payload:
 *   { jobId, slideshow, imagePrompt, outDir }
 *
 * On success, writes to outDir/slide_01_hook.jpg, then enqueues the next stage
 * (compositor) with the slideshow blueprint.
 */
import path from 'node:path';
import fs from 'node:fs/promises';
import { makeWorker, compositorQ } from '../queue.js';
import { generateImage, saveImage } from '../nanoBanana2Client.js';

export const imageWorker = makeWorker(
  'image',
  async (job) => {
    const { slideshow, imagePrompt, outDir } = job.data;
    await fs.mkdir(outDir, { recursive: true });

    const hookPath = path.join(outDir, 'slide_01_hook.jpg');
    const result = await generateImage({
      prompt: imagePrompt,
      aspectRatio: '9:16',
      size: '1080x1920',
    });
    await saveImage(result, hookPath);

    // Hand off to compositor
    await compositorQ.add('compose', { slideshow, hookPath, outDir });

    return { hookPath, ok: true };
  },
  { concurrency: 1 },
);

imageWorker.on('failed', (job, err) => {
  console.error(`[imageWorker] job ${job?.id} failed:`, err.message);
});

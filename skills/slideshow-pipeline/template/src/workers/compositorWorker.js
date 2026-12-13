/**
 * compositorWorker — renders slides 2..N and the hook caption (if applicable).
 *
 * Reads the slideshow blueprint, picks library images for slides 2..N via
 * pinterestLibrary, then composites text overlays. Saves all to outDir.
 *
 * On success, enqueues postizWorker with the final media + caption.
 */
import path from 'node:path';
import { makeWorker, postizQ } from '../queue.js';
import { composite } from '../compositor.js';
import { pickImage, markUsed } from '../pinterestLibrary.js';
import { buildCaption, validateSlideText } from '../safety.js';

export const compositorWorker = makeWorker(
  'compositor',
  async (job) => {
    const { slideshow, hookPath, outDir } = job.data;
    const slides = slideshow.slides;
    const usedFiles = [];
    const finalPaths = [];

    // Slide 1 — hook. The AI image already has text rendered into it.
    // If the format schema asked for a caption pass on the hook, layer it here.
    const hookFinal = path.join(outDir, 'slide_01.jpg');
    if (slides[0].overlayCaptionOnHook) {
      await composite({
        bgPath: hookPath,
        text: slides[0].text,
        position: slides[0].position || 'center',
        style: slides[0].style || {},
        outPath: hookFinal,
      });
    } else {
      // Just rename: hook image is final
      await fsRename(hookPath, hookFinal);
    }
    finalPaths.push(hookFinal);

    // Slides 2..N — library + overlay
    for (let i = 1; i < slides.length; i += 1) {
      const slide = slides[i];
      const v = validateSlideText(slide.text);
      if (!v.ok) {
        throw new Error(`Slide ${i + 1} rejected: ${v.reason}`);
      }
      const picked = await pickImage({
        niche: slideshow.niche,
        intent: slide.intent || slide.text,
        mood: slide.mood,
      });
      usedFiles.push(picked.file);

      const outPath = path.join(outDir, `slide_${String(i + 1).padStart(2, '0')}.jpg`);
      await composite({
        bgPath: picked.abs,
        text: slide.text,
        position: slide.position || 'center',
        style: slide.style || {},
        outPath,
      });
      finalPaths.push(outPath);
    }

    // Mark library usage so dedupe doesn't repeat them within window
    await markUsed(usedFiles);

    // Build final caption + hashtags
    const caption = buildCaption({
      hook: slideshow.captionHook,
      body: slideshow.captionBody,
      cta: slideshow.cta,
      hashtags: slideshow.hashtags,
    });

    // Hand off to Postiz
    await postizQ.add(
      'post',
      {
        slidePaths: finalPaths,
        caption,
        scheduleAt: slideshow.scheduleAt || null,
        slideshow,
      },
      slideshow.delayMs ? { delay: slideshow.delayMs } : {},
    );

    return { ok: true, slides: finalPaths.length, libraryFiles: usedFiles };
  },
  { concurrency: 2 },
);

compositorWorker.on('failed', (job, err) => {
  console.error(`[compositorWorker] job ${job?.id} failed:`, err.message);
});

async function fsRename(from, to) {
  const fs = await import('node:fs/promises');
  try {
    await fs.rename(from, to);
  } catch {
    // Cross-device — fall back to copy + unlink
    await fs.copyFile(from, to);
    await fs.unlink(from);
  }
}

/**
 * Entry point — boots workers + cron and stays alive.
 *
 * Usage:
 *   node src/index.js                        ← starts daemon
 *   DRY_RUN=true node src/index.js           ← dry-run mode (no Postiz calls)
 *
 * Run with a process manager (pm2, systemd, Docker, etc.) for resilience.
 */
import 'dotenv/config';
import { imageWorker } from './workers/imageWorker.js';
import { compositorWorker } from './workers/compositorWorker.js';
import { postizWorker } from './workers/postizWorker.js';
import { startCron } from './cron.js';
import { ping } from './postizClient.js';
import { shutdown } from './queue.js';

async function main() {
  console.log('═══════════════════════════════════════════════');
  console.log(' Slideshow Pipeline — booting');
  console.log(`  brand:    ${process.env.BRAND_NAME || '(unset)'}`);
  console.log(`  niches:   ${process.env.NICHES || '(unset)'}`);
  console.log(`  dry run:  ${process.env.DRY_RUN === 'true' ? 'YES' : 'no'}`);
  console.log(`  cron:     ${process.env.CRON_PATTERN || '0 9 * * *'}`);
  console.log('═══════════════════════════════════════════════');

  // Quick Postiz health check (non-blocking warning)
  if (process.env.DRY_RUN !== 'true') {
    const health = await ping();
    if (!health.ok) {
      console.warn('[boot] Postiz health check failed:', health.error);
      console.warn('[boot] Continuing — fix Postiz before next cron fire.');
    } else {
      console.log(`[boot] Postiz OK (${health.integrations} integrations)`);
    }
  }

  // Workers are already instantiated by their module imports.
  // Just log that they're alive.
  console.log('[boot] workers running: image, compositor, postiz');

  // Start cron
  startCron();

  // Graceful shutdown
  for (const sig of ['SIGINT', 'SIGTERM']) {
    process.on(sig, async () => {
      console.log(`\n[boot] received ${sig}, shutting down...`);
      await Promise.all([
        imageWorker.close(),
        compositorWorker.close(),
        postizWorker.close(),
      ]);
      await shutdown();
      process.exit(0);
    });
  }

  console.log('[boot] ready — waiting for cron');
}

main().catch((e) => {
  console.error('[boot] fatal:', e);
  process.exit(1);
});

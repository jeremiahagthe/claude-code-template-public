/**
 * Cron trigger — schedules the daily orchestrator run.
 *
 * Default pattern: '0 9 * * *' (09:00 every day, local TZ).
 * Override via CRON_PATTERN env var.
 */
import cron from 'node-cron';
import { runDaily } from './orchestrator.js';

const PATTERN = process.env.CRON_PATTERN || '0 9 * * *';
const TZ = process.env.TIMEZONE || undefined;

export function startCron() {
  if (!cron.validate(PATTERN)) {
    throw new Error(`Invalid CRON_PATTERN: ${PATTERN}`);
  }
  console.log(`[cron] Scheduled daily run: "${PATTERN}"${TZ ? ` (${TZ})` : ''}`);
  return cron.schedule(
    PATTERN,
    async () => {
      console.log(`[cron] firing at ${new Date().toISOString()}`);
      try {
        await runDaily();
      } catch (e) {
        console.error('[cron] runDaily failed:', e);
      }
    },
    TZ ? { timezone: TZ } : {},
  );
}

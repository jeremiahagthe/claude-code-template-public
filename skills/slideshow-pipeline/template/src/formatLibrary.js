/**
 * Format library — reusable JSON schemas reverse-engineered from viral slideshows.
 *
 * Each format defines: hook strategy, slide count, per-slide intent + text-position
 * presets + tone guidance + maxWords. Orchestrator picks one + asks NB2 to FILL it,
 * never to regenerate the layout. This is the cost-saving trick from the article.
 *
 * Files live in data/formats/*.json. Add by hand or copy an example.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FORMATS_DIR = path.resolve(__dirname, '../data/formats');

/**
 * List every format file as { id, path, schema }
 */
export async function listFormats() {
  await fs.mkdir(FORMATS_DIR, { recursive: true });
  const files = (await fs.readdir(FORMATS_DIR)).filter((f) => f.endsWith('.json'));
  const out = [];
  for (const f of files) {
    const full = path.join(FORMATS_DIR, f);
    const schema = JSON.parse(await fs.readFile(full, 'utf8'));
    out.push({ id: path.basename(f, '.json'), path: full, schema });
  }
  return out;
}

/**
 * Load a single format by id (filename without .json).
 */
export async function loadFormat(id) {
  const full = path.join(FORMATS_DIR, `${id}.json`);
  const schema = JSON.parse(await fs.readFile(full, 'utf8'));
  return { id, path: full, schema };
}

/**
 * Pick a random format from those tagged for the given niche.
 * Fallback to any format if niche has no specific schema.
 */
export async function pickFormat(niche) {
  const all = await listFormats();
  if (!all.length) {
    throw new Error(
      `No formats found in ${FORMATS_DIR}. Create at least one — see example-pov-pain-point.json.`,
    );
  }
  const matches = all.filter(
    (f) => Array.isArray(f.schema.niches) && f.schema.niches.includes(niche),
  );
  const pool = matches.length ? matches : all;
  return pool[Math.floor(Math.random() * pool.length)];
}

/**
 * Persist a new format to disk.
 */
export async function saveFormat(id, schema) {
  await fs.mkdir(FORMATS_DIR, { recursive: true });
  const full = path.join(FORMATS_DIR, `${id}.json`);
  await fs.writeFile(full, JSON.stringify(schema, null, 2));
  return full;
}

/* -------------------------------------------------------------------------- */
/*  CLI                                                                       */
/* -------------------------------------------------------------------------- */

if (import.meta.url === `file://${process.argv[1]}`) {
  const cmd = process.argv[2] || '--list';
  if (cmd === '--list') {
    const all = await listFormats();
    console.log(`Found ${all.length} formats in ${FORMATS_DIR}:`);
    for (const f of all) {
      console.log(
        `  - ${f.id}  (${f.schema.slides?.length || '?'} slides, niches: ${(f.schema.niches || []).join(',')})`,
      );
    }
  }
}

export default { listFormats, loadFormat, pickFormat, saveFormat };

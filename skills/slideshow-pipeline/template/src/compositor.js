/**
 * Slide compositor — text overlay using @napi-rs/canvas + sharp finishing.
 *
 * Renders a 1080x1920 9:16 JPEG with:
 *   - background image (cover-fit, center-cropped)
 *   - optional dark gradient for readability
 *   - text overlay with stroke + fill, auto-wrapped, position presets
 *   - full UTF-8 / diacritics support (Inter font preferred)
 *
 * The hook slide skips the background-image step (the AI image IS the background)
 * but still goes through this compositor for caption polishing if the AI didn't
 * render text well — controlled by the format schema.
 */
import { GlobalFonts, createCanvas, loadImage } from '@napi-rs/canvas';
import sharp from 'sharp';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FONTS_DIR = path.resolve(__dirname, '../assets/fonts');

const W = 1080;
const H = 1920;

let fontsLoaded = false;
async function ensureFonts() {
  if (fontsLoaded) return;
  try {
    const reg = path.join(FONTS_DIR, 'Inter-Regular.ttf');
    const bold = path.join(FONTS_DIR, 'Inter-Bold.ttf');
    if (await fileExists(reg)) GlobalFonts.registerFromPath(reg, 'Inter');
    if (await fileExists(bold)) GlobalFonts.registerFromPath(bold, 'Inter Bold');
  } catch (e) {
    console.warn('[compositor] font load issue:', e.message);
  }
  fontsLoaded = true;
}

async function fileExists(p) {
  try {
    await fs.stat(p);
    return true;
  } catch {
    return false;
  }
}

/* -------------------------------------------------------------------------- */
/*  Position presets                                                          */
/* -------------------------------------------------------------------------- */

const POSITIONS = {
  'top-third': { y: H * 0.18, align: 'center' },
  center: { y: H * 0.5, align: 'center' },
  'bottom-third': { y: H * 0.78, align: 'center' },
  'bottom-safe': { y: H * 0.85, align: 'center' }, // above TikTok UI
};

/* -------------------------------------------------------------------------- */
/*  Word wrap                                                                 */
/* -------------------------------------------------------------------------- */

function wrap(ctx, text, maxWidth) {
  const words = text.split(/\s+/);
  const lines = [];
  let line = '';
  for (const w of words) {
    const test = line ? `${line} ${w}` : w;
    if (ctx.measureText(test).width > maxWidth && line) {
      lines.push(line);
      line = w;
    } else {
      line = test;
    }
  }
  if (line) lines.push(line);
  return lines;
}

/* -------------------------------------------------------------------------- */
/*  Public API                                                                */
/* -------------------------------------------------------------------------- */

/**
 * composite({ bgPath, text, position, style, outPath }) → outPath
 *
 *   bgPath:    path to background image (or null for solid color)
 *   text:      the slide text to overlay
 *   position:  one of POSITIONS keys (default 'center')
 *   style:     {
 *                font: 'Inter Bold',
 *                fontSize: 84,
 *                fillColor: '#FFFFFF',
 *                strokeColor: '#000000',
 *                strokeWidth: 8,
 *                lineHeight: 1.1,
 *                gradient: true,        // dark fade for readability
 *                bgFallback: '#111111', // if bgPath missing
 *                paddingX: 80,
 *                maxLines: 6,
 *              }
 */
export async function composite({ bgPath, text, position = 'center', style = {}, outPath }) {
  await ensureFonts();

  const cfg = {
    font: 'Inter Bold',
    fontSize: 84,
    fillColor: '#FFFFFF',
    strokeColor: '#000000',
    strokeWidth: 8,
    lineHeight: 1.1,
    gradient: true,
    bgFallback: '#111111',
    paddingX: 80,
    maxLines: 6,
    ...style,
  };

  const canvas = createCanvas(W, H);
  const ctx = canvas.getContext('2d');

  // Background
  if (bgPath && (await fileExists(bgPath))) {
    const img = await loadImage(bgPath);
    drawCoverFit(ctx, img, W, H);
  } else {
    ctx.fillStyle = cfg.bgFallback;
    ctx.fillRect(0, 0, W, H);
  }

  // Optional dark gradient for text readability
  if (cfg.gradient) {
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, 'rgba(0,0,0,0.35)');
    g.addColorStop(0.5, 'rgba(0,0,0,0)');
    g.addColorStop(1, 'rgba(0,0,0,0.45)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
  }

  // Text
  if (text && text.trim()) {
    drawText(ctx, text, position, cfg);
  }

  // Encode → buffer → sharp → JPEG (sharp gives better compression than canvas)
  const png = await canvas.encode('png');
  const out = outPath || path.resolve(__dirname, '../output/_compositor_test.jpg');
  await fs.mkdir(path.dirname(out), { recursive: true });
  await sharp(png).jpeg({ quality: 90, mozjpeg: true }).toFile(out);
  return out;
}

function drawCoverFit(ctx, img, w, h) {
  const r = Math.max(w / img.width, h / img.height);
  const dw = img.width * r;
  const dh = img.height * r;
  const dx = (w - dw) / 2;
  const dy = (h - dh) / 2;
  ctx.drawImage(img, dx, dy, dw, dh);
}

function drawText(ctx, text, position, cfg) {
  ctx.font = `${cfg.fontSize}px "${cfg.font}"`;
  ctx.textAlign = POSITIONS[position]?.align || 'center';
  ctx.textBaseline = 'middle';
  ctx.lineWidth = cfg.strokeWidth;
  ctx.strokeStyle = cfg.strokeColor;
  ctx.fillStyle = cfg.fillColor;
  // Smooth font edges via shadow blur trick (canvas has no built-in AA toggle)
  ctx.shadowColor = 'rgba(0,0,0,0.4)';
  ctx.shadowBlur = 6;
  ctx.shadowOffsetY = 2;

  const maxWidth = W - 2 * cfg.paddingX;
  let lines = wrap(ctx, text, maxWidth);

  // Auto-shrink font if too many lines
  let size = cfg.fontSize;
  while (lines.length > cfg.maxLines && size > 32) {
    size -= 6;
    ctx.font = `${size}px "${cfg.font}"`;
    lines = wrap(ctx, text, maxWidth);
  }

  const lineHeight = size * cfg.lineHeight;
  const totalH = lines.length * lineHeight;
  const pos = POSITIONS[position] || POSITIONS.center;
  const startY = pos.y - totalH / 2 + lineHeight / 2;
  const x = W / 2;

  // Reset shadow before stroke pass to keep stroke crisp
  ctx.shadowColor = 'transparent';
  ctx.shadowBlur = 0;

  lines.forEach((line, i) => {
    const y = startY + i * lineHeight;
    ctx.strokeText(line, x, y);
    ctx.fillText(line, x, y);
  });
}

/* -------------------------------------------------------------------------- */
/*  CLI / smoke test                                                          */
/* -------------------------------------------------------------------------- */

if (import.meta.url === `file://${process.argv[1]}`) {
  const out = await composite({
    bgPath: null,
    text: 'POV: you finally found a system that just works — ja se toimii myös suomeksi.',
    position: 'center',
    style: { fontSize: 96, gradient: true },
    outPath: path.resolve(__dirname, '../output/_compositor_test.jpg'),
  });
  console.log(`Wrote ${out}`);
}

export default { composite };

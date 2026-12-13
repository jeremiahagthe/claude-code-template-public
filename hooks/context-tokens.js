#!/usr/bin/env node
// context-tokens.js — report Claude Code context usage / fire a threshold notification.
//
// Two modes:
//   node context-tokens.js --report [transcript.jsonl]
//       Prints exact context usage, threshold, and headroom. With no argument it
//       finds the most recently modified transcript for the current project
//       (~/.claude/projects/<cwd-slug>/*.jsonl).
//   node context-tokens.js --hook
//       Stop-hook mode: reads the hook JSON from stdin ({session_id,
//       transcript_path}), and fires ONE native OS notification per threshold
//       per session when context usage crosses it. Never blocks the session
//       (always exits 0).
//
// Threshold: CLAUDE_TOKENS_THRESHOLD env var, default 200000. The usable
// context window (for headroom %) is CLAUDE_CONTEXT_WINDOW, default 200000.

'use strict';
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

const THRESHOLD = parseInt(process.env.CLAUDE_TOKENS_THRESHOLD || '200000', 10);
const WINDOW = parseInt(process.env.CLAUDE_CONTEXT_WINDOW || '200000', 10);

// Claude Code encodes a project cwd by replacing EVERY character outside
// [A-Za-z0-9] with '-' (unicode included: "Golfmökit" -> "Golfm-kit").
function projectSlug(dir) {
  return dir.replace(/[^a-zA-Z0-9]/g, '-');
}

// Exact match: the running session exports CLAUDE_CODE_SESSION_ID, and the
// transcript is <session-id>.jsonl under some ~/.claude/projects/<slug>/ dir.
// This can never pick a stale sibling session.
function sessionTranscript() {
  const id = process.env.CLAUDE_CODE_SESSION_ID;
  if (!id || !/^[0-9a-fA-F-]{8,64}$/.test(id)) return null;
  const root = path.join(os.homedir(), '.claude', 'projects');
  const dirs = [...candidateDirs()];
  try {
    for (const name of fs.readdirSync(root)) dirs.push(path.join(root, name));
  } catch { /* no projects root */ }
  const seen = new Set();
  for (const dir of dirs) {
    if (seen.has(dir)) continue;
    seen.add(dir);
    const p = path.join(dir, `${id}.jsonl`);
    if (fs.existsSync(p)) return p;
  }
  return null;
}

// The session may be running from a subdirectory of the project, and a slug
// dir can EXIST yet hold zero transcripts (e.g. a tool once ran with that cwd,
// or engine subprocesses registered it). So: collect EVERY existing ancestor
// slug dir — never stop at the first hit — and pick transcripts across all of
// them, newest first. Last resort: any project dir whose slug extends an
// ancestor's slug (sessions started deeper in the tree).
function candidateDirs() {
  const root = path.join(os.homedir(), '.claude', 'projects');
  const dirs = [];
  const ancestorSlugs = [];
  let cwd = process.cwd();
  while (true) {
    const slug = projectSlug(cwd);
    ancestorSlugs.push(slug);
    const dir = path.join(root, slug);
    if (fs.existsSync(dir)) dirs.push(dir);
    const parent = path.dirname(cwd);
    if (parent === cwd) break;
    cwd = parent;
  }
  if (!dirs.length) {
    let siblings = [];
    try { siblings = fs.readdirSync(root); } catch { /* no projects root */ }
    for (const name of siblings) {
      if (ancestorSlugs.some((s) => s.length > 1 && name.startsWith(s + '-'))) {
        dirs.push(path.join(root, name));
      }
    }
  }
  return dirs;
}

// All transcripts across the candidate dirs, newest first. Main-session
// transcripts (<uuid>.jsonl) are preferred over subagent sidechains
// (agent-*.jsonl) — a sidechain's usage block describes the SUBAGENT's
// context, not this session's.
function transcriptsNewestFirst() {
  const files = [];
  for (const dir of candidateDirs()) {
    let names = [];
    try { names = fs.readdirSync(dir); } catch { continue; }
    for (const f of names) {
      if (!f.endsWith('.jsonl')) continue;
      const p = path.join(dir, f);
      let m = 0;
      try { m = fs.statSync(p).mtimeMs; } catch { continue; }
      files.push({ p, m, agent: f.startsWith('agent-') });
    }
  }
  files.sort((a, b) => (a.agent !== b.agent ? (a.agent ? 1 : -1) : b.m - a.m));
  return files.map((f) => f.p);
}

// Context usage = the usage block of the LAST assistant message: what the model
// actually saw (input + cache read + cache creation) plus what it produced.
function lastUsage(transcript) {
  let raw;
  try { raw = fs.readFileSync(transcript, 'utf8'); } catch { return null; }
  const lines = raw.split('\n');
  for (let i = lines.length - 1; i >= 0; i--) {
    const line = lines[i].trim();
    if (!line) continue;
    let obj;
    try { obj = JSON.parse(line); } catch { continue; }
    if (obj?.isSidechain) continue; // subagent usage describes the SUBAGENT's context
    const u = obj?.message?.usage;
    if (u && (u.input_tokens != null)) {
      const parsed = {
        input: u.input_tokens || 0,
        cacheRead: u.cache_read_input_tokens || 0,
        cacheCreation: u.cache_creation_input_tokens || 0,
        output: u.output_tokens || 0,
        model: obj?.message?.model || null,
      };
      // synthetic/error rows carry all-zero usage — keep scanning backwards
      if (total(parsed) === 0) continue;
      return parsed;
    }
  }
  return null;
}

function total(u) {
  return u.input + u.cacheRead + u.cacheCreation + u.output;
}

function report(transcript) {
  let u = null;
  if (transcript) {
    if (!fs.existsSync(transcript)) {
      console.log(`Transcript not found: ${transcript}`);
      process.exit(1);
    }
    u = lastUsage(transcript);
    if (!u) {
      console.log('Transcript has no usage records yet.');
      process.exit(1);
    }
  } else {
    // No explicit path: the exact session transcript (via
    // CLAUDE_CODE_SESSION_ID) wins. Fall back to walking the project's
    // transcripts newest-first only when the env var is absent (e.g. the
    // script is run outside a Claude Code session).
    const exact = sessionTranscript();
    if (exact) {
      u = lastUsage(exact);
      if (u) transcript = exact;
      else {
        console.log('This session\'s transcript has no usage records yet (needs one completed assistant turn).');
        process.exit(1);
      }
    }
  }
  if (!u) {
    const candidates = transcriptsNewestFirst();
    if (!candidates.length) {
      console.log('No transcript found for this project — cannot compute usage.');
      process.exit(1);
    }
    for (const p of candidates) {
      u = lastUsage(p);
      if (u) { transcript = p; break; }
    }
    if (!u) {
      console.log('No transcript with usage records yet (needs one completed assistant turn).');
      process.exit(1);
    }
  }
  const t = total(u);
  const pct = ((t / WINDOW) * 100).toFixed(1);
  const defaults = !process.env.CLAUDE_CONTEXT_WINDOW;
  // Past the default window the model's real window must be larger, so a % of 200k is meaningless.
  const share = defaults && t > WINDOW
    ? `over the ${WINDOW.toLocaleString()} default window — this model's window is larger`
    : `${pct}% of ${WINDOW.toLocaleString()}${defaults ? ' — default window' : ''}`;
  console.log(`Context usage:   ${t.toLocaleString()} tokens (${share})`);
  if (u.model) console.log(`Model:           ${u.model}`);
  if (defaults) {
    console.log('Note:            window/threshold are 200k defaults; set CLAUDE_CONTEXT_WINDOW');
    console.log('                 and CLAUDE_TOKENS_THRESHOLD to match your model\'s real window.');
  }
  console.log(`  fresh input:   ${u.input.toLocaleString()}`);
  console.log(`  cache read:    ${u.cacheRead.toLocaleString()}`);
  console.log(`  cache write:   ${u.cacheCreation.toLocaleString()}`);
  console.log(`  output:        ${u.output.toLocaleString()}`);
  console.log(`Threshold:       ${THRESHOLD.toLocaleString()}`);
  console.log(`Headroom:        ${Math.max(0, THRESHOLD - t).toLocaleString()} tokens ${t >= THRESHOLD ? '— OVER THRESHOLD, run /handoff and start a fresh session' : ''}`);
  console.log(`Transcript:      ${transcript}`);
}

function notify(title, body) {
  try {
    if (process.platform === 'darwin') {
      execFileSync('osascript', ['-e',
        `display notification ${JSON.stringify(body)} with title ${JSON.stringify(title)} sound name "Sosumi"`]);
    } else {
      execFileSync('notify-send', [title, body]);
    }
  } catch { /* notification failure must never break the session */ }
}

function hookMode() {
  let raw = '';
  try { raw = fs.readFileSync(0, 'utf8'); } catch { process.exit(0); }
  let hook = {};
  try { hook = JSON.parse(raw); } catch { process.exit(0); }
  const transcript = hook.transcript_path;
  const session = hook.session_id || 'unknown';
  if (!transcript || !fs.existsSync(transcript)) process.exit(0);
  const u = lastUsage(transcript);
  if (!u) process.exit(0);
  const t = total(u);
  if (t < THRESHOLD) process.exit(0);
  // one warning per threshold per session
  const marker = path.join(os.tmpdir(), `claude-tokens-warned-${session}-${THRESHOLD}`);
  if (fs.existsSync(marker)) process.exit(0);
  fs.writeFileSync(marker, String(t));
  notify('Claude Code: context threshold crossed',
    `Session at ${t.toLocaleString()} tokens (threshold ${THRESHOLD.toLocaleString()}). Run /handoff and restart with a clean context.`);
  process.exit(0);
}

const mode = process.argv[2];
if (mode === '--hook') hookMode();
else report(process.argv[3]);

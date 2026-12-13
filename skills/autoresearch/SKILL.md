---
name: autoresearch
description: >
  Autonomous optimization loop for any single file against a measurable metric.
  Git-based checkpointing with automatic keep/revert decisions and 4-strategy system
  for escaping local optima. Supports script-based eval, LLM-as-judge, and skill-creator interop.
  TRIGGER CONDITIONS (all 3 must be true): (1) optimizing a SINGLE file — prompt, skill, template,
  copy, config, or instructions, (2) a measurable score EXISTS or can be defined — eval script,
  rubric, or skill-creator evals, (3) diminishing returns — obvious improvements are done,
  user needs compounding micro-gains from iterative experimentation.
  BEST FOR: skill SKILL.md descriptions, system prompts, marketing copy, email templates,
  landing page text, documentation, any file where "try 20 variations, keep the best" beats guessing.
  DO NOT USE when: user knows exactly what to change, multi-file edits needed, no meaningful metric,
  or speed matters more than quality.
  Trigger phrases: "autoresearch", "optimize this file", "run autoresearch on X",
  "run the research loop", "autoresearch this", "optimize this prompt/skill/template",
  "improve this iteratively", "run optimization loop".
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, AskUserQuestion
---

# /autoresearch — Autonomous File Optimization Loop

**Input:** Target file path (+ optional eval harness path)
**Output:** Optimized target file + `.autoresearch/experiment.jsonl` + git commit history

---

## Arguments

Parse these from the user's invocation message. All are optional.

| Arg | Default | Max | Description |
|-----|---------|-----|-------------|
| `--max-iterations N` | 20 | 100 | Maximum loop iterations |
| `--threshold N` | none | — | Exit when score reaches this value |
| `--checkpoint-every N` | none | — | Pause for human review every N iterations |
| `--eval PATH` | auto-detect | — | Explicit eval harness path |

**Validation:** If `--max-iterations` is set to a value less than 12, print a warning:
> "Low iteration cap — only {N/3} of 4 strategies may be tried."

If `--max-iterations` exceeds 100, clamp to 100 and warn.

---

## Pre-flight Checks

All 6 checks must pass before entering the loop. Halt on first failure.

### 1. Git Check

```bash
git rev-parse --git-dir
```

If this fails → halt with: "Target file must be in a git repository. Run `git init` first."

### 2. Text File Check

```bash
file --mime-type {target_file}
```

Output must contain `text/`. If not → halt with: "Target must be a text file. Binary files are not supported."

### 3. Clean Target Check

```bash
git status --porcelain {target_file}
```

If output is non-empty (target has uncommitted changes) → halt with: "Target has uncommitted changes. Commit or stash them first."

### 4. Staged Files Check

```bash
git diff --cached --name-only
```

If other files (besides target) are staged → warn: "Other files are staged. Only {target_file} will be committed during the loop." Continue — this is a warning, not a halt.

### 5. Eval Harness Detection

See the Eval Harness Detection section below. At least one eval mode must be detected. If none found, offer to copy templates.

### 6. Eval Harness Smoke Test

Run the detected eval once against the target file with a 60-second timeout. Verify:
- The eval process exits successfully (or with a known exit code)
- stdout contains a parseable number (regex: `-?[0-9]+\.?[0-9]*`)

If the eval errors → halt with the error output and diagnostics.
If the eval hangs (>60s) → kill process and halt with: "Eval harness timed out after 60 seconds."
If stdout cannot be parsed as a number → halt with: "Eval harness did not produce a parseable numeric score. Last line of stdout: {line}"

---

## Eval Harness Detection

Checked in order. First match wins.

### Mode 1: Explicit `--eval PATH`

If the user passed `--eval PATH`, use that script/file directly. Skip auto-detection.

### Mode 2: Script mode — `eval.sh` or `eval.py` in target's directory

Look for `eval.sh` or `eval.py` (in that order) in the same directory as the target file.

**Execution:**
```bash
chmod +x {eval_script} && perl -e 'alarm shift; exec @ARGV' 60 {eval_script} {target_file}
```

macOS has no GNU `timeout`: the perl wrapper kills the eval after 60 s (exit code 142). Alternatively, run the plain command with the Bash tool's `timeout` parameter (60000 ms).

**Score parsing:** Take the last line of stdout, extract the first number matching regex `-?[0-9]+\.?[0-9]*`.

**Error handling:**
- Non-zero exit code = eval failure → iteration skipped and logged
- Timeout (60s) = eval failure → iteration skipped and logged
- Unparseable stdout = halt with error (this is a harness bug, not an iteration failure)

### Mode 3: LLM-as-judge — `criteria.md` in target's directory

Read the `criteria.md` file. It contains a user-defined rubric describing scoring criteria.

**Execution:** Evaluate the target file against the criteria. Return a single numeric score. Run 3 times, take the median to reduce variance.

**Known limitation:** This is self-evaluation — Claude judges its own output within the same context. Scores may carry ~10-15% optimism bias. Script mode is preferred for objectivity. LLM-as-judge is best for soft metrics (copy quality, clarity) where no programmatic score exists.

**Threshold validation:** If `--threshold` is set, check the rubric's max possible score at startup. If threshold exceeds max, warn and adjust threshold to max.

### Mode 4: Skill-creator interop — `evals/evals.json` in target's directory

Detects the skill-creator eval format (queries + `expectations` arrays).

**Execution:** Run expectations-based evaluation. Score = `expectation_pass_rate × 100` (0-100 scale).

**Constraint:** Read-only consumption of skill-creator eval definitions. Do NOT create or modify skill-creator workspace files (`iteration-N/`, `eval-ID/`, etc.). Write results only to `.autoresearch/experiment.jsonl`.

### Mode 5: None found

No eval harness detected. Offer to copy starter templates from `~/.claude/skills/autoresearch/templates/`:
- `eval-script.sh` — Starter bash eval template
- `eval-script.py` — Starter Python eval template
- `criteria.md` — Starter LLM-as-judge criteria template

Ask the user which template to use, copy it to the target's directory, then let them customize it before continuing.

For detailed eval mode reference, read `~/.claude/skills/autoresearch/eval-modes.md`.

---

## Baseline Setup

After all pre-flight checks pass:

1. Create `.autoresearch/` directory as a sibling to the target file (same parent directory).

2. Create `.autoresearch/.gitignore` with content `*` (exclude all loop artifacts from git).

3. Run the eval harness on the target file → `score_0` (the baseline score).

4. Initialize state:
   - `best_score = score_0`
   - `revert_streak = 0`
   - `current_strategy = "incremental"` (strategy #1)
   - `kept_count = 0`
   - `revert_count = 0`

5. Commit the baseline:
   ```bash
   git commit --allow-empty -m "autoresearch: baseline (score: {score_0})" -- {target_file}
   ```
   The target is clean after pre-flight check 3, so this is an empty marker commit; `-- {target_file}` keeps anything else that's staged out of it.

6. Write the first entry to `.autoresearch/experiment.jsonl`:
   ```json
   {"iter": 0, "score": <score_0>, "best_score": <score_0>, "kept": true, "strategy": "baseline", "change_summary": "Initial baseline measurement"}
   ```

7. Print:
   ```
   Baseline score: {score_0} | Eval mode: {mode} | Max iterations: {N}
   ```

---

## The Loop

For each iteration `n` from 1 to `max_iterations`:

### ANALYZE phase

1. Read the current target file.
2. Read the last 5 entries from `.autoresearch/experiment.jsonl` to see what was tried and what worked/failed.
3. Read the current strategy from `~/.claude/skills/autoresearch/strategies.md`.
4. Think about what specific change could improve the score:
   - What aspects of the target are weakest relative to the eval criteria?
   - What was tried before and failed? Do NOT repeat failed approaches.
   - Use the current strategy's prompt hint to guide the approach.

### MODIFY phase

1. Make exactly **ONE** focused change to the target file using the Edit tool.
2. The change must align with the current strategy's approach:
   - **incremental**: Change one specific thing — a word, a sentence, a parameter
   - **structural**: Reorganize flow, order, grouping — not just wording
   - **contrarian**: Try the opposite of recent failed attempts
   - **minimal**: Strip to bare essentials, rebuild from core
3. **Constraint:** Do NOT modify any other file. Only the target file is editable.

### EVALUATE phase

1. Run the eval harness (same method as baseline, same timeout).
2. Record the result as `score_n`.
3. If eval fails (script error, timeout, non-zero exit):
   - Log as failure in experiment.jsonl
   - Treat as a revert (score did not improve)
   - Continue to next iteration

### DECIDE phase

**If `score_n > best_score` (strictly better):**

- **KEEP** the change:
  ```bash
  git commit -m "autoresearch: iter {n} [KEEP] (score: {score_n}, +{delta})" -- {target_file}
  ```
  Where `delta = score_n - best_score` (formatted to 1 decimal place).
- Update `best_score = score_n`
- Reset `revert_streak = 0`
- Increment `kept_count`
- Print: `Iter {n}: {score_n} [KEEP] (+{delta}) | Strategy: {current_strategy}`

**If `score_n <= best_score` (equal or worse):**

- **REVERT** the change:
  ```bash
  git checkout -- {target_file}
  ```
- Increment `revert_streak`
- Increment `revert_count`
- Print: `Iter {n}: {score_n} [REVERT] | Strategy: {current_strategy} | Streak: {revert_streak}/3`

### STUCK check (after REVERT only)

If `revert_streak >= 3`:
- Switch to the next strategy in order: incremental → structural → contrarian → minimal
- Reset `revert_streak = 0`
- Print: `Strategy switch: {old_strategy} → {new_strategy}`
- If all 4 strategies have been exhausted (minimal reached 3 consecutive reverts without any improvement): set exit reason to PLATEAU

### LOG phase

Append one line to `.autoresearch/experiment.jsonl`:
```json
{"iter": <n>, "score": <score_n>, "best_score": <best_score>, "kept": <true|false>, "strategy": "<current_strategy>", "change_summary": "<brief description of what was changed>"}
```

### CHECKPOINT check

If `--checkpoint-every` is set and `n % checkpoint_every == 0`:
1. Print a progress summary:
   ```
   ── Checkpoint (iter {n}/{max_iterations}) ──
   Current best: {best_score} (started at {score_0}, +{improvement})
   Strategy: {current_strategy} | Kept: {kept_count} | Reverted: {revert_count}
   ```
2. Ask the user: "Continue, adjust parameters, or stop?"
   - **Continue** → resume loop
   - **Adjust** → let user change max-iterations or threshold, then resume
   - **Stop** → exit loop with reason STOPPED

### EXIT check

After each iteration, check exit conditions in order:

1. `best_score >= threshold` (if threshold is set) → exit with reason **CONVERGED**
2. All 4 strategies exhausted (PLATEAU flag set) → exit with reason **PLATEAU**
3. `n == max_iterations` → exit with reason **MAX_REACHED**

If none triggered, continue to next iteration.

---

## Finish

After the loop exits (for any reason), print the final summary:

```
═══ Autoresearch Complete ═══
Target:      {target_file}
Eval:        {eval_mode}
Iterations:  {iters_used} / {max_iterations}
Exit:        {CONVERGED|PLATEAU|MAX_REACHED|STOPPED}

Score:       {score_0} → {best_score} (+{abs_delta} pts, +{pct_delta}%)
Kept:        {kept_count} / {iters_used} improvements
Reverted:    {revert_count} / {iters_used} attempts
Strategies:  {strategy_usage_summary}
```

Where:
- `abs_delta = best_score - score_0`
- `pct_delta = ((best_score - score_0) / score_0) * 100` (formatted to 1 decimal)
- `strategy_usage_summary` = e.g. `incremental (8), structural (4)` — count of iterations spent in each strategy

Then show the git commit log for all autoresearch commits:

```bash
git log --oneline --grep="autoresearch:"
```

---

## Constraints & Safety

- **Single file only** — Claude may only modify the target file. Everything else is read-only.
- **Read-only eval** — the eval harness must not modify the target file.
- **Git safety** — only uses `git commit … -- {target}` and `git checkout -- {target}`. No force push, no branch deletion, no `reset --hard`.
- **Max iterations cap** — hard limit of 100 prevents infinite loops.
- **No network calls** — the loop itself doesn't make external API calls (except if the user's eval script does).
- **Experiment log** — every iteration is logged regardless of keep/revert for full audit trail.
- **No eval gaming** — Claude cannot modify the eval harness, criteria file, or scoring logic.

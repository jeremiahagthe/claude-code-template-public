---
name: autoresearch
description: >
  Runs an autonomous keep-or-revert optimization loop on one text file — a prompt, skill,
  template, marketing copy or config — against a measurable score from an eval script, an
  LLM-as-judge rubric or skill-creator evals. Each iteration makes one change and re-scores;
  improvements are committed to git, everything else is reverted, and it moves through four
  strategies when it gets stuck. Use when the user says "autoresearch", "optimize this
  file/prompt/skill", "run the optimization loop" or "improve this iteratively" and the obvious
  fixes are done. Not for multi-file changes, edits the user can already name, or work with no
  metric.
argument-hint: "[target-file] [--max-iterations N] [--threshold N] [--checkpoint-every N] [--eval PATH]"
allowed-tools: Read Edit Write Glob Bash(git rev-parse *) Bash(git status *) Bash(git diff *) Bash(git commit *) Bash(git log *) Bash(file --mime-type *)
---

# Autoresearch — Autonomous File Optimization Loop

**Input:** target file (+ optional eval harness). **Output:** the optimized target,
`.autoresearch/experiment.jsonl`, and one git commit per kept change.

## Rules

- **Only the target file is edited.** The eval harness, criteria, evals and every other file
  are read-only. Never change how the score is computed.
- **Git:** only `git commit … -- {target}` and `git checkout -- {target}`. No push, no branch
  deletion, no `reset --hard`. The revert command is not pre-approved: a `git checkout -- *` grant
  would also let `git checkout -- .` discard all uncommitted work. Ask the user to approve the exact
  `git checkout -- {target}` once at the start of the loop.
- **Hard cap of 100 iterations.** Every iteration is logged, kept or reverted.
- The loop makes no network calls of its own (the user's eval script may).
- Eval commands are not pre-approved by this skill. At the smoke test, tell the user that
  approving the eval command for the session lets the loop run unattended.

## Arguments

All optional. Parse them from the user's message or the slash-command arguments: $ARGUMENTS

| Arg | Default | Max | Meaning |
|-----|---------|-----|---------|
| `--max-iterations N` | 20 | 100 | Maximum loop iterations |
| `--threshold N` | none | — | Exit when the best score reaches this value |
| `--checkpoint-every N` | none | — | Pause for human review every N iterations |
| `--eval PATH` | auto-detect | — | Explicit eval harness |

- `--max-iterations` below 10 → warn: "Low iteration cap — only {ceil(N/3)} of 4 strategies can
  be reached."
- `--max-iterations` 10 or 11 → warn: "Low iteration cap — the minimal strategy may get fewer
  than 3 attempts."
- `--max-iterations` above 100 → clamp to 100 and warn.

## 1. Pre-flight — halt on the first failure

Copy this checklist and tick it:

```
- [ ] git rev-parse --git-dir succeeds
      else halt: "Target file must be in a git repository. Run `git init` first."
- [ ] file --mime-type {target} contains "text/"
      else halt: "Target must be a text file. Binary files are not supported."
- [ ] git status --porcelain {target} prints nothing
      else halt: "Target has uncommitted changes. Commit or stash them first."
- [ ] git diff --cached --name-only lists no file besides the target
      else WARN and continue: "Other files are staged. Only {target} will be committed during the loop."
- [ ] An eval harness is detected (section 2)
- [ ] Smoke test: the eval runs once and produces a score (script mode: within 60 s)
      error → halt with its output; timeout → halt: "Eval harness timed out after 60 seconds."
      no number → halt: "Eval harness did not produce a parseable numeric score. Last line of stdout: {line}"
```

## 2. Detect the eval harness

First match wins. Then read `${CLAUDE_SKILL_DIR}/eval-modes.md` for the detected mode — it holds
the execution, scoring and error rules for each.

| Mode | Detected by | Score |
|------|-------------|-------|
| Explicit | `--eval PATH` — a `.md` rubric runs as LLM-as-judge, an `evals.json` as skill-creator evals, anything else as a script | per that mode |
| Script | `eval.sh`, then `eval.py`, in the target's directory | first number on the last stdout line |
| LLM-as-judge | `criteria.md` in the target's directory | median of 3 rubric scores |
| Skill-creator evals | `evals/evals.json` in the target's directory | expectation pass rate × 100 |

**Script mode command:** run from the target's directory, with the Bash tool's `timeout` set to
60000 ms — `bash eval.sh {absolute target path}` or `python3 eval.py {absolute target path}`. An
explicit `--eval` script runs the same way by extension (`.sh` → `bash`, `.py` → `python3`,
anything else → `{path} {absolute target path}`). Non-zero exit or timeout = failed iteration.
No number on the last stdout line = harness bug → halt.

**None found** → offer the starter templates in `${CLAUDE_SKILL_DIR}/templates/`:
`eval-script.sh`, `eval-script.py` (script mode) or `criteria.md` (LLM-as-judge). Ask which one,
copy it into the target's directory as `eval.sh`, `eval.py` or `criteria.md`, let the user
customize it, then rerun pre-flight.

## 3. Baseline

1. Create `.autoresearch/` in the target's directory, with a `.gitignore` containing `*`.
2. Run the eval on the target → `score_0`.
3. Set `best_score = score_0`, `revert_streak = 0`, `strategy = incremental`, `kept = 0`,
   `reverted = 0`.
4. Commit an empty marker — `-- {target}` keeps any other staged file out of it:
   ```bash
   git commit --allow-empty -m "autoresearch: baseline (score: {score_0})" -- {target}
   ```
5. Write the first line of `.autoresearch/experiment.jsonl`:
   ```json
   {"iter": 0, "score": <score_0>, "best_score": <score_0>, "kept": true, "strategy": "baseline", "change_summary": "Initial baseline measurement"}
   ```
6. Print `Baseline score: {score_0} | Eval mode: {mode} | Max iterations: {N}`.
7. Read `${CLAUDE_SKILL_DIR}/strategies.md`.

## 4. The loop — for n = 1 … max_iterations

1. **Analyze.** Read the target, the last 5 lines of `experiment.jsonl`, and the extra context
   `strategies.md` lists for the current strategy. Find the target's weakest point against the
   eval. Never repeat a change that was already reverted.
2. **Modify.** Make exactly ONE focused change to the target with Edit, in the current
   strategy's style:
   - incremental — one word, sentence or parameter
   - structural — reorder or regroup; not just rewording
   - contrarian — the opposite of what recently failed
   - minimal — strip to the essentials, rebuild from the core
3. **Evaluate** the same way as the baseline → `score_n`. Eval failed (non-zero exit, timeout)
   → log it with `"score": null` and the reason, and treat it as a revert.
4. **Decide.**
   - `score_n > best_score` (strictly) → **KEEP**:
     ```bash
     git commit -m "autoresearch: iter {n} [KEEP] (score: {score_n}, +{delta})" -- {target}
     ```
     `delta = score_n - best_score`, 1 decimal. Then `best_score = score_n`,
     `revert_streak = 0`, `kept += 1`.
     Print `Iter {n}: {score_n} [KEEP] (+{delta}) | Strategy: {strategy}`.
   - Otherwise → **REVERT**: `git checkout -- {target}`, `revert_streak += 1`, `reverted += 1`.
     Print `Iter {n}: {score_n} [REVERT] | Strategy: {strategy} | Streak: {revert_streak}/3`.
5. **Log.** Append one line to `experiment.jsonl`, under the strategy this iteration used:
   ```json
   {"iter": <n>, "score": <score_n>, "best_score": <best_score>, "kept": <true|false>, "strategy": "<strategy>", "change_summary": "<what changed>"}
   ```
6. **Stuck?** After a revert with `revert_streak >= 3`: move to the next strategy
   (incremental → structural → contrarian → minimal, never back), reset `revert_streak = 0`,
   print `Strategy switch: {old} → {new}`, and reread that strategy in `strategies.md`. On
   minimal there is no next strategy: set PLATEAU instead.
7. **Checkpoint.** `--checkpoint-every` set and `n % checkpoint_every == 0` → print:
   ```
   ── Checkpoint (iter {n}/{max_iterations}) ──
   Current best: {best_score} (started at {score_0}, +{improvement})
   Strategy: {strategy} | Kept: {kept} | Reverted: {reverted}
   ```
   Ask "Continue, adjust parameters, or stop?" — continue; let the user change
   `--max-iterations` or `--threshold`, then continue; or exit with STOPPED.
8. **Exit check**, in order:
   1. `--threshold` set and `best_score >= threshold` → **CONVERGED**
   2. PLATEAU set → **PLATEAU**
   3. `n == max_iterations` → **MAX_REACHED**

## 5. Finish

Print the summary:

```
═══ Autoresearch Complete ═══
Target:      {target}
Eval:        {eval_mode}
Iterations:  {iters_used} / {max_iterations}
Exit:        {CONVERGED|PLATEAU|MAX_REACHED|STOPPED}

Score:       {score_0} → {best_score} (+{abs_delta} pts, +{pct_delta}%)
Kept:        {kept} / {iters_used} improvements
Reverted:    {reverted} / {iters_used} attempts
Strategies:  {strategy_usage_summary}
```

- `abs_delta = best_score - score_0`
- `pct_delta = (best_score - score_0) / score_0 × 100`, 1 decimal ("n/a" when `score_0` is 0)
- `strategy_usage_summary` = iterations per strategy, e.g. `incremental (8), structural (4)`

Then show the autoresearch commits: `git log --oneline --grep="autoresearch:"`.

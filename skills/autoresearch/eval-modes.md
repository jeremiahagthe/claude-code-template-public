# Eval Modes Reference

## Contents
1. [Script Mode](#1-script-mode) — `eval.sh` / `eval.py`
2. [LLM-as-Judge Mode](#2-llm-as-judge-mode) — `criteria.md`
3. [Skill-Creator Interop Mode](#3-skill-creator-interop-mode) — `evals/evals.json`
4. [Detection Priority](#detection-priority)

Autoresearch auto-detects 3 eval modes; the first match in detection order wins. An explicit
`--eval PATH` skips auto-detection and uses that file in the mode its type implies: a `.md`
rubric → LLM-as-judge, an `evals.json` → skill-creator interop, anything else → script mode.

---

## 1. Script Mode

### Detection

Look for `eval.sh` or `eval.py` (checked in that order) in the target file's directory.

### Execution

Run from the target file's directory, with the Bash tool's `timeout` parameter set to 60000 ms:

```bash
bash eval.sh {absolute_target_path}      # or: python3 eval.py {absolute_target_path}
```

- The target file's absolute path is passed as `$1` (first argument)
- The script runs from the target file's directory (its working directory)
- Invoking it through `bash` / `python3` means it needs no execute bit, so the loop never changes
  the script's file mode. An explicit `--eval` script with another extension runs as
  `{eval_path} {absolute_target_path}`.
- Timeout: 60 seconds — the Bash tool stops the command and reports the timeout

### Score Parsing

Take the **last line** of stdout. Extract the first number matching this regex:

```
-?[0-9]+\.?[0-9]*
```

Higher score = better. Always.

### Error Handling

| Condition | Result |
|-----------|--------|
| Non-zero exit code | Eval failure — iteration skipped and logged |
| Timeout (60 seconds) | Eval failure — iteration skipped and logged |
| Multiple numbers on last line | First regex match is used |
| No parseable number on stdout | **Halt with error** — this is a harness bug, not an iteration failure |
| Stderr output | Ignored for scoring — safe to use for debug output |

The distinction matters: eval failures (bad exit code, timeout) are iteration-level problems — the loop continues. Unparseable stdout is a harness-level problem — the loop halts because every future iteration would also fail.

### Examples of Scoring Approaches

**Keyword/pattern matching:**
```bash
#!/bin/bash
grep -c "pattern" "$1" || true   # grep exits 1 on zero matches; that's a score of 0, not a failure
```

**External linter score:**
```bash
#!/bin/bash
# pylint exits non-zero whenever it reports a message; --exit-zero keeps that from failing the eval
pylint --exit-zero "$1" | grep -o 'rated at [0-9.-]*' | grep -o '[0-9.-]*$'
```

**Character/word count proximity** (score = closeness to target):
```bash
#!/bin/bash
TARGET_WORDS=500
ACTUAL=$(wc -w < "$1")
DIFF=$(( TARGET_WORDS - ACTUAL ))
if [ $DIFF -lt 0 ]; then DIFF=$(( -DIFF )); fi
echo $(( 100 - DIFF ))
```

**Custom test suite:**
```bash
#!/bin/bash
PASS=0
TOTAL=5
# run tests against $1, increment PASS for each
echo "$PASS"
```

### Best Practices

- **Higher score = better** — design your scoring so improvements yield higher numbers
- **Keep scoring deterministic** when possible — non-deterministic scores add noise to the optimization signal
- **Use stderr for debug logging** — stdout must be clean; only the final score line matters
- **Test your eval script manually** before starting the loop:
  ```bash
  bash eval.sh target-file.md
  ```
  Verify the last line of output is a parseable number.
- **Exit 0 on success** — non-zero exit codes are treated as eval failures (the iteration is skipped, not scored)

---

## 2. LLM-as-Judge Mode

### Detection

Look for `criteria.md` in the target file's directory.

### How It Works

1. Claude reads the `criteria.md` file (the rubric)
2. Claude reads the target file (the thing being optimized)
3. Claude evaluates the target against each criterion in the rubric
4. Claude returns a single numeric total score

This all happens within Claude's context — no external process is invoked.

### Variance Reduction

The evaluation runs **3 separate times**. The **median** score is used.

Claude's scoring is stochastic — the same input can produce slightly different scores on each evaluation. Taking the median of 3 runs reduces this noise and gives a more stable signal for keep/revert decisions.

### Self-Evaluation Bias Warning

Claude is evaluating its own modifications. This creates an inherent conflict of interest.

**Expected bias:** Scores tend to run optimistic compared to an external judge — Claude rates its own changes more favorably than a disinterested evaluator would.

**Implications:**
- Absolute scores from LLM-as-judge should not be compared to scores from script mode
- The loop still works because optimization is relative (each iteration compared to best), and the bias is roughly constant
- For high-stakes optimization where accuracy matters, **prefer script mode**

### Threshold Validation

At startup, the skill parses the `criteria.md` file for the maximum possible score. It looks for patterns like:

- "total: 0-30"
- "1-10 on each" combined with the number of criteria listed
- Explicit max score declarations
- Sum of individual dimension maximums

If `--threshold` exceeds the detected maximum possible score, the skill:
1. Warns: "Threshold {threshold} exceeds maximum possible score {max}. Adjusting threshold to {max}."
2. Adjusts the threshold down to the detected max

This prevents the loop from running all iterations chasing an unreachable score.

### Writing Good Criteria

**Be specific, not vague.**

| Vague (bad) | Specific (good) |
|-------------|-----------------|
| "Clarity" | "Can a new developer understand this in under 30 seconds?" |
| "Good writing" | "Uses active voice, sentences under 20 words, no jargon without definition" |
| "Completeness" | "Covers all 5 required sections: intro, setup, usage, API reference, troubleshooting" |

**Use bounded scales** so scores are comparable across iterations. Prefer 1-10 or 1-5. Unbounded scales (0-100, 0-infinity) make it harder to detect meaningful improvement.

**Include explicit anchors.** For each dimension, define what the numbers mean:

```markdown
## Clarity (1-10)
- 1-3: Confusing, requires re-reading, ambiguous terminology
- 4-6: Understandable but requires effort, some unclear passages
- 7-8: Clear on first read, well-structured, precise language
- 9-10: Crystal clear, a new reader grasps it immediately, no ambiguity
```

**Keep dimensions independent.** One dimension should not influence another. If "completeness" and "conciseness" are both criteria, define them so a file can score high on both (they measure different things, not opposing goals).

### Example Rubrics

**For copy/marketing text:**
```markdown
Score each dimension 1-10.

## Clarity (1-10)
Is the message immediately understandable? No jargon, no ambiguity.

## Persuasiveness (1-10)
Does it motivate the reader to take the desired action?

## Conciseness (1-10)
Every word earns its place. No filler, no redundancy.

## Emotional Impact (1-10)
Does it create an emotional response appropriate to the context?

Total: 0-40
```

**For prompts/instructions:**
```markdown
Score each dimension 1-10.

## Specificity (1-10)
Are instructions precise enough to produce consistent results?

## Completeness (1-10)
Are all necessary steps, constraints, and context included?

## Lack of Ambiguity (1-10)
Could two different people interpret any instruction differently?

Total: 0-30
```

**For code files:**
```markdown
Score each dimension 1-10.

## Readability (1-10)
Can a mid-level developer understand this without external context?

## Correctness (1-10)
Does it handle edge cases, errors, and expected inputs properly?

## Efficiency (1-10)
No unnecessary computation, memory allocation, or complexity.

## Maintainability (1-10)
Easy to modify, extend, or debug. Clear separation of concerns.

Total: 0-40
```

### When to Use LLM-as-Judge vs Script

**Use LLM-as-judge for soft metrics** — qualities with no programmatic proxy:
- Copy quality, tone, persuasiveness
- Prompt effectiveness, instruction clarity
- Documentation readability
- Creative writing quality
- UX copy appropriateness

**Use script mode for hard metrics** — quantities you can measure programmatically:
- Test pass rate
- Linter score
- Performance benchmarks
- Pattern compliance (regex matches, keyword counts)
- File size / word count targets
- API response accuracy

If a metric can be measured by a script, script mode is always preferred — it is faster, deterministic, and not subject to self-evaluation bias.

---

## 3. Skill-Creator Interop Mode

### Detection

Look for `evals/evals.json` in the target file's directory.

This mode activates when the target file is a Claude Code skill that already has a skill-creator eval set. It lets autoresearch optimize the skill using the existing eval definitions.

### Schema

The `evals/evals.json` file follows this structure:

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "User's example prompt",
      "expected_output": "Description of expected result",
      "files": ["evals/files/sample1.pdf"],
      "expectations": ["The output includes X", "The skill used script Y"]
    }
  ]
}
```

`id` is an integer; `files` is optional (input files, relative to the skill root).

Fields consumed by autoresearch:
- `evals[].prompt` — the task to run
- `evals[].files` — input files the task needs
- `evals[].expectations` — the verifiable statements to grade
- `evals[].expected_output` — additional context for grading

### How Scoring Works

1. Run expectations-based evaluation across all eval entries
2. Check each expectation in each eval entry for pass/fail
3. Calculate: **Score = `expectation_pass_rate x 100`** (0-100 scale)

The score is the fraction of all expectations that pass, multiplied by 100. For example:
- 3 eval entries with 2, 3, and 5 expectations = 10 total expectations
- If 8 out of 10 pass → score = 80

### Read-Only Consumption

Autoresearch treats the skill-creator workspace as **read-only**. It only reads `evals/evals.json` for test definitions.

Autoresearch does NOT:
- Create `iteration-N/` directories
- Write `eval_metadata.json` files
- Modify `history.json`
- Write `grading.json` or `benchmark.json`
- Create or modify any other skill-creator workspace files

All autoresearch results go to `.autoresearch/experiment.jsonl` only.

### Files to Look For vs Ignore

| Action | Files |
|--------|-------|
| **Read** | `evals/evals.json` (the eval definitions) |
| **Ignore** | `iteration-*/` directories |
| **Ignore** | `eval_metadata.json` |
| **Ignore** | `grading.json` |
| **Ignore** | `benchmark.json` |
| **Ignore** | `history.json` |
| **Ignore** | Any other skill-creator workspace artifacts |

These ignored files belong to the skill-creator workflow. Autoresearch must not read them, write them, or factor them into decisions.

---

## Detection Priority

When auto-detecting (no `--eval` flag), modes are checked in this order:

1. **Script mode** — `eval.sh` then `eval.py` in target's directory
2. **LLM-as-judge** — `criteria.md` in target's directory
3. **Skill-creator interop** — `evals/evals.json` in target's directory

First match wins. If multiple eval harnesses exist (e.g., both `eval.sh` and `criteria.md`), the higher-priority one is used. To override, use `--eval PATH` to specify explicitly.

If none are found, the skill offers to copy a starter template from this skill's `templates/` folder.

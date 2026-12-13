# Optimization Strategies

4 strategies, tried in strict order. Each gets 3 consecutive reverts before switching to the next. Strategies never cycle back.

## Contents
1. [Strategy Table](#strategy-table) — the four strategies and their prompt hints
2. [Strategy Details](#strategy-details) — [Incremental](#1-incremental), [Structural](#2-structural), [Contrarian](#3-contrarian), [Minimal](#4-minimal)
3. [Switching Rules](#switching-rules)
4. [Context for Each Iteration](#context-for-each-iteration)
5. [Interaction with --max-iterations](#interaction-with---max-iterations)

## Strategy Table

| # | Name | When Active | Approach | Prompt Hint |
|-|-|-|-|-|
| 1 | **Incremental** | Default (start) | Small, focused, single-aspect changes. Change one variable at a time. | "Focus on one specific aspect. What single change would most improve the score?" |
| 2 | **Structural** | After 3 reverts on Incremental | Reorganize structure, flow, ordering. Don't just reword -- restructure. | "The content may be fine but organized poorly. Restructure the flow, grouping, or order without changing the core ideas." |
| 3 | **Contrarian** | After 3 reverts on Structural | Try the opposite of what's been attempted. Challenge assumptions. | "Previous approaches haven't worked. What assumption are you making that might be wrong? Try the opposite direction." |
| 4 | **Minimal** | After 3 reverts on Contrarian | Strip to bare essentials. Remove everything non-critical, rebuild from core. | "Remove everything that isn't absolutely essential. Start from the minimum viable version and only add back what demonstrably improves the score." |

---

## Strategy Details

### 1. Incremental

**Philosophy:** Most improvements come from small, targeted fixes. Changing one thing at a time isolates what works, building a reliable improvement trail.

**What to do:**
- Identify the single weakest aspect of the target relative to the eval criteria
- Change exactly one thing: a word, a sentence, a parameter value, a single section
- Keep changes small enough that cause-and-effect is clear
- Prioritize low-hanging fruit first -- obvious gaps, missing keywords, unclear phrasing

**What NOT to do:**
- Don't change multiple unrelated things in one iteration (you won't know which helped)
- Don't reorganize or restructure -- that's strategy 2
- Don't make stylistic changes unless the eval specifically measures style

**Examples:**
- Replace a vague instruction with a specific one
- Add a missing constraint or guardrail
- Tighten a loose definition
- Fix a misleading example
- Adjust a numeric threshold or parameter

**When it works best:** Early in optimization when there are clear gaps to fill. Files that are mostly good but have specific weak spots. Eval criteria with multiple independent dimensions.

---

### 2. Structural

**Philosophy:** Sometimes content is correct but poorly organized. Readers (and evaluators) are sensitive to flow, grouping, and ordering. Restructuring can unlock scores that rewording never will.

**What to do:**
- Reorder sections so the most critical information comes first
- Group related items that are currently scattered
- Split a dense section into logical subsections
- Merge redundant sections
- Change the hierarchy (promote subsections, demote over-emphasized content)
- Reorder list items by priority or logical dependency

**What NOT to do:**
- Don't just reword the same structure -- that's falling back to incremental
- Don't add new content (restructure what exists)
- Don't remove content unless merging duplicates
- Don't change the core ideas, just their arrangement

**Examples:**
- Move a buried key instruction to the top of the file
- Group all constraints into one section instead of scattering them
- Reorder steps to follow a natural workflow
- Convert a flat list into a hierarchical structure with categories
- Move examples closer to the rules they illustrate

**When it works best:** Files that are information-dense but poorly organized. Long documents where evaluators penalize for burying important content. Prompts where instruction ordering affects LLM attention.

---

### 3. Contrarian

**Philosophy:** After 6+ failed attempts across two strategies, you're likely stuck in a local optimum. The way out is to challenge your assumptions about what the eval rewards. Try the opposite of what seems obvious.

**What to do:**
- Review the experiment log: what approaches have been tried and failed?
- Identify the implicit assumptions behind those attempts
- Deliberately try the opposite direction
- If you've been adding detail, try removing it
- If you've been making things formal, try making them casual
- If you've been lengthening, try shortening (and vice versa)
- Question whether the eval rewards what you think it rewards

**What NOT to do:**
- Don't make random changes hoping to get lucky
- Don't repeat any previously reverted approach
- Don't make changes so extreme they break the file's core purpose
- Don't ignore the experiment log -- it's your map of dead ends

**Examples:**
- Remove a section everyone assumes is essential (test if the eval actually needs it)
- Reverse the ordering assumption (bottom-up instead of top-down)
- Replace explicit instructions with examples-only (or vice versa)
- Switch from prescriptive ("do X") to descriptive ("X is important because...")
- Simplify where you've been adding complexity

**When it works best:** Plateaus where incremental and structural changes keep bouncing off the same score. Files where the eval criteria are ambiguous or surprising. Situations where the obvious optimization direction is wrong.

---

### 4. Minimal

**Philosophy:** When nothing works, the problem may be accumulated complexity. Strip to the absolute core, then rebuild only what proves its value. Less is often more -- every line must earn its place.

**What to do:**
- Identify the 20% of content that delivers 80% of the value
- Remove everything else in one bold cut
- Keep only what is directly measured by the eval
- Use the simplest possible phrasing for what remains
- If the stripped version scores better, rebuild from there in future iterations
- If it scores worse, you've at least mapped what content the eval values

**What NOT to do:**
- Don't remove content that the eval explicitly checks for
- Don't strip so aggressively that the file becomes non-functional
- Don't treat this as "delete random stuff" -- be surgical about what stays
- Don't add anything back in the same iteration (strip only, rebuild later)

**Examples:**
- Reduce a 200-line prompt to its 40-line core
- Remove all examples and keep only rules
- Remove all explanatory text and keep only instructions
- Collapse 10 specific rules into 3 general principles
- Remove formatting/decoration that doesn't affect scoring

**When it works best:** Overly complex files where additions have made things worse. Situations where the eval penalizes verbosity or noise. Files that have grown through accumulated "improvements" that actually hurt.

---

## Switching Rules

### Trigger

A strategy switch happens when `revert_streak >= 3` within the current strategy. This means 3 consecutive iterations where the score did not strictly improve.

### On Switch

1. Advance to the next strategy in order: incremental -> structural -> contrarian -> minimal
2. Reset `revert_streak = 0`
3. Log the switch in the iteration output

### Progression is One-Way

Strategies progress strictly forward. They never cycle back to a previous strategy.

```
incremental -> structural -> contrarian -> minimal -> PLATEAU (exit)
```

### Exhaustion

After Minimal accumulates 3 reverts without any improvement, the loop exits with status **PLATEAU**. This means all 4 strategies have been tried and none could improve the score further.

### Iteration Accounting

- **Minimum iterations for full strategy cycle:** 12 (3 attempts x 4 strategies, all reverted)
- **The iteration counter is global** -- it does NOT reset when strategies switch
- A successful KEEP within any strategy resets `revert_streak` to 0, which means the strategy gets more attempts before switching
- Example: if incremental KEEPs on iter 1 and 3 but reverts on 4, 5, 6 -- the switch happens on iter 6, not iter 9

---

## Context for Each Iteration

When entering the ANALYZE phase, include the following context.

### Always Include

1. **Last 5 experiment log entries** -- what was tried, what scored, what was kept/reverted
2. **Current strategy name** and its **prompt hint** (copy verbatim from the table above)
3. **Current best score** and **target threshold** (if set)
4. **Explicit instruction:** "Do NOT repeat changes that were already reverted"

### Additional Context by Strategy

| Strategy | Extra Context |
|-|-|
| Incremental | None -- the experiment log is sufficient |
| Structural | List of structural changes attempted so far (if any) |
| Contrarian | Full summary of ALL approaches tried so far (kept and reverted), so the contrarian can identify assumptions to challenge |
| Minimal | Full summary of ALL approaches tried so far + which content/sections were present in the highest-scoring version |

---

## Interaction with --max-iterations

- If `max_iterations < 12`, not every strategy gets its full 3 attempts before MAX_REACHED
- At startup, warn: below 10, `"Low iteration cap -- only {ceil(N/3)} of 4 strategies can be reached."`; at 10 or 11, `"Low iteration cap -- the minimal strategy may get fewer than 3 attempts."` (matches the table below)
- This is by design -- users can set low caps for quick experiments
- A low cap does not change the switching rules; it just means the loop may exit mid-strategy

### Effective Strategy Coverage by Iteration Cap

| Max Iterations | Strategies Reachable (worst case) | Note |
|-|-|-|
| 1-3 | Incremental only | Quick test |
| 4-6 | Incremental + Structural | |
| 7-9 | Incremental + Structural + Contrarian | |
| 10-11 | All 4, but Minimal may not get full 3 attempts | |
| 12+ | All 4 strategies, full cycle possible | Recommended minimum |
| 20 (default) | All 4 + room for successful KEEPs to extend strategies | Good default |

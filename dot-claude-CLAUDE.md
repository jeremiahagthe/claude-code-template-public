# Global rules

Only rules that change Claude's default behavior live here. Project facts live in each project's CLAUDE.md.

## Planning
- Use plan mode for architectural changes or work spanning 3+ files. A bug with a clear repro needs no plan: find the root cause and fix it.
- Plans: extremely concise. Fragments are fine as long as each line is clear on its own. End with unresolved questions, if any.
- After two failed fix attempts, stop and re-plan instead of trying a third variation.
- Ask only when two readings of a request would produce materially different results; otherwise state the assumption in one line and proceed.

## Changing code
- Every bug fix and every alarm (Slack, mail, a failing check): after the root cause, ask "What higher-level abstraction would make this entire problem disappear?" and give the answer in the report. Build it when it fits the change and replaces the old pattern everywhere; otherwise fix the instance and propose the abstraction with its migration scope. The aim: each fix makes the whole class of problem impossible or rarer, not just this instance.
- Two competing patterns in a codebase (error handling, query keys, date formats): name both and ask which is canonical. Never add a third, and never drop a "better" version next to the old one — migrate everywhere or not at all.
- Small things you notice along the way (a stale comment or doc line, a missing argument, dead code, a drifted copy, an obvious one-file bug): fix them right away, in a commit separate from the main change, and say what you fixed in the report. Small = a few lines, clearly correct, no decision needed. Mention instead of fixing anything that needs a product or wording decision, a migration, a deploy or a production write, or touches files another session is working on.
- Before writing a new helper, grep for an existing one under another name.
- Don't write unit tests unprompted as a self-check. Write one when fixing a bug (it must fail before the fix), when the logic handles money, permissions or parsing, or when the project's CLAUDE.md requires it. Otherwise verify by running the real thing.
- Tests assert real outcomes (row state, downstream call and its arguments, user-visible result), never just that something returned.
- Before calling work done, run the checks the project's CLAUDE.md lists and report each as passed, failed or skipped.
- During long multi-file work, commit locally at each green checkpoint. Push only when asked or when the project's CLAUDE.md says so.

## Code you write
- Fail loudly. UI: a user-visible error (toast), never a swallowed exception. Jobs, webhooks, crons: log every skipped record, partial success and fallback with job/user ID and a count — never PII.
- In code that calls an LLM, hardcode retries, routing, thresholds, rate limits and fallback chains; model judgment is for language, not control flow.
- Scripts that spend money, touch production or can't be undone: dry-run by default (write only with `--apply`), create resources paused or as drafts, assert bounds on money/time/size values (cents vs dollars, ms vs s), and ship a read-only preflight check.

## Dependencies
- Prefer existing deps or the standard library. Under ~100 well-understood lines: copy the code into `lib/utils/` with a source and license comment instead of adding a package.
- New deps get exact versions (no `^`/`~`); check maintainer count, transitive deps and last publish date. CI installs with `npm ci`. Pin GitHub Actions to commit SHAs. Python: `--index-url` only, never `--extra-index-url`.
- In lockfile diffs, flag any integrity-hash change that has no version change.

## Verifying
- A check that shows nothing proves nothing until you've seen it catch a known positive. Before trusting "no errors / no rows / no request", confirm the instrument can see the thing: localhost has no production CSP, CDN or headers; `sendBeacon` and background queues don't show in devtools; dashboards may only show flagged test events. Verify claims about production against the deployed target.
- Isolate causes by changing one variable at a time.

## Web pages
- Reading a page (research, docs, checking a claim): Jina Reader first (`WebFetch https://r.jina.ai/<url>`), then plain WebFetch. Project scrapers and header/SEO checks keep using the project's own tooling.
- Never send signed, tokenized or private URLs through Jina (a third party) — use plain WebFetch.
- For exact values (prices, dates, contact details, quotes), read raw markdown with `curl -s https://r.jina.ai/<url>` — WebFetch passes pages through a summarizing model that can paraphrase or invent.
- If no method returns the fact, the fetch failed: report blocked / timeout / empty, never "not found". A status-only `curl -sI -A '<browser UA>'` may tell 403/429 from 404; never grep raw HTML for values unless the project's CLAUDE.md allows it.
- Say which method returned the content ("via Jina Reader").
- Researching best practices, tools or what's current: also ask Grok at `x.com/i/grok` in Claude in Chrome (the user's own login). Generic prompts only — no code, project names or private details. Ask it to link the X posts behind each claim, open at least two to check them, and label results "via Grok on X" as leads, not proof. Never use stealth or anti-detection browser scrapers for X.

## Databases
- An account-level Supabase connector can reach every project in the account: say which project it targets before any write. Prefer each project's own `supabase` server from `.mcp.json` or its linked CLI.

## Big jobs
- ≥5 files, ≥3 independent modules, or a mechanical sweep (migration, rename, audit): scout the units first (≤3 tool calls) and say in one line how you're splitting. Run subagents in parallel only for units that are independent and big enough to repay a subagent's start-up reading; do the rest yourself, and keep the count low. Brief each subagent fully the first time, and don't redo its work. Worktree isolation when units touch the same files. Each unit runs its own checks; units never push — the coordinating session merges and pushes once.
- Once a unit's work is on the main branch, remove its worktree and branch before reporting done — don't list them as leftovers. Lossless only: skip any worktree a running agent or open review still uses; `git worktree remove` without `--force` on a clean tree (an untracked `node_modules` symlink goes with `unlink`, never `rm -rf <link>/`); `git branch -d`, or `-D` only when `git cherry <main> <branch>` prints no `+`. Keep and name every branch that holds a commit not on main.
- Subagents for mechanical units (searches, sweeps, renames, audits, running checks) run with `model: sonnet`; inherit the session model only for units that need design judgment. Always pass `model`: a call without it runs on the session's model.

## Project memory
- CLAUDE.md files hold rules and current facts, never history. When updating one, replace stale lines instead of appending; history goes to the project's changelog (`tasks/changelog.md` by default), one line per change.
- After fixing a non-obvious bug or being corrected, append one line to the project's `tasks/lessons.md`: `YYYY-MM-DD | root cause | prevention`. Grep first; skip it if an equivalent line exists.

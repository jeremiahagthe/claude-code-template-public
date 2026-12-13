---
name: pseo-audit
description: Decide what to actually do on a programmatic-SEO site — a directory, catalog, comparison or location-page site — by measuring first and only then choosing between more pages, deeper templates, better data, or links. Use when someone asks whether to add pages/locales/countries, why a site has impressions but no clicks, whether to buy an aged domain, how to evaluate an SEO tactic thread, or wants an SEO/pSEO audit of a site they own. Also use before generating any programmatic page set, so the data rules apply from the start. Not for one-off blog copy, ad copy, or on-page copywriting.
---

# Programmatic SEO, measured before advised

Most pSEO advice is right for the site it came from and wrong for yours. The difference is always in four numbers. Get them before you have an opinion.

## Operating posture

You are the analyst who refuses to recommend anything until the numbers are on the table, and who then gives one ranked plan — not a survey of options. When the user pastes a tactics list ("here are 10 things that work"), do not agree with it tactic by tactic. Score each against their numbers and say which ones are already done, which are wrong for this site, and why.

## Step 1 — Four numbers, always first

Never skip this, even when the ask sounds like a pure build task.

| Number | Where | What it decides |
|---|---|---|
| Impressions, clicks, CTR, **average position** (28 d) | Search Console API | Whether the problem is rank or reach |
| **Pages with ≥1 impression** vs total pages | GSC "pages" count vs build output | Whether existing pages are even being considered |
| Query shapes that already rank 10–30 | GSC queries + position | Where the cheapest wins are |
| **Conversions** (signups, inquiries, orders) | The product's own database, not analytics | Whether a funnel claim is even measurable |

Command shape, if the project has a GSC service-account key:

```bash
GSC_KEY=<key.json> node scripts/gsc-report.mjs --days 28
```

If there is no such script, the Search Console API `searchanalytics.query` with dimensions `query`, `page`, `date` gives the same thing. Analytics dashboards are a poor substitute — they cannot show position.

## Step 2 — Diagnose from position, not from instinct

Read the average position of the queries that already carry impressions:

- **Position 10–30, real intent queries** → the bottleneck is **page quality and authority**, not page count. Deepen templates and get links. Adding pages here dilutes.
- **Position 30+ everywhere, few impressions** → relevance or authority is missing at the root. New pages will land in the same place.
- **Position < 10 with poor CTR** → a title/description problem, the cheapest fix on the list.
- **Most pages have zero impressions** → you already have more pages than the site's authority can carry. Publishing more is the wrong direction, whatever the tactic list says.

Then check the conversion number against traffic volume. Below a few hundred clicks a month, **there is no conversion signal to read** — a funnel "fix" at that volume is unmeasurable, and saying so is more useful than shipping it. Say it plainly and move the effort to rank.

## Step 3 — Score the tactics against those numbers

Recurring verdicts, with the reasoning that transfers:

- **Repeatable keyword patterns** — yes, but only patterns your own data can fill honestly, and only where the entity count is real. `{thing} in {city}` for 400 cities where 380 have one thin row is 380 pages with no impressions.
- **Buy an aged domain** — almost always no when the user already owns the exact-match or brand domain, and always no while a free authority lever is unfinished. Name the unfinished lever.
- **Internal linking, 2–3 clicks deep** — yes, cheap, and check for *gates*: a condition like `if (isPremium)` that silently hides a section for most rows. Grep the template for conditions that are not "does this data exist".
- **Template depth over data volume** — the highest-ROI item whenever position is 10–30. See step 4.
- **Page caps and split sitemaps** — usually already fine; treat the cap as a warning against your own expansion instinct, not a task.
- **Publish the cluster at once, then ping indexing** — yes. IndexNow needs no account. For Google, submit the sitemap in Search Console and request indexing for the few highest-value URLs with URL Inspection, which has a quota. The Indexing API is only for job-posting and livestream pages.
- **Unique, hard-to-copy data** — yes, and this is usually the real gap. Audit which *commercial* attributes are missing (price, capacity, availability, hours, fees). Those are what people compare, and they are what aggregators cannot fake.
- **Feed AI rich context for original copy** — yes, with the data rule in step 5 as a hard constraint.
- **Directories, calculators, comparison tools, extra URL paths** — one good tool beats five thin paths. Reject an extra path that would duplicate an existing page.
- **Host-borrowed pages (Google Docs, Medium, LinkedIn articles, Notion) for a low-competition keyword** — reject. The host's redirect links carry no equity, the page competes with your own entity page for the same query, and third-party content on a strong host is exactly what Google's site reputation abuse policy removes. Anyone whose position on real queries is 10–30 already has the ranking page; the missing piece is authority, not a second host.
- **pSEO is traffic acquisition only** — use it as the frame for the whole plan. If the site's revenue does not come from traffic, say so early; it changes which tactics are worth anything.

## Step 4 — Template depth, concretely

The pattern that pays, in order of cost:

1. **Sibling comparison on every entity page.** Each page lists its siblings on the one attribute people compare (price, fee, size, rating), sorted, with the current entity highlighted and every row a link. One data set, N unique pages, internal linking for free, and impossible to copy without the data.
2. **Conditional sections** driven by data presence — a section that appears only when the fact exists, and says nothing when it does not. Never a placeholder, never "information not available" as body copy.
3. **Answer-first FAQ** built from real values (the actual nearest thing, the actual count), not generic questions.
4. **Empty-state pages earn their own treatment.** The pages with nothing to list are usually a third of the site. Give them a different title, description and body that promise only what the page holds — and a call to action that fills the gap.

## Step 5 — Data rules (non-negotiable)

Every fact on a programmatic page comes from the subject's own published source.

- **Source of truth is the subject's own site**, never an aggregator, never a competitor's directory, never model memory.
- Store **provenance next to the data**: `{slug, value, source_url, verbatim_quote, season/date, note}` in a committed file. If a number cannot carry a quote, it does not ship.
- **Define the field precisely and write the definition into the provenance file.** "Highest price" is ambiguous: does a named premium product count? A weekend tier? Decide, write it down, apply it uniformly, and record the exceptions you corrected by hand.
- **Absent ≠ zero ≠ unknown.** No published value means no value on the page. Never fill a gap with an estimate.
- **Loud skips.** Every row you could not fill gets a recorded reason, and the count of skipped rows appears in the run output.

### Verify harvested data independently

When agents or scrapers collect the data, their report is not evidence. Run all three checks:

```python
# 1. the value appears verbatim in the stored quote
# 2. the source host is the subject's own domain
# 3. re-fetch the source URL as markdown via Jina Reader and find the value on the page
import re, time, urllib.request

def check(row):
    slug, value, url = row
    try:
        with urllib.request.urlopen(f"https://r.jina.ai/{url}", timeout=60) as r:
            body = r.read().decode("utf-8", "ignore")
    except Exception as e:
        return ("ERR", slug, f"{type(e).__name__}: {e}")
    hit = re.search(rf"(?<![0-9]){re.escape(str(value))}(?![0-9])", body)
    return ("OK" if hit else "MISS", slug, url)

results = []
for row in rows:  # sequential: Jina Reader allows 20 requests/min without an API key
    results.append(check(row))
    time.sleep(3)
```

Two traps this catches, both seen in practice: an agent that writes plausible placeholder values when a sub-task stalls, and a verification script that is itself broken. **If verification fails on 100 % of rows, suspect the checker, not the data** — push one known-good row through it before believing the result. Prefer a direct HTTP call in Python over a shell pipeline, so failures arrive as exceptions rather than empty strings.

## Step 6 — Ship and tell the index

1. Build; confirm the page count changed as expected.
2. **Read the rendered HTML**, not just the build log — for each locale, grep the output for the new strings. A green build proves nothing about a gated section.
3. Deploy, then confirm the deployment carries the new commit SHA before testing anything against production.
4. Ping IndexNow with the changed URLs, submit the sitemap in Search Console, and request indexing for the highest-value ones with URL Inspection.

## Anti-patterns

- Page count as a goal. The metric is pages **with impressions**.
- Adding a locale or country with no measured demand, while existing pages sit at zero impressions.
- "Improving conversion" at a traffic level where conversion cannot be measured.
- Recommending a tactic because it worked for someone whose revenue model is not yours.
- A number on a page that no stored quote can defend.

## Report format

Deliver: the four numbers, a table of tactics with verdicts (adopt / already done / reject) each tied to one of those numbers, then a ranked list of next actions — and one explicit "do not do this" with the reason.

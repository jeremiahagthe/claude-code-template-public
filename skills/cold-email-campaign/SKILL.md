---
name: cold-email-campaign
description: "Runs a cold email campaign to businesses or individuals — recruiting listings, partner/link outreach, supplier or customer prospecting — with the guardrails that keep it legal, deliverable and answerable: per-campaign authorization, published-address-only sourcing, a hard daily cap enforced in code, one handwritten message per recipient, a replyable inbox that is actually read, opt-out and escalation rules. Use when asked to send, draft, schedule or scale outreach to a list, to build a prospect list for mailing, or to fix a campaign that stalled or got no replies. Not for transactional mail, newsletters to opted-in subscribers, or replying to inbound mail."
---

# Cold outreach that a person would answer

The failure mode is never "the copy was weak". It is sending to addresses nobody published, sending faster than you can answer, sending twice, or building a pipeline nothing ever runs.

## 0. Authorization gate — check before anything else

**A standing authorization to answer inbound mail is not authorization to send cold mail. A green light for one campaign is not a green light for the next.** Before drafting, confirm in the conversation that the user has approved *this* campaign: who is being written to, how many, what is being asked, and which of the user's accounts sends it — the account is decided per campaign, so if it is not stated, ask. If that approval is not present, ask for it and stop. Say what you would send, to how many, at what pace.

Never send from an address that is not the user's own, never sign with a name the user has not used, and never present the mail as coming from a person or organisation other than them.

## 1. The list

- **Only addresses the recipient published for this kind of contact**, with the URL where you found it stored on the row. A price list, a contact page, a rental listing — those are published. A pattern you guessed (`info@`, `firstname.lastname@`) is not; drop the row instead.
- Store the list as a committed file with a **stable id and a status column per row**: `id, name, email, source_url, status`. Status is the ledger — `sent1 <date>`, `sent1r <date>`, `replied <date>`, `opt-out <date>`, `customer`, `skip <reason>`.
- Rebuild the list with a merge script that **keys on id and preserves status**, so a new scraping round never resurrects someone who said no.
- Exclude, every run: opt-outs, existing customers, anyone already in a live conversation, and rows whose address was inferred rather than published.

## 2. Send path and pace — hardcode it, do not judge it

- **Drafts** go into the sending account through a mail tool that can draft but not send.
- **Sending** goes through one named path only (for example the Gmail connector's send tool). Name it in the project before the campaign starts.
- **Before any send, whatever the path:** check the ledger, enforce the daily cap below, and run the dry run first — send only in the explicit `--send` step. The connector enforces none of this on its own, so a connector send passes the same gate as a script send.

Rate limits, retry counts and daily caps are control flow, not language tasks. Put them in the sending script, not in a prompt or a habit:

- **5 per day the first week, 10 after, hard cap 15.** Weekdays, morning, one send window.
- The cap must be enforced by the script reading the ledger, and it must **count reminders too**. A reminder written as `sent1r 2026-09-04` does not match a naive prefix filter for `sent1 ` — a real bug, and the symptom is a quiet cap overrun. Test the counter against a ledger containing both.
- A slow pace is the point: it is what makes a real reply answerable the same day, and it is what keeps the sending domain healthy.

## 3. One message per recipient, written by hand

Each mail states, in the user's own voice and in plain text:

1. Who is writing and what the site/company is, in one sentence.
2. **Where you found them** — name the page. This is the sentence that separates you from spam.
3. **One real question** whose answer you actually need and cannot look up.
4. What you will do with the answer.
5. A one-line opt-out: say you will not write again if they are not interested.

Rules that matter more than the wording:

- **No bait openers.** "Is this the right address for questions about X?" to get a reply and then pitch is a two-step trick; do not use it even when it is proposed.
- No merge-field padding that pretends at familiarity. Personalisation is the real detail you looked up, not `{{FirstName}}`.
- Plain text, no tracking pixels, no shortened links.
- Write in the recipient's language when their own site is in it.
- If the ask involves money, contracts or anything you cannot honour unilaterally, it is not a cold-mail subject.

## 4. Replies must land somewhere you read

- **Reply-To routes to an address that becomes a queryable row**, tagged with the recipient's id — e.g. `o-<id>@inbox.example.com` into an inbound-mail table via a webhook. Check replies across every account the campaign sends from.
- **Check the forwarding gaps.** People answer the address in your signature, not your Reply-To; they answer from a different address than the one you wrote to. Both must reach the same queue. An empty queue is not proof that nobody replied.
- Beware testing your own pipeline with your own domain: send-as aliases and loop-protection filters will drop your test for the right reasons and teach you nothing. **Test from an address outside the sending domain.**

## 5. Follow-up and stopping

- No reply in 7 days → **one** short reminder. Then stop, permanently.
- A "no", however phrased → `opt-out <date>`, never another mail, and no attempt to re-qualify.
- A reply of any kind → the row leaves the campaign and becomes a conversation.
- Never a second cold mail to a non-responder beyond that single reminder.

## 6. Escalate instead of answering

Send to the user first, and wait, when a reply involves: money, invoicing, commissions or any paid deal · legal, GDPR, deletion demands, complaints or threats · press, partnerships or anything that commits the organisation · two parties claiming the same thing · a request to remove or change a listing from someone whose ownership is unverified · any answer that would state a policy you do not have. One message: what came in verbatim, your reading, your recommendation, and what you will do if no answer arrives.

## 7. Schedule it, or it will not happen

The most common cause of a stalled campaign is not the copy — **nothing was scheduled to run it**. A batch that goes out only when someone remembers goes out far less often than planned, and the ledger still looks fine.

- Put the run on a real schedule, and have it report **what it did not do and why**, because silent skipping is the failure that repeats.
- If the scheduler cannot hold secrets (many cannot, and some accept the field then drop it), split the work: the scheduled job **writes** the day's drafts and commits them; a session with the credentials **sends**. Verify the scheduler actually stored what you gave it by reading the config back.
- Check expiry: session-scoped schedules die in days, which is fatal for a weekly cadence.

## 8. Run checklist

```
[ ] this campaign, and the account that sends it, approved in this conversation
[ ] every address has a source_url; guessed addresses dropped
[ ] opt-outs and existing relationships excluded
[ ] drafts written per recipient, each naming where I found them and asking one real question
[ ] dry run first — send only in the explicit --send step, script or connector alike
[ ] daily cap counted from the ledger, reminders included
[ ] Reply-To routes into the queue and the queue is readable
[ ] ledger updated in the same run, then committed
[ ] report: sent / skipped with reasons / due reminders left undone
```

Report faithfully: "8 sent, 2 skipped (no published address), 3 reminders due tomorrow" — never "done".

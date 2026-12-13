---
name: stripe-dispute-evidence
description: The non-obvious traps in Stripe dispute handling — file-ID-only evidence fields, the free receipt PDF, one-shot evidence submission, size limits, and conceding versus refunding. Use when handling Stripe chargebacks, disputes or inquiries, submitting evidence via the disputes API, implementing charge.dispute.* or radar.early_fraud_warning.* webhooks, or debugging evidence that doesn't show up on the dispute.
---

# Stripe Dispute Evidence

## Overview

The Stripe Disputes API has traps that cost you the dispute without an obvious error: text sent where a file is expected, evidence submitted before it was complete, numbers read from a stale local DB. This skill documents the traps standard webhook hygiene won't catch.

Standard practices (ack webhooks fast, dedup on `event.id`, backfill existing disputes via `disputes.list`, subscribe to `updated` + `closed`) are assumed knowledge and not repeated here.

After every `disputes.update`, read `dispute.evidence` back from the response and check that each field you set holds what you meant to send. Fix and re-stage (`submit: false`) until it does.

## The Six Gotchas

### 1. Nine evidence fields take file IDs, not text

| Type | Fields |
|------|--------|
| **File ID (`file_xxx`) only** | `receipt`, `service_documentation`, `cancellation_policy`, `refund_policy`, `customer_communication`, `customer_signature`, `shipping_documentation`, `duplicate_charge_documentation`, `uncategorized_file` |
| **Text (string)** | `product_description`, `customer_name`, `customer_email_address`, `customer_purchase_ip`, `access_activity_log`, `billing_address`, `service_date`, `shipping_address`, `shipping_carrier`, `shipping_date`, `shipping_tracking_number`, `duplicate_charge_explanation`, `duplicate_charge_id`, `refund_policy_disclosure`, `cancellation_policy_disclosure`, `refund_refusal_explanation`, `cancellation_rebuttal`, `uncategorized_text` |

Upload files via `files.create({ purpose: 'dispute_evidence', file: { data: fs.readFileSync(path), name: 'receipt.pdf', type: 'application/pdf' } })` (stripe-node), pass the returned `file.id`. The policy text, a URL or a base64 blob in a file field is not evidence.

**Watch the `_disclosure` vs non-`_disclosure` split**: `refund_policy` is a file (the actual policy PDF); `refund_policy_disclosure` is text describing *when and where* the policy was shown to the customer. Same for `cancellation_policy` / `cancellation_policy_disclosure`. Putting the description in the file field is the most common way to send "comprehensive" evidence the bank never sees.

Two nested objects exist for programs, not general evidence: `enhanced_evidence` (Visa Compelling Evidence 3.0, Visa and Mastercard compliance — only when `dispute.enhanced_eligibility_types` lists them) and `appeal`.

### 2. The receipt PDF is free — don't generate your own

`invoice.invoice_pdf` links to a ready-made PDF (null until the invoice is finalized). Download it, upload via `files.create`, pass the ID as `evidence.receipt`.

On API version `2025-03-31.basil` and later, Charge has no `invoice` field — find the invoice with `invoicePayments.list({ payment: { type: 'payment_intent', payment_intent: dispute.payment_intent } })` and read `data[0].invoice`.

Do NOT pass `charge.receipt_url` — that's a hosted HTML page, not a file ID.

### 3. Stripe API is the source of truth, not your local DB

At evidence-submission time, your local columns may be wrong:

- **Plan/tier**: typically cleared on cancellation. Read it from `subscriptions.list({ customer, status: 'all' })` — the default excludes canceled subscriptions, which is exactly the case here, and `customer.subscriptions` holds only current ones and only when expanded.
- **Total paid**: often null or stale. Sum `charges.list({ customer, limit: 100 })` with pagination, filtering to `status === 'succeeded'` minus `amount_refunded`.

Fall back to local DB only if the Stripe call fails, and log that you did.

### 4. Size limits — resize aggressively

- Each `dispute_evidence` file: PDF, JPEG or PNG, at most 5 MB.
- All files together: at most 4.5 MB and under 50 pages; some acquirers allow fewer (Mastercard: 19 pages). When a page limit applies, `disputes.update` returns an error whose message gives the limit and the page breakdown — shorten and retry.
- Text: most long-text fields (`product_description`, `access_activity_log`, `uncategorized_text`, the `_disclosure`, `_rebuttal` and `_explanation` fields) cap at 20,000 characters; all text fields together at 150,000. Truncate long `access_activity_log` entries.

Embedding product screenshots in a `service_documentation` PDF? Resize to ~500 px wide at JPEG quality 75 *before* embedding — a handful of full-res photos blows the combined limit.

### 5. `submit: true` is one-shot and the default

`disputes.update` submits evidence to the bank immediately unless you pass `submit: false`. You can submit only once; afterwards you can't edit the response or add files. Safer pattern:

1. On `charge.dispute.created`: build evidence, save with `submit: false` (staged — visible in the API and Dashboard).
2. Cron job runs ~24 h before `dispute.evidence_details.due_by`, re-fetches fresh data, and submits with `submit: true`.
3. Humans can intervene in the window between.

This also lets you collect more usage data (extra days of activity log) before the deadline. If Smart Disputes auto-respond is on for the account, Stripe sends its own packet at the deadline unless you've already responded — so a cron run that fails must alert, not just log.

### 6. Don't fight disputes you'll lose — concede them, and refund before they start

When the customer's claim is true, some dispute reasons are near-unwinnable:

- `credit_not_processed` — you promised a refund or credit and didn't issue it
- `duplicate` — same charge twice
- Most `fraudulent` cases where you don't have strong identity proof (for Visa, check `enhanced_eligibility_types` for `visa_compelling_evidence_3` first — evidence of two prior undisputed payments from the same customer can overturn it)

For these, concede with `disputes.close` instead of building evidence — the dispute becomes `lost`, irreversibly. Don't reach for `refunds.create`: a refund on a disputed charge fails with `charge_disputed`. Fighting doesn't change your dispute count either — monitoring programs ignore outcomes and refunds.

**Refund-first is for the stages before a dispute exists:**

- **Inquiries** (`warning_needs_response`) — explaining the payment or a full refund can close the inquiry before it becomes a dispute (a partial refund doesn't), and an unescalated inquiry doesn't count toward monitoring programs. Answer them: an ignored inquiry can escalate into a dispute you can't respond to.
- **Early fraud warnings.** Subscribe to `radar.early_fraud_warning.created`. These come from the card issuer (Visa, Mastercard, JCB) before any dispute; refunding then can head off the fraud dispute. The warning itself still counts toward Visa's VAMP, and a dispute filed after a refund still counts toward monitoring programs. Most integrations miss this event.

## Red Flags — STOP and Fix

| About to... | Fix |
|-------------|-----|
| Pass text to any field in the file-ID table above | Upload via `files.create({ purpose: 'dispute_evidence' })`, pass the `file.id` |
| Pass the text of your refund policy as `evidence.refund_policy` | That's a file field. Upload a PDF. Put the *disclosure* text in `refund_policy_disclosure` |
| Pass `charge.receipt_url` as `evidence.receipt` | Use `invoice.invoice_pdf` → download → `files.create` → `file.id` |
| Assume an update worked because it returned 200 | Read `dispute.evidence` back and check every field you set |
| Read plan/total from your own DB for evidence | Pull from Stripe subscriptions + charges APIs at submission time |
| Embed full-res images in the evidence PDF | Resize to ~500 px wide / JPEG q75 first; keep all files under 4.5 MB combined |
| Call `disputes.update` in a webhook handler without `submit: false` (it submits by default) | Save as draft with `submit: false`, submit via cron near `evidence_details.due_by` |
| Auto-fight every dispute reason | Skip `credit_not_processed` / `duplicate` / weak `fraudulent`; concede with `disputes.close` (a refund fails with `charge_disputed`) |
| Ignore `radar.early_fraud_warning.created` | Subscribe; refund payments you wouldn't contest before they become fraud disputes |

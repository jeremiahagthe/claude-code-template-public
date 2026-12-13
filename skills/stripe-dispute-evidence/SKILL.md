---
name: stripe-dispute-evidence
description: The non-obvious traps in Stripe dispute handling — file-ID-only evidence fields, the free receipt PDF, one-shot evidence submission, and conceding versus refunding. Use when handling Stripe chargebacks or disputes, submitting evidence via the disputes API, implementing charge.dispute.* webhooks, or debugging why submitted evidence silently fails to populate
---

# Stripe Dispute Evidence

## Overview

The Stripe Disputes API has several non-obvious traps that cause silent failures or stale data. A malformed `evidence` payload is often accepted without error — fields just stay empty. This skill documents the traps standard webhook hygiene won't catch.

Standard practices (ack webhooks fast, dedup on `event.id`, backfill existing disputes via `disputes.list`, subscribe to `updated` + `closed`) are assumed knowledge and not repeated here.

## The Six Gotchas

### 1. Nine evidence fields require file IDs, not strings

Stripe rejects or silently ignores strings passed to these fields — payload "succeeds" but field stays blank:

| Type | Fields |
|------|--------|
| **File ID (`file_xxx`) only** | `receipt`, `service_documentation`, `cancellation_policy`, `refund_policy`, `customer_communication`, `customer_signature`, `shipping_documentation`, `duplicate_charge_documentation`, `uncategorized_file` |
| **Text (string)** | `product_description`, `customer_name`, `customer_email_address`, `customer_purchase_ip`, `access_activity_log`, `billing_address`, `service_date`, `refund_policy_disclosure`, `cancellation_policy_disclosure`, `refund_refusal_explanation`, `cancellation_rebuttal`, `uncategorized_text` |

Upload files via `files.create({ purpose: 'dispute_evidence', file: fs.createReadStream(path) })`, pass the returned `file.id`.

**Watch the `_disclosure` vs non-`_disclosure` split**: `refund_policy` is a file (the actual policy PDF); `refund_policy_disclosure` is a text string describing *when and where* the policy was shown to the customer. Same for `cancellation_policy` / `cancellation_policy_disclosure`. Passing the description text to the file field is the single most common way to submit "comprehensive" evidence that Stripe discards.

### 2. The receipt PDF is free — don't generate your own

`invoices.retrieve(charge.invoice).invoice_pdf` returns a signed URL to a ready-made PDF. Download it, upload via `files.create`, pass the ID as `evidence.receipt`.

On API version `2025-03-31.basil` and later, Charge has no `invoice` field — find the invoice by listing `invoice_payments` filtered by the payment.

Do NOT pass `charge.receipt_url` — that's a hosted HTML page, not a PDF, and it is not a valid file field input.

### 3. Stripe API is the source of truth, not your local DB

At evidence-submission time, your local columns may be wrong:

- **Plan/tier**: typically cleared on cancellation. Read `customer.subscriptions` (or `subscriptions.list({ customer })`) from Stripe.
- **Total paid**: often null or stale. Sum `charges.list({ customer, limit: 100 })` with pagination, filtering to `status === 'succeeded'` minus `amount_refunded`.

Fall back to local DB only if the Stripe call fails.

### 4. File uploads have a 5 MB limit — resize aggressively

Embedding product screenshots in a `service_documentation` PDF? Resize to ~500 px wide at JPEG quality 75 *before* embedding. A handful of full-res photos blows the limit and Stripe rejects the upload with a generic error.

Text fields also have byte limits (~150 KB per field, ~500 KB total payload). Truncate long `access_activity_log` entries.

### 5. `submit: true` is one-shot and destructive

It is also the default: `disputes.update` submits evidence to the bank immediately unless you pass `submit: false`. Once submitted, evidence is final — `disputes.update` will reject further changes. Safer pattern:

1. On `charge.dispute.created`: build evidence, save with `submit: false` (draft).
2. Cron job runs ~24 h before `dispute.evidence_details.due_by`, re-fetches fresh data, and submits.
3. Humans can intervene in the window between.

This also lets you collect more usage data (extra days of activity log) before the deadline.

### 6. Don't fight disputes you'll lose — concede them, and refund before they start

Some dispute reasons are near-unwinnable and count against your dispute ratio whether you fight or not:

- `credit_not_processed` — lost credit for a promised refund
- `duplicate` — same charge twice
- Most `fraudulent` cases where you don't have strong identity proof

For these, concede with `disputes.close` instead of building evidence — the dispute becomes `lost`, irreversibly. Don't reach for `refunds.create`: a refund on a disputed charge fails with `charge_disputed`, and nothing changes the count — monitoring programs count every dispute, won, lost or refunded.

**Refund-first is for the stages before a dispute exists:**

- **Inquiries** (`warning_needs_response`) — a full refund resolves the inquiry without a dispute fee, and an inquiry that never escalates doesn't count toward monitoring programs.
- **Early fraud warnings.** Subscribe to `radar.early_fraud_warning.created`. When Radar detects likely fraud *before* the cardholder disputes, a proactive refund prevents the dispute (Visa's VAMP still counts the warning itself). This is the highest-leverage event in the dispute lifecycle and most integrations miss it.

## Red Flags — STOP and Fix

| About to... | Fix |
|-------------|-----|
| Pass a string to any field in the file-ID table above | Upload via `files.create({ purpose: 'dispute_evidence' })`, pass the `file.id` |
| Pass the text of your refund policy as `evidence.refund_policy` | That's a file field. Upload a PDF. Put the *disclosure* text in `refund_policy_disclosure` |
| Pass `charge.receipt_url` as `evidence.receipt` | Use `invoice.invoice_pdf` → download → `files.create` → `file.id` |
| Read plan/total from your own DB for evidence | Pull from Stripe subscriptions + charges APIs at submission time |
| Embed full-res images in the evidence PDF | Resize to ~500 px wide / JPEG q75 first |
| Call `disputes.update` in a webhook handler without `submit: false` (it submits by default) | Save as draft with `submit: false`, submit via cron near `evidence_details.due_by` |
| Auto-fight every dispute reason | Skip `credit_not_processed` / `duplicate` / weak `fraudulent`; concede with `disputes.close` (a refund fails with `charge_disputed`) |
| Ignore `radar.early_fraud_warning.created` | Subscribe and refund proactively to prevent the dispute |

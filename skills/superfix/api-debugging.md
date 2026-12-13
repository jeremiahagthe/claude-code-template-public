# API & Integration Debugging Reference

## Table of Contents
1. [HTTP Error Triage](#http-error-triage)
2. [Authentication Debugging](#authentication-debugging)
3. [Rate Limiting](#rate-limiting)
4. [Webhook Debugging](#webhook-debugging)
5. [Payload & Data Mismatch](#payload--data-mismatch)
6. [Timeout Chains](#timeout-chains)
7. [Third-Party API Patterns](#third-party-api-patterns)

---

## HTTP Error Triage

When an API returns an error, the status code tells you WHERE to look:

### Client Errors (4xx) — Your Request is Wrong

| Code | Meaning | Likely Cause | First Action |
|------|---------|-------------|--------------|
| **400** | Bad Request | Malformed JSON, missing required field, wrong data type | Compare your payload against API docs field by field |
| **401** | Unauthorized | Token expired, wrong API key, missing auth header | Check: is the token fresh? Is the header format correct? (`Bearer` vs `Basic`) |
| **403** | Forbidden | Valid auth but insufficient permissions/scope | Check API key scopes, user role, IP allowlist |
| **404** | Not Found | Wrong URL, resource deleted, wrong ID format | Verify URL path, check if resource exists, check ID format (UUID vs integer) |
| **405** | Method Not Allowed | GET instead of POST, etc. | Check HTTP method matches API docs |
| **409** | Conflict | Duplicate entry, version conflict | Check if resource already exists, check ETags |
| **422** | Unprocessable Entity | Valid JSON but semantic errors | Read response body — usually lists which fields failed validation |
| **429** | Too Many Requests | Rate limit hit | Read `Retry-After` header, implement exponential backoff |

### Server Errors (5xx) — Their Problem (Usually)

| Code | Meaning | Your Action |
|------|---------|-------------|
| **500** | Internal Server Error | Retry once. If persistent, check if YOUR payload triggers it (bad input that crashes their server) |
| **502** | Bad Gateway | Their upstream is down. Wait and retry with backoff |
| **503** | Service Unavailable | Server overloaded or in maintenance. Check their status page |
| **504** | Gateway Timeout | Your request may be too large/complex. Try smaller payload/pagination |

### The Golden Rule

**Always read the response body.** Status codes tell you the category — the body tells you the specifics. Most APIs return a JSON body with `error`, `message`, or `detail` fields that contain the actual problem.

```javascript
// Don't just check status — read the body
const response = await fetch(url, options);
if (!response.ok) {
  const body = await response.json().catch(() => response.text());
  console.error(`${response.status}: ${JSON.stringify(body)}`);
  // The body usually tells you EXACTLY what's wrong
}
```

---

## Authentication Debugging

### Token Lifecycle Problems

Most auth bugs follow this pattern:

```
Token obtained → Works initially → Breaks after X time → Silent failure
```

**Debugging checklist:**
1. When was the token created? When does it expire?
2. Is there a refresh mechanism? Is it actually running?
3. Check: are you using the access token where a refresh token is needed (or vice versa)?
4. Is the token being stored/retrieved correctly? (Check for encoding issues, whitespace)

### Common Auth Patterns and Their Failure Modes

**API Key (header or query param):**
```
Failure: Key rotated but old key still in env/config
Fix:    Check env var value matches current key in provider dashboard
```

**Bearer Token (OAuth2):**
```
Failure: Token expired, refresh token also expired, or refresh endpoint changed
Debug:  Decode JWT at jwt.io — check `exp` claim against current time
Fix:    Implement proper token refresh BEFORE expiry (not after 401)
```

**Webhook Signatures (HMAC):**
```
Failure: Signature verification fails despite correct secret
Debug:  Check: raw body vs parsed body (JSON.parse can change field order)
        Check: encoding (UTF-8 vs Latin-1)
        Check: HMAC algorithm (SHA256 vs SHA1)
Fix:    Always compute HMAC on the RAW request body, not parsed JSON
```

### Debug Flow for Auth Failures

```
1. Is the auth header/param actually being sent? (Check with curl or network tab)
2. Is the value correct? (Print first 8 chars + last 4 to verify without leaking)
3. Is it expired? (Decode JWT, check API key dashboard)
4. Is the format correct? ("Bearer " with space? "Basic " base64-encoded?)
5. Is it going to the right environment? (Prod key to staging endpoint?)
```

---

## Rate Limiting

### Detection
- HTTP 429 response
- `Retry-After` header (seconds or HTTP-date)
- `X-RateLimit-Remaining: 0` header
- Sudden burst of failures after period of success

### Implementation Pattern
```javascript
async function apiCallWithBackoff(fn, maxRetries = 3) {
  for (let attempt = 0; attempt < maxRetries; attempt++) {
    try {
      return await fn();
    } catch (error) {
      if (error.status === 429) {
        const retryAfter = error.headers?.['retry-after'] || Math.pow(2, attempt);
        console.error(`Rate limited. Waiting ${retryAfter}s (attempt ${attempt + 1})`);
        await new Promise(r => setTimeout(r, retryAfter * 1000));
        continue;
      }
      throw error; // Non-rate-limit error — don't retry
    }
  }
  throw new Error('Max retries exceeded due to rate limiting');
}
```

### Common Rate Limit Patterns
- **Per-minute limits**: Space requests with delays
- **Per-day limits**: Track usage, stop before hitting limit
- **Concurrent request limits**: Use a queue/semaphore
- **Burst then throttle**: Initial burst allowed, then throttled

### Debugging Rate Limits
```
1. What are the documented limits? (Check API docs, pricing page)
2. Are you hitting them? (Log X-RateLimit-* headers on every response)
3. Are multiple processes/instances sharing the same API key?
4. Is a loop making requests without delay?
5. Are retries making it worse? (Retry storms)
```

---

## Webhook Debugging

Webhooks are the hardest integration to debug because they're fire-and-forget.

### The Webhook Debugging Stack

```
1. Is the webhook actually being sent? (Check provider's webhook logs/dashboard)
2. Is your endpoint reachable? (Test with curl from outside your network)
3. Is your endpoint returning 200? (Webhooks retry on non-2xx)
4. Is the payload what you expect? (Log the raw body before parsing)
5. Is your handler processing correctly? (Add try/catch with logging)
6. Is your handler fast enough? (Most providers timeout at 5-30 seconds)
```

### Common Webhook Failures

**"Not receiving webhooks":**
```
Check:  Is the URL registered correctly? (https, not http)
Check:  Is the endpoint publicly accessible? (Not localhost)
Check:  Is there a firewall/cloudflare blocking the provider's IPs?
Check:  Did the provider disable your webhook after too many failures?
```

**"Receiving but not processing":**
```
Check:  Is the Content-Type what your parser expects?
Check:  Are you reading the raw body for signature verification?
Check:  Is your handler throwing silently? (Add explicit error logging)
Check:  Is there a queue/worker that's down?
```

**"Processing but data is wrong":**
```
Check:  Log the EXACT raw payload received
Check:  Did the provider change their payload format? (API version change)
Check:  Are you handling all event types? (created vs updated vs deleted)
Check:  Is there a race condition? (Webhook arrives before your DB write completes)
```

### Webhook Testing Tools
- **webhook.site**: Free endpoint that logs all incoming requests
- **ngrok**: Tunnel localhost to a public URL for testing
- **Provider replay**: Most services let you replay failed webhook deliveries
- **Request logging**: Always log the raw body in development

---

## Payload & Data Mismatch

The #1 integration bug: you're sending data in a format the API doesn't expect.

### Debugging Data Mismatches

```
1. Capture the EXACT request you're sending (headers + body)
2. Compare field-by-field against API documentation
3. Check types:  string "123" vs number 123
4. Check format: ISO date vs Unix timestamp vs "MM/DD/YYYY"
5. Check nesting: {user: {name: "x"}} vs {user_name: "x"}
6. Check arrays:  [1,2,3] vs "1,2,3" vs {items: [1,2,3]}
7. Check encoding: UTF-8 vs URL-encoded vs base64
8. Check nulls:   null vs "" vs undefined vs missing field
```

### Type Coercion Traps
```javascript
// These are NOT the same to most APIs:
"123"     // string
123       // number
true      // boolean
"true"    // string

// Date formats that break APIs:
"2024-01-15"                    // Date only (ISO)
"2024-01-15T10:30:00Z"         // DateTime with UTC
"2024-01-15T10:30:00+02:00"    // DateTime with timezone
1705312200                      // Unix timestamp (seconds)
1705312200000                   // Unix timestamp (milliseconds!)
```

---

## Timeout Chains

When a request times out, the root cause is often 2-3 layers deep.

### Tracing Timeout Chains

```
Client (30s timeout) → API Gateway (15s timeout) → Service (10s timeout) → Database (5s timeout)

If the DB query takes 6 seconds:
  DB times out at 5s → Service gets error at 5s → Gateway gets error at 5s → Client sees "timeout" at 5s

But the client's error says "request timed out" with no mention of the DB.
```

**Debug approach:**
```
1. Add timing logs at EVERY layer boundary
2. Identify which layer is actually slow
3. Fix the slow layer — don't just increase timeouts

console.time('db-query');
const result = await db.query(sql);
console.timeEnd('db-query');
// Output: db-query: 4823ms ← Found it
```

---

## Third-Party API Patterns

### OpenAI API
```
Common issues:
- 429: Rate limit → Use exponential backoff, check tier limits
- 400 "context_length_exceeded" → Reduce input tokens or use larger model
- 500: Transient → Retry with backoff
- Streaming breaks mid-response → Implement reconnection logic
- model parameter wrong → Check exact model name string
```

### Supabase
```
Common issues:
- RLS blocking queries → Check policies, check auth.uid() in RLS
- PostgREST errors → Check column names, operators (.eq., .ilike.)
- Realtime not firing → Check publication, table RLS for SELECT
- Storage 403 → Check bucket policy, file path format
- Edge Functions timeout / 504 → Check the request idle timeout, wall-clock and CPU-time limits
  (supabase.com/docs/guides/functions/limits); optimize or move work to background tasks
```

### Social Media APIs
```
Common patterns:
- Token scopes: each endpoint needs specific permissions
- Sandbox/test mode: limited data, different behavior
- Pagination: cursor vs offset, and cursors expire
- Webhooks: signature verification required, IP allowlisting
- Rate limits: often per-endpoint, not just global
```

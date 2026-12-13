# Workflow Automation Debugging Reference

## Table of Contents
1. [Universal Workflow Debugging Method](#universal-workflow-debugging-method)
2. [n8n Specific Patterns](#n8n-specific-patterns)
3. [Data Flow Debugging](#data-flow-debugging)
4. [Expression & Code Node Errors](#expression--code-node-errors)
5. [Trigger & Webhook Issues](#trigger--webhook-issues)
6. [Timing & Execution Issues](#timing--execution-issues)
7. [Common n8n Error Patterns](#common-n8n-error-patterns)

---

## Universal Workflow Debugging Method

Workflow automations fail at **nodes** and **connections between nodes**.
The technique is always the same:

### The Node-by-Node Trace

```
1. Find the FAILING NODE (the one with the red X or error)
2. Check that node's INPUT data — is it what you expected?
3. If input is wrong → the problem is UPSTREAM. Go to the previous node.
4. If input is correct → the problem is THIS NODE's configuration.
5. Repeat until you find where data first goes wrong.
```

**This is the #1 technique. Every workflow bug resolves by tracing data node-by-node.**

### The Three Questions for Every Failed Node

```
1. WHAT data came in?     → Check node input panel
2. WHAT did you expect?   → Compare against your design
3. WHERE is the mismatch? → Field name? Type? Missing? Extra?
```

---

## n8n Specific Patterns

### Architecture Awareness

n8n processes data as **items** (array of objects). Every node receives items and outputs items.
Most bugs come from misunderstanding how items flow.

```
Key concepts:
- Each node gets an array of items
- Each item is a JSON object with fields
- Nodes process items independently (unless batching)
- "No items" means the array is empty — downstream nodes may not execute
- Binary data (files) is attached to items, not separate
```

### n8n Execution Debugging Steps

```
1. Open the failed execution in the execution log
2. Click each node to see its input/output
3. Find the FIRST node where output doesn't match expectations
4. That's your problem node — investigate its configuration
5. Check the node's settings, credentials, and expressions
```

### Node Configuration Checklist

When a node fails, verify:
```
- [ ] Credentials: Are they valid? Test in the credential editor
- [ ] Resource & Operation: Is the right action selected?
- [ ] Field Mapping: Are field names exact? (case-sensitive!)
- [ ] Expressions: Do they resolve to the expected values?
- [ ] Options/Settings: Pagination enabled? Batch size? Continue on fail?
- [ ] Input data: Is the structure what the node expects?
```

---

## Data Flow Debugging

### Data Shape Mismatches (The #1 n8n Bug)

**Symptom:** Node fails with "Cannot read property 'X' of undefined"

**Root cause:** The data shape from the previous node doesn't match what this node expects.

**Debug approach:**
```
Previous node outputs:          This node expects:
{                               {
  "data": {                       "name": "John",
    "results": [{                 "email": "john@x.com"
      "name": "John",          }
      "email": "john@x.com"
    }]
  }
}

The data is nested under data.results[0] but the node expects it flat.
```

**Fix:** Add a Set node or Code node to reshape the data between nodes.

### Empty Data / No Items

**Symptom:** Downstream nodes don't execute at all

**Causes:**
```
1. Filter/IF node filtered out all items → Check the condition logic
2. HTTP Request returned empty array → Check the API query/filters
3. Previous node errored silently → Check "Continue on Fail" settings
4. Split in Batches consumed all items → Check batch configuration
5. Merge node waiting for both inputs → One branch has no data
```

**Debug:** Check the item count at each node's output. Where does it drop to 0?

### Item Count Multiplication/Reduction

**Symptom:** You expected 1 item, got 100 (or vice versa)

```
Multiplying:
- Split Out node exploding arrays into individual items
- Loop/SplitInBatches creating items per batch
- HTTP Request inside a loop sending per item

Reducing:
- Aggregate/Summarize merging items into one
- Code node returning single item instead of array
- Limit node capping output
```

### Data Type Mismatches

```
Common traps in n8n:
- Number as string:  "123" vs 123 → Use .toNumber() or parseInt()
- Boolean as string: "true" vs true → Use === "true" for string comparison
- Date formats:      ISO vs Unix vs display → Use DateTime functions
- Null vs undefined: Check with {{ $json.field === undefined }}
- Array vs object:   API returns object when you expect array (single result)
- Nested access:     $json.data.items vs $json["data"]["items"]
```

---

## Expression & Code Node Errors

### n8n Expression Debugging

**Common expression errors:**

```
ERROR: "Cannot read properties of undefined (reading 'X')"
CAUSE: Accessing a field that doesn't exist on the current item
FIX:   Check the exact field path. Use optional chaining: {{ $json.data?.field }}

ERROR: "Expression evaluation error"
CAUSE: Syntax error in expression
FIX:   Check brackets, quotes, method names. Test with simple value first.

ERROR: "ReferenceError: X is not defined"
CAUSE: Using a variable that doesn't exist in expression context
FIX:   In expressions, data is accessed via $json, $node, $input, etc.
       Plain variable names don't work.
```

**Expression debugging technique:**
```
1. Start with the simplest possible expression: {{ $json }}
2. View the output — confirm you see the full data
3. Add one level: {{ $json.fieldName }}
4. Keep adding levels until it breaks
5. The level where it breaks = the missing/wrong field
```

### Code Node (JavaScript) Common Errors

```javascript
// Return format: the Code node adds the `json` key and the array wrapper if
// they're missing (n8n 0.166.0+), so both of these work:
return { name: "test" };
return [{ json: { name: "test" } }];
// Custom nodes you build yourself must still return [{ json: ... }].

// ERROR: Accessing input items wrong
// ❌ Wrong:
const data = $input.all().data;
// ✅ Correct:
const data = $input.first().json;
// Or for all items:
const allData = $input.all().map(item => item.json);

// ERROR: Async operations not awaited
// ❌ Wrong:
const response = fetch(url);
// ✅ Correct:
const response = await fetch(url);

// ERROR: Not handling errors
// ❌ Wrong:
const result = JSON.parse(someString);
// ✅ Correct:
try {
  const result = JSON.parse(someString);
} catch (e) {
  return [{ json: { error: `JSON parse failed: ${e.message}`, input: someString } }];
}
```

### Code Node Data Access Reference

```javascript
// Access input from the current node
const items = $input.all();          // All items
const firstItem = $input.first();    // First item
const itemData = $input.first().json; // First item's JSON data

// Access output from a specific node
const nodeData = $('NodeName').all();
const firstFromNode = $('NodeName').first().json;

// Access workflow variables
const varValue = $vars.myVariable;

// Access environment variables
const envValue = $env.MY_ENV_VAR;

// Access execution metadata
const executionId = $execution.id;
const workflowId = $workflow.id;

// Binary data
const binaryData = $input.first().binary.data; // Binary attachment (key is often 'data')
```

---

## Trigger & Webhook Issues

### Webhook Triggers Not Firing

```
Debug steps:
1. Is the webhook registered? → Check n8n's webhook URL in the node settings
2. Is the workflow ACTIVE? → Inactive workflows don't listen for webhooks
3. Is the URL correct? → Test mode uses different URL than production mode
4. Is n8n accessible? → Can external services reach your n8n instance?
5. Is the HTTP method correct? → POST vs GET
6. Is there authentication? → Check if the webhook node requires auth headers
```

**Key n8n webhook gotcha:**
```
TEST mode URL:    https://your-n8n.com/webhook-test/path
PRODUCTION URL:   https://your-n8n.com/webhook/path

Test mode only works when you click "Listen for Test Event".
Production mode only works when the workflow is ACTIVE.
These are DIFFERENT URLs. Don't mix them up.
```

### Cron/Schedule Triggers

```
Common issues:
- Timezone mismatch → n8n server timezone vs your timezone
- "Every 5 minutes" doesn't start when you think → Check actual next execution
- Missed executions after restart → n8n doesn't backfill missed crons
- Multiple instances → Each n8n instance runs its own cron (duplicates!)
```

### Polling Triggers

```
Common issues:
- Duplicate processing → Polling re-fetches seen items if dedup fails
- API rate limits → Polling interval too aggressive
- "No new items" forever → Check API filters, date range, permissions
```

---

## Timing & Execution Issues

### Execution Timeout

```
Symptom: Workflow stops mid-execution or node hangs
Causes:
1. HTTP Request to slow API without timeout setting
2. Loop processing too many items
3. Code node in infinite loop
4. Waiting for webhook response that never comes

Fix:
- Set an explicit Timeout option (milliseconds) on HTTP Request nodes
- Add pagination/batching for large datasets
- Add loop guards in Code nodes
- Set workflow execution timeout in n8n settings
```

### Race Conditions

```
Symptom: Works sometimes, fails sometimes — especially with parallel branches
Causes:
1. Two branches writing to same resource simultaneously
2. Webhook arrives before the triggering action completes
3. Database write not committed before the read

Fix:
- Add Wait nodes between dependent operations
- Use Merge nodes to synchronize parallel branches
- Add retry logic with delay for eventual consistency
```

---

## Common n8n Error Patterns

| Error | Likely Cause | Fix |
|-------|-------------|-----|
| `NodeOperationError: The resource you are requesting could not be found` | Wrong ID, deleted resource, wrong API endpoint | Verify the resource exists, check ID format |
| `ERROR: ECONNREFUSED` | Target service is down or wrong URL | Check service is running, verify URL/port |
| `ERROR: 401 Unauthorized` | Credentials expired or wrong | Re-authenticate in credential editor |
| `ERROR: Request failed with status code 429` | Rate limit hit | Add delay between items, reduce batch size |
| `NodeOperationError: The property "X" does not exist` | Field name mismatch in node config | Check exact field name in input data |
| `Expression evaluation error` | Broken expression syntax | Simplify expression, test piece by piece |
| `ERROR: Unexpected token in JSON` | Received HTML/text instead of JSON | Check URL (hitting login page?), check Content-Type |
| `ERROR: self signed certificate` | SSL certificate issue | Enable "Ignore SSL Issues" in HTTP node, or fix the cert |
| `Execution timed out` | Long-running operation | Add timeout settings, paginate, optimize queries |
| Binary data errors | File too large, wrong format, missing binary | Check file size limits, verify binary key name |

# Performance Debugging Reference

## Table of Contents
1. [Performance Debugging Method](#performance-debugging-method)
2. [Identifying the Bottleneck](#identifying-the-bottleneck)
3. [Database Performance](#database-performance)
4. [Network & API Performance](#network--api-performance)
5. [Memory Issues](#memory-issues)
6. [Frontend Performance](#frontend-performance)
7. [Profiling Techniques](#profiling-techniques)

---

## Performance Debugging Method

Performance bugs are different from logic bugs. The system works — it's just slow.

### The Golden Rule

**Measure first. Optimize second. Never guess.**

```
1. Define "slow" — what's the actual vs expected time?
2. Measure at every layer boundary (see below)
3. Find the layer consuming the most time
4. Investigate THAT layer specifically
5. Fix the specific bottleneck
6. Measure again — verify improvement
7. Repeat until target is met
```

### Layer Timing Pattern

```
Total request: 3200ms
├── Route handling:    5ms
├── Auth middleware:   50ms
├── Database query:    2800ms  ← 87.5% of total time — START HERE
├── Data transform:    20ms
├── Serialization:     15ms
└── Network/response:  310ms
```

**Always add timing to every layer BEFORE optimizing.**

```javascript
// JavaScript
console.time('db-query');
const result = await db.query(sql);
console.timeEnd('db-query');

// Python
import time
start = time.perf_counter()
result = await db.execute(query)
print(f"db-query: {(time.perf_counter() - start) * 1000:.0f}ms", file=sys.stderr)
```

---

## Identifying the Bottleneck

### The Five Usual Suspects

| Suspect | Symptoms | Quick Check |
|---------|----------|-------------|
| **Database** | Slow queries, N+1 problems | Enable query logging, check EXPLAIN |
| **Network** | High latency, timeouts | Measure round-trip time to external services |
| **Memory** | Growing memory, GC pauses | Monitor process memory over time |
| **CPU** | High utilization, slow computation | Profile CPU-bound operations |
| **I/O** | Slow file reads, disk writes | Measure file operation timing |

### Is It Really Slow?

Before debugging, establish baselines:
```
Reasonable response times:
- Simple DB lookup:        < 50ms
- Complex DB query:        < 500ms
- External API call:       100-2000ms (depends on service)
- File system read:        < 10ms (SSD), < 100ms (HDD)
- Memory operation:        < 1ms
- DNS resolution:          < 50ms (cached), 50-200ms (uncached)
- TLS handshake:           50-150ms
```

If your operation takes 10x longer than expected, that's the bottleneck.

---

## Database Performance

### The N+1 Query Problem

The most common performance bug in applications:

```
N+1 Problem:
  1 query to get 100 users
  + 100 queries to get each user's profile (one per user)
  = 101 queries instead of 2

Symptom: Page loads proportionally to data count
Fix:     JOIN or batch fetch (WHERE id IN (...))
```

**Detection:**
```
- Enable query logging and count queries per request
- If query count grows with data size → N+1 problem
- Look for queries inside loops
```

### Slow Query Debugging

```sql
-- Always check the query plan:
EXPLAIN ANALYZE SELECT * FROM users WHERE email = 'test@example.com';

-- Look for:
-- "Seq Scan" on large tables → needs an index
-- "Nested Loop" with high row counts → consider JOIN strategy
-- "Sort" on unindexed columns → add index or limit results
-- High "actual time" vs low "rows" → inefficient query
```

**Common fixes:**
```
1. Add index on filtered/sorted columns
2. Add LIMIT to queries that don't need all rows
3. Select only needed columns (not SELECT *)
4. Use connection pooling (not new connection per query)
5. Cache frequently-read, rarely-changed data
6. Pagination for large result sets
```

### Connection Pool Exhaustion

```
Symptom: Requests hang waiting for DB connection, then timeout
Cause:   All pool connections are in use (often from leaked connections)
Debug:   Monitor active/idle/waiting connection counts
Fix:     
  - Set connection timeout
  - Ensure connections are released (finally blocks)
  - Increase pool size if legitimately needed
  - Fix connection leaks (unreturned connections)
```

---

## Network & API Performance

### External API Latency

```
Symptom: Your app is slow but your code is fast
Cause:   Waiting for external API responses

Debug:
1. Measure time per external call
2. Are you making sequential calls that could be parallel?
3. Is DNS resolution slow? (Cache DNS or use IP directly)
4. Is TLS handshake repeated? (Reuse connections / keep-alive)

Fix:
- Parallel requests: Promise.all() instead of sequential await
- Connection reuse: HTTP keep-alive, connection pooling
- Caching: Cache API responses with appropriate TTL
- Timeout + fallback: Don't let one slow API block everything
```

### Sequential vs Parallel

```javascript
// ❌ Sequential: 3 × 500ms = 1500ms total
const users = await getUsers();
const orders = await getOrders();
const products = await getProducts();

// ✅ Parallel: max(500ms) = 500ms total
const [users, orders, products] = await Promise.all([
  getUsers(),
  getOrders(),
  getProducts()
]);
```

### Retry Storm Prevention

```
Symptom:  System overloaded after recovering from brief outage
Cause:    All retries fire simultaneously when service returns
Fix:      Exponential backoff WITH jitter

delay = min(base * 2^attempt + random_jitter, max_delay)
```

---

## Memory Issues

### Memory Leak Detection

```
Symptom: Memory usage grows over time, never returns to baseline
         Process eventually crashes with OOM or degrades

Pattern:
  Start:   100MB
  1 hour:  250MB
  4 hours: 700MB  ← Linear growth = leak
  Crash:   OOM

Debug steps:
1. Monitor memory at regular intervals (process.memoryUsage() / psutil)
2. Identify: does memory grow with requests or with time?
3. Growing with requests → leak in request handler
4. Growing with time → leak in background process/cache
```

### Common Leak Sources

```
JavaScript/Node.js:
- Event listeners not removed (addEventListener without removeEventListener)
- Closures holding references to large objects
- Global arrays/maps that grow without cleanup
- Uncleared setInterval/setTimeout
- Streams not properly closed

Python:
- Growing lists/dicts in module scope
- Circular references with __del__ methods
- Unclosed file handles / database connections
- Cache without eviction policy (size limit)
```

### Immediate Fixes

```
1. Add size limits to caches (LRU with max entries)
2. Use WeakRef/WeakMap for optional references
3. Clear intervals/listeners in cleanup/shutdown
4. Stream large data instead of loading into memory
5. Process in batches instead of loading all at once
```

---

## Frontend Performance

### Core Web Vitals Quick Check

```
LCP  (Largest Contentful Paint) > 2.5s → Slow initial render
FID  (First Input Delay)        > 100ms → Unresponsive to interaction
CLS  (Cumulative Layout Shift)  > 0.1  → Layout jumping around
```

### Common Frontend Bottlenecks

```
1. Massive JavaScript bundle → Code splitting, lazy loading
2. Unoptimized images → WebP, proper sizing, lazy load below fold
3. Render-blocking resources → Async/defer scripts, critical CSS
4. Too many API calls on load → Combine, paginate, cache
5. Expensive re-renders → React.memo, useMemo, virtualization
6. No caching → Cache-Control headers, service worker
```

---

## Profiling Techniques

### Node.js Profiling

```bash
# CPU profile: writes a .cpuprofile on exit — open it in Chrome DevTools
node --cpu-prof app.js

# V8 tick profile, as text
node --prof app.js
# Then: node --prof-process isolate-*.log > profile.txt

# Heap snapshot
node --inspect app.js
# Open chrome://inspect → Memory tab → Take heap snapshot

# Quick timing
console.time('operation');
// ... code ...
console.timeEnd('operation');
```

### Python Profiling

```python
# cProfile for CPU profiling
import cProfile
cProfile.run('my_function()', sort='cumulative')

# memory_profiler for memory
from memory_profiler import profile
@profile
def my_function():
    ...

# Quick timing
import time
start = time.perf_counter()
my_function()
elapsed = time.perf_counter() - start
print(f"{elapsed*1000:.1f}ms")
```

### Database Profiling

```sql
-- PostgreSQL: slow query log
ALTER SYSTEM SET log_min_duration_statement = 100;  -- Log queries > 100ms
SELECT pg_reload_conf();

-- MySQL: slow query log
SET GLOBAL slow_query_log = 'ON';
SET GLOBAL long_query_time = 0.1;  -- Log queries > 100ms
```

### Profiling Discipline

```
1. Profile BEFORE optimizing (establish baseline)
2. Profile the REAL workload (not synthetic toy data)
3. Fix the BIGGEST bottleneck first (80/20 rule)
4. Profile AFTER each change (verify improvement)
5. Stop when target is met (don't over-optimize)
```

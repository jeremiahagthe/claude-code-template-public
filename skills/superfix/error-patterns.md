# Error Pattern Quick Reference

A fast-lookup guide for common error signatures. Find your error → understand the cause → take action.

## Table of Contents
1. [Network & Connection Errors](#network--connection-errors)
2. [JavaScript / Node.js Errors](#javascript--nodejs-errors)
3. [Python Errors](#python-errors)
4. [HTTP Status Codes Quick Reference](#http-status-codes-quick-reference)
5. [Database Errors](#database-errors)
6. [Docker & Container Errors](#docker--container-errors)
7. [Git Errors](#git-errors)
8. [n8n / Workflow Errors](#n8n--workflow-errors)
9. [Universal Debug Commands](#universal-debug-commands)

---

## Network & Connection Errors

| Error | Meaning | Likely Cause | Immediate Action |
|-------|---------|-------------|-----------------|
| `ECONNREFUSED` | Connection actively rejected | Service is down, wrong port, firewall blocking | Verify service is running on the expected host:port |
| `ECONNRESET` | Connection was forcibly closed | Server crashed mid-request, load balancer timeout | Retry once; if persistent, check server logs |
| `ETIMEDOUT` | Connection attempt timed out | Host unreachable, firewall silently dropping packets | Check network path: `ping`, `telnet host port` |
| `ENOTFOUND` / `getaddrinfo ENOTFOUND` | DNS lookup failed | Wrong domain name, DNS server down, no network | Check spelling, test `nslookup domain`, check DNS config |
| `EHOSTUNREACH` | No route to host | Network misconfiguration, host truly offline | Check routing, VPN, network config |
| `EPIPE` / `Broken pipe` | Write to a closed connection | Server closed before you finished sending | Check request size, server timeout settings |
| `CERT_HAS_EXPIRED` | SSL certificate expired | Certificate not renewed | Renew the cert; temporarily bypass with caution |
| `UNABLE_TO_VERIFY_LEAF_SIGNATURE` | SSL chain incomplete | Missing intermediate certificate | Install full cert chain on server |
| `SELF_SIGNED_CERT_IN_CHAIN` | Self-signed certificate | Dev cert in production, or corporate proxy | Install CA cert, or acknowledge the proxy |

---

## JavaScript / Node.js Errors

| Error | Meaning | Likely Cause | Immediate Action |
|-------|---------|-------------|-----------------|
| `TypeError: Cannot read properties of undefined` | Accessing property on undefined | Missing data, wrong variable path, async timing | Add `console.log()` before the line to check the variable value |
| `TypeError: X is not a function` | Calling non-function | Wrong import, typo, wrong version of library | Check: is the import correct? Is the method name right? |
| `ReferenceError: X is not defined` | Variable doesn't exist | Typo, wrong scope, missing import | Check spelling, check if variable is in scope |
| `SyntaxError: Unexpected token` | Invalid JavaScript | Syntax error, wrong file type parsed as JS, old Node version | Check the line number, check Node version for new syntax |
| `RangeError: Maximum call stack size exceeded` | Infinite recursion | Function calls itself without base case | Find the recursive function, add/fix the base case |
| `UnhandledPromiseRejection` (or the rejection's own error and stack) | Promise rejected without .catch | Missing error handling on async operation | Add `.catch()` or try/catch around the await. Node 15+ exits the process on this; older Node only printed `UnhandledPromiseRejectionWarning` |
| `MODULE_NOT_FOUND` | Import/require can't find module | Not installed, wrong path, case mismatch | `npm install`, check path, check file case on Linux |
| `ERR_REQUIRE_ESM` / `ERR_REQUIRE_ASYNC_MODULE` | `require()` of an ES module | Library upgraded to ESM-only; Node older than 20.19 / 22.12; or the module uses top-level `await` | Upgrade Node (20.19+ and 22.12+ can `require()` ESM without top-level await), use dynamic `import()`, or switch to ESM (`"type": "module"`) |
| `ENOMEM` | Out of memory | Processing too much data, memory leak | Increase memory limit (`--max-old-space-size`), fix the leak |
| `EMFILE: too many open files` | File descriptor limit hit | Opening files without closing them | Close files in finally blocks, increase ulimit |

---

## Python Errors

| Error | Meaning | Likely Cause | Immediate Action |
|-------|---------|-------------|-----------------|
| `ModuleNotFoundError: No module named 'X'` | Module not installed | Missing pip install, wrong virtual env | `pip install X`, check `which python` |
| `AttributeError: 'NoneType' object has no attribute 'X'` | Calling method on None | Function returned None, missing data | Check what returned None — trace backward |
| `KeyError: 'X'` | Dict key doesn't exist | Wrong key name, missing data | Use `dict.get('X', default)` or check key exists first |
| `IndentationError` | Inconsistent indentation | Mixed tabs and spaces | Configure editor: spaces only, 4 per indent |
| `RecursionError: maximum recursion depth` | Infinite recursion | Missing base case | Find recursive call, fix the termination condition |
| `ConnectionRefusedError` | Can't connect to service | Service down, wrong port | Check service is running on expected port |
| `PermissionError: [Errno 13]` | No file access | Wrong user, wrong permissions | Check `ls -la`, fix with `chmod` or run as correct user |
| `JSONDecodeError` | Invalid JSON | Received HTML/XML/text instead of JSON | Log raw response, check URL (login page?), check Content-Type |
| `UnicodeDecodeError` | Wrong text encoding | File isn't UTF-8, binary read as text | Specify encoding: `open(f, encoding='utf-8')` or read as binary |
| `asyncio.TimeoutError` | Async operation timed out | Slow external call, network issue | Add timeout parameter, check target service health |

---

## HTTP Status Codes Quick Reference

### Informational (1xx)
| Code | Meaning | Action |
|------|---------|--------|
| **101** | Switching Protocols | Normal for WebSocket upgrade |

### Success (2xx)
| Code | Meaning | Note |
|------|---------|------|
| **200** | OK | Standard success |
| **201** | Created | Resource was created (POST) |
| **204** | No Content | Success but empty body (common for DELETE) |

### Redirect (3xx)
| Code | Meaning | Action |
|------|---------|--------|
| **301** | Moved Permanently | Update your URL |
| **302/307** | Temporary Redirect | Follow the Location header |
| **304** | Not Modified | Cached version is still valid |

### Client Error (4xx)
| Code | Meaning | Action |
|------|---------|--------|
| **400** | Bad Request | Fix your request body/params |
| **401** | Unauthorized | Fix authentication (token, key) |
| **403** | Forbidden | Fix authorization (permissions, scopes) |
| **404** | Not Found | Check URL path and resource ID |
| **405** | Method Not Allowed | Check HTTP method (GET/POST/PUT/DELETE) |
| **409** | Conflict | Resource already exists or version conflict |
| **413** | Payload Too Large | Reduce request size |
| **422** | Unprocessable | Valid JSON but invalid values — read body for details |
| **429** | Too Many Requests | Rate limited — wait and retry with backoff |

### Server Error (5xx)
| Code | Meaning | Action |
|------|---------|--------|
| **500** | Internal Server Error | Retry once; if persistent, it might be YOUR input causing it |
| **502** | Bad Gateway | Upstream service down — wait and retry |
| **503** | Service Unavailable | Overloaded or maintenance — check status page |
| **504** | Gateway Timeout | Request too slow — try smaller request |

---

## Database Errors

| Error | Meaning | Action |
|-------|---------|--------|
| `relation "X" does not exist` | Table doesn't exist | Run migrations, check table name spelling |
| `column "X" does not exist` | Wrong column name | Check schema, exact column name (case-sensitive in quotes) |
| `unique constraint violated` | Duplicate entry | Check for existing record before insert, use UPSERT |
| `foreign key constraint` | Referenced record missing | Insert parent record first, or check ID exists |
| `connection refused` | Can't reach database | Check host, port, firewall, is DB running? |
| `too many connections` | Pool exhausted | Fix connection leaks, increase pool size |
| `deadlock detected` | Two transactions blocking each other | Simplify transactions, consistent lock ordering |
| `statement timeout` | Query took too long | Optimize query, add index, add LIMIT |
| `out of disk space` | Database storage full | Clean old data, increase storage, vacuum |

---

## Docker & Container Errors

| Error | Meaning | Action |
|-------|---------|--------|
| `OCI runtime error` | Container failed to start | Check command, check if binary exists in image |
| `port already in use` | Port conflict | Stop other container using that port, or use different port |
| `no space left on device` | Disk full | `docker system prune`, clean old images/volumes |
| `exec format error` | Wrong platform binary | Build for correct platform: `--platform linux/amd64` |
| `no such file or directory` | Missing file in container | Check Dockerfile COPY commands, check .dockerignore |
| `permission denied` | Wrong file ownership | Fix ownership in Dockerfile with `chown` |
| `network not found` | Docker network missing | Create network or use existing one |

---

## Git Errors

| Error | Meaning | Action |
|-------|---------|--------|
| `CONFLICT (content)` | Merge conflict | Manually resolve conflicting files, then `git add` + `git commit` |
| `fatal: not a git repository` | Not in a git repo | `cd` to correct directory, or `git init` |
| `rejected: non-fast-forward` | Remote has commits you don't | `git pull --rebase` then push again |
| `detached HEAD` | Not on a branch | `git checkout main` or `git switch -c new-branch` |
| `fatal: refusing to merge unrelated histories` | Different repos | `git pull --allow-unrelated-histories` if intentional |

---

## n8n / Workflow Errors

| Error | Meaning | Action |
|-------|---------|--------|
| `NodeOperationError` | Node execution failed | Check node config, credentials, input data |
| `ECONNREFUSED` in HTTP node | Target unreachable | Check URL, is service running? |
| `401 Unauthorized` in API node | Auth failed | Re-authenticate in credential editor |
| `Expression evaluation error` | Broken n8n expression | Simplify to `{{ $json }}` and build up incrementally |
| `No items` / empty output | No data to process | Check upstream node output, check API filters |
| `Unexpected token in JSON` | Got HTML instead of JSON | Check URL (hitting login page?), check Content-Type header |
| `Execution timed out` | Workflow too slow | Optimize, paginate, add timeouts to HTTP nodes |

---

## Universal Debug Commands

```bash
# Check if service is running
curl -v https://service:port/health

# Check DNS resolution
nslookup domain.com

# Check port accessibility
nc -zv host port

# Check SSL certificate
openssl s_client -connect domain.com:443 -servername domain.com 2>/dev/null | openssl x509 -noout -dates

# Check environment variables
env | grep -i "relevant_term"

# Check disk space
df -h

# Check memory
free -h       # Linux
vm_stat       # macOS

# Check running processes
ps aux | grep "process-name"

# Check listening ports
ss -tlnp      # Linux
lsof -i :port # macOS
```

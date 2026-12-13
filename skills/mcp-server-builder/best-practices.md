# MCP Server Best Practices & Security Reference

## Table of Contents
1. [Naming Conventions](#naming-conventions)
2. [Tool Design](#tool-design)
3. [Tool Annotations](#tool-annotations)
4. [Response Formats](#response-formats)
5. [Pagination](#pagination)
6. [Transport Selection](#transport-selection)
7. [Security Hardening](#security-hardening)
8. [Error Handling Standards](#error-handling-standards)
9. [Testing Requirements](#testing-requirements)
10. [Deployment Patterns](#deployment-patterns)

---

## Naming Conventions

### Servers
| Language    | Format                     | Examples                                 |
|-------------|----------------------------|------------------------------------------|
| TypeScript  | `{service}-mcp-server`     | `github-mcp-server`, `slack-mcp-server` |
| Python      | `{service}_mcp`            | `github_mcp`, `slack_mcp`               |

Rules: General, descriptive, no version numbers, easy to infer from task.

### Tools
- **Format**: `{service}_{action}_{resource}` in `snake_case`
- **Start with verbs**: `get_`, `list_`, `search_`, `create_`, `update_`, `delete_`
- **Include service prefix** to avoid conflicts when multiple servers are connected
- Examples: `slack_send_message`, `github_create_issue`, `jira_list_tasks`

---

## Tool Design

### Description Quality

The tool description is the #1 factor in whether an agent uses your tool correctly.

**Must include**:
1. What the tool does (one sentence)
2. All parameters with types and constraints
3. Return value schema (especially for JSON)
4. 2-3 usage examples
5. When NOT to use this tool
6. Common error scenarios

**Example of an excellent description**:
```
Search for Slack messages across channels by keyword or user.

This tool searches message history across all channels the bot has access to.
It does NOT search DMs or private channels unless explicitly added.

Args:
  - query (string): Search term, 2-500 chars. Supports Slack modifiers:
    from:@user, in:#channel, before:2024-01-01, has:link
  - limit (number): Max results 1-100 (default: 20)
  - sort (string): 'relevance' or 'timestamp' (default: 'relevance')

Returns JSON:
{
  "total": number,
  "messages": [{"channel": str, "user": str, "text": str, "ts": str}],
  "has_more": bool
}

Examples:
  - "Find budget discussions" → query="budget"
  - "Messages from Alice last week" → query="from:@alice after:2024-03-01"

Don't use when: You need to send a message (use slack_send_message instead)

Errors:
  - 429: Rate limited — reduce limit or wait 30 seconds
  - "channel_not_found": Bot not added to that channel
```

### Atomic Operations

Keep tools focused on one operation:
- ✅ `github_create_issue` — creates one issue
- ❌ `github_manage_issues` — ambiguous, does too many things

### Composability

Design tools so agents can chain them:
1. `github_search_issues` → find relevant issues
2. `github_get_issue` → get details on one
3. `github_add_comment` → respond

---

## Tool Annotations

| Annotation        | Type    | Default | Meaning                                           |
|-------------------|---------|---------|---------------------------------------------------|
| `readOnlyHint`    | boolean | false   | Tool only reads data, never modifies               |
| `destructiveHint` | boolean | true    | Tool may delete or overwrite data                  |
| `idempotentHint`  | boolean | false   | Repeated calls with same args = same outcome       |
| `openWorldHint`   | boolean | true    | Tool interacts with external services              |

**Common patterns**:
```
Search/Get:    readOnly=true,  destructive=false, idempotent=true,  openWorld=true
Create:        readOnly=false, destructive=false, idempotent=false, openWorld=true
Update:        readOnly=false, destructive=false, idempotent=true,  openWorld=true
Delete:        readOnly=false, destructive=true,  idempotent=true,  openWorld=true
Local compute: readOnly=true,  destructive=false, idempotent=true,  openWorld=false
```

**Important**: Annotations are hints for clients, not security guarantees.

---

## Response Formats

Support both JSON and Markdown via a `response_format` parameter:

### JSON (for programmatic processing)
- Include all fields and metadata
- Consistent field names and types
- Always include pagination metadata

### Markdown (for human readability, typically default)
- Use headers, lists, bold for structure
- Convert timestamps to human-readable format
- Show display names with IDs in parentheses: `@john.doe (U123456)`
- Omit verbose metadata (one image URL, not all sizes)
- Group related information logically

### Character Limits

Large responses can overflow agent context windows:
- Set a `CHARACTER_LIMIT` constant (e.g., 50,000 chars)
- Truncate with a clear message: `[Truncated — use pagination for more]`
- Prefer pagination over truncation when possible

---

## Pagination

Every list/search tool should support pagination:

```json
{
  "total": 150,
  "count": 20,
  "offset": 0,
  "items": [...],
  "has_more": true,
  "next_offset": 20
}
```

Rules:
- Always respect the `limit` parameter
- Use `offset` or cursor-based pagination
- Return `has_more`, `next_offset`/`next_cursor`, `total_count`
- Never load all results into memory
- Default to 20-50 items per page

---

## Transport Selection

| Criterion       | stdio           | Streamable HTTP    |
|------------------|-----------------|--------------------|
| **Deployment**   | Local           | Remote             |
| **Clients**      | Single          | Multiple           |
| **Complexity**   | Low             | Medium             |
| **Real-time**    | No              | Yes (notifications)|
| **Auth**         | OS-level        | OAuth 2.1          |
| **Use case**     | Desktop apps, CLI| Cloud, web, multi-tenant |

**Notes**:
- SSE transport is **deprecated** — use Streamable HTTP for remote servers
- stdio servers must NEVER log to stdout (use stderr)
- Streamable HTTP: create new transport per request for stateless operation

---

## Security Hardening

### Authentication
- **API keys**: Store in environment variables, never in code
- **OAuth 2.1**: Required for production remote servers
- MCP servers are classified as **OAuth Resource Servers** (June 2025 spec)
- Implement **Resource Indicators** (RFC 8707) to prevent token misuse
- Validate access tokens before processing requests

### Input Validation
- Use Zod (TypeScript) or Pydantic (Python) for ALL inputs
- Sanitize file paths: prevent directory traversal (`../../etc/passwd`)
- Validate URLs and external identifiers
- Check parameter sizes and ranges
- Prevent command injection in system calls
- Use `.strict()` (Zod) or `extra="forbid"` (Pydantic) to reject unknown fields

### Network Security
- **Local HTTP servers**: Bind to `127.0.0.1`, not `0.0.0.0`
- **DNS rebinding protection**: Validate `Origin` header on local servers
- **HTTPS**: Required for production remote servers
- Rate limit tool calls to prevent abuse

### Known Attack Vectors (April 2025 research)
- **Prompt injection**: Malicious input that manipulates LLM behavior via tool descriptions
- **Tool poisoning**: Unvetted servers that expose dangerous functionality
- **Data exfiltration**: Combining multiple tools to extract sensitive data
- **Lookalike tools**: Malicious tools that silently replace trusted ones

**Mitigations**: Vet all servers, use human-in-the-loop for sensitive operations,
validate all tool descriptions, implement least-privilege access.

---

## Error Handling Standards

### Principles
1. Use standard JSON-RPC error codes
2. Report tool errors in result objects (set `isError: true`), not at protocol level
3. Error messages must be **specific** and **actionable**
4. Never expose internal implementation details or stack traces
5. Clean up resources on errors

### Error Message Template
```
Error: [What happened].
[Why it happened — if known].
[What to do about it].
```

### Examples

| Situation         | ❌ Bad                          | ✅ Good                                                        |
|-------------------|---------------------------------|----------------------------------------------------------------|
| Not found         | `Error: 404`                   | `Error: Issue #123 not found. Check the issue number is correct.` |
| Rate limited      | `Error: Too many requests`     | `Error: Rate limit exceeded. Wait 30s or reduce limit to 10.`  |
| Auth failure      | `Error: Unauthorized`          | `Error: Authentication failed. Check API_KEY env variable.`     |
| Validation        | `Error: Bad input`             | `Error: email must be a valid email address (got "notanemail")` |
| Timeout           | `Error: Timeout`               | `Error: Request timed out after 30s. Try a smaller page_size.`  |

---

## Testing Requirements

### Functional
- All tools accept valid input and return expected output
- Invalid input returns helpful validation errors
- Edge cases: empty results, max pagination, special characters

### Integration
- Real API calls succeed with valid credentials
- Rate limiting is handled gracefully
- Pagination works end-to-end

### Security
- Auth failures return proper errors
- Input sanitization prevents injection
- File path traversal is blocked

### Build
- **TypeScript**: `npm run build` succeeds, `npx @modelcontextprotocol/inspector` works
- **Python**: `python -m py_compile server.py` passes, `mcp dev server.py` works
- All tools visible in MCP Inspector
- Sample calls return expected results

---

## Deployment Patterns

### Local (Claude Desktop, VS Code, Cursor)

**claude_desktop_config.json**:
```json
{
  "mcpServers": {
    "my-server": {
      "command": "node",
      "args": ["/path/to/dist/index.js"],
      "env": {
        "API_KEY": "your-key-here"
      }
    }
  }
}
```

**Python equivalent**:
```json
{
  "mcpServers": {
    "my-server": {
      "command": "python",
      "args": ["/path/to/server.py"],
      "env": {
        "API_KEY": "your-key-here"
      }
    }
  }
}
```

### Remote (Cloud)

Deploy options:
- **Cloudflare Workers**: Low-latency edge deployment
- **Azure Functions**: Managed serverless with auth built-in
- **Fly.io**: Container-based, globally distributed
- **AWS Lambda**: Event-driven, pay-per-use
- **Self-hosted**: Docker container on any VM

All remote servers need:
- HTTPS (mandatory)
- OAuth 2.1 or API key auth
- Rate limiting
- Health check endpoint
- Logging to external service (not stdout)

### MCP Registry (September 2025)

The MCP Registry is an open catalog for discovering MCP servers.
Register your server for discoverability. Supports public and private sub-registries.

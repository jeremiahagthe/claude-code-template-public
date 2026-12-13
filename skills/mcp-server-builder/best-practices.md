# MCP Server Best Practices

Language-neutral rules for tool design, responses, security and deployment. Code lives in `typescript.md` and `python.md`.

## Contents
1. [Naming](#naming)
2. [Tool descriptions](#tool-descriptions)
3. [Tool design](#tool-design)
4. [Annotations](#annotations)
5. [Responses: format and size](#responses-format-and-size)
6. [Pagination](#pagination)
7. [Error messages](#error-messages)
8. [Transport selection](#transport-selection)
9. [Security](#security)
10. [Deployment](#deployment)

## Naming

| Element | Convention | Example |
|---|---|---|
| Package (TS) | `{service}-mcp-server` | `github-mcp-server` |
| Package (Python) | `{service}_mcp` | `github_mcp` |
| Tool | `{service}_{verb}_{resource}`, snake_case | `github_create_issue`, `slack_search_messages` |

- Start tools with a verb: `get_`, `list_`, `search_`, `create_`, `update_`, `delete_`.
- Prefix the service: hosts load several servers at once, and two `search` tools collide. The server's `name` is not a reliable disambiguator.
- Spec limits: 1–128 characters from `A-Z a-z 0-9 _ - .`, case-sensitive, unique within the server.

## Tool descriptions

The description is the only thing the model reads when choosing a tool and its arguments. Include:

1. What it does, in one sentence.
2. When to use it — and when not to, naming the tool to use instead.
3. Constraints the schema can't express (formats, modifiers, units).
4. The shape of the result, if the output isn't obvious.
5. The errors the model can act on.

Put per-argument detail in the schema field descriptions (`.describe()` / `Field(description=)`), not the main description.

```
Search Slack messages across the channels the bot belongs to.
Not for DMs or private channels the bot hasn't joined. To send a message, use slack_send_message.
query supports Slack modifiers: from:@user, in:#channel, before:YYYY-MM-DD, has:link.
Returns { total, messages: [{ channel, user, text, ts }], has_more, next_offset }.
"channel_not_found" means the bot isn't in that channel — ask the user to add it.
```

## Tool design

- **One operation per tool.** `github_create_issue`, not `github_manage_issues` with a `mode` argument.
- **Composable.** Design for chains: `search_issues` → `get_issue` → `add_comment`. Search results return the ids the next tool needs.
- **Few, high-value tools.** Every tool's schema costs context in every conversation; start with the 5–10 operations users actually need and add on demand.
- **State across calls** goes in an explicit id the server returns and the model passes back (e.g. `draft_id`), never in connection or session state — 2026-07-28 requests are stateless.
- **Return `tools/list` in a stable order** (the spec says SHOULD); it lets clients and prompt caches reuse the list.

## Annotations

Hints for the host's UI and approval logic. They never change execution and are not a security boundary — enforce permissions in the server.

| Annotation | Spec default | Meaning |
|---|---|---|
| `readOnlyHint` | `false` | Doesn't modify its environment |
| `destructiveHint` | `true` | May delete or overwrite (only meaningful when `readOnlyHint` is false) |
| `idempotentHint` | `false` | Repeating the call with the same arguments has no extra effect (only when `readOnlyHint` is false) |
| `openWorldHint` | `true` | Talks to external systems; `false` for a closed domain such as a local store |

The defaults describe a destructive, non-idempotent, open-world tool — set them explicitly on every tool:

```
Search / get:  readOnly=true                                               openWorld=true
Create:        readOnly=false  destructive=false  idempotent=false         openWorld=true
Update (PUT):  readOnly=false  destructive=true   idempotent=true          openWorld=true
Append/patch:  readOnly=false  destructive=false  idempotent=false         openWorld=true
Delete:        readOnly=false  destructive=true   idempotent=true          openWorld=true
Local compute: readOnly=true                                               openWorld=false
```

An update that overwrites existing values is destructive; one that only adds data is not.

## Responses: format and size

- **Text for the model, structure for programs.** `content` is what the model reads. When a client will consume fields, also declare `outputSchema` and return `structuredContent` (both SDKs validate it before sending).
- **Readable text.** Show display names with ids (`@jane (U123456)`), human-readable dates, one image URL rather than every size; drop internal metadata.
- **Optional `response_format`** (`"markdown"` default, `"json"`) is worth it only when callers genuinely need both.
- **Cap size.** Set a `CHARACTER_LIMIT` (e.g. 50 000 characters) and truncate with a message that says how to get the rest (`[Truncated — narrow the query or page with offset]`). Prefer pagination over truncation.

## Pagination

Every list or search tool paginates:

```json
{ "total": 150, "count": 20, "offset": 0, "items": [], "has_more": true, "next_offset": 20 }
```

- Default 20–50 items; respect `limit`; never load the full result set into memory.
- Offset or cursor (`next_cursor`), but always return `has_more` and the value for the next call.
- Describe in the tool description how to fetch the next page.

## Error messages

A tool error is a turn in the conversation: the model reads it and retries. Template: **what happened, why (if known), what to do next.**

| Situation | Bad | Good |
|---|---|---|
| Not found | `Error: 404` | `Issue #123 not found in acme/api. Check the number with github_search_issues.` |
| Rate limited | `Too many requests` | `Rate limit exceeded. Wait 30 s or lower limit to 10.` |
| Auth | `Unauthorized` | `Authentication failed. Check the GITHUB_TOKEN environment variable.` |
| Validation | `Bad input` | `email must be a valid address (got "notanemail").` |
| Timeout | `Timeout` | `Request timed out after 30 s. Narrow the date range.` |

- Tool failures → tool error (`isError` / `ToolError`). Protocol errors are for requests no retry can fix, and the model never sees them.
- No stack traces, SQL or internal hostnames in messages; log those to stderr with the request id.
- Fail loudly: never return empty results or a success message when the upstream call failed.

## Transport selection

| | stdio | Streamable HTTP |
|---|---|---|
| Who starts it | The host, as a child process | You, as a web service |
| Clients | One | Many |
| Auth | Credentials from the environment (the spec says stdio servers SHOULD NOT use the OAuth flow) | OAuth 2.1 bearer tokens, or an API key header for private use |
| Typical use | Desktop apps, CLIs, Claude Code on one machine | Shared/remote servers, multi-tenant SaaS |

- stdio: stdout is the protocol; log to stderr.
- Streamable HTTP: one endpoint (usually `/mcp`); each POST gets a JSON body or a request-scoped SSE stream. 2026-07-28 requests carry no session id, so any replica can answer; 2025-era clients still open sessions, which need sticky routing if you serve them statefully.
- HTTP+SSE (the 2024 transport) is deprecated — don't build it.

## Security

### Authentication (HTTP)
- The server is an **OAuth 2.1 resource server**: it validates tokens an identity provider issues; it doesn't issue them.
- **MUST** publish Protected Resource Metadata (RFC 9728) and answer `401` with a `WWW-Authenticate: Bearer resource_metadata="…"` challenge. Both SDKs generate these.
- **MUST** reject tokens not issued for this server (audience / RFC 8707 `resource` check) and expired tokens.
- **MUST NOT** pass the client's token through to an upstream API. Call upstream with the server's own credentials or a token issued for that API.
- Client registration: Client ID Metadata Documents are the recommended mechanism; Dynamic Client Registration is deprecated. This matters when choosing an identity provider.
- API keys and upstream secrets live in environment variables, never in code or tool output.

### Input
- Validate every argument with Zod / Pydantic; reject unknown fields (`.strict()` / `extra="forbid"`) where the schema is yours.
- Resolve file paths against an allowed root and reject anything outside it (`../`, symlinks).
- Never build shell commands or SQL from arguments by string concatenation; use argument arrays and parameterized queries.
- Bound sizes: string lengths, array lengths, page sizes; the TS SDK's `maxToolInputElements` and both SDKs' request-body limit (4 MiB default) help.

### Network
- Local HTTP: bind `127.0.0.1`, keep Host/Origin validation on (DNS-rebinding protection).
- Public HTTP: HTTPS only, explicit host allowlist, rate limits per token.

### Threats to design against
- **Prompt injection** through data the tools return (issue bodies, web pages, emails) — treat it as untrusted text and keep it out of tool descriptions.
- **Tool poisoning / lookalike tools** — malicious descriptions or a server that shadows a trusted tool name.
- **Exfiltration by composition** — a read tool plus a send tool is an exfiltration channel; require confirmation (`destructiveHint`, input-required) on outbound and destructive actions.
- **Confused deputy** — a proxy server that uses one static client ID at a third-party authorization server MUST get the user's consent for each client before forwarding to it.

## Deployment

### Claude Code
```bash
claude mcp add --transport stdio --env SERVICE_API_KEY=... service -- node /abs/path/dist/index.js
claude mcp add --transport http service https://mcp.example.com/mcp
```
Add `--scope project` to write the entry to the repo's `.mcp.json` so the team shares it (keep secrets out of that file).

### Claude Desktop and other hosts
They take the same launch command or URL in their own config. Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "service": {
      "command": "node",
      "args": ["/abs/path/dist/index.js"],
      "env": { "SERVICE_API_KEY": "..." }
    }
  }
}
```

Python: `"command": "uv", "args": ["run", "--directory", "/abs/path", "server.py"]`, or `uv run mcp install server.py -f .env`.

### Remote hosting
Any HTTPS host works: web-standard runtimes (Cloudflare Workers, Deno, Bun) take the TypeScript handler directly; containers or serverless functions run the Node or ASGI app. Every remote server needs HTTPS, token verification, a host allowlist, rate limiting, a health check and logs that go somewhere other than stdout.

### MCP Registry
The official registry (https://modelcontextprotocol.io/registry/about — in preview) lists public servers from a `server.json` (name such as `io.github.user/server-name`, package or remote URL, launch arguments, env vars). Publishing requires proving namespace ownership via GitHub, DNS or HTTP.

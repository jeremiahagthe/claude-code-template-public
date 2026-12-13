---
name: mcp-server-builder
description: >
  Comprehensive guide for building production-ready MCP (Model Context Protocol) servers and tools
  that let AI agents interact with external APIs, databases, and services. Use this skill whenever
  the user asks to build, create, scaffold, or debug an MCP server — whether in TypeScript or Python.
  Also trigger when users mention "MCP tools", "MCP resources", "MCP prompts", "FastMCP",
  "@modelcontextprotocol/sdk", connecting AI to APIs, building agent tools, or creating integrations
  for Claude Desktop, VS Code Copilot, Cursor, or any MCP-compatible host. Covers stdio and
  Streamable HTTP transports, OAuth/auth, tool annotations, structured outputs, and deployment.
---

# MCP Server Builder — Complete Guide

## What is MCP?

The **Model Context Protocol (MCP)** is an open standard (by Anthropic, now under the Linux Foundation's
Agentic AI Foundation) that lets AI applications connect to external tools and data through a unified
JSON-RPC 2.0 interface. Think of it as "USB-C for AI agents" — build one server, connect it everywhere.

An MCP server exposes three capability types:

| Capability  | Purpose                                        | Example                        |
|-------------|------------------------------------------------|--------------------------------|
| **Tools**   | Functions the LLM can call (with user approval)| `github_create_issue`          |
| **Resources**| Read-only data accessed via URI templates      | `file://docs/{name}`           |
| **Prompts** | Pre-written templates for common tasks         | `summarize-pr` prompt template |

This skill focuses primarily on **Tools** — the most common and impactful capability.

---

## Quick Decision: TypeScript vs Python

| Factor                 | TypeScript                          | Python                              |
|------------------------|-------------------------------------|--------------------------------------|
| **SDK**                | `@modelcontextprotocol/sdk` + `zod` | `mcp` (includes FastMCP)            |
| **Validation**         | Zod schemas                        | Pydantic v2 models                  |
| **Best for**           | Node stacks, editor tools, web APIs| Data/ML pipelines, rapid prototyping|
| **Transport**          | stdio + Streamable HTTP (mature)   | stdio + Streamable HTTP             |
| **Framework**          | Official SDK `McpServer` class     | FastMCP decorator-based             |

Both are first-class. Pick whichever matches your existing stack.

---

## Build Process (4 Phases)

### Phase 1 — Plan

1. **Identify the API/service** you're wrapping. Fetch its docs.
2. **List the tools** you'll expose. Start with the 5–10 most valuable operations.
3. **Choose language** (TypeScript recommended for most; Python for data-heavy work).
4. **Choose transport**: `stdio` for local/CLI use, `Streamable HTTP` for remote/multi-client.

### Phase 2 — Implement

Read the language-specific reference before writing code:

- **TypeScript** → [📘 typescript.md](./typescript.md)
- **Python** → [📘 python.md](./python.md)

Core implementation checklist:

- [ ] Initialize server with name + version
- [ ] Create shared API client (auth, error handling, rate limiting)
- [ ] Register each tool with: name, description, inputSchema, annotations
- [ ] Support pagination for list operations
- [ ] Return both text + structured content where possible
- [ ] Handle errors with actionable messages (not stack traces)
- [ ] **STDIO logging**: Never write to stdout — use stderr only

### Phase 3 — Test

```bash
# TypeScript
npm run build
npx @modelcontextprotocol/inspector

# Python
python -m py_compile your_server.py
# Or run with MCP Inspector
```

Verify:
- All tools appear in Inspector's tool list
- Valid inputs return expected results
- Invalid inputs return helpful error messages
- Pagination works correctly
- Auth failures are handled gracefully

### Phase 4 — Deploy & Connect

**Local (stdio)**:
Add to Claude Desktop config (`claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "my-server": {
      "command": "node",
      "args": ["dist/index.js"],
      "env": { "API_KEY": "..." }
    }
  }
}
```

**Remote (Streamable HTTP)**:
Deploy to any HTTPS host (Cloudflare Workers, Fly.io, AWS, Azure Functions).
Use HTTPS in production. During dev, tunnel with `ngrok http <port>`.

---

## Universal Best Practices

### Naming Conventions

| Element       | Convention                               | Example                    |
|---------------|------------------------------------------|----------------------------|
| Server (TS)   | `{service}-mcp-server`                  | `github-mcp-server`        |
| Server (Py)   | `{service}_mcp`                         | `github_mcp`               |
| Tool names    | `snake_case` with service prefix        | `github_create_issue`      |
| Tool actions  | Start with verb                          | `get_`, `list_`, `create_` |

### Tool Design Principles

1. **Descriptions are critical** — the LLM reads them to decide which tool to call.
   Include: what it does, parameters explained, return schema, examples, when NOT to use it.
2. **Always add annotations**: `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`.
3. **Input validation**: Use Zod (TS) or Pydantic (Py) — never manual validation.
4. **Pagination**: Return `has_more`, `next_offset`, `total_count`. Default 20–50 items.
5. **Response formats**: Support both JSON and Markdown. JSON for programmatic use, Markdown for human readability.
6. **Error messages**: Guide the agent toward solutions. Example:
   `"Error: Rate limit exceeded. Try again in 30s or reduce page_size to 10."`

### Security Essentials

- Store API keys in environment variables, never in code
- Validate and sanitize all inputs (Zod/Pydantic handle this)
- Sanitize file paths to prevent directory traversal
- For HTTP servers: validate `Origin` header, bind to `127.0.0.1` locally
- OAuth 2.1 recommended for production remote servers (see MCP spec June 2025 updates)
- MCP servers are now classified as OAuth Resource Servers — implement Resource Indicators (RFC 8707)

### Code Quality

- Extract shared utilities (API client, error formatting, pagination helpers)
- Never duplicate code between tools — DRY principle
- Use async/await for all I/O operations
- Set character limits on large responses to avoid context overflow
- Type everything explicitly (no `any` in TS, full type hints in Python)

---

## Transport Reference

### stdio (Local)
- Communication via stdin/stdout JSON-RPC
- Server runs as subprocess of the client
- **Critical**: Never log to stdout — use stderr only
- Best for: desktop apps, CLI tools, single-user

### Streamable HTTP (Remote)
- HTTP POST endpoint (typically `/mcp`)
- Create new transport per request for stateless operation
- Supports multiple simultaneous clients
- Best for: cloud deployment, multi-user, web services
- **Replaces deprecated SSE transport**

---

## Advanced Features

Read the language-specific references for implementation details on:

- **Resources**: URI-template based data access (`@mcp.resource` / `server.registerResource`)
- **Prompts**: Pre-built prompt templates for common workflows
- **Structured Outputs**: `outputSchema` + `structuredContent` for typed responses
- **Lifespan Management** (Python): Persistent DB connections, config loading
- **Context API** (Python): Progress reporting, logging, user elicitation
- **Notifications**: Alert clients when tools/resources change
- **MCP Apps**: Full HTML UI widgets served as MCP resources (new in late 2025)

---

## Reference Files

Load these as needed during implementation:

- [📘 TypeScript Implementation Guide](./typescript.md) — Full TS/Node patterns, project structure, McpServer API, Zod schemas, Streamable HTTP setup, quality checklist
- [📘 Python Implementation Guide](./python.md) — FastMCP patterns, Pydantic models, @mcp.tool decorator, Context API, lifespan management, quality checklist
- [📘 Best Practices & Security](./best-practices.md) — Naming, pagination, response formats, transport selection, security hardening, tool annotations

For the latest SDK docs, read the READMEs with `gh api repos/<owner>/<repo>/contents/<path>` (the raw Accept header returns markdown instead of base64 JSON):
- **TypeScript**: `gh api repos/modelcontextprotocol/typescript-sdk/contents/README.md -H "Accept: application/vnd.github.raw"`
- **Python**: `gh api repos/modelcontextprotocol/python-sdk/contents/README.md -H "Accept: application/vnd.github.raw"`
- **MCP Spec**: Start at `https://modelcontextprotocol.io/sitemap.xml`, then fetch pages with `.md` suffix

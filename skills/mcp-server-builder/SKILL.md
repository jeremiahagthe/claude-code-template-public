---
name: mcp-server-builder
description: >
  Builds, extends and debugs MCP (Model Context Protocol) servers in TypeScript or Python with the
  official v2 SDKs — tool design, input and output schemas, tool errors, stdio and Streamable HTTP
  transports, bearer-token auth, MCP Inspector testing, and connecting the server to Claude Code or
  another host. Use when the user asks to build, scaffold, add tools to, debug, migrate or deploy an
  MCP server, wrap an API or database as agent tools, or mentions MCP tools, resources or prompts,
  FastMCP, MCPServer, @modelcontextprotocol/server or @modelcontextprotocol/sdk. Not for adding an
  existing third-party server to a host (that is `claude mcp add` or the host's config) or for
  building an MCP client.
---

# MCP Server Builder

## Rules

- **Current majors only.** The spec revision is 2026-07-28; the SDKs are TypeScript `@modelcontextprotocol/server` 2.x and Python `mcp` 2.x (`from mcp.server import MCPServer`). Check the live versions before installing (`npm view @modelcontextprotocol/server version`, `pip index versions mcp`) and pin exact ones (`npm install --save-exact`, `uv add "mcp[cli]==X.Y.Z"`).
- **Existing v1 project** (`@modelcontextprotocol/sdk`, `mcp.server.fastmcp.FastMCP`): never mix v1 and v2 code in one server. Either stay on v1 throughout or migrate first — TypeScript: `npx @modelcontextprotocol/codemod@latest v1-to-v2 .` then fix every `@mcp-codemod-error` marker; Python: https://py.sdk.modelcontextprotocol.io/migration/. The standalone `fastmcp` package (gofastmcp.com) is a different, third-party framework; if the project already uses it, follow its docs.
- **stdio: stdout is the protocol channel.** Log to stderr only (`console.error`, Python `logging`). One `console.log` corrupts the JSON-RPC stream.
- **Failures the model can fix are tool errors**, with a message that names the fix: TypeScript returns `{ isError: true, content: [...] }` (or throws); Python raises `ToolError`. Never return an error as a normal result — it reads as success. Python sends any other exception to the model only as `Error executing tool <name>` and logs the traceback.
- **Every tool gets** a description that says what it does, when to use it and when not to; a typed input schema (Zod / Pydantic) with a description on every field; explicit annotations. The spec defaults assume the worst (`readOnlyHint: false`, `destructiveHint: true`, `openWorldHint: true`), so a read-only tool without annotations looks destructive to the host.
- **Secrets come from environment variables.** HTTP servers bind `127.0.0.1` locally, keep the SDK's Host/Origin validation on, allowlist real hostnames when public, and verify bearer tokens (including audience) before the MCP handler runs.
- **Don't add Sampling, Roots, MCP protocol logging or the HTTP+SSE transport** to a new server — all deprecated in 2026-07-28. To ask the user something mid-call, use the SDK's input-required helpers (see the language reference), not push-style elicitation.

## Workflow

1. **Plan.** Read the target API's docs. List the 5–10 most valuable operations, one tool each (`service_verb_resource`). Pick the language that matches the user's stack, and the transport: **stdio** when a host launches the server as a local process, **Streamable HTTP** for one remote endpoint many clients share.
2. **Read the references.** Load `${CLAUDE_SKILL_DIR}/typescript.md` or `${CLAUDE_SKILL_DIR}/python.md` before writing code, and `${CLAUDE_SKILL_DIR}/best-practices.md` for tool descriptions, pagination, response size and security.
3. **Implement.** One shared API client (auth, timeouts, error mapping); register each tool with schema, annotations and description; paginate list tools; cap response size; add `outputSchema` + structured content where a program will consume the result.
4. **Validate → fix → repeat** until every tool passes:
   - Build or type-check (`npx tsc --noEmit`; `python -m py_compile server.py`).
   - Open the MCP Inspector — `npx @modelcontextprotocol/inspector npx tsx src/index.ts` or `uv run mcp dev server.py` — and call every tool with valid input, invalid input (expect a tool error, not a crash), an empty result and a page past the end.
   - HTTP: also `curl` a `tools/list` POST at the endpoint (see the language reference).
   - Logic that parses, handles money or checks permissions gets an in-memory client test (both SDKs ship one).
5. **Connect.** Claude Code: `claude mcp add --transport stdio --env API_KEY=... <name> -- node /abs/path/dist/index.js`, or `claude mcp add --transport http <name> https://host/mcp`. Other hosts take the same command or URL in their own config (`${CLAUDE_SKILL_DIR}/best-practices.md` → Deployment).

## What the 2026-07-28 spec changed

Changes that alter how a server is written (full list: https://modelcontextprotocol.io/specification/2026-07-28/changelog):

- **Stateless.** No `initialize` handshake and no `Mcp-Session-Id`: every request carries its protocol version and client capabilities in `_meta`, and servers answer `server/discover`. The SDKs handle this; your job is to keep no per-connection state. State that spans calls goes in an explicit handle the server mints and the model passes back as a tool argument.
- **No server-initiated requests.** Elicitation, sampling and `roots/list` pushed from the server are replaced by multi round-trip requests: the handler returns an `input_required` result, the client answers and retries the call.
- **Deprecated** (still work, don't adopt): Roots, Sampling, Logging (`notifications/message`), the HTTP+SSE transport, and OAuth Dynamic Client Registration (replaced by Client ID Metadata Documents).
- **Legacy clients.** Hosts on 2025-era revisions still open with `initialize`. Both v2 SDKs serve both eras from the same server by default — keep that default unless every host you target speaks 2026-07-28.
- **Schemas.** `inputSchema` / `outputSchema` accept any JSON Schema 2020-12; tool names should be 1–128 characters of `A-Z a-z 0-9 _ - .`, unique within the server.

## Reference files

- `${CLAUDE_SKILL_DIR}/typescript.md` — v2 TypeScript: setup, `registerTool`, Zod schemas, structured output, errors, stdio and HTTP serving, auth, input-required, tests, v1 migration.
- `${CLAUDE_SKILL_DIR}/python.md` — v2 Python: `MCPServer`, type-hint schemas, structured output, `ToolError`, `run()` transports, context and lifespan, `Resolve`/`Elicit`, tests, v1 migration.
- `${CLAUDE_SKILL_DIR}/best-practices.md` — naming, tool descriptions, annotations, response formats, pagination, errors, security, deployment, registry.

When a detail isn't in these files, read the current docs (Jina Reader, or append `.md` to a modelcontextprotocol.io URL): TypeScript https://ts.sdk.modelcontextprotocol.io/v2/, Python https://py.sdk.modelcontextprotocol.io/, spec https://modelcontextprotocol.io/specification/latest.

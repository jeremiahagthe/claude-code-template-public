# TypeScript MCP Server — v2 SDK Reference

Package `@modelcontextprotocol/server` (v2, spec 2026-07-28). Node 20+, ES modules only. Full docs: https://ts.sdk.modelcontextprotocol.io/v2/. Naming, descriptions, pagination and security rules live in `best-practices.md`; this file is the code.

## Contents
1. [Project setup](#project-setup)
2. [Register a tool](#register-a-tool)
3. [Structured output](#structured-output)
4. [Errors](#errors)
5. [Serve over stdio](#serve-over-stdio)
6. [Serve over HTTP](#serve-over-http)
7. [Bearer-token auth](#bearer-token-auth)
8. [Resources](#resources)
9. [Asking the user mid-call](#asking-the-user-mid-call)
10. [Progress and cancellation](#progress-and-cancellation)
11. [Test](#test)
12. [Migrating from v1](#migrating-from-v1)

## Project setup

```bash
mkdir service-mcp-server && cd service-mcp-server
npm init -y && npm pkg set type=module
npm install --save-exact @modelcontextprotocol/server zod
npm install --save-exact -D typescript tsx @types/node
# HTTP over Express only:
npm install --save-exact @modelcontextprotocol/express @modelcontextprotocol/node express
```

`tsconfig.json` — the packages resolve through an `exports` map, so use Node module resolution:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "outDir": "dist",
    "rootDir": "src",
    "strict": true,
    "skipLibCheck": true
  },
  "include": ["src"]
}
```

Scripts: `"build": "tsc"`, `"start": "node dist/index.js"`, `"dev": "tsx src/index.ts"`. Layout: `src/index.ts` (factory + transport), `src/tools/*.ts` (one file per domain, each exporting `register(server)`), `src/client.ts` (shared API client), `src/constants.ts` (`API_BASE`, `CHARACTER_LIMIT`).

## Register a tool

`registerTool(name, config, handler)`. `inputSchema` is a Zod **object** schema (`import * as z from 'zod/v4'`); the SDK derives the JSON Schema, validates arguments before the handler runs, and types the handler's arguments. Invalid arguments come back to the model as an `isError: true` result without reaching your code.

```ts
import { McpServer } from '@modelcontextprotocol/server';
import * as z from 'zod/v4';
import { api } from './client.js';

export function createServer(): McpServer {
    const server = new McpServer({ name: 'service-mcp-server', version: '1.0.0' });

    server.registerTool(
        'service_search_items',
        {
            title: 'Search items',
            description: `Search items by keyword. Use to find an item's id before calling service_get_item.
Not for listing every item — use service_list_items.
Returns { total, items: [{ id, name, status }], has_more, next_offset }.`,
            inputSchema: z.object({
                query: z.string().min(2).max(200).describe('Keyword, e.g. "invoice" or "status:open"'),
                limit: z.number().int().min(1).max(100).default(20).describe('Results per page'),
                offset: z.number().int().min(0).default(0).describe('Items to skip, from next_offset')
            }),
            annotations: { readOnlyHint: true, openWorldHint: true }
        },
        async ({ query, limit, offset }) => {
            const page = await api.search(query, limit, offset);
            const has_more = page.total > offset + page.items.length;
            const output = { total: page.total, items: page.items, has_more, next_offset: has_more ? offset + page.items.length : null };
            return { content: [{ type: 'text', text: JSON.stringify(output) }] };
        }
    );

    return server;
}
```

- A tool without arguments omits `inputSchema`.
- Write tools: `annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false }` for create; `destructiveHint: true` for delete/overwrite. Annotations never change execution — they tell the host what to confirm.
- `new McpServer(info, { maxToolInputElements: 10_000 })` caps array elements + object members per call (off by default).
- Content blocks: `text`, `image` / `audio` (base64 `data` + `mimeType`), `resource` (embedded contents), `resource_link` (a `uri` without bytes).

## Structured output

Add `outputSchema` and return the value as `structuredContent`. The SDK validates it at runtime before it leaves the server and advertises the schema in `tools/list`. With a typed `outputSchema` you may omit `content`; the SDK then sends the JSON as one text block.

```ts
server.registerTool(
    'service_get_item',
    {
        description: 'Get one item by id',
        inputSchema: z.object({ id: z.string().describe('Item id from service_search_items') }),
        outputSchema: z.object({ id: z.string(), name: z.string(), status: z.enum(['open', 'closed']) }),
        annotations: { readOnlyHint: true }
    },
    async ({ id }) => {
        const item = await api.getItem(id);
        return { content: [{ type: 'text', text: JSON.stringify(item) }], structuredContent: item };
    }
);
```

For compile-time checking of the result, type the handler as `ToolCallback<typeof inputSchema, typeof outputSchema>`. `isError` results skip output validation.

## Errors

- **Tool handlers** only produce tool errors. Return `{ isError: true, content: [{ type: 'text', text }] }` to control the message, or throw — the SDK converts any thrown error (even a `ProtocolError`) to the same shape with the error's `message` as text. The only exception that escapes is `UrlElicitationRequiredError`.
- **Resource, prompt and completion callbacks** have no `isError` channel: throw `ProtocolError(ProtocolErrorCode.InvalidParams, message)` or `ResourceNotFoundError(uri)` (code `-32602`). Anything else becomes `-32603`.

Map upstream failures once, in the shared client, to messages that say what to do:

```ts
export function describeHttpError(status: number, body: string): string {
    switch (status) {
        case 401: return 'Authentication failed. Check the SERVICE_API_KEY environment variable.';
        case 403: return 'Permission denied. The API key lacks the scope this call needs.';
        case 404: return 'Not found. Check the id — get one from service_search_items.';
        case 429: return 'Rate limited. Wait 30 s or lower `limit`.';
        default: return `Service returned HTTP ${status}: ${body.slice(0, 300)}`;
    }
}
```

Cap long text before returning it:

```ts
export const CHARACTER_LIMIT = 50_000;
export const truncate = (text: string) =>
    text.length <= CHARACTER_LIMIT ? text
        : `${text.slice(0, CHARACTER_LIMIT)}\n\n[Truncated ${text.length - CHARACTER_LIMIT} chars — narrow the query or page with offset.]`;
```

## Serve over stdio

```ts
import { serveStdio } from '@modelcontextprotocol/server/stdio';
import { createServer } from './server.js';

const handle = serveStdio(createServer);
console.error('service-mcp-server running on stdio'); // stderr — stdout is the protocol
process.on('SIGINT', () => void handle.close());
```

`serveStdio` serves 2025-era clients from the same factory by default (`legacy: 'serve'`).

## Serve over HTTP

`createMcpHandler(factory)` returns a web-standard handler (`fetch`, `close`). The factory runs **once per request** — register everything inside it, keep it cheap, and create pools and caches at module scope.

```ts
import { createMcpExpressApp } from '@modelcontextprotocol/express';
import { toNodeHandler } from '@modelcontextprotocol/node';
import { createMcpHandler } from '@modelcontextprotocol/server';
import { createServer } from './server.js';

const handler = createMcpHandler(createServer);
const app = createMcpExpressApp(); // express.json() + Host/Origin checks on the default 127.0.0.1 bind
const node = toNodeHandler(handler);
app.all('/mcp', (req, res) => void node(req, res, req.body));
app.listen(3000, '127.0.0.1');
process.on('SIGINT', async () => { await handler.close(); process.exit(0); });
```

- Public deployment: `createMcpExpressApp({ host: '0.0.0.0', allowedHosts: ['mcp.example.com'] })`. Binding to all interfaces without `allowedHosts` drops the DNS-rebinding protection.
- Cloudflare Workers / Deno / Bun: `export default handler`; put `hostHeaderValidationResponse` / `originValidationResponse` in front of `handler.fetch`.
- `createMcpHandler(factory, { responseMode: 'json' })` never streams (drops mid-call progress); the default upgrades to SSE only when a handler sends a notification.
- 2025-era clients are served statelessly by default; `{ legacy: 'reject' }` makes the endpoint 2026-07-28 only.
- Smoke test:

```bash
curl -s -X POST http://127.0.0.1:3000/mcp -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Bearer-token auth

The server is an OAuth **resource server**: it verifies tokens an identity provider issued and never issues them.

```ts
import { createMcpExpressApp, getOAuthProtectedResourceMetadataUrl, mcpAuthMetadataRouter, requireBearerAuth } from '@modelcontextprotocol/express';
import type { OAuthTokenVerifier } from '@modelcontextprotocol/express';

const mcpServerUrl = new URL('https://mcp.example.com/mcp');
const verifier: OAuthTokenVerifier = { verifyAccessToken }; // yours: JWT check or introspection; set expiresAt and resource
const auth = requireBearerAuth({
    verifier,
    requiredScopes: ['mcp'],
    resourceMetadataUrl: getOAuthProtectedResourceMetadataUrl(mcpServerUrl),
    expectedResource: mcpServerUrl // rejects tokens minted for another audience
});

const app = createMcpExpressApp({ host: '0.0.0.0', allowedHosts: ['mcp.example.com'] });
app.use(mcpAuthMetadataRouter({ oauthMetadata, resourceServerUrl: mcpServerUrl })); // RFC 9728 metadata
app.all('/mcp', auth, (req, res) => void node(req, res, req.body));
```

- Upgrade `@modelcontextprotocol/express` together with `@modelcontextprotocol/server`; older express adapters don't forward `expectedResource`, so the audience is never compared.
- A token without `expiresAt` gets `401 invalid_token` — populate it from `exp`.
- Handlers read the verified token as `ctx.http.authInfo`; the factory receives it as `({ authInfo }) => …`.

## Resources

`registerResource(name, uriOrTemplate, metadata, read)`:

```ts
import { ResourceNotFoundError, ResourceTemplate } from '@modelcontextprotocol/server';

server.registerResource('config', 'config://app', { title: 'App config', mimeType: 'text/plain' },
    async uri => ({ contents: [{ uri: uri.href, text: 'log_level=info' }] }));

server.registerResource('note', new ResourceTemplate('note://{id}', { list: undefined }), { description: 'A note by id' },
    async (uri, { id }) => {
        const note = notes.get(String(id));
        if (!note) throw new ResourceNotFoundError(uri.href);
        return { contents: [{ uri: uri.href, text: note }] };
    });
```

Resources are read by the host application; tools are called by the model. Anything that needs validation or side effects is a tool.

## Asking the user mid-call

On 2026-07-28 requests the server can't push requests: return `inputRequired(...)` and read the answer on the retry. `ctx.mcpReq.elicitInput` still works for 2025-era clients but throws on modern ones.

```ts
import { acceptedContent, inputRequired } from '@modelcontextprotocol/server';
import type { CallToolResult, InputRequiredResult } from '@modelcontextprotocol/server';

const confirmSchema = z.object({ confirm: z.boolean().meta({ title: 'Confirm deletion' }) });

server.registerTool('service_delete_item',
    { description: 'Delete an item after the user confirms', inputSchema: z.object({ id: z.string() }),
      annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: true } },
    async ({ id }, ctx): Promise<CallToolResult | InputRequiredResult> => {
        const answer = acceptedContent(ctx.mcpReq.inputResponses, 'confirm', confirmSchema);
        if (answer?.confirm !== true) {
            return inputRequired({ inputRequests: { confirm: inputRequired.elicit({ message: `Delete ${id}?`, requestedSchema: confirmSchema }) } });
        }
        await api.deleteItem(id);
        return { content: [{ type: 'text', text: `Deleted ${id}` }] };
    });
```

The elicitation schema must be a flat object of primitives (strings, numbers with inclusive bounds, booleans, enums). Treat `inputResponses` as untrusted — `acceptedContent` validates them with your schema. Sequential rounds carry state in `requestState`; see https://ts.sdk.modelcontextprotocol.io/v2/ → Input required.

## Progress and cancellation

```ts
async ({ urls }, ctx) => {
    const token = ctx.mcpReq._meta?.progressToken;
    for (const [i, url] of urls.entries()) {
        if (ctx.mcpReq.signal.aborted) break;                       // client cancelled or disconnected
        await fetch(url, { signal: ctx.mcpReq.signal });
        if (token !== undefined) {
            await ctx.mcpReq.notify({ method: 'notifications/progress', params: { progressToken: token, progress: i + 1, total: urls.length } });
        }
    }
    return { content: [{ type: 'text', text: `Imported ${urls.length}` }] };
}
```

`progress` must increase on every notification. Skip MCP logging (`ctx.mcpReq.log`) in new servers — deprecated; log to stderr.

## Test

In-process, through the same handler you deploy (needs `@modelcontextprotocol/client` as a dev dependency):

```ts
import { Client, StreamableHTTPClientTransport } from '@modelcontextprotocol/client';
import { createMcpHandler } from '@modelcontextprotocol/server';

const handler = createMcpHandler(createServer);
const transport = new StreamableHTTPClientTransport(new URL('http://test.local/mcp'), {
    fetch: (url, init) => handler.fetch(new Request(url, init))
});
const client = new Client({ name: 'test', version: '1.0.0' }, { versionNegotiation: { mode: 'auto' } });
await client.connect(transport);
const result = await client.callTool({ name: 'service_get_item', arguments: { id: 'abc' } });
// assert on result.structuredContent / result.isError, not just that it returned
```

Interactive: `npx @modelcontextprotocol/inspector npx tsx src/index.ts` (stdio) or point the Inspector at `http://127.0.0.1:3000/mcp`.

## Migrating from v1

`@modelcontextprotocol/sdk` 1.x gets fixes on the `v1.x` branch only. To move to v2:

```bash
npx @modelcontextprotocol/codemod@latest v1-to-v2 .
grep -rn '@mcp-codemod-error' .   # what the codemod could not rewrite
```

Main renames: deep imports `@modelcontextprotocol/sdk/server/mcp.js` → `@modelcontextprotocol/server`; `server.tool()` / `resource()` → `registerTool` / `registerResource`; raw-shape `inputSchema: { … }` → `z.object({ … })`; `StdioServerTransport` + `connect()` → `serveStdio(factory)`; per-request `StreamableHTTPServerTransport` → `createMcpHandler(factory)`; `McpError` / `ErrorCode` → `ProtocolError` / `ProtocolErrorCode`; handler `extra.*` → `ctx.mcpReq.*` / `ctx.http?.*`. Full guide: https://ts.sdk.modelcontextprotocol.io/v2/migration/upgrade-to-v2.

# TypeScript MCP Server — Implementation Reference

## Table of Contents
1. [Project Setup](#project-setup)
2. [Server Initialization](#server-initialization)
3. [Tool Registration](#tool-registration)
4. [Input Validation with Zod](#input-validation-with-zod)
5. [Response Formatting](#response-formatting)
6. [Error Handling](#error-handling)
7. [Transport Setup](#transport-setup)
8. [Resource Registration](#resource-registration)
9. [Complete Working Example](#complete-working-example)
10. [Quality Checklist](#quality-checklist)

---

## Project Setup

```bash
mkdir my-service-mcp-server && cd my-service-mcp-server
npm init -y
npm install @modelcontextprotocol/sdk zod express
npm install -D typescript @types/node @types/express
```

**package.json** essentials:
```json
{
  "name": "my-service-mcp-server",
  "version": "1.0.0",
  "type": "module",
  "main": "dist/index.js",
  "scripts": {
    "build": "tsc",
    "start": "node dist/index.js",
    "dev": "tsc --watch"
  }
}
```

**tsconfig.json**:
```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "Node16",
    "moduleResolution": "Node16",
    "outDir": "./dist",
    "rootDir": "./src",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true,
    "declaration": true
  },
  "include": ["src/**/*"],
  "exclude": ["node_modules"]
}
```

**Project structure**:
```
my-service-mcp-server/
├── package.json
├── tsconfig.json
├── src/
│   ├── index.ts          # Entry point — server init + transport
│   ├── tools/            # One file per tool domain
│   │   ├── users.ts
│   │   └── projects.ts
│   ├── services/         # API client, shared utilities
│   │   └── api-client.ts
│   ├── schemas/          # Zod schemas (if complex)
│   ├── types.ts          # TypeScript interfaces
│   └── constants.ts      # API_URL, CHARACTER_LIMIT, etc.
└── dist/                 # Build output
```

---

## Server Initialization

```typescript
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";

const server = new McpServer({
  name: "my-service-mcp-server",
  version: "1.0.0"
});
```

**IMPORTANT — Use Modern APIs Only:**
- ✅ `server.registerTool()`, `server.registerResource()`, `server.registerPrompt()`
- ❌ Old deprecated: `server.tool()`, `server.setRequestHandler(...)`, manual handler registration

---

## Tool Registration

```typescript
import { z } from "zod";

server.registerTool(
  "service_search_items",          // snake_case with service prefix
  {
    title: "Search Items",          // Human-readable display name
    description: `Search for items in the service by keyword.

Args:
  - query (string): Search term (2-200 chars)
  - limit (number): Max results, 1-100 (default: 20)
  - offset (number): Pagination offset (default: 0)

Returns JSON: { total, count, items: [{id, name, status}], has_more, next_offset }

Examples:
  - "Find active projects" → query="status:active"
  - "Search for John" → query="john"

Errors:
  - 429: Rate limit — wait and retry
  - 404: Resource not found — check ID`,

    inputSchema: {
      query: z.string().min(2).max(200).describe("Search term"),
      limit: z.number().int().min(1).max(100).default(20).describe("Max results"),
      offset: z.number().int().min(0).default(0).describe("Pagination offset")
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: true
    }
  },
  async ({ query, limit, offset }) => {
    try {
      const data = await apiClient.search(query, limit, offset);

      const output = {
        total: data.total,
        count: data.items.length,
        offset,
        items: data.items,
        has_more: data.total > offset + data.items.length,
        next_offset: data.total > offset + data.items.length
          ? offset + data.items.length
          : undefined
      };

      return {
        content: [{ type: "text", text: JSON.stringify(output, null, 2) }],
        structuredContent: output   // Modern SDK feature for typed responses
      };
    } catch (error) {
      return {
        isError: true,
        content: [{ type: "text", text: formatError(error) }]
      };
    }
  }
);
```

### Write vs Read Tools

For tools that **modify** data:
```typescript
server.registerTool(
  "service_create_item",
  {
    title: "Create Item",
    description: "Create a new item in the service. This is a WRITE operation.",
    inputSchema: {
      name: z.string().min(1).max(100).describe("Item name"),
      description: z.string().optional().describe("Item description")
    },
    annotations: {
      readOnlyHint: false,       // Modifies state
      destructiveHint: false,    // Creates, doesn't destroy
      idempotentHint: false,     // Each call creates a new item
      openWorldHint: true
    }
  },
  async ({ name, description }) => {
    const item = await apiClient.createItem({ name, description });
    return {
      content: [{ type: "text", text: `Created item "${item.name}" (ID: ${item.id})` }]
    };
  }
);
```

For **destructive** tools:
```typescript
annotations: {
  readOnlyHint: false,
  destructiveHint: true,     // Can delete/overwrite
  idempotentHint: true,      // Deleting same ID twice = same result
  openWorldHint: true
}
```

---

## Input Validation with Zod

Use `.strict()` to reject unknown fields and `.describe()` for every field:

```typescript
const CreateUserSchema = z.object({
  name: z.string()
    .min(1, "Name is required")
    .max(100, "Name too long")
    .describe("User's full name"),
  email: z.string()
    .email("Invalid email format")
    .describe("User's email address"),
  role: z.enum(["admin", "member", "viewer"])
    .default("member")
    .describe("User role"),
  tags: z.array(z.string())
    .max(10, "Maximum 10 tags")
    .optional()
    .describe("Optional tags")
}).strict();

type CreateUserInput = z.infer<typeof CreateUserSchema>;
```

---

## Response Formatting

Support both JSON and Markdown:

```typescript
enum ResponseFormat {
  JSON = "json",
  MARKDOWN = "markdown"
}

function formatUsers(users: User[], format: ResponseFormat): string {
  if (format === ResponseFormat.JSON) {
    return JSON.stringify(users, null, 2);
  }

  // Markdown format
  return users.map(u =>
    `### ${u.name} (${u.id})\n- Email: ${u.email}\n- Role: ${u.role}\n- Active: ${u.active ? "Yes" : "No"}`
  ).join("\n\n");
}
```

**Character limiting** for large responses:
```typescript
const CHARACTER_LIMIT = 50_000;

function truncateIfNeeded(text: string): string {
  if (text.length <= CHARACTER_LIMIT) return text;
  return text.slice(0, CHARACTER_LIMIT) +
    `\n\n[Truncated — ${text.length - CHARACTER_LIMIT} chars omitted. Use pagination to see more.]`;
}
```

---

## Error Handling

Centralize error formatting:

```typescript
function formatError(error: unknown): string {
  if (error instanceof z.ZodError) {
    const issues = error.issues.map(i => `${i.path.join(".")}: ${i.message}`);
    return `Validation error:\n${issues.join("\n")}`;
  }

  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    switch (status) {
      case 401: return "Error: Authentication failed. Check your API key in environment variables.";
      case 403: return "Error: Permission denied. Your token may lack the required scope.";
      case 404: return "Error: Resource not found. Verify the ID is correct.";
      case 429: return "Error: Rate limit exceeded. Wait 30s before retrying, or reduce page_size.";
      default:  return `Error: API returned status ${status}. ${error.response?.data?.message || ""}`;
    }
  }

  if (error instanceof Error) {
    if (error.message.includes("ECONNREFUSED")) {
      return "Error: Cannot connect to API. Check the service URL and your network.";
    }
    return `Error: ${error.message}`;
  }

  return "Error: An unexpected error occurred.";
}
```

---

## Transport Setup

### stdio (Local — default)

```typescript
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

async function runStdio() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("MCP server running on stdio");  // stderr only!
}
```

### Streamable HTTP (Remote)

```typescript
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import express from "express";

async function runHTTP() {
  const app = express();
  app.use(express.json());

  app.post("/mcp", async (req, res) => {
    // New transport per request = stateless (recommended)
    const transport = new StreamableHTTPServerTransport({
      sessionIdGenerator: undefined,
      enableJsonResponse: true
    });
    res.on("close", () => transport.close());
    await server.connect(transport);
    await transport.handleRequest(req, res, req.body);
  });

  const port = parseInt(process.env.PORT || "3000");
  app.listen(port, () => {
    console.error(`MCP server at http://localhost:${port}/mcp`);
  });
}
```

### Entry point — auto-select transport

```typescript
const transport = process.env.TRANSPORT || "stdio";

if (transport === "http") {
  runHTTP().catch(err => { console.error(err); process.exit(1); });
} else {
  runStdio().catch(err => { console.error(err); process.exit(1); });
}
```

---

## Resource Registration

For read-only data with simple URI patterns:

```typescript
server.registerResource(
  {
    uri: "file://documents/{name}",
    name: "Document Resource",
    description: "Access documents by name",
    mimeType: "text/plain"
  },
  async (uri: string) => {
    const match = uri.match(/^file:\/\/documents\/(.+)$/);
    if (!match) throw new Error("Invalid URI format");
    const content = await loadDocument(match[1]);
    return { contents: [{ uri, mimeType: "text/plain", text: content }] };
  }
);
```

**Use Resources for** simple data access. **Use Tools for** complex operations with validation.

---

## Complete Working Example

A minimal weather MCP server:

```typescript
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const server = new McpServer({ name: "weather-mcp-server", version: "1.0.0" });

const API_BASE = "https://api.weather.gov";

async function fetchJSON(url: string): Promise<unknown> {
  const res = await fetch(url, {
    headers: { "User-Agent": "weather-mcp-server/1.0" }
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${res.statusText}`);
  return res.json();
}

server.registerTool(
  "weather_get_forecast",
  {
    title: "Get Weather Forecast",
    description: `Get the weather forecast for a US location by latitude/longitude.

Args:
  - latitude (number): Latitude (-90 to 90)
  - longitude (number): Longitude (-180 to 180)

Returns: Multi-day forecast with temperature, wind, and conditions.`,
    inputSchema: {
      latitude: z.number().min(-90).max(90).describe("Latitude"),
      longitude: z.number().min(-180).max(180).describe("Longitude")
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true }
  },
  async ({ latitude, longitude }) => {
    try {
      const pointData = await fetchJSON(`${API_BASE}/points/${latitude},${longitude}`) as any;
      const forecastUrl = pointData.properties?.forecast;
      if (!forecastUrl) {
        return { isError: true, content: [{ type: "text", text: "Error: Could not find forecast URL for this location. Verify coordinates are within the US." }] };
      }

      const forecast = await fetchJSON(forecastUrl) as any;
      const periods = forecast.properties?.periods?.slice(0, 5) || [];

      const text = periods.map((p: any) =>
        `**${p.name}**: ${p.temperature}°${p.temperatureUnit} — ${p.shortForecast} (Wind: ${p.windSpeed} ${p.windDirection})`
      ).join("\n");

      return { content: [{ type: "text", text: text || "No forecast data available." }] };
    } catch (error) {
      return { isError: true, content: [{ type: "text", text: `Error: ${error instanceof Error ? error.message : "Unknown error"}` }] };
    }
  }
);

// Run
const transport = new StdioServerTransport();
server.connect(transport).then(() => console.error("Weather MCP server running"));
```

---

## Quality Checklist

### Design
- [ ] Tool names use `snake_case` with service prefix
- [ ] Descriptions include: purpose, args, return schema, examples, error cases
- [ ] Annotations set correctly on every tool
- [ ] Error messages are actionable and specific

### Implementation
- [ ] All tools registered with `server.registerTool()` (not deprecated APIs)
- [ ] Zod schemas with `.describe()` on every field
- [ ] Shared API client — no duplicated HTTP logic
- [ ] Pagination with `has_more`, `next_offset`, `total_count`
- [ ] Character limit on large responses
- [ ] All async operations use `await`

### TypeScript Quality
- [ ] No `any` types — use `unknown` or proper types
- [ ] `strict: true` in tsconfig
- [ ] All functions have explicit return types
- [ ] Proper error type guards (axios, zod, etc.)

### Build & Test
- [ ] `npm run build` succeeds without errors
- [ ] `npx @modelcontextprotocol/inspector` shows all tools
- [ ] stdio logging goes to stderr only
- [ ] Sample tool calls return expected results

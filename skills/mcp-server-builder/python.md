# Python MCP Server — v2 SDK Reference

Package `mcp` 2.x (spec 2026-07-28), high-level class `MCPServer` (v1 called it `FastMCP`). Python 3.10+. Full docs: https://py.sdk.modelcontextprotocol.io/. Naming, descriptions, pagination and security rules live in `best-practices.md`; this file is the code.

## Contents
1. [Project setup](#project-setup)
2. [Register a tool](#register-a-tool)
3. [Structured output](#structured-output)
4. [Errors](#errors)
5. [Run: stdio and Streamable HTTP](#run-stdio-and-streamable-http)
6. [Bearer-token auth](#bearer-token-auth)
7. [Context, lifespan, progress, logging](#context-lifespan-progress-logging)
8. [Asking the user mid-call](#asking-the-user-mid-call)
9. [Resources](#resources)
10. [Test](#test)
11. [Migrating from v1](#migrating-from-v1)

## Project setup

```bash
uv init service-mcp && cd service-mcp
uv add "mcp[cli]==X.Y.Z"        # exact current version: pip index versions mcp
uv add --dev pytest anyio
```

The `cli` extra adds `mcp dev` (Inspector), `mcp run` and `mcp install` (Claude Desktop). The SDK already depends on `httpx2` (pydantic's fork of httpx, same API) and `pydantic`; use them for your API client instead of adding more HTTP libraries. Layout: `server.py` (the `MCPServer` and `run()`), `tools/*.py` (one module per domain), `client.py` (shared API client), `constants.py` (`API_BASE`, `CHARACTER_LIMIT`).

## Register a tool

`@mcp.tool()` on a function. The function name is the tool name, the docstring is the description, the type hints are the input schema — arguments that fail them are rejected as a tool error before your code runs. `def` tools run on a worker thread; use `async def` for I/O.

```python
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from client import api

mcp = MCPServer("service_mcp")


class Item(BaseModel):
    id: str
    name: str
    status: Literal["open", "closed"]


class ItemPage(BaseModel):
    total: int
    items: list[Item]
    has_more: bool
    next_offset: int | None = Field(description="Pass as offset to get the next page")


@mcp.tool(
    name="service_search_items",
    title="Search items",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True),
)
async def search_items(
    query: Annotated[str, Field(min_length=2, max_length=200, description='Keyword, e.g. "invoice"')],
    limit: Annotated[int, Field(ge=1, le=100, description="Results per page")] = 20,
    offset: Annotated[int, Field(ge=0, description="Items to skip, from next_offset")] = 0,
) -> ItemPage:
    """Search items by keyword. Use to find an item's id before calling service_get_item.
    Not for listing every item: use service_list_items."""
    page = await api.search(query, limit=limit, offset=offset)
    has_more = page["total"] > offset + len(page["items"])
    return ItemPage(
        total=page["total"],
        items=page["items"],
        has_more=has_more,
        next_offset=offset + len(page["items"]) if has_more else None,
    )
```

- Many arguments: take one Pydantic model parameter (`def add_item(item: NewItem)`); it arrives validated.
- Write tools: `ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)` for create; `destructive_hint=True` for delete/overwrite.
- All wire types are snake_case attributes in v2 (`result.is_error`, `tool.input_schema`); the JSON stays camelCase.

## Structured output

The return annotation decides it. Return a Pydantic model (or `TypedDict`, dataclass, `dict[str, T]`) and the SDK publishes its JSON Schema as `outputSchema`, sends the value as `structured_content`, and puts the JSON in `content` for the model. A primitive return (`-> int`, `-> str`) is wrapped as `{"result": value}`. See https://py.sdk.modelcontextprotocol.io/servers/structured-output/.

## Errors

| Raise | Who sees it | Use for |
|---|---|---|
| `ToolError` (`mcp.server.mcpserver.exceptions`) | The model: `is_error=True`, your message prefixed with the tool name | Anything a better call could fix — unknown id, bad combination, upstream timeout |
| `MCPError(code=..., message=...)` (`from mcp import MCPError`) | The host, as a JSON-RPC error; the model gets nothing | Requests no retry can fix — missing client capability, server not ready |
| Anything else | The model gets only `Error executing tool <name>`; the traceback is logged at ERROR | Bugs |

Never `return` an error string — it has `is_error=False` and reads as success. Map upstream failures once, in the shared client:

```python
import httpx2

from mcp.server.mcpserver.exceptions import ToolError

MESSAGES = {
    401: "Authentication failed. Check the SERVICE_API_KEY environment variable.",
    403: "Permission denied. The API key lacks the scope this call needs.",
    404: "Not found. Check the id; get one from service_search_items.",
    429: "Rate limited. Wait 30 s or lower `limit`.",
}


async def get_json(client: httpx2.AsyncClient, path: str, **params) -> dict:
    try:
        resp = await client.get(path, params=params, timeout=30)
        resp.raise_for_status()
    except httpx2.HTTPStatusError as e:
        code = e.response.status_code
        raise ToolError(MESSAGES.get(code, f"Service returned HTTP {code}: {e.response.text[:300]}")) from e
    except httpx2.TimeoutException as e:
        raise ToolError("Request timed out after 30 s. Narrow the query or lower `limit`.") from e
    return resp.json()


CHARACTER_LIMIT = 50_000


def truncate(text: str) -> str:
    if len(text) <= CHARACTER_LIMIT:
        return text
    return text[:CHARACTER_LIMIT] + f"\n\n[Truncated {len(text) - CHARACTER_LIMIT} chars; narrow the query or page with offset.]"
```

Resources raise `ResourceNotFoundError` (same module as `ToolError`) for a miss; the SDK answers `-32602` with the URI in `data`.

## Run: stdio and Streamable HTTP

```python
if __name__ == "__main__":
    mcp.run()                                            # stdio (default)
    # mcp.run(transport="streamable-http", port=8000)    # http://127.0.0.1:8000/mcp
```

- Keep `run()` under the `__main__` guard: `mcp dev`, `mcp run`, `mcp install` and tests import the file.
- Transport options (`host`, `port`, `streamable_http_path`, `json_response`, `stateless_http`, `transport_security`) go to `run()` or `streamable_http_app()`, never to `MCPServer(...)` — that's a `TypeError`. `MCPServer` takes what the server *is*: name, instructions, `lifespan`, `log_level`, auth.
- stdio: the SDK diverts flushed `print()` output to stderr while serving, but log with `logging` anyway.
- Behind a real hostname the default DNS-rebinding protection rejects every request (`421 Invalid Host header`) until you allowlist it:

```python
from mcp.server.transport_security import TransportSecuritySettings

security = TransportSecuritySettings(
    allowed_hosts=["mcp.example.com", "mcp.example.com:*"],
    allowed_origins=["https://app.example.com"],   # browsers only
)
app = mcp.streamable_http_app(transport_security=security)   # serve with any ASGI host, e.g. uvicorn
```

A non-localhost `host=` does **not** allowlist anything; it only switches the check off. Both eras (2025 `initialize` clients and 2026-07-28 clients) are served from the same app with nothing to configure.

## Bearer-token auth

The server is an OAuth resource server: it verifies tokens, never issues them.

```python
from pydantic import AnyHttpUrl

from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings


class JWTVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        ...  # verify signature + exp (or call the IdP's introspection endpoint); return None when invalid;
             # set AccessToken.resource from the token's audience


mcp = MCPServer(
    "service_mcp",
    token_verifier=JWTVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl("https://auth.example.com"),
        resource_server_url=AnyHttpUrl("https://mcp.example.com/mcp"),
        required_scopes=["mcp"],
        validate_token_resource=True,   # reject tokens issued for another audience
    ),
)
```

The SDK then serves RFC 9728 metadata at `/.well-known/oauth-protected-resource/mcp`. `token_verifier` and `auth` must be passed together. If your IdP uses its own audience ids, leave `validate_token_resource` off and check `aud` in the verifier.

## Context, lifespan, progress, logging

Add a `ctx: Context` parameter (from `mcp.server.mcpserver`) to any tool; it is hidden from the model.

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from mcp.server.mcpserver import Context


@dataclass
class AppContext:
    http: httpx2.AsyncClient


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[AppContext]:
    async with httpx2.AsyncClient(base_url=API_BASE, headers={"Authorization": f"Bearer {API_KEY}"}) as http:
        yield AppContext(http=http)


mcp = MCPServer("service_mcp", lifespan=lifespan)


@mcp.tool()
async def import_items(urls: list[str], ctx: Context[AppContext]) -> str:
    """Import items from a list of URLs."""
    http = ctx.request_context.lifespan_context.http
    for done, url in enumerate(urls, start=1):
        await get_json(http, url)
        await ctx.report_progress(done, total=len(urls), message=f"Imported {url}")
    return f"Imported {len(urls)} items."
```

- Over Streamable HTTP the lifespan runs **once at startup** and is shared by every request — put pools there, not per-connection resources.
- Logging: standard `logging.getLogger(__name__)`; `MCPServer(..., log_level="DEBUG")` configures the root logger. MCP protocol logging is deprecated — don't add it.

## Asking the user mid-call

Annotate a parameter with `Resolve(fn)`; the resolver returns a value or `Elicit(question, Model)`. The SDK carries the question over whatever the connection supports (input-required on 2026-07-28, push elicitation for legacy clients), and the parameter is invisible to the model.

```python
from mcp.server.mcpserver import (
    AcceptedElicitation, CancelledElicitation, DeclinedElicitation, Elicit, ElicitationResult, Resolve,
)


class Confirm(BaseModel):
    ok: bool


async def confirm_delete(item_id: str) -> Confirm | Elicit[Confirm]:
    return Elicit(f"Delete item {item_id}? This cannot be undone.", Confirm)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True))
async def delete_item(item_id: str, confirm: Annotated[ElicitationResult[Confirm], Resolve(confirm_delete)]) -> str:
    """Delete one item after the user confirms."""
    match confirm:
        case AcceptedElicitation(data=Confirm(ok=True)):
            await api.delete(item_id)
            return f"Deleted {item_id}"
        case AcceptedElicitation() | DeclinedElicitation() | CancelledElicitation():
            return "Not deleted: the user did not confirm."
```

`ctx.elicit()` and `ctx.session.create_message()` raise `NoBackChannelError` on 2026-07-28 connections; prefer `Resolve`.

## Resources

```python
import json

from mcp.server.mcpserver.exceptions import ResourceNotFoundError


@mcp.resource("items://{item_id}")
async def item_resource(item_id: str) -> str:
    """One item as JSON."""
    item = await api.get(item_id)          # dict, or None when the id is unknown
    if item is None:
        raise ResourceNotFoundError(f"No item {item_id!r}")
    return json.dumps(item)
```

Templates are RFC 6570 (`{+path}`, `{?query}`) and reject path traversal in extracted values by default. Resources are read by the host; anything the model should trigger is a tool.

## Test

`Client(mcp)` connects in memory — no transport, no subprocess:

```python
import pytest

from mcp import Client

from server import mcp


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_unknown_id_is_a_tool_error():
    async with Client(mcp, raise_exceptions=True) as client:
        result = await client.call_tool("service_get_item", {"item_id": "missing"})
    assert result.is_error
    assert "service_search_items" in result.content[0].text   # the message names the fix
```

Interactive: `uv run mcp dev server.py` opens the Inspector (needs `npx`). Register with Claude Code via `claude mcp add --transport stdio --env SERVICE_API_KEY=... service -- uv run --directory /abs/path server.py`.

## Migrating from v1

v1.x gets critical fixes only (docs at https://py.sdk.modelcontextprotocol.io/v1/); keep `mcp<2` pinned until migrated. The renames almost every server hits:

- `from mcp.server.fastmcp import FastMCP` → `from mcp.server import MCPServer`; `mcp.server.fastmcp.*` → `mcp.server.mcpserver.*`; `ctx.fastmcp` → `ctx.mcp_server`; `get_context()` removed (declare `ctx: Context`).
- `McpError` → `MCPError(code, message, data)`; `MCPError` raised in a tool is now a protocol error, not a tool result.
- `MCPServer("x", port=...)` → `mcp.run(transport="streamable-http", port=...)`.
- camelCase attributes → snake_case (`inputSchema` → `input_schema`, `isError` → `is_error`).
- `httpx` → `httpx2`; WebSocket transport and experimental Tasks removed.

Search https://py.sdk.modelcontextprotocol.io/migration/ for any other symbol that fails.

# Python MCP Server — Implementation Reference

## Table of Contents
1. [Project Setup](#project-setup)
2. [Server Initialization](#server-initialization)
3. [Tool Registration with FastMCP](#tool-registration-with-fastmcp)
4. [Input Validation with Pydantic](#input-validation-with-pydantic)
5. [Response Formatting](#response-formatting)
6. [Error Handling](#error-handling)
7. [Transport Setup](#transport-setup)
8. [Advanced Features](#advanced-features)
9. [Complete Working Example](#complete-working-example)
10. [Quality Checklist](#quality-checklist)

---

## Project Setup

```bash
# Option A: Using uv (recommended)
uv init my-service-mcp && cd my-service-mcp
uv add mcp httpx pydantic

# Option B: Using pip
mkdir my_service_mcp && cd my_service_mcp
python -m venv venv && source venv/bin/activate
pip install mcp httpx pydantic
```

**Requirements**: Python 3.10+, MCP SDK 1.2.0+

**Project structure**:
```
my_service_mcp/
├── pyproject.toml        # or requirements.txt
├── src/
│   ├── __init__.py
│   ├── server.py         # FastMCP init + tool registration
│   ├── tools/            # One file per tool domain
│   │   ├── users.py
│   │   └── projects.py
│   ├── services/         # API client, shared utilities
│   │   └── api_client.py
│   ├── models.py         # Pydantic input/output models
│   └── constants.py      # API_URL, CHARACTER_LIMIT, etc.
└── README.md
```

---

## Server Initialization

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("my_service_mcp")
```

Naming convention: `{service}_mcp` (lowercase with underscores).

---

## Tool Registration with FastMCP

```python
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List

class SearchItemsInput(BaseModel):
    """Input for searching items."""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )

    query: str = Field(
        ...,
        description="Search term (e.g., 'status:active', 'john')",
        min_length=2,
        max_length=200
    )
    limit: int = Field(
        default=20,
        description="Maximum results to return",
        ge=1,
        le=100
    )
    offset: int = Field(
        default=0,
        description="Number of results to skip for pagination",
        ge=0
    )

@mcp.tool(
    name="service_search_items",
    annotations={
        "title": "Search Items",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True
    }
)
async def service_search_items(params: SearchItemsInput) -> str:
    """Search for items in the service by keyword.

    Args:
        params (SearchItemsInput): Validated search parameters containing:
            - query (str): Search term, 2-200 characters
            - limit (int): Max results, 1-100 (default: 20)
            - offset (int): Pagination offset (default: 0)

    Returns:
        str: JSON response with schema:
        {
            "total": int,
            "count": int,
            "offset": int,
            "items": [{"id": str, "name": str, "status": str}],
            "has_more": bool,
            "next_offset": int | null
        }

    Examples:
        - "Find active projects" → query="status:active"
        - "Search for John" → query="john"

    Errors:
        - 429: Rate limit — wait and retry
        - 404: Resource not found — verify ID
    """
    try:
        data = await api_client.search(
            query=params.query,
            limit=params.limit,
            offset=params.offset
        )

        result = {
            "total": data["total"],
            "count": len(data["items"]),
            "offset": params.offset,
            "items": data["items"],
            "has_more": data["total"] > params.offset + len(data["items"]),
            "next_offset": (
                params.offset + len(data["items"])
                if data["total"] > params.offset + len(data["items"])
                else None
            )
        }
        return json.dumps(result, indent=2)

    except Exception as e:
        return handle_api_error(e)
```

**Key points**:
- The docstring becomes the tool's `description` automatically
- Pydantic handles all input validation — no manual checks needed
- Always include `name` and `annotations` in the decorator
- Always use `async def` for tool functions

---

## Input Validation with Pydantic

Use Pydantic v2 patterns:

```python
from pydantic import BaseModel, Field, field_validator, ConfigDict
from enum import Enum

class ResponseFormat(str, Enum):
    MARKDOWN = "markdown"
    JSON = "json"

class CreateUserInput(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid"
    )

    name: str = Field(
        ...,
        description="User's full name",
        min_length=1,
        max_length=100
    )
    email: str = Field(
        ...,
        description="User's email address",
        pattern=r'^[\w\.-]+@[\w\.-]+\.\w+$'
    )
    role: str = Field(
        default="member",
        description="User role: 'admin', 'member', or 'viewer'"
    )
    tags: Optional[List[str]] = Field(
        default_factory=list,
        description="Optional tags (max 10)",
        max_length=10
    )
    response_format: ResponseFormat = Field(
        default=ResponseFormat.MARKDOWN,
        description="Output format: 'markdown' or 'json'"
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.lower().strip()

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        valid = {"admin", "member", "viewer"}
        if v not in valid:
            raise ValueError(f"Role must be one of: {', '.join(valid)}")
        return v
```

**Pydantic v2 reminders**:
- Use `model_config = ConfigDict(...)` not nested `Config` class
- Use `@field_validator` not deprecated `@validator`
- Use `model_dump()` not deprecated `dict()`
- Validators need `@classmethod` decorator

---

## Response Formatting

```python
def format_users_markdown(users: list[dict]) -> str:
    """Format users as Markdown for human readability."""
    lines = []
    for u in users:
        lines.append(f"### {u['name']} ({u['id']})")
        lines.append(f"- Email: {u['email']}")
        lines.append(f"- Role: {u.get('role', 'member')}")
        lines.append(f"- Active: {'Yes' if u.get('active', True) else 'No'}")
        lines.append("")
    return "\n".join(lines)

def format_users_json(users: list[dict]) -> str:
    """Format users as JSON for programmatic use."""
    return json.dumps(users, indent=2)

CHARACTER_LIMIT = 50_000

def truncate_if_needed(text: str) -> str:
    if len(text) <= CHARACTER_LIMIT:
        return text
    return (
        text[:CHARACTER_LIMIT]
        + f"\n\n[Truncated — {len(text) - CHARACTER_LIMIT} chars omitted. "
        + "Use pagination to see more.]"
    )
```

---

## Error Handling

```python
import httpx

def handle_api_error(e: Exception) -> str:
    """Consistent, actionable error formatting."""
    if isinstance(e, httpx.HTTPStatusError):
        status = e.response.status_code
        match status:
            case 401:
                return "Error: Authentication failed. Check your API key in environment variables."
            case 403:
                return "Error: Permission denied. Your token may lack the required scope."
            case 404:
                return "Error: Resource not found. Verify the ID is correct."
            case 429:
                return "Error: Rate limit exceeded. Wait 30s before retrying, or reduce limit."
            case _:
                return f"Error: API returned status {status}."

    if isinstance(e, httpx.TimeoutException):
        return "Error: Request timed out. Try again or use a smaller page_size."

    if isinstance(e, httpx.ConnectError):
        return "Error: Cannot connect to API. Check service URL and network."

    return f"Error: {type(e).__name__}: {str(e)}"
```

---

## Transport Setup

### stdio (default — local)

```python
if __name__ == "__main__":
    mcp.run()  # stdio is the default transport
```

**Critical**: Never use `print()` — it writes to stdout and corrupts JSON-RPC.
```python
import sys
import logging

# ❌ BAD
print("Processing request")

# ✅ GOOD
print("Processing request", file=sys.stderr)
logging.info("Processing request")  # logging uses stderr by default
```

### Streamable HTTP (remote)

```python
if __name__ == "__main__":
    mcp.run(transport="streamable_http", port=8000)
```

---

## Advanced Features

### Context API

```python
from mcp.server.fastmcp import Context

@mcp.tool()
async def long_search(query: str, ctx: Context) -> str:
    """Search with progress reporting."""
    await ctx.report_progress(0.1, "Starting search...")

    results = await api_client.search(query)
    await ctx.report_progress(0.75, "Formatting results...")

    ctx.log_info(f"Found {len(results)} results")
    return format_results(results)
```

Context capabilities:
- `ctx.report_progress(progress, message)` — Progress updates
- `ctx.log_info()`, `ctx.log_error()`, `ctx.log_debug()` — Logging
- `ctx.elicit(prompt, input_type)` — Request user input
- `ctx.fastmcp.name` — Access server config
- `ctx.read_resource(uri)` — Read MCP resources

### Resource Registration

```python
@mcp.resource("file://documents/{name}")
async def get_document(name: str) -> str:
    """Expose documents as MCP resources."""
    with open(f"./docs/{name}", "r") as f:
        return f.read()

@mcp.resource("config://settings/{key}")
async def get_setting(key: str, ctx: Context) -> str:
    """Configuration as resources with context."""
    settings = await load_settings()
    return json.dumps(settings.get(key, {}))
```

### Lifespan Management

Persistent connections that live across all requests:

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def app_lifespan():
    """Manage DB connections and config for server lifetime."""
    db = await connect_to_database()
    config = load_configuration()
    yield {"db": db, "config": config}
    await db.close()

mcp = FastMCP("my_service_mcp", lifespan=app_lifespan)

@mcp.tool()
async def query_data(query: str, ctx: Context) -> str:
    """Access lifespan resources through context."""
    db = ctx.request_context.lifespan_state["db"]
    results = await db.query(query)
    return format_results(results)
```

### Structured Output Types

```python
from typing import TypedDict
from pydantic import BaseModel

class UserData(TypedDict):
    id: str
    name: str
    email: str

@mcp.tool()
async def get_user(user_id: str) -> UserData:
    """Returns typed data — FastMCP handles serialization."""
    return {"id": user_id, "name": "John Doe", "email": "john@example.com"}
```

---

## Complete Working Example

A minimal weather MCP server:

```python
import json
import httpx
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field, ConfigDict

mcp = FastMCP("weather_mcp")

API_BASE = "https://api.weather.gov"

class GetForecastInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(..., description="Latitude (-90 to 90)", ge=-90, le=90)
    longitude: float = Field(..., description="Longitude (-180 to 180)", ge=-180, le=180)

@mcp.tool(
    name="weather_get_forecast",
    annotations={
        "title": "Get Weather Forecast",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True
    }
)
async def weather_get_forecast(params: GetForecastInput) -> str:
    """Get the weather forecast for a US location by coordinates.

    Args:
        params: Coordinates with latitude and longitude.

    Returns:
        str: Multi-day forecast with temperature, wind, and conditions.
    """
    try:
        async with httpx.AsyncClient() as client:
            # Get forecast URL from coordinates
            point_resp = await client.get(
                f"{API_BASE}/points/{params.latitude},{params.longitude}",
                headers={"User-Agent": "weather-mcp/1.0"}
            )
            point_resp.raise_for_status()
            point_data = point_resp.json()

            forecast_url = point_data.get("properties", {}).get("forecast")
            if not forecast_url:
                return "Error: Could not determine forecast URL. Verify coordinates are in the US."

            # Get actual forecast
            forecast_resp = await client.get(
                forecast_url,
                headers={"User-Agent": "weather-mcp/1.0"}
            )
            forecast_resp.raise_for_status()
            forecast_data = forecast_resp.json()

        periods = forecast_data.get("properties", {}).get("periods", [])[:5]

        lines = []
        for p in periods:
            lines.append(
                f"**{p['name']}**: {p['temperature']}°{p['temperatureUnit']} "
                f"— {p['shortForecast']} (Wind: {p['windSpeed']} {p['windDirection']})"
            )

        return "\n".join(lines) if lines else "No forecast data available."

    except httpx.HTTPStatusError as e:
        return f"Error: Weather API returned status {e.response.status_code}."
    except Exception as e:
        return f"Error: {type(e).__name__}: {str(e)}"

if __name__ == "__main__":
    mcp.run()
```

---

## Quality Checklist

### Design
- [ ] Tool names use `snake_case` with service prefix
- [ ] Comprehensive docstrings (becomes tool description)
- [ ] Docstrings include args, return schema, examples, error cases
- [ ] Annotations set correctly on every tool
- [ ] Error messages are actionable and specific

### Implementation
- [ ] All tools use `@mcp.tool()` with `name` and `annotations`
- [ ] Pydantic models with `Field()` for every parameter
- [ ] `ConfigDict(extra="forbid")` to reject unknown fields
- [ ] Shared API client — no duplicated HTTP logic
- [ ] Pagination with `has_more`, `next_offset`, `total_count`
- [ ] Character limit on large responses
- [ ] All tool functions are `async def`

### Python Quality
- [ ] Full type hints on all functions
- [ ] `httpx` with `async with` context managers
- [ ] `field_validator` with `@classmethod` (Pydantic v2)
- [ ] Constants in `UPPER_CASE` at module level
- [ ] No `print()` — use `logging` or `file=sys.stderr`

### Testing
- [ ] `python -m py_compile server.py` passes
- [ ] Server runs: `python server.py` (stdio) or with `--help`
- [ ] MCP Inspector shows all tools
- [ ] Sample tool calls return expected results
- [ ] Error scenarios handled gracefully

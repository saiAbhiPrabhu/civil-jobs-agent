"""Helpers for function-calling bots (Grok via the xAI API, OpenAI-compatible SDKs, LangChain, etc.).

    from civiljobs.agent import tool_schemas, call_tool
    tools = tool_schemas("responses")       # xAI / OpenAI Responses API shape
    tools = tool_schemas("chat")            # Chat Completions shape
    result = call_tool("search_jobs", {"levels": ["intern"], "location": "MD"})

Schemas are generated from the MCP tool definitions, and calls go through the MCP server
in-process, so arguments are validated exactly the same way as over MCP.
"""

from __future__ import annotations

import asyncio
import copy
import json
from typing import Any

from .mcp_server import mcp


def _simplify(schema: Any) -> Any:
    """Collapse `anyOf: [X, null]` -> X and drop null defaults; friendlier for strict-ish tool parsers."""
    if isinstance(schema, list):
        return [_simplify(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    s = {k: _simplify(v) for k, v in schema.items()}
    any_of = s.get("anyOf")
    if isinstance(any_of, list):
        non_null = [x for x in any_of if not (isinstance(x, dict) and x.get("type") == "null")]
        if len(non_null) == 1 and len(non_null) < len(any_of):
            merged = {k: v for k, v in s.items() if k != "anyOf"}
            merged.update(non_null[0])
            s = merged
    if s.get("default", "x") is None:
        s.pop("default")
    s.pop("title", None)
    return s


async def atool_schemas(fmt: str = "responses") -> list[dict[str, Any]]:
    out = []
    for t in await mcp.list_tools():
        params = _simplify(copy.deepcopy(t.parameters))
        params.setdefault("type", "object")
        params.setdefault("properties", {})
        desc = " ".join((t.description or "").split())
        if fmt == "chat":
            out.append({"type": "function", "function": {"name": t.name, "description": desc, "parameters": params}})
        elif fmt == "responses":
            out.append({"type": "function", "name": t.name, "description": desc, "parameters": params})
        elif fmt == "mcp":
            out.append({"name": t.name, "description": desc, "inputSchema": params})
        else:
            raise ValueError("fmt must be 'responses', 'chat' or 'mcp'")
    return out


def tool_schemas(fmt: str = "responses") -> list[dict[str, Any]]:
    return asyncio.run(atool_schemas(fmt))


async def acall_tool(name: str, arguments: dict[str, Any] | str | None = None) -> dict[str, Any]:
    """Run one tool. Errors come back as {"error": ...} so a bot can show them to the model."""
    if isinstance(arguments, str):
        arguments = json.loads(arguments or "{}")
    try:
        result = await mcp.call_tool(name, arguments or {})
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"[:1500]}
    if result.structured_content is not None:
        sc = result.structured_content
        # FastMCP wraps non-object returns as {"result": ...}
        return sc if isinstance(sc, dict) else {"result": sc}
    texts = [getattr(c, "text", "") for c in result.content or []]
    try:
        return json.loads("".join(texts))
    except Exception:
        return {"result": "".join(texts)}


def call_tool(name: str, arguments: dict[str, Any] | str | None = None) -> dict[str, Any]:
    """Sync wrapper. Inside an existing event loop, use `await acall_tool(...)` instead."""
    return asyncio.run(acall_tool(name, arguments))

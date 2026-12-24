"""Real MCP Streamable HTTP client (mcp 2.x SDK) used by the Genie ordering workflow.

Calls our actual `/mcp` endpoint with the user's Bearer JWT token so the web
assistant executes the exact same MCP protocol path as external clients like
MCP Inspector, Claude Desktop, or Cursor.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def call_mcp_tool(
    tool_name: str,
    arguments: dict[str, Any],
    bearer_token: str,
    mcp_url: str | None = None,
) -> dict[str, Any]:
    """Invoke one tool on the Streamable HTTP MCP server using Bearer authentication."""
    url = mcp_url or get_settings().mcp_server_url
    headers = {"Authorization": f"Bearer {bearer_token}"}

    async with httpx2.AsyncClient(headers=headers, timeout=30.0) as http_client:
        async with streamable_http_client(url, http_client=http_client) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments=arguments)

                if result.is_error:
                    text_parts = [c.text for c in result.content if hasattr(c, "text")]
                    return {
                        "ok": False,
                        "error": " ".join(text_parts) or f"MCP tool '{tool_name}' returned an error.",
                    }

                if getattr(result, "structured_content", None) is not None:
                    data = result.structured_content
                    if isinstance(data, dict) and "result" in data and len(data) == 1:
                        data = data["result"]
                    return {"ok": True, "data": data}

                text_parts = [c.text for c in result.content if hasattr(c, "text")]
                joined = "\n".join(text_parts).strip()
                if joined:
                    try:
                        return {"ok": True, "data": json.loads(joined)}
                    except json.JSONDecodeError:
                        return {"ok": True, "data": {"text": joined}}

                return {"ok": True, "data": {}}


async def list_mcp_tools(bearer_token: str, mcp_url: str | None = None) -> list[dict[str, Any]]:
    """Discover tools from the live Streamable HTTP MCP server."""
    url = mcp_url or get_settings().mcp_server_url
    headers = {"Authorization": f"Bearer {bearer_token}"}

    async with httpx2.AsyncClient(headers=headers, timeout=30.0) as http_client:
        async with streamable_http_client(url, http_client=http_client) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                response = await session.list_tools()
                return [
                    {
                        "name": t.name,
                        "description": t.description,
                        "input_schema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None),
                    }
                    for t in response.tools
                ]

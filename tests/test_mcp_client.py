import asyncio

import pytest
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

from app.providers.swiggy.client import (
    MCPToolCaller,
    MCPToolError,
    SwiggyMCPClient,
    ToolResult,
)
from app.providers.swiggy.config import SwiggyOAuthSettings
from app.providers.swiggy.oauth import SwiggyOAuthClient
from tests.test_swiggy_oauth import FakeStorage


class FakeSession:
    def __init__(self, tools, result):
        self._tools = tools
        self._result = result
        self.calls = []

    async def list_tools(self):
        return ListToolsResult(tools=self._tools)

    async def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        return self._result


def test_caller_preserves_structured_and_text() -> None:
    result = CallToolResult(
        content=[TextContent(type="text", text="hello")],
        structured_content={"a": 1},
    )
    caller = MCPToolCaller(FakeSession([], result))

    out = asyncio.run(caller.call_tool("x", {"k": "v"}))

    assert out == ToolResult(structured={"a": 1}, text="hello")


def test_caller_lists_tools() -> None:
    session = FakeSession([Tool(name="get_addresses", input_schema={})], None)
    caller = MCPToolCaller(session)

    tools = asyncio.run(caller.list_tools())

    assert [t.name for t in tools] == ["get_addresses"]


def test_is_error_raises_tool_error() -> None:
    result = CallToolResult(
        content=[TextContent(type="text", text="boom")],
        structured_content={"error": {"code": "upstream_timeout"}},
        is_error=True,
    )
    caller = MCPToolCaller(FakeSession([], result))

    with pytest.raises(MCPToolError) as excinfo:
        asyncio.run(caller.call_tool("place_food_order", {}))

    assert excinfo.value.structured == {"error": {"code": "upstream_timeout"}}


def test_client_requires_connection() -> None:
    settings = SwiggyOAuthSettings(
        server_url="https://example.test/food",
        redirect_uri="http://127.0.0.1:8765/callback",
        environment="staging",
    )
    client = SwiggyMCPClient(settings, SwiggyOAuthClient(settings, FakeStorage()))

    with pytest.raises(RuntimeError):
        _ = client.caller

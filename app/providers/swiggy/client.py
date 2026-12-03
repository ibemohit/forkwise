import contextlib
from dataclasses import dataclass
from typing import Any, Protocol, Self, runtime_checkable

from mcp import ClientSession
from mcp.client.streamable_http import (
    create_mcp_http_client,
    streamable_http_client,
)
from mcp.types import CallToolResult, ListToolsResult, Tool

from app.providers.swiggy.config import SwiggyOAuthSettings
from app.providers.swiggy.oauth import SwiggyOAuthClient


@dataclass(frozen=True)
class ToolResult:
    """A tool call result preserving both structured and text content."""

    structured: Any
    text: str


class MCPToolError(Exception):
    """A tool-level error (``is_error``) with its structured/text payload.

    Distinct from transport/protocol failures so callers can decide whether the
    error is a definitive business rejection or an uncertain outcome.
    """

    def __init__(self, structured: Any, text: str) -> None:
        super().__init__(text or "tool returned an error")
        self.structured = structured
        self.text = text


@runtime_checkable
class SessionLike(Protocol):
    async def list_tools(self) -> ListToolsResult: ...

    async def call_tool(
        self, name: str, arguments: dict[str, Any] | None = None
    ) -> CallToolResult: ...


def _extract_text(result: CallToolResult) -> str:
    parts: list[str] = []
    for block in result.content or []:
        text = getattr(block, "text", None)
        if isinstance(text, str):
            parts.append(text)
    return "\n".join(parts)


class MCPToolCaller:
    """Thin, testable wrapper over an MCP session.

    ``list_tools`` returns the live tool catalogue; ``call_tool`` invokes a
    discovered tool by name and returns a :class:`ToolResult` that keeps both
    the structured payload and the human-readable text.
    """

    def __init__(self, session: SessionLike) -> None:
        self._session = session

    async def list_tools(self) -> list[Tool]:
        result = await self._session.list_tools()
        return list(result.tools)

    async def call_tool(
        self, name: str, arguments: dict[str, Any] | None = None
    ) -> ToolResult:
        result = await self._session.call_tool(name, arguments)
        structured = getattr(result, "structured_content", None)
        text = _extract_text(result)
        if getattr(result, "is_error", False):
            raise MCPToolError(structured, text)
        return ToolResult(structured=structured, text=text)


class SwiggyMCPClient:
    """Async context manager that owns the authenticated MCP session.

    Lifecycle: ``create_mcp_http_client`` (with the OAuth provider) ->
    ``streamable_http_client`` -> ``ClientSession`` -> ``initialize``. Exit
    unwinds the stack in reverse, closing the session and HTTP client.
    """

    def __init__(
        self,
        settings: SwiggyOAuthSettings,
        oauth_client: SwiggyOAuthClient,
    ) -> None:
        self._settings = settings
        self._oauth = oauth_client
        self._stack: contextlib.AsyncExitStack | None = None
        self._caller: MCPToolCaller | None = None

    async def __aenter__(self) -> Self:
        provider = self._oauth.build_provider()
        http_client = create_mcp_http_client(auth=provider)
        stack = contextlib.AsyncExitStack()
        await stack.enter_async_context(http_client)
        read_stream, write_stream = await stack.enter_async_context(
            streamable_http_client(self._settings.server_url, http_client=http_client)
        )
        session = await stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )
        await session.initialize()
        self._stack = stack
        self._caller = MCPToolCaller(session)
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        stack = self._stack
        self._stack = None
        self._caller = None
        if stack is not None:
            await stack.aclose()

    @property
    def caller(self) -> MCPToolCaller:
        if self._caller is None:
            raise RuntimeError("SwiggyMCPClient is not connected")
        return self._caller

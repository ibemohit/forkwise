import asyncio
import webbrowser
from urllib.parse import parse_qs, urlsplit

from mcp.shared.auth import AuthorizationCodeResult

DEFAULT_TIMEOUT_SECONDS = 300.0
MAX_REQUEST_BYTES = 8192
_LOOPBACK_HOST = "127.0.0.1"
_SUCCESS_BODY = (
    b"<html><body>Authorization complete. You may close this tab.</body></html>"
)


class CallbackError(Exception):
    """Raised when the OAuth callback listener fails (for example, a timeout)."""


class OAuthCallbackListener:
    """One-shot loopback HTTP listener that captures an OAuth redirect.

    The listener binds exactly the host/port/path of ``redirect_uri`` so the
    value matches what was registered with the authorization server. It never
    validates ``state`` or ``iss``; the MCP SDK's ``OAuthClientProvider`` does
    that. The listener only captures and returns the values faithfully.
    """

    def __init__(
        self, redirect_uri: str, timeout: float = DEFAULT_TIMEOUT_SECONDS
    ) -> None:
        parsed = urlsplit(redirect_uri)
        if parsed.scheme not in ("http", "https"):
            raise ValueError("redirect_uri must be an http(s) URL")
        if parsed.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("redirect_uri host must be 127.0.0.1 or localhost")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("redirect_uri has an invalid port") from exc
        if port is None:
            raise ValueError(
                "redirect_uri must include an explicit port so it can be "
                "registered exactly and bound locally"
            )
        self._path = parsed.path or "/"
        self._port = port
        self._timeout = timeout
        self._result: AuthorizationCodeResult | None = None
        self._captured = asyncio.Event()
        self._served = False
        self._server: asyncio.AbstractServer | None = None

    async def run(self) -> AuthorizationCodeResult:
        """Bind the listener, wait for one valid callback, then clean up."""

        self._server = await asyncio.start_server(
            self._handle_client, _LOOPBACK_HOST, self._port
        )
        try:
            await asyncio.wait_for(self._captured.wait(), timeout=self._timeout)
        except TimeoutError as exc:
            raise CallbackError("timed out waiting for the OAuth callback") from exc
        finally:
            self._close_server()
        if self._result is None:  # pragma: no cover - defensive
            raise CallbackError("callback completed without a result")
        return self._result

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            await self._process(reader, writer)
        except (TimeoutError, ValueError, ConnectionError):
            await self._respond(writer, "400 Bad Request")
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):  # pragma: no cover - best effort
                pass

    async def _process(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        if self._served:
            await self._respond(writer, "200 OK", _SUCCESS_BODY)
            return

        try:
            request_line = await asyncio.wait_for(
                reader.readline(), timeout=self._timeout
            )
        except (TimeoutError, ValueError):
            await self._respond(writer, "400 Bad Request")
            return
        if not request_line:
            return
        if len(request_line) > MAX_REQUEST_BYTES:
            await self._respond(writer, "414 URI Too Long")
            return

        parts = request_line.decode("latin-1").strip().split(" ")
        if len(parts) != 3 or parts[2] not in ("HTTP/1.1", "HTTP/1.0"):
            await self._respond(writer, "400 Bad Request")
            return
        method, target, _version = parts
        if method != "GET":
            await self._respond(writer, "405 Method Not Allowed")
            return

        total = len(request_line)
        while True:
            try:
                line = await asyncio.wait_for(reader.readline(), timeout=self._timeout)
            except (TimeoutError, ValueError):
                await self._respond(writer, "400 Bad Request")
                return
            total += len(line)
            if total > MAX_REQUEST_BYTES:
                await self._respond(writer, "431 Request Header Fields Too Large")
                return
            if line in (b"\r\n", b"\n", b""):
                break

        split = urlsplit(target)
        if split.path != self._path:
            await self._respond(writer, "404 Not Found")
            return

        params = parse_qs(split.query, keep_blank_values=True)
        code = params.get("code")
        state = params.get("state")
        iss = params.get("iss")
        if not code or len(code) != 1:
            await self._respond(writer, "400 Bad Request")
            return
        if not state or len(state) != 1:
            await self._respond(writer, "400 Bad Request")
            return
        if iss is not None and len(iss) != 1:
            await self._respond(writer, "400 Bad Request")
            return

        result = AuthorizationCodeResult(
            code=code[0],
            state=state[0],
            iss=iss[0] if iss else None,
        )
        await self._respond(writer, "200 OK", _SUCCESS_BODY)
        if not self._served:
            self._served = True
            self._result = result
            self._captured.set()

    async def _respond(
        self, writer: asyncio.StreamWriter, status: str, body: bytes = b""
    ) -> None:
        headers = (
            f"HTTP/1.1 {status}\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("latin-1")
        writer.write(headers + body)
        await writer.drain()

    def _close_server(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None


async def open_authorization_url(url: str) -> None:
    """Open the authorization URL in a browser without blocking the loop."""

    await asyncio.to_thread(webbrowser.open, url)

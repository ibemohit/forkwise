import asyncio
import contextlib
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
        if parsed.scheme != "http":
            raise ValueError(
                "redirect_uri must use http on a loopback host; https is not "
                "supported because this listener does not configure TLS"
            )
        if parsed.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("redirect_uri host must be 127.0.0.1 or localhost")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("redirect_uri must not contain user information")
        if parsed.query:
            raise ValueError("redirect_uri must not contain a query string")
        if parsed.fragment:
            raise ValueError("redirect_uri must not contain a fragment")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("redirect_uri has an invalid port") from exc
        if port is None:
            raise ValueError(
                "redirect_uri must include an explicit port so it can be "
                "registered exactly and bound locally"
            )
        if not 1 <= port <= 65535:
            raise ValueError(
                "redirect_uri must use an explicit port in the range 1-65535"
            )
        self._path = parsed.path or "/"
        self._port = port
        self._timeout = timeout
        self._result: AuthorizationCodeResult | None = None
        self._captured = asyncio.Event()
        self._bound = asyncio.Event()
        self._startup_error: BaseException | None = None
        self._served = False
        self._server: asyncio.AbstractServer | None = None
        self._handlers: set[asyncio.Task] = set()

    async def wait_ready(self) -> None:
        """Wait until the listening socket is bound and accepting.

        Re-raises any startup failure (for example, a port already in use) so
        the OAuth flow fails fast instead of waiting forever.
        """

        await self._bound.wait()
        if self._startup_error is not None:
            raise self._startup_error

    async def run(self) -> AuthorizationCodeResult:
        """Bind the listener, wait for one valid callback, then clean up."""

        try:
            self._server = await asyncio.start_server(
                self._handle_client, _LOOPBACK_HOST, self._port
            )
        except BaseException as exc:
            self._startup_error = exc
            self._bound.set()
            raise
        self._bound.set()
        try:
            await asyncio.wait_for(self._captured.wait(), timeout=self._timeout)
        except TimeoutError as exc:
            raise CallbackError("timed out waiting for the OAuth callback") from exc
        finally:
            await self._cleanup()
        if self._result is None:  # pragma: no cover - defensive
            raise CallbackError("callback completed without a result")
        return self._result

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._handlers.add(task)
        try:
            await self._process(reader, writer)
        except (TimeoutError, ValueError, ConnectionError):
            with contextlib.suppress(ConnectionError, OSError):
                await self._respond(writer, "400 Bad Request")
        finally:
            try:
                writer.close()
                try:
                    with contextlib.suppress(ConnectionError, OSError):
                        await writer.wait_closed()
                finally:
                    if task is not None:
                        self._handlers.discard(task)
            finally:
                if task is not None:
                    self._handlers.discard(task)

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
        if not code or len(code) != 1 or code[0] == "":
            await self._respond(writer, "400 Bad Request")
            return
        if not state or len(state) != 1 or state[0] == "":
            await self._respond(writer, "400 Bad Request")
            return
        if iss is not None and (len(iss) != 1 or iss[0] == ""):
            await self._respond(writer, "400 Bad Request")
            return

        result = AuthorizationCodeResult(
            code=code[0],
            state=state[0],
            iss=iss[0] if iss else None,
        )

        # Claim the callback atomically: no ``await`` between the check and the
        # assignment, so only one concurrent request can win.
        if self._served:
            await self._respond(writer, "200 OK", _SUCCESS_BODY)
            return
        self._served = True
        self._result = result
        await self._respond(writer, "200 OK", _SUCCESS_BODY)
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

    async def _cleanup(self) -> None:
        server = self._server
        self._server = None
        if server is not None:
            server.close()
            with contextlib.suppress(ConnectionError, OSError):
                await server.wait_closed()

        current = asyncio.current_task()
        others = [task for task in self._handlers if task is not current]
        for task in others:
            if not task.done():
                task.cancel()
        if others:
            await asyncio.gather(*others, return_exceptions=True)


async def open_authorization_url(url: str) -> None:
    """Open the authorization URL in a browser without blocking the loop."""

    await asyncio.to_thread(webbrowser.open, url)

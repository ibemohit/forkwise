import asyncio
import contextlib
import socket

import pytest
from mcp.client.auth import TokenStorage
from mcp.shared.auth import (
    AuthorizationCodeResult,
    OAuthClientInformationFull,
    OAuthToken,
)

from app.providers.swiggy.callback import CallbackError, OAuthCallbackListener
from app.providers.swiggy.config import SwiggyOAuthSettings
from app.providers.swiggy.oauth import SwiggyOAuthClient

TIMEOUT = 5.0


class FakeStorage(TokenStorage):
    def __init__(self) -> None:
        self.tokens: OAuthToken | None = None
        self.client_info: OAuthClientInformationFull | None = None

    async def get_tokens(self) -> OAuthToken | None:
        return self.tokens

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self.tokens = tokens

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return self.client_info

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self.client_info = client_info


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _settings(port: int) -> SwiggyOAuthSettings:
    return SwiggyOAuthSettings(
        server_url="https://example.test/food",
        redirect_uri=f"http://127.0.0.1:{port}/callback",
        environment="staging",
    )


async def _send(port: int, raw: bytes) -> str:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(raw)
    await writer.drain()
    data = await reader.read(4096)
    writer.close()
    try:
        await writer.wait_closed()
    except (ConnectionError, OSError):
        pass
    return data.decode("latin-1")


def test_listener_readiness() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(
        f"http://127.0.0.1:{port}/callback", timeout=TIMEOUT
    )

    async def scenario() -> None:
        task = asyncio.create_task(listener.run())
        await listener.wait_ready()
        assert listener._server is not None
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        await task

    asyncio.run(scenario())


def test_build_provider_uses_settings() -> None:
    port = _free_port()
    client = SwiggyOAuthClient(_settings(port), FakeStorage())

    provider = asyncio.run(_build(client))

    assert provider.context.server_url == "https://example.test/food"
    assert (
        str(provider.context.client_metadata.redirect_uris[0])
        == f"http://127.0.0.1:{port}/callback"
    )


async def _build(client: SwiggyOAuthClient):
    return client.build_provider()


def test_successful_callback_handoff() -> None:
    port = _free_port()
    client = SwiggyOAuthClient(_settings(port), FakeStorage(), timeout=TIMEOUT)
    order: list[str] = []

    async def browser(url: str) -> None:
        order.append("browser")
        assert client._listener is not None
        assert client._listener._server is not None
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )

    client._browser_opener = browser

    async def scenario() -> AuthorizationCodeResult:
        await client.redirect_handler("https://auth.example/authorize")
        order.append("callback")
        return await client.callback_handler()

    result = asyncio.run(scenario())

    assert result.code == "abc"
    assert result.state == "xyz"
    assert order == ["browser", "callback"]
    assert client._task is None


def test_browser_open_failure_cancels_listener() -> None:
    port = _free_port()
    client = SwiggyOAuthClient(_settings(port), FakeStorage(), timeout=TIMEOUT)
    captured: dict[str, OAuthCallbackListener] = {}

    async def browser(url: str) -> None:
        captured["listener"] = client._listener
        raise RuntimeError("browser failed")

    client._browser_opener = browser

    async def scenario() -> None:
        with pytest.raises(RuntimeError):
            await client.redirect_handler("https://auth.example/authorize")

    asyncio.run(scenario())

    assert client._task is None
    assert captured["listener"]._server is None


def test_timeout_propagates() -> None:
    port = _free_port()
    client = SwiggyOAuthClient(_settings(port), FakeStorage(), timeout=0.2)

    async def browser(url: str) -> None:
        return None

    client._browser_opener = browser

    async def scenario() -> None:
        await client.redirect_handler("https://auth.example/authorize")
        with pytest.raises(CallbackError):
            await client.callback_handler()

    asyncio.run(scenario())


def test_outer_cancellation_cleans_up() -> None:
    port = _free_port()
    client = SwiggyOAuthClient(_settings(port), FakeStorage(), timeout=TIMEOUT)
    captured: dict[str, OAuthCallbackListener] = {}
    never = asyncio.Event()

    async def browser(url: str) -> None:
        captured["listener"] = client._listener
        await never.wait()

    client._browser_opener = browser

    async def scenario() -> None:
        task = asyncio.create_task(
            client.redirect_handler("https://auth.example/authorize")
        )
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert client._task is None
    assert captured["listener"]._server is None


def test_start_server_failure_propagates_without_browser() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    port = sock.getsockname()[1]
    client = SwiggyOAuthClient(_settings(port), FakeStorage(), timeout=TIMEOUT)
    called = {"browser": False}

    async def browser(url: str) -> None:
        called["browser"] = True

    client._browser_opener = browser

    async def scenario() -> None:
        with pytest.raises(OSError):
            await client.redirect_handler("https://auth.example/authorize")

    try:
        asyncio.run(scenario())
    finally:
        sock.close()

    assert called["browser"] is False
    assert client._task is None
    assert client._listener is None


def test_listener_startup_failure_unblocks_wait_ready() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    port = sock.getsockname()[1]
    listener = OAuthCallbackListener(
        f"http://127.0.0.1:{port}/callback", timeout=TIMEOUT
    )

    async def scenario() -> None:
        task = asyncio.create_task(listener.run())
        with pytest.raises(OSError):
            await listener.wait_ready()
        with contextlib.suppress(OSError):
            await task
        assert task.done()

    try:
        asyncio.run(scenario())
    finally:
        sock.close()


def test_cleanup_after_successful_handoff() -> None:
    port = _free_port()
    client = SwiggyOAuthClient(_settings(port), FakeStorage(), timeout=TIMEOUT)

    async def browser(url: str) -> None:
        assert client._listener is not None
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )

    client._browser_opener = browser

    async def scenario() -> AuthorizationCodeResult:
        await client.redirect_handler("https://auth.example/authorize")
        result = await client.callback_handler()
        with pytest.raises((ConnectionRefusedError, OSError)):
            await _send(
                port, b"GET /callback?code=x&state=y HTTP/1.1\r\nHost: x\r\n\r\n"
            )
        return result

    result = asyncio.run(scenario())

    assert result.code == "abc"
    assert client._task is None
    assert client._listener is None

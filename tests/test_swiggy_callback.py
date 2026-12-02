import asyncio
import socket

import pytest

from app.providers.swiggy.callback import (
    CallbackError,
    OAuthCallbackListener,
)

TIMEOUT = 5.0


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _redirect_uri(port: int) -> str:
    return f"http://127.0.0.1:{port}/callback"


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


async def _start(listener: OAuthCallbackListener):
    task = asyncio.create_task(listener.run())
    await asyncio.sleep(0.05)
    return task


def test_successful_callback_parsing() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        response = await _send(
            port,
            b"GET /callback?code=abc&state=xyz&iss=https://issuer.example "
            b"HTTP/1.1\r\nHost: localhost\r\n\r\n",
        )
        result = await task
        return response, result

    response, result = asyncio.run(scenario())

    assert "200" in response
    assert result.code == "abc"
    assert result.state == "xyz"
    assert result.iss == "https://issuer.example"


def test_wrong_path_is_rejected_then_succeeds() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        wrong = await _send(
            port, b"GET /wrong?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        right = await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        return wrong, right, result

    wrong, right, result = asyncio.run(scenario())

    assert "404" in wrong
    assert "200" in right
    assert result.code == "abc"


def test_missing_parameter_is_rejected() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        missing = await _send(
            port, b"GET /callback?code=abc HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        return missing, result

    missing, result = asyncio.run(scenario())

    assert "400" in missing
    assert result.state == "xyz"


def test_duplicate_parameter_is_rejected() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        duplicate = await _send(
            port,
            b"GET /callback?code=a&code=b&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n",
        )
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        return duplicate, result

    duplicate, result = asyncio.run(scenario())

    assert "400" in duplicate
    assert result.code == "abc"


def test_malformed_request_is_rejected() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        bad = await _send(port, b"GARBAGE\r\n\r\n")
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        return bad, result

    bad, result = asyncio.run(scenario())

    assert "400" in bad
    assert result.code == "abc"


def test_oversized_request_is_rejected() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        huge = b"GET /callback?" + b"a" * 9000 + b" HTTP/1.1\r\nHost: x\r\n\r\n"
        oversized = await _send(port, huge)
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        return oversized, result

    oversized, result = asyncio.run(scenario())

    assert "414" in oversized
    assert result.code == "abc"


def test_timeout_raises_callback_error() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=0.2)

    async def scenario():
        with pytest.raises(CallbackError):
            await listener.run()

    asyncio.run(scenario())


def test_one_time_use_and_cleanup() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        with pytest.raises((ConnectionRefusedError, OSError)):
            await _send(
                port,
                b"GET /callback?code=second&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n",
            )
        return result

    result = asyncio.run(scenario())

    assert result.code == "abc"
    assert listener._server is None


def test_non_loopback_host_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("http://example.com/callback")


def test_missing_port_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("http://127.0.0.1/callback")

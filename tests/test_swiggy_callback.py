import asyncio
import contextlib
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


def test_https_redirect_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("https://127.0.0.1:8765/callback")


def test_query_string_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("http://127.0.0.1:8765/callback?x=1")


def test_fragment_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("http://127.0.0.1:8765/callback#frag")


def test_userinfo_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("http://user:pass@127.0.0.1:8765/callback")


def test_port_zero_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("http://127.0.0.1:0/callback")


def test_valid_port_1_accepted() -> None:
    listener = OAuthCallbackListener("http://127.0.0.1:1/callback")
    assert listener._port == 1


def test_valid_port_8765_accepted() -> None:
    listener = OAuthCallbackListener("http://127.0.0.1:8765/callback")
    assert listener._port == 8765


def test_valid_port_65535_accepted() -> None:
    listener = OAuthCallbackListener("http://127.0.0.1:65535/callback")
    assert listener._port == 65535


def test_port_65536_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("http://127.0.0.1:65536/callback")


def test_non_numeric_port_rejected() -> None:
    with pytest.raises(ValueError):
        OAuthCallbackListener("http://127.0.0.1:notaport/callback")


def test_handler_wait_closed_blocked_cancelled() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    closed = False

    class _BlockingWriter:
        def close(self) -> None:
            nonlocal closed
            closed = True

        async def wait_closed(self) -> None:
            never = asyncio.Event()
            await never.wait()

    async def scenario() -> None:
        task = asyncio.create_task(
            listener._handle_client(_FakeReader(), _BlockingWriter())
        )
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert closed is True
    assert listener._handlers == set()


class _FakeReader:
    async def readline(self) -> bytes:
        return b""


class _FakeWriter:
    def close(self) -> None:
        pass

    async def wait_closed(self) -> None:
        raise asyncio.CancelledError()


def test_handler_removed_when_wait_closed_cancelled() -> None:
    listener = OAuthCallbackListener(_redirect_uri(_free_port()))

    async def scenario() -> None:
        with pytest.raises(asyncio.CancelledError):
            await listener._handle_client(_FakeReader(), _FakeWriter())

    asyncio.run(scenario())

    assert listener._handlers == set()


def test_empty_code_rejected() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        empty = await _send(
            port, b"GET /callback?code=&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        return empty, result

    empty, result = asyncio.run(scenario())

    assert "400" in empty
    assert result.code == "abc"


def test_empty_state_rejected() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        empty = await _send(
            port, b"GET /callback?code=abc&state= HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        return empty, result

    empty, result = asyncio.run(scenario())

    assert "400" in empty
    assert result.state == "xyz"


def test_empty_iss_rejected() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        empty = await _send(
            port,
            b"GET /callback?code=abc&state=xyz&iss= HTTP/1.1\r\nHost: x\r\n\r\n",
        )
        await _send(
            port, b"GET /callback?code=abc&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
        )
        result = await task
        return empty, result

    empty, result = asyncio.run(scenario())

    assert "400" in empty
    assert result.iss is None


def test_simultaneous_callbacks_capture_one_result() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = await _start(listener)
        first, second = await asyncio.gather(
            _send(
                port, b"GET /callback?code=aaa&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
            ),
            _send(
                port, b"GET /callback?code=bbb&state=xyz HTTP/1.1\r\nHost: x\r\n\r\n"
            ),
        )
        result = await task
        return first, second, result

    first, second, result = asyncio.run(scenario())

    assert "200" in first
    assert "200" in second
    assert result.code in {"aaa", "bbb"}


def test_slow_client_times_out_and_cleans_up() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=0.2)

    async def scenario():
        task = asyncio.create_task(listener.run())
        await asyncio.sleep(0.05)
        _reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"GET /callback?code=abc")
        await writer.drain()
        with pytest.raises(CallbackError):
            await task
        writer.close()
        with contextlib.suppress(ConnectionError, OSError):
            await writer.wait_closed()

    asyncio.run(scenario())

    assert listener._server is None
    assert listener._handlers == set()


def test_run_cancellation_cleans_up() -> None:
    port = _free_port()
    listener = OAuthCallbackListener(_redirect_uri(port), timeout=TIMEOUT)

    async def scenario():
        task = asyncio.create_task(listener.run())
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert listener._server is None
    assert listener._handlers == set()

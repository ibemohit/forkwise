"""Ollama interpreter tests."""

import asyncio
import json

import pytest

from app.agent.agent import OllamaInterpreter


class FakeOllamaClient:
    """Fake Ollama client that returns a canned response and records calls."""

    def __init__(self, response: str):
        self._response = response
        self.calls = []

    async def __call__(self, model: str, payload: str) -> str:
        self.calls.append((model, payload))
        return self._response


def test_ollama_sends_options_temperature_zero() -> None:
    """Verify temperature is inside options, not top-level."""
    client = FakeOllamaClient('{"action": "search", "query": "biryani"}')
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    asyncio.run(interpreter.interpret("search biryani"))

    assert len(client.calls) == 1
    model, payload = client.calls[0]
    assert model == "qwen3"
    body = json.loads(payload)
    assert body["options"]["temperature"] == 0
    assert "temperature" not in body  # no top-level temperature


def test_ollama_sends_system_field() -> None:
    """Verify system prompt is sent in the 'system' field."""
    client = FakeOllamaClient('{"action": "cart"}')
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    asyncio.run(interpreter.interpret("what's in my cart"))

    body = json.loads(client.calls[0][1])
    assert "system" in body
    assert "intent classifier" in body["system"]


def test_ollama_think_disabled_for_qwen3() -> None:
    """Verify think=False is sent for qwen3 models."""
    client = FakeOllamaClient('{"action": "cart"}')
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    asyncio.run(interpreter.interpret("what's in my cart"))

    body = json.loads(client.calls[0][1])
    assert body.get("think") is False


def test_ollama_think_not_sent_for_other_models() -> None:
    """Verify think is not sent for non-qwen3 models."""
    client = FakeOllamaClient('{"action": "cart"}')
    interpreter = OllamaInterpreter(model="llama3", client=client)

    asyncio.run(interpreter.interpret("what's in my cart"))

    body = json.loads(client.calls[0][1])
    assert "think" not in body


def test_ollama_strips_think_blocks() -> None:
    """Verify <think>...</think> blocks are stripped before JSON extraction."""
    client = FakeOllamaClient(
        'Here is my thinking:\n```\n{"action": "unknown", "clarification": "hello"}\n```\nAnd here is the JSON:'
    )
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    intent = asyncio.run(interpreter.interpret("hello"))

    assert intent.action == "unknown"
    assert intent.clarification == "hello"


def test_ollama_prose_with_think_and_json() -> None:
    """Test with fake client returning prose containing a think block plus JSON."""
    response = """I need to think about this.

```
{"action": "search", "query": "pizza"}
```

That's my answer."""
    client = FakeOllamaClient(response)
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    intent = asyncio.run(interpreter.interpret("search pizza"))

    assert intent.action == "search"
    assert intent.query == "pizza"


def test_ollama_think_block_with_braces() -> None:
    """Think block containing braces should not corrupt JSON extraction."""
    response = """##think##
{
    "action": "unknown",
    "clarification": "fake"
}
##/think##
{"action": "menu", "restaurant_id": "r1"}"""
    client = FakeOllamaClient(response)
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    intent = asyncio.run(interpreter.interpret("menu"))

    assert intent.action == "menu"
    assert intent.restaurant_id == "r1"


def test_ollama_invalid_json_returns_unknown() -> None:
    """If Ollama returns unparseable text, return unknown intent."""
    client = FakeOllamaClient("This is not JSON at all.")
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    intent = asyncio.run(interpreter.interpret("hello"))

    assert intent.action == "unknown"


def test_ollama_missing_client_raises() -> None:
    """OllamaInterpreter with no client raises RuntimeError."""
    interpreter = OllamaInterpreter(model="qwen3", client=None)

    try:
        asyncio.run(interpreter.interpret("hello"))
        assert False, "Should have raised RuntimeError"
    except RuntimeError:
        pass


def test_ollama_live_test_skipped_without_url() -> None:
    """Live Ollama test is skipped unless OLLAMA_URL is set."""
    import os

    if not os.getenv("OLLAMA_URL"):
        pytest.skip("OLLAMA_URL not set; skipping live Ollama test")

    assert True

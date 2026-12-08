"""Ollama interpreter tests."""

import asyncio

import pytest

from app.agent.agent import OllamaInterpreter


class FakeOllamaClient:
    """Fake Ollama client that returns a canned response."""

    def __init__(self, response: str):
        self._response = response
        self.calls = []

    async def __call__(self, model: str, payload: dict) -> str:
        self.calls.append((model, payload))
        return self._response


def test_ollama_sends_system_prompt_and_temperature_zero() -> None:
    """Verify the interpreter sends system prompt, temperature 0, JSON schema format."""
    client = FakeOllamaClient('{"action": "search", "query": "biryani"}')
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    asyncio.run(interpreter.interpret("search biryani"))

    assert len(client.calls) == 1
    model, payload = client.calls[0]
    assert model == "qwen3"
    assert payload["temperature"] == 0
    assert "format" in payload
    assert payload["format"]["type"] == "object"
    assert (
        "system prompt" in payload["prompt"].lower()
        or "intent classifier" in payload["prompt"]
    )
    assert "search biryani" in payload["prompt"]


def test_ollama_think_disabled_for_qwen3() -> None:
    """Verify think=False is sent for qwen3 models."""
    client = FakeOllamaClient('{"action": "cart"}')
    interpreter = OllamaInterpreter(model="qwen3", client=client)

    asyncio.run(interpreter.interpret("what's in my cart"))

    assert len(client.calls) == 1
    _, payload = client.calls[0]
    assert payload.get("think") is False


def test_ollama_think_not_sent_for_other_models() -> None:
    """Verify think is not sent for non-qwen3 models."""
    client = FakeOllamaClient('{"action": "cart"}')
    interpreter = OllamaInterpreter(model="llama3", client=client)

    asyncio.run(interpreter.interpret("what's in my cart"))

    assert len(client.calls) == 1
    _, payload = client.calls[0]
    assert "think" not in payload


def test_ollama_strips_think_blocks() -> None:
    """Verify ``` blocks are stripped from the response."""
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

    # This would only run if OLLAMA_URL is set
    assert True

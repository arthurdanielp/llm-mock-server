import socket
import threading
import time

import openai
import pytest
import uvicorn

from llm_mock_server.app import create_app
from llm_mock_server.config import Config

REQUEST = {"model": "local", "messages": [{"role": "user", "content": "Hi"}]}


@pytest.fixture(scope="module")
def sdk():
    config = Config(
        models=["local"],
        default_scenario="ok",
        scenarios={
            "ok": {"content": "Hello 🌍", "chunk_size": 3},
            "busy": {"status": 429, "message": "Try again."},
            "slow": {"content": "Late", "delay_ms": 250},
        },
    )
    server = uvicorn.Server(uvicorn.Config(create_app(config), log_level="warning"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(0.01)
            with openai.OpenAI(
                base_url=f"http://127.0.0.1:{port}/v1", api_key="dummy", max_retries=0,
                timeout=3,
            ) as client:
                yield client
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def test_sdk_models_and_reply(sdk):
    assert [model.id for model in sdk.models.list()] == ["local"]
    reply = sdk.chat.completions.create(**REQUEST)
    assert reply.choices[0].message.content == "Hello 🌍"
    assert reply.usage.total_tokens == 3
    assert reply.usage.simulated is True


def test_sdk_stream(sdk):
    chunks = list(sdk.chat.completions.create(**REQUEST, stream=True))
    assert "".join(c.choices[0].delta.content or "" for c in chunks) == "Hello 🌍"
    assert chunks[-1].choices[0].finish_reason == "stop"


def test_sdk_rate_limit(sdk):
    with pytest.raises(openai.RateLimitError):
        sdk.chat.completions.create(**REQUEST, extra_headers={"X-Mock-Scenario": "busy"})


def test_sdk_timeout_and_latency(sdk):
    headers = {"X-Mock-Scenario": "slow"}
    with pytest.raises(openai.APITimeoutError):
        sdk.chat.completions.create(**REQUEST, extra_headers=headers, timeout=0.05)
    start = time.monotonic()
    result = sdk.chat.completions.create(**REQUEST, extra_headers=headers)
    assert time.monotonic() - start >= 0.24
    assert result.choices[0].message.content == "Late"

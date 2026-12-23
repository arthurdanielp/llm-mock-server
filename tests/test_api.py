import asyncio
import json
import logging
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from llm_mock_server.app import create_app
from llm_mock_server.config import Config, load_config

BODY = {
    "model": "mock-chat",
    "messages": [{"role": "user", "content": "private example"}],
}
CHAT = "/v1/chat/completions"
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("LLM_MOCK_CONFIG", raising=False)
    monkeypatch.delenv("LLM_MOCK_DEFAULT_SCENARIO", raising=False)


def make_client(config=None):
    transport = httpx.ASGITransport(app=create_app(config))
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def client():
    async with make_client() as session:
        yield session


async def test_health_and_docs(client):
    assert (await client.get("/health")).json() == {"status": "ok"}
    assert "SwaggerUIBundle" in (await client.get("/docs")).text
    assert CHAT in (await client.get("/openapi.json")).json()["paths"]


async def test_models(client):
    response = (await client.get("/v1/models")).json()
    assert response["object"] == "list"
    assert [m["id"] for m in response["data"]] == ["mock-chat", "mock-small"]


async def test_repeatable_response_and_privacy(client, caplog):
    caplog.set_level(logging.DEBUG)
    response = await client.post(CHAT, json=BODY)
    assert response.status_code == 200
    assert response.content == (await client.post(CHAT, json=BODY)).content
    data = response.json()
    assert data["choices"][0]["message"] == {
        "role": "assistant",
        "content": "Hello from LLM Mock Server!",
    }
    assert data["usage"] == {
        "prompt_tokens": 2, "completion_tokens": 5, "total_tokens": 7, "simulated": True
    }
    invalid = await client.post(CHAT, json={**BODY, "temperature": 0.5})
    assert invalid.status_code == 400
    assert "private example" not in invalid.text + response.text + caplog.text


@pytest.mark.parametrize("scenario,status", [
    ("bad_request", 400), ("unauthorized", 401), ("rate_limit", 429),
    ("server_error", 500), ("unavailable", 503), ("missing", 400),
])
async def test_errors(client, scenario, status):
    result = await client.post(
        CHAT, json={**BODY, "stream": True}, headers={"X-Mock-Scenario": scenario}
    )
    assert result.status_code == status
    assert result.json()["error"]["message"]


@pytest.mark.parametrize("changes", [
    {"model": "unknown"}, {"model": ""}, {"messages": []}, {"messages": None},
    {"messages": [{"role": "tool", "content": "x"}]},
    {"messages": [{"role": "user", "content": ["x"]}]},
    {"messages": [{"role": "user", "content": "x", "name": "foo"}]},
    {"stream": "false"}, {"tools": []},
])
async def test_invalid_body(client, changes):
    assert (await client.post(CHAT, json={**BODY, **changes})).status_code == 400


async def test_malformed_json(client):
    response = await client.post(CHAT, content=b"{", headers={"Content-Type": "application/json"})
    assert response.status_code == 400


async def test_file_and_override(monkeypatch):
    monkeypatch.setenv("LLM_MOCK_CONFIG", str(Path("examples/config.json")))
    assert load_config().models == ["mock-chat"]
    monkeypatch.setenv("LLM_MOCK_DEFAULT_SCENARIO", "offline")
    async with make_client() as client:
        assert (await client.post(CHAT, json=BODY)).status_code == 503
        reply = await client.post(CHAT, json=BODY, headers={"X-Mock-Scenario": "success"})
        assert reply.json()["choices"][0]["message"]["content"] == "All systems ready."
    monkeypatch.setenv("LLM_MOCK_DEFAULT_SCENARIO", "missing")
    with pytest.raises(ValueError):
        create_app()


@pytest.mark.parametrize("scenario", [
    {"content": "x", "chunk_size": 0}, {"content": "x", "delay_ms": -1},
    {"message": "x", "status": 404}, {"content": "x", "typo": 4},
])
def test_invalid_config(scenario):
    with pytest.raises(ValidationError):
        Config(models=["mock"], default_scenario="ok", scenarios={"ok": scenario})


async def test_sse_and_delays(monkeypatch):
    settings = Config(
        models=["mock-chat"], default_scenario="ok",
        scenarios={"ok": {
            "delay_ms": 200, "content": "olá\n🌍", "chunk_size": 2, "chunk_delay_ms": 30,
        }},
    )
    delays = []

    async def record(seconds):
        delays.append(seconds)

    async with make_client(settings) as client:
        monkeypatch.setattr("llm_mock_server.app.sleep", record)
        result = await client.post(CHAT, json={**BODY, "stream": True})
    assert result.headers["content-type"].startswith("text/event-stream")
    frames = result.text.split("\n\n")
    assert frames[-2:] == ["data: [DONE]", ""]
    choices = [json.loads(f.removeprefix("data: "))["choices"][0] for f in frames[:-2]]
    assert choices[0]["delta"] == {"role": "assistant"}
    assert [c["delta"]["content"] for c in choices[1:-1]] == ["ol", "á\n", "🌍"]
    assert choices[-1]["finish_reason"] == "stop"
    assert delays == [0.2, 0.03, 0.03]


async def test_concurrent_scenarios(client):
    names = ["slow", "success", "rate_limit", "unauthorized"] * 5
    results = await asyncio.gather(*(
        client.post(CHAT, json=BODY, headers={"X-Mock-Scenario": name})
        for name in names
    ))
    assert [r.status_code for r in results] == [200, 200, 429, 401] * 5
    for slow, success in zip(results[::4], results[1::4]):
        assert "Slow response" in slow.text
        assert "Hello from" in success.text

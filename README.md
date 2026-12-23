# LLM Mock Server

[![GitHub Actions](https://github.com/arthurdanielp/llm-mock-server/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/arthurdanielp/llm-mock-server/actions/workflows/ci.yml)
[![Docker Hub pulls](https://img.shields.io/docker/pulls/arthurdanielp/llm-mock-server?logo=docker&label=Docker%20Hub)](https://hub.docker.com/r/arthurdanielp/llm-mock-server)
[![MIT license](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/arthurdanielp/llm-mock-server)](https://github.com/arthurdanielp/llm-mock-server/releases/latest)

[Português](README.pt-BR.md)

Test a chat client locally without a model, provider account or token charges. Return the same text on every run, stream it in chunks, or make one request fail while another succeeds. The server never forwards prompts to an AI provider.

## Run in Docker

```sh
docker run --rm -p 127.0.0.1:8000:8000 arthurdanielp/llm-mock-server:0.1.0
```

In another terminal, try these commands (Bash). The chat reply is `Hello from LLM Mock Server!`.

```sh
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/v1/models
curl -sS http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"mock-chat","messages":[{"role":"user","content":"Hi"}]}'
```

Open [Swagger UI](http://127.0.0.1:8000/docs) or inspect the [OpenAPI schema](http://127.0.0.1:8000/openapi.json). Swagger UI uses CDN assets. The HTTP API works offline once installed.

## Run from source

```sh
git clone https://github.com/arthurdanielp/llm-mock-server.git
cd llm-mock-server
docker compose up --build --wait
```

Stop with `docker compose down`. To run directly with Python 3.12 instead, use the following commands from the repository root. In PowerShell replace the activation line with `.\.venv\Scripts\Activate.ps1`.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[test]"
python -m uvicorn llm_mock_server.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

## Use the official OpenAI Python SDK

With the server running, open a second terminal and activate the same environment, or install the client with `python -m pip install "openai>=1.68,<3"`. Point the client to the local **/v1** URL and use a dummy key. Disabling automatic retries makes each call exercise one scenario once.

```python
from openai import OpenAI

with OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="dummy", max_retries=0) as client:
    reply = client.chat.completions.create(
        model="mock-chat",
        messages=[{"role": "user", "content": "Hi"}],
        extra_headers={"X-Mock-Scenario": "success"},
    )
    print(reply.choices[0].message.content)
```

Run `python examples/client.py` with the default configuration for the [complete example](examples/client.py), including model discovery, streaming and handling HTTP 429.

## Choose a scenario per request

Set `X-Mock-Scenario` on the chat request. It overrides `LLM_MOCK_DEFAULT_SCENARIO`, which overrides `default_scenario` in JSON. No shared counter or scenario switch is involved. Concurrent clients can choose independently.

| Name | Default behavior |
| --- | --- |
| `success` | Fixed reply, HTTP 200 |
| `slow` | Wait 1.5 seconds before replying |
| `timeout` | Wait 10 seconds. Use a shorter client timeout, e.g. `timeout=0.5`, to trigger a client exception |
| `stream` | Five characters per chunk, 80 ms between content chunks when `stream: true` |
| `bad_request` | 400 invalid request |
| `unauthorized` | 401 authentication failure |
| `rate_limit` | 429 rate limit |
| `server_error` | 500 internal error |
| `unavailable` | 503 provider unavailable |

The body flag `stream` controls the response format for every successful scenario. Try a stream and a failure below.

```sh
curl -N http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' -H 'X-Mock-Scenario: stream' \
  -d '{"model":"mock-chat","messages":[{"role":"user","content":"Hi"}],"stream":true}'

curl -i http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' -H 'X-Mock-Scenario: unavailable' \
  -d '{"model":"mock-chat","messages":[{"role":"user","content":"Hi"}]}'
```

## Configure fixtures

Start with [the defaults](llm_mock_server/default.json) or [a smaller example](examples/config.json). Set `LLM_MOCK_CONFIG` to a JSON file path. Compose mounts the selected host file read-only. For example, the following Bash command makes the custom `offline` scenario the default.

```sh
LLM_MOCK_CONFIG=./examples/config.json LLM_MOCK_DEFAULT_SCENARIO=offline docker compose up --build
```

For PowerShell, set `$env:LLM_MOCK_CONFIG = "./examples/config.json"` and `$env:LLM_MOCK_DEFAULT_SCENARIO = "offline"` before starting Compose or Uvicorn. With plain Docker, mount the file and set `LLM_MOCK_CONFIG` to its path **inside** the container.

- `models` is a nonempty list of unique IDs. `default_scenario` must name a key in `scenarios`. Names accept ASCII letters, digits, dots, underscores, slashes and hyphens.
- A reply requires string `content`. Optional `chunk_size` defaults to 8 characters (minimum 1). An error requires `status` from the table and a nonempty `message`.
- `delay_ms` applies before either kind of response. `chunk_delay_ms` applies between streamed content chunks. Both default to zero and take nonnegative integers. Invalid configuration fails startup. Restart after edits.

## API subset and limits

| Route | Contract |
| --- | --- |
| `GET /health` | Returns `{"status":"ok"}` independently of chat scenarios |
| `GET /v1/models` | Lists configured IDs in order. Defaults are `mock-chat` and `mock-small` |
| `POST /v1/chat/completions` | JSON with required `model` and nonempty `messages` array. Each message has `role` (`system`, `user` or `assistant`) and string `content`. Optional boolean `stream` defaults to false |

All models share the same fixtures. The server returns one assistant choice with fixed ID and timestamp. Non-streamed `usage.simulated` is true. Counts are whitespace-separated words in message contents and reply text, unsuitable for billing or token limits. SSE sends a role, content deltas, a final `stop` and `[DONE]` without usage. Errors are JSON with an `error` object even in streaming mode.

This is a limited OpenAI-style interface. Unknown models, scenarios, invalid bodies and extra fields (including `temperature`, `max_tokens`, `tools`, `stream_options` and multimodal content) return 400. No Responses API, embeddings, inference, real authentication, quotas or persisted history. Prompts are not logged by the app by default. Keep the server on loopback and use synthetic data.

## Test and contribute

Run `python -m pytest -q` after installing the test extra. The suite includes concurrent requests and SDK integration against a temporary local Uvicorn server. CI also builds and checks the Docker container. See [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the [changelog](CHANGELOG.md).

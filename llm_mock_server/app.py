import json
from asyncio import sleep
from typing import Annotated, Literal

from fastapi import FastAPI, Header
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from .config import Config, Reply, load_config

ERROR_TYPES = {
    400: "invalid_request_error",
    401: "authentication_error",
    429: "rate_limit_error",
    500: "server_error",
    503: "service_unavailable_error",
}


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    model: str = Field(min_length=1)
    messages: list[Message] = Field(min_length=1)
    stream: bool = False


def error(status: int, message: str):
    kind = ERROR_TYPES[status]
    return JSONResponse(
        {"error": {"message": message, "type": kind, "param": None, "code": kind}},
        status_code=status,
    )


def usage(messages: list[Message], content: str):
    prompt = sum(len(message.content.split()) for message in messages)
    completion = len(content.split())
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
        "simulated": True,
    }


async def events(metadata: dict, reply: Reply):
    def chunk(delta: dict, finish_reason=None):
        payload = {
            **metadata,
            "object": "chat.completion.chunk",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    yield chunk({"role": "assistant"})
    for start in range(0, len(reply.content), reply.chunk_size):
        if start and reply.chunk_delay_ms:
            await sleep(reply.chunk_delay_ms / 1000)
        yield chunk({"content": reply.content[start : start + reply.chunk_size]})
    yield chunk({}, "stop")
    yield "data: [DONE]\n\n"


def create_app(config: Config | None = None) -> FastAPI:
    settings = config or load_config()
    app = FastAPI(
        title="LLM Mock Server",
        version="0.1.0",
        description="Local chat fixtures. Token counts are simulated. No API key required.",
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # Never reflect prompts, invalid field values or request bodies.
        return error(400, "Invalid request. Check the supported fields at /docs.")

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/v1/models")
    async def models():
        return {
            "object": "list",
            "data": [
                {"id": name, "object": "model", "created": 0, "owned_by": "mock"}
                for name in settings.models
            ],
        }

    @app.post(
        "/v1/chat/completions",
        responses={
            200: {"content": {"text/event-stream": {}}},
            **{status: {"description": kind} for status, kind in ERROR_TYPES.items()},
        },
    )
    async def chat(
        body: ChatRequest,
        x_mock_scenario: Annotated[
            str | None, Header(description="Scenario name for this request only")
        ] = None,
    ):
        """Set stream=true for SSE. All models use the selected scenario."""
        name = settings.default_scenario if x_mock_scenario is None else x_mock_scenario
        scenario = settings.scenarios.get(name)
        if scenario is None:
            return error(400, "Unknown scenario.")
        if body.model not in settings.models:
            return error(400, "Unknown model.")
        if scenario.delay_ms:
            await sleep(scenario.delay_ms / 1000)
        if not isinstance(scenario, Reply):
            return error(scenario.status, scenario.message)

        metadata = {"id": "chatcmpl-mock", "created": 0, "model": body.model}
        if body.stream:
            return StreamingResponse(
                events(metadata, scenario),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        return {
            **metadata,
            "object": "chat.completion",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": scenario.content},
                    "finish_reason": "stop",
                }
            ],
            "usage": usage(body.messages, scenario.content),
        }

    return app

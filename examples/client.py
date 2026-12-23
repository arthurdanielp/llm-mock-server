"""Run with python examples/client.py against the default local server."""

from openai import OpenAI, RateLimitError

with OpenAI(
    base_url="http://127.0.0.1:8000/v1", api_key="dummy", max_retries=0, timeout=5
) as client:
    print([model.id for model in client.models.list()])
    messages = [{"role": "user", "content": "Hello!"}]
    reply = client.chat.completions.create(model="mock-chat", messages=messages)
    print(reply.choices[0].message.content)
    print("Simulated usage:", reply.usage)

    stream = client.chat.completions.create(
        model="mock-chat",
        messages=messages,
        stream=True,
        extra_headers={"X-Mock-Scenario": "stream"},
    )
    for chunk in stream:
        print(chunk.choices[0].delta.content or "", end="", flush=True)
    print()

    try:
        client.chat.completions.create(
            model="mock-chat",
            messages=messages,
            extra_headers={"X-Mock-Scenario": "rate_limit"},
        )
    except RateLimitError as exc:
        print("Simulated HTTP", exc.status_code)

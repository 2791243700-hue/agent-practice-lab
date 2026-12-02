import json

import httpx
import pytest
from pydantic import SecretStr

from agent_school.contracts import ModelAccess


def probe_message(body):
    if body.get("tools") and body["messages"][-1]["role"] != "tool":
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "check-call",
                    "type": "function",
                    "function": {"name": "connection_probe", "arguments": '{"value":"ok"}'},
                }
            ],
        }
    return {"role": "assistant", "content": "ok"}


def probe_stream(message, *, finish=True):
    delta = dict(message)
    calls = delta.pop("tool_calls", [])
    parts = [delta]
    if calls:
        call = calls[0]
        name = call["function"]["name"]
        arguments = call["function"]["arguments"]
        delta["tool_calls"] = [{"index": 0, **call, "function": {"name": name, "arguments": arguments[:5]}}]
        parts.append({"tool_calls": [{"index": 0, "function": {"arguments": arguments[5:]}}]})
    frames = [{"choices": [{"index": 0, "delta": part, "finish_reason": None}]} for part in parts]
    if finish:
        frames.extend(
            [
                {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if calls else "stop"}]},
                {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}},
            ]
        )
    data = "".join(f"data: {json.dumps(frame)}\r\n\r\n" for frame in frames)
    return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, text=data + "data: [DONE]\n\n")


async def test_connection_check_requires_successful_tool_roundtrip_and_hides_provider_errors():
    from agent_school.runtime.model_connector import ModelConnector

    def handle(request):
        body = json.loads(request.content)
        message = {"role": "assistant", "content": "ok"}
        if body["stream"]:
            return probe_stream(message)
        return httpx.Response(200, json={"choices": [{"message": message}]})

    access = ModelAccess(
        base_url="https://model.example/v1", model="test", api_key=SecretStr("private-key-123")
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        result = await ModelConnector(client).check(access)
    assert result["text_ok"] and not result["tools_ok"]
    assert result["error_code"] == "MODEL_INCOMPATIBLE"

    def unauthorized(request):
        return httpx.Response(401, json={"error": {"message": "private-key-123"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(unauthorized)) as client:
        result = await ModelConnector(client).check(access)
    assert result["error_code"] == "MODEL_AUTH_FAILED"
    assert "private-key-123" not in str(result)


async def test_connection_check_replays_streamed_noop_call_with_tool_result():
    from agent_school.runtime.model_connector import ModelConnector

    requests = []

    def handle(request):
        body = json.loads(request.content)
        requests.append(body)
        message = probe_message(body)
        if body["stream"]:
            return probe_stream(message)
        return httpx.Response(200, json={"choices": [{"message": message}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        result = await ModelConnector(client).check(
            ModelAccess(base_url="https://model.example/v1", model="test", api_key=SecretStr("private-key"))
        )
    assert result["tools_ok"]
    assert result["status"] == "passed"
    assert [request["stream"] for request in requests] == [False, True, True]
    assert "stream_options" not in requests[0]
    assert requests[1]["stream_options"] == requests[2]["stream_options"] == {"include_usage": True}
    assert requests[1]["tools"] == requests[2]["tools"]
    assistant, tool = requests[2]["messages"][-2:]
    assert assistant["role"] == "assistant"
    assert assistant["tool_calls"] == [
        {
            "id": "check-call",
            "type": "function",
            "function": {"name": "connection_probe", "arguments": '{"value":"ok"}'},
        }
    ]
    assert tool == {"role": "tool", "tool_call_id": "check-call", "content": '{"ok":true}'}


@pytest.mark.parametrize("broken_turn", ["tool", "final"])
async def test_connection_check_rejects_a_buffered_response_on_streaming_turns(broken_turn):
    from agent_school.runtime.model_connector import ModelConnector

    def handle(request):
        body = json.loads(request.content)
        message = probe_message(body)
        if body["stream"] and broken_turn == "final" and message.get("tool_calls"):
            return probe_stream(message)
        return httpx.Response(200, json={"choices": [{"message": message}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        result = await ModelConnector(client).check(
            ModelAccess(base_url="https://model.example/v1", model="test", api_key=SecretStr("test-only"))
        )
    assert result["text_ok"] and not result["tools_ok"]
    assert result["error_code"] == "MODEL_INCOMPATIBLE"


@pytest.mark.parametrize("case", ["wrong-arguments", "truncated-tool", "truncated-final"])
async def test_connection_check_rejects_invalid_tool_round_trip(case):
    from agent_school.runtime.model_connector import ModelConnector

    def handle(request):
        body = json.loads(request.content)
        message = probe_message(body)
        if not body["stream"]:
            return httpx.Response(200, json={"choices": [{"message": message}]})
        calls = message.get("tool_calls")
        if calls and case == "wrong-arguments":
            calls[0]["function"]["arguments"] = '{"value":"no"}'
        return probe_stream(message, finish=case != ("truncated-tool" if calls else "truncated-final"))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        result = await ModelConnector(client).check(
            ModelAccess(base_url="https://model.example/v1", model="test", api_key=SecretStr("test-only"))
        )
    assert result["text_ok"] and not result["tools_ok"]
    assert result["error_code"] == "MODEL_INCOMPATIBLE"


@pytest.mark.parametrize("base_url", ["https://api.deepseek.com", "https://api.deepseek.com/v1"])
async def test_deepseek_check_disables_default_thinking_for_standard_tool_calls(base_url):
    from agent_school.runtime.model_connector import ModelConnector

    requests = []

    def handle(request):
        body = json.loads(request.content)
        requests.append(body)
        if body.get("thinking") != {"type": "disabled"}:
            return httpx.Response(
                400, json={"error": {"message": "Thinking mode does not support this tool_choice"}}
            )
        message = probe_message(body)
        if body["stream"]:
            return probe_stream(message)
        return httpx.Response(200, json={"choices": [{"message": message}]})

    access = ModelAccess(base_url=base_url, model="deepseek-flash", api_key=SecretStr("test-only"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        result = await ModelConnector(client).check(access)
    assert result["status"] == "passed"
    assert len(requests) == 3
    assert requests[2]["messages"][-1]["role"] == "tool"


@pytest.mark.parametrize(
    "base_url,expected",
    [
        ("https://api.deepseek.com", {"thinking": {"type": "disabled"}}),
        ("https://api.deepseek.com/v1", {"thinking": {"type": "disabled"}}),
        ("https://model.example/v1", None),
        ("https://api.deepseek.com.example/v1", None),
    ],
)
async def test_runtime_uses_same_provider_mode_as_connection_check(base_url, expected):
    from agent_school.contracts import RuntimeRequest
    from agent_school.runtime.agentscope_runtime import make_model

    request = RuntimeRequest(
        run_id="test-run",
        attempt_id="test-attempt",
        messages=[],
        allowed_tools=[],
        settings={"temperature": 0.3},
        model=ModelAccess(base_url=base_url, model="deepseek-flash", api_key=SecretStr("test-only")),
    )
    model = make_model(request)
    try:
        assert model.extra_body == expected
    finally:
        await model.client.close()

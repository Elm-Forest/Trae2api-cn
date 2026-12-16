"""Offline regressions for the opt-in research response policy."""
import json

import pytest

from src import sse


MODEL = "deepseek-v4.1-flash"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def frames(events):
    for name, payload in events:
        yield f"event: {name}"
        yield "data: " + json.dumps(payload)
        yield ""


def run_events(events):
    return events + [("token_usage", {"input_token": 3, "output_token": 5}),
                     ("done", {"finish_reason": "stop"})]


@pytest.mark.anyio
@pytest.mark.parametrize("events, expected", [
    ([("output", {"response": "  "}), ("output", {"response": "  hello"}),
      ("output", {"response": "  hello\n"})], "  hello\n"),
    ([("text_delta", {"delta": "ha"}), ("text_delta", {"delta": "ha"})], "haha"),
    ([("output", {"response": '<think>literal</think><tool_call>{"name":"x","arguments":{}}</tool_call>'})],
      '<think>literal</think><tool_call>{"name":"x","arguments":{}}</tool_call>'),
    ([("request_wait_in_queue", {"position": 3}), ("output", {"response": '{"x":1}'})], '{"x":1}'),
])
async def test_text_preserved(events, expected):
    options = dict(research_clean=True, allowed_tools=[], fail_on_empty=True)
    events = run_events(events)
    result = await sse.collect_nonstream_ide(frames(events), MODEL, **options)
    assert result["choices"][0]["message"]["content"] == expected
    assert not result["choices"][0]["message"].get("tool_calls")
    chunks = [c async for c in sse.translate_ide_stream(frames(events), MODEL, **options)]
    objects = [json.loads(c[6:]) for c in chunks if c.startswith("data: ") and c != "data: [DONE]\n\n"]
    assert "".join(choice["delta"].get("content", "") for obj in objects for choice in obj["choices"]) == expected
    assert chunks[-1] == "data: [DONE]\n\n"


@pytest.mark.anyio
@pytest.mark.parametrize("stream", [False, True])
async def test_unexpected_native_call_fails_closed(stream):
    events = run_events([("output", {"tool_calls": [{"id": "x", "function": {"name": "read", "arguments": "{}"}}]})])
    with pytest.raises(sse.InvalidNativeToolArguments) as error:
        if stream:
            async for _ in sse.translate_ide_stream(frames(events), MODEL, research_clean=True):
                pass
        else:
            await sse.collect_nonstream_ide(frames(events), MODEL, research_clean=True)
    assert not error.value.retryable
    assert error.value.observed_model_event


@pytest.mark.anyio
async def test_missing_terminal_fails():
    with pytest.raises(sse.IncompleteUpstreamResponse):
        await sse.collect_nonstream_ide(frames([("output", {"response": "partial"})]), MODEL,
                                        research_clean=True, fail_on_empty=True)

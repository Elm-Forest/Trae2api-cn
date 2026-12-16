# Research-clean LLM evaluation gateway

**Purpose: models are experiment subjects, not research planners or reviewers.** The gateway gives an OpenAI-compatible interface to fixed model IDs for benchmark runs. It is deliberately text-only so a separate research Harness cannot accidentally contaminate a model's input with its own tool definitions or agent instructions.

## Deploy, one Docker container

```sh
# Keep the same local key; DO NOT check it into Git.
chmod 600 ~/.config/trae_key
./scripts/deploy_research_clean.sh
python3 scripts/check_research_clean.py
```

The deployment explicitly limits Trae to four simultaneous model requests per account (`TRAE_MODEL_REQUEST_PARALLEL_LIMIT=4`). This limit is shared by **all local clients** using the relay. A 4-worker Research3 grading job plus a 3-worker Research1 benchmark job will compete for the same four sessions and may fail with `Trae account session slot busy: parallel limit reached`; **do not raise the configured limit to conceal upstream account capacity**. Coordinate workloads or defer one cohort. The experiment workspace includes a fail-closed socket-capacity preflight.

The container configures `STREAM_TIMEOUT=480` seconds for slow reasoning-heavy upstream responses; callers must separately use an equal-or-larger socket timeout for requests where that is needed. The upstream gateway may bill hidden reasoning tokens beyond the submitted `max_tokens`. This is not a guaranteed compute budget: inspect `usage.completion_tokens_details.reasoning_tokens` and apply a run-level token cap in the experiment harness. Never conceal these tokens or recode them as visible output.

Base URL: `http://127.0.0.1:8000/v1`. Container: `trae2api`. Persistent volume: `trae2api-data`. Docker binds the port to local `127.0.0.1` only. The deployment script creates a temporary `--env-file` derived from `~/.config/trae_key`, removes it immediately, and leaves the original key unchanged. The API key is still inspectable by Docker administrators in the process environment. Do not publish it.

`TRAE_RESEARCH_CLEAN=1` pins `UPSTREAM_MODE=ide`, disables fallback and automatic model switching, disallows `auto`, rejects caller-supplied `tools`, `tool_choice`, `parallel_tool_calls`, `client_context`, tool-result history and non-text message parts. Any rejected request returns HTTP 400; it is never silently sanitized and evaluated as a different experiment.

The relay transmits only user-supplied message contents and roles, with required routing/session metadata. An outbound invariant checks each role and text block and forbids injected tool schemas. The selected upstream endpoint is **`/api/agent/v3/llm_utils_chat`**, not `/api/ide/v2/llm_raw_chat` and not Remote `/chat_sessions`. This eliminates local Agent-harness prompt pollution, but **cannot verify that TRAE's own servers add no hidden prompts**. These test results should not be described as equivalent to a direct vendor foundation-model API.

## Response fidelity

Clean mode uses the shared IDE SSE transport, but bypasses text-encoded tool
recognition and embedded markup rewriting. Literal JSON/XML (including
`<think>` and tool-call examples) in model text is preserved; explicit
upstream reasoning fields are kept separate when requested. Queue notices
are not model output. Unexpected structured native tool events fail the turn
without replay. Explicit text deltas are appended even when repeated; the
legacy untyped `response` field still uses prefix-based cumulative snapshot
detection, so ambiguous provider framing cannot guarantee byte-level fidelity.
Missing terminal events are errors. Existing provider-identity and usage
handling remains shared with normal mode.

Run the offline regression suite with:
```sh
python -m pytest -q tests/test_research_clean.py tests/test_research_response.py
```

## Model identity and test evidence

Three mandatory models: `glm-5.3-flash`, `deepseek-v4.1-flash`, `qwen3.8-flash`. In the earlier controlled clean adapter each passed **20/20** real calls (12 serial, 8 with at most 2 concurrent) on 2026-11-24, plus multi-turn-history and ~1.4K-token-long-prompt tests. The integrated fork was built and independently called successfully as well. Qwen3.8-Flash uses function `solo_agent` because it is not exposed in the `solo_work_lite` catalog; the other two use `solo_work_lite`.

Additional models tested as **experimental baselines**, not evaluators: DeepSeek-V4-Pro-Official, DeepSeek-V4-Flash-Official, GLM-5.3, GLM-5.3-FlashX, Qwen3.8-Max, Doubao-Seed-2.1-Pro/Turbo/Evolving, MiniMax-M3.1-Flash, Kimi-K3, MiMo-V2.6-Flash/Pro, and Step-5-Preview. These have shorter smoke evidence and are not granted the same statistical stability status as the mandatory three. `glm-5.4`, `qwen4-max`, `kimi-k3.1-pro` returned upstream 1005 during checks; do not claim they are available. The `minimax-m3` plain response can include `<think>...</think>` and needs special output-format validation.

For valid benchmark comparisons fix the `model` string, dataset version, prompts and any optional explicit system instruction, decoding controls, random seed when supported, timestamps, usage accounting, and store the returned model and (when present) upstream provider model ID. Do not silently use a different model when a name errors. Concurrent throughput and high-load rate limits are **not** established by these short tests.

### Python client example

```python
from pathlib import Path
from openai import OpenAI
client = OpenAI(
    base_url='http://127.0.0.1:8000/v1',
    api_key=(Path.home()/'.config/trae_key').read_text().strip(),
)
response = client.chat.completions.create(
    model='qwen3.8-flash',
    messages=[{'role':'user','content':'Reply exactly OK'}],
    max_tokens=128,
)
assert response.model == 'qwen3.8-flash'
print(response.choices[0].message.content)
```

This **is not a tools API for Agent execution**. To test an Agent policy, have the experimental Harness execute tools and then explicitly decide what plain text to include in each evaluated model request; the relay will reject native tool calls/tool result messages by design. If your benchmark requires genuine function calling as a model behavior, use a separately verified, clearly labelled tool-aware backend instead.

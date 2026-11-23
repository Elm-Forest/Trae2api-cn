"""Opt-in, fail-closed text-only transport for reproducible LLM experiments.

This constrains *the relay's outbound payload*, not any opaque upstream policy.
The upstream transport is llm_utils_chat; it is not the vendor's raw API.
"""
from __future__ import annotations

import os
from collections.abc import Mapping, Sequence


def enabled() -> bool:
    return os.getenv('TRAE_RESEARCH_CLEAN', '').strip().lower() in ('1','true','yes','on')


FUNCTION_OVERRIDES = {
    # Verified on this account: qwen3.8-flash is absent from solo_work_lite.
    'qwen3.8-flash': 'solo_agent',
    # For a bound Kimi -auto descriptor, use the matching Solo function.
    'kimi-k3.1-pro': 'solo_agent',
}


def function_for_model(model: str) -> str:
    return FUNCTION_OVERRIDES.get(str(model).casefold(), 'solo_work_lite')


def validate(messages: Sequence[Mapping], options: Mapping, model: str) -> None:
    if not model or str(model).strip().lower() in ('auto','work','auto-work','solo-work'):
        raise ValueError('research clean mode requires an explicit model ID')
    forbidden = ('tools','tool_choice','parallel_tool_calls','_inherited_tools',
                 'client_context','clientContext','_traework_custom_model',
                 '_traecode_native_tools','_inherited_tool_calls','_traecode_raw_chat_function')
    flagged = [key for key in forbidden if key in options]
    if not isinstance(messages, (list, tuple)) or not messages:
        flagged.append('empty_or_invalid_messages')
    for msg in messages or ():
        if not isinstance(msg, Mapping):
            flagged.append('invalid_message')
            continue
        if str(msg.get('role') or '').lower() not in ('user','assistant','system'):
            flagged.append('invalid_role_or_tool_history')
        if any(k in msg for k in ('tool_calls','tool_call_id','function_call','name','recipient')):
            flagged.append('tool_history')
        if not isinstance(msg.get('content'), str):
            flagged.append('non_text_or_tool_content')
    if flagged:
        raise ValueError('research clean mode rejects runtime/tools/invalid content: '+', '.join(sorted(set(flagged))))


def assert_outbound(original: Sequence[Mapping], converted: Sequence[Mapping], body: Mapping) -> None:
    if len(original) != len(converted):
        raise ValueError('research clean outbound message count differs from input')
    for source, sent in zip(original, converted):
        if str(source['role']).lower() != str(sent.get('role') or '').lower():
            raise ValueError('research clean outbound role differs from input')
        content = sent.get('content')
        if not isinstance(content, list) or len(content) != 1:
            raise ValueError('research clean outbound content has unexpected blocks')
        block = content[0]
        if not isinstance(block, Mapping) or block.get('type') != 'text' or block.get('text') != source['content']:
            raise ValueError('research clean outbound text differs from input')
        if any(k in sent for k in ('tool_calls','function_call','tool_call_id')):
            raise ValueError('research clean tool history present in outbound message')
    if any(k in body for k in ('tools','tool_choice','parallel_tool_calls','client_context','context_resolvers')):
        raise ValueError('research clean outbound payload includes tool/client context')
    if len(body.get('messages') or ()) != len(original):
        raise ValueError('research clean outbound messages changed during serialization')

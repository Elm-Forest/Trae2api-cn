import pytest
from src import research_clean, trae_client


def test_payload_is_text_only(monkeypatch):
    monkeypatch.setenv('TRAE_RESEARCH_CLEAN', '1')
    messages = [{'role':'user','content':'Say OK'}]
    research_clean.validate(messages, {}, 'qwen3.8-flash')
    body = trae_client.build_llm_chat_body(messages, 'qwen3.8-flash', False, options={})
    assert body['function'] == 'solo_agent'
    assert len(body['messages']) == 1
    assert body['messages'][0]['role'] == 'user'
    assert body['messages'][0]['content'] == [{'type':'text','text':'Say OK'}]
    assert not any(k in body for k in ('tools','tool_choice','client_context','context_resolvers'))


@pytest.mark.parametrize('bad', [
    {'tools': []}, {'tool_choice':'none'}, {'client_context':{}},
    {'parallel_tool_calls':False}, {'_inherited_tools':[]},
])
def test_tool_or_context_options_rejected(bad):
    with pytest.raises(ValueError):
        research_clean.validate([{'role':'user','content':'Say OK'}], bad, 'glm-5.3-flash')


@pytest.mark.parametrize('messages', [
    [{'role':'tool','tool_call_id':'1','content':'hello'}],
    [{'role':'assistant','content':'answer','tool_calls':[]}],
    [{'role':'developer','content':'hidden'}],
    [{'role':'user','content':[{'type':'text','text':'hello'}]}],
])
def test_tool_or_structured_messages_rejected(messages):
    with pytest.raises(ValueError):
        research_clean.validate(messages, {}, 'glm-5.3-flash')


def test_plain_model_and_function():
    assert research_clean.function_for_model('qwen3.8-flash') == 'solo_agent'
    assert research_clean.function_for_model('deepseek-v4.1-flash') == 'solo_work_lite'
    with pytest.raises(ValueError):
        research_clean.validate([{'role':'user','content':'hi'}], {}, 'auto')

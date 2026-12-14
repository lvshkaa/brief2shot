"""Same agent loop through the OpenAI provider, with a fake client (no key, no network)."""

import json
from types import SimpleNamespace

import pytest

from agent.agent import AgentError, run_agent
from agent.knowledge import KnowledgeBase
from agent.tools import ROOT


def call(id, name, args):
    raw = args if isinstance(args, str) else json.dumps(args)
    return SimpleNamespace(id=id, type="function", function=SimpleNamespace(name=name, arguments=raw))


def reply(tool_calls=None, content=None, finish="tool_calls", refusal=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls, refusal=refusal)
    return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=finish)])


class FakeOpenAI:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.responses.pop(0)


@pytest.fixture
def kb():
    return KnowledgeBase(ROOT / "references")


def run(client, kb, tmp_path):
    return run_agent("brief", client=client, kb=kb, output_dir=tmp_path,
                     log=lambda *_: None, provider_name="openai")


def test_openai_full_run(good_package, kb, tmp_path):
    client = FakeOpenAI([
        reply([call("c1", "get_platform_spec", {"platform": "instagram_reels"}),
               call("c2", "check_timing", "{not json")]),
        reply([call("c3", "save_package", {"package": good_package})]),
        reply(content="Frost to steam.", finish="stop"),
    ])
    result = run(client, kb, tmp_path)
    assert result["saved"] is True
    assert result["summary"] == "Frost to steam."

    first = client.calls[0]
    assert first["messages"][0]["role"] == "system"
    assert all(t["type"] == "function" and t["function"]["strict"] for t in first["tools"])

    # each result is its own role="tool" message with the matching id
    second = client.calls[1]["messages"]
    tool_msgs = [m for m in second if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["c1", "c2"]
    # broken JSON arguments came back as an error, not a crash
    assert "not valid JSON" in tool_msgs[1]["content"]

    trace = json.loads((tmp_path / "steppe-honey-latte-launch" / "trace.json").read_text(encoding="utf-8"))
    assert trace["provider"] == "openai"


def test_openai_refusal(kb, tmp_path):
    client = FakeOpenAI([reply(content=None, finish="stop", refusal="no")])
    with pytest.raises(AgentError, match="declined"):
        run(client, kb, tmp_path)


def test_openai_cut_off(kb, tmp_path):
    client = FakeOpenAI([reply(content="half", finish="length")])
    with pytest.raises(AgentError, match="cut off"):
        run(client, kb, tmp_path)


def test_missing_key_gives_clear_error(kb, tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(AgentError, match="OPENAI_API_KEY"):
        run_agent("brief", kb=kb, output_dir=tmp_path, provider_name="openai")


def test_unknown_provider(kb, tmp_path):
    with pytest.raises(AgentError, match="Unknown LLM_PROVIDER"):
        run_agent("brief", client=object(), kb=kb, output_dir=tmp_path, provider_name="gemini")

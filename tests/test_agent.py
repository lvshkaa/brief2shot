"""Agent loop tests with a fake Claude client (no API key, no network)."""

import json
from types import SimpleNamespace

import pytest

from agent.agent import AgentError, run_agent
from agent.knowledge import KnowledgeBase
from agent.tools import ROOT


def tool_use(id, name, input):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


def text(t):
    return SimpleNamespace(type="text", text=t)


def reply(*blocks, stop="tool_use"):
    return SimpleNamespace(content=list(blocks), stop_reason=stop)


class FakeClient:
    """Returns prepared responses one by one and remembers what was sent."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        # copy the list: the agent keeps appending to the same list after this call
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.responses.pop(0)


@pytest.fixture
def kb():
    return KnowledgeBase(ROOT / "references")


def test_full_run_saves_package_and_trace(good_package, kb, tmp_path):
    bad = dict(good_package, aspect_ratio="16:9")
    client = FakeClient([
        reply(tool_use("t1", "get_platform_spec", {"platform": "instagram_reels"}),
              tool_use("t2", "search_references", {"query": "hook", "top_k": 2})),
        reply(tool_use("t3", "save_package", {"package": bad})),          # invalid first
        reply(tool_use("t4", "save_package", {"package": good_package})),  # fixed
        reply(text("Saved: frost to steam."), stop="end_turn"),
    ])
    result = run_agent("brief", client=client, kb=kb, output_dir=tmp_path, log=lambda *_: None, provider_name="anthropic")

    assert result["saved"] is True
    assert result["steps"] == 4
    assert result["summary"] == "Saved: frost to steam."

    # both parallel tool results went back in ONE user message, with matching ids
    second_call = client.calls[1]["messages"]
    results = second_call[-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]

    # the invalid save was reported back as an error so the model could fix it
    third_call = client.calls[2]["messages"]
    assert third_call[-1]["content"][0]["is_error"] is True

    trace = json.loads((tmp_path / "steppe-honey-latte-launch" / "trace.json").read_text(encoding="utf-8"))
    assert [c["tool"] for c in trace["tool_calls"]] == ["get_platform_spec", "search_references",
                                                       "save_package", "save_package"]


def test_stops_with_error_if_nothing_saved(kb, tmp_path):
    client = FakeClient([reply(text("Here is an idea..."), stop="end_turn")])
    with pytest.raises(AgentError, match="without saving"):
        run_agent("brief", client=client, kb=kb, output_dir=tmp_path, log=lambda *_: None, provider_name="anthropic")


def test_refusal_is_reported(kb, tmp_path):
    client = FakeClient([reply(stop="refusal")])
    with pytest.raises(AgentError, match="declined"):
        run_agent("brief", client=client, kb=kb, output_dir=tmp_path, log=lambda *_: None, provider_name="anthropic")


def test_step_limit(kb, tmp_path):
    loop = [reply(tool_use(f"t{i}", "check_timing", {"shot_durations": [1], "target_seconds": 1}))
            for i in range(20)]
    client = FakeClient(loop)
    with pytest.raises(AgentError, match="did not finish"):
        run_agent("brief", client=client, kb=kb, output_dir=tmp_path, log=lambda *_: None, provider_name="anthropic")


def test_request_settings(good_package, kb, tmp_path):
    client = FakeClient([reply(tool_use("t1", "save_package", {"package": good_package})),
                         reply(text("ok"), stop="end_turn")])
    run_agent("brief", client=client, kb=kb, output_dir=tmp_path, log=lambda *_: None, provider_name="anthropic")
    call = client.calls[0]
    assert call["thinking"] == {"type": "adaptive"}
    assert "tool_choice" not in call
    assert {t["name"] for t in call["tools"]} == {"search_references", "get_platform_spec",
                                                  "check_timing", "save_package"}

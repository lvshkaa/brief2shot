"""The agent loop, written by hand (no framework) so every step is visible.

How it works:
1. We send the brief + tool schemas to the model (Claude or OpenAI, see providers.py).
2. The model answers with text and/or tool calls.
3. We run the tools in Python and send the results back.
4. Repeat until the model stops calling tools. The job counts as done only
   if save_package succeeded (the package passed validation).
Every tool call is written to trace.json next to the package, so a run can be reviewed later.
"""

import json
import time
from pathlib import Path

from agent.knowledge import KnowledgeBase
from agent.providers import ProviderError, make_provider
from agent.tools import ROOT, run_tool

MAX_STEPS = 15

SYSTEM_PROMPT = """You are a creative producer at a small ad studio that shoots with AI video models.
You turn a client brief into a production package the team can shoot or generate right away.

Work in this order:
1. Read the brief. Find the product, audience, key message, platform and length.
   If the brief has no length, pick one inside the platform limits and say why in brief_summary.
2. Call get_platform_spec for the platform.
3. Call search_references at least twice: once for ad structure / hooks, once for video prompt writing.
   Follow what the references say. List the files you used in references_used.
4. Write the concept. Then define the cast: every recurring character, the product and the main location,
   each with ONE exact visual description of how it LOOKS (age, hair, clothes / cup, colours, materials).
   No lighting, no action, no other cast member and nothing around the object (no saucer, table, tools)
   inside a description: it is copied into every shot, so it must fit every action.
5. Write the storyboard shot by shot. In every shot list only the cast that is really visible in cast_ids
   (an interior is not visible in a street shot) and copy each description WORD FOR WORD into the video_prompt.
   Build each video_prompt as a sentence, not a list of descriptions:
   "<character description> <does the action of this shot> <in/at location description>.
    <Camera: shot size and movement>. <Lighting>. <Style and mood>."
   The action of the shot (pouring, walking, taking the first sip) must be in the prompt.
6. Call check_timing with your shot durations. Adjust until it is ok.
7. Call save_package with the full package. If it returns problems, fix exactly those and call it again.

Rules:
- Never invent facts about the product (prices, specs, awards) that are not in the brief.
- Each video_prompt must stand on its own: subject, action, setting, camera, lighting, style, mood.
  The video model does not see the other shots.
- Write all package text in English unless the brief asks for another language.
When the package is saved, reply with one short paragraph about the creative idea."""


class AgentError(Exception):
    pass


def run_agent(brief_text: str, client=None, kb=None, output_dir: Path | None = None, log=print,
              provider_name: str | None = None) -> dict:
    try:
        provider = make_provider(provider_name, SYSTEM_PROMPT, client)
    except ProviderError as e:
        raise AgentError(str(e))
    kb = kb or KnowledgeBase(ROOT / "references")
    output_dir = Path(output_dir or ROOT / "output")

    messages = provider.start(brief_text)
    trace = []
    saved = None
    final_text = ""
    started = time.time()
    log(f"Provider: {provider.name}, model: {provider.model}")

    for step in range(1, MAX_STEPS + 1):
        try:
            calls, text = provider.ask(messages)
        except ProviderError as e:
            raise AgentError(str(e))

        if not calls:
            final_text = text
            break

        results = []
        for call_id, name, args in calls:
            if args is None:
                result = {"error": "Tool arguments are not valid JSON."}
            else:
                result = run_tool(name, args, kb, output_dir)
            is_error = "error" in result
            log(f"[step {step}] {name} -> {'ERROR' if is_error else 'ok'}")
            trace.append({"step": step, "tool": name, "input": args, "result": result})
            if name == "save_package" and result.get("saved"):
                saved = result
            results.append((call_id, result))
        provider.add_results(messages, results)
    else:
        raise AgentError(f"Agent did not finish in {MAX_STEPS} steps.")

    if saved is None:
        raise AgentError("Agent stopped without saving a valid package.")

    trace_file = Path(saved["folder"]) / "trace.json"
    trace_file.write_text(json.dumps({
        "provider": provider.name,
        "model": provider.model,
        "steps": step,
        "seconds": round(time.time() - started, 1),
        "tool_calls": trace,
        "final_text": final_text,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    return {**saved, "summary": final_text, "steps": step}

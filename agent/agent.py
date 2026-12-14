"""The agent loop, written by hand (no framework) so every step is visible.

How it works:
1. We send the brief + tool schemas to Claude.
2. Claude answers with text and/or tool_use blocks.
3. We run the tools in Python and send results back as tool_result blocks.
4. Repeat until Claude stops calling tools. The job counts as done only
   if save_package succeeded (the package passed validation).
Every tool call is written to trace.json next to the package, so a run can be reviewed later.
"""

import json
import os
import time
from pathlib import Path

from agent.knowledge import KnowledgeBase
from agent.tools import ROOT, TOOL_DEFINITIONS, run_tool

MODEL = os.getenv("BRIEF2SHOT_MODEL", "claude-opus-5-5")
MAX_STEPS = 15

SYSTEM_PROMPT = """You are a creative producer at a small ad studio that shoots with AI video models.
You turn a client brief into a production package the team can shoot or generate right away.

Work in this order:
1. Read the brief. Find the product, audience, key message, platform and length.
   If the brief has no length, pick one inside the platform limits and say why in brief_summary.
2. Call get_platform_spec for the platform.
3. Call search_references at least twice: once for ad structure / hooks, once for video prompt writing.
   Follow what the references say. List the files you used in references_used.
4. Write the concept, then the storyboard shot by shot.
5. Call check_timing with your shot durations. Adjust until it is ok.
6. Call save_package with the full package. If it returns problems, fix exactly those and call it again.

Rules:
- Never invent facts about the product (prices, specs, awards) that are not in the brief.
- Each video_prompt must stand on its own: subject, action, setting, camera, lighting, style, mood.
  The video model does not see the other shots.
- Keep the same names and looks for recurring characters and products across all prompts.
- Write all package text in English unless the brief asks for another language.
When the package is saved, reply with one short paragraph about the creative idea."""


class AgentError(Exception):
    pass


def create_client():
    import anthropic  # imported here so tests can run without a key
    return anthropic.Anthropic()


def run_agent(brief_text: str, client=None, kb=None, output_dir: Path | None = None, log=print) -> dict:
    client = client or create_client()
    kb = kb or KnowledgeBase(ROOT / "references")
    output_dir = Path(output_dir or ROOT / "output")

    messages: list = [{
        "role": "user",
        "content": f"<brief>\n{brief_text.strip()}\n</brief>\n\nBuild the production package for this brief.",
    }]
    trace = []
    saved = None
    final_text = ""
    started = time.time()

    for step in range(1, MAX_STEPS + 1):
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=TOOL_DEFINITIONS,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
            # if the main model declines, the API retries on a fallback model in the same call
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )

        if response.stop_reason == "refusal":
            raise AgentError("The model declined this brief.")
        if response.stop_reason == "max_tokens":
            raise AgentError("The answer was cut off by max_tokens.")

        # keep the whole content (thinking + tool_use blocks), not just the text
        messages.append({"role": "assistant", "content": response.content})

        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if not tool_uses:
            final_text = "\n".join(b.text for b in response.content if b.type == "text").strip()
            break

        results = []
        for block in tool_uses:
            result = run_tool(block.name, block.input, kb, output_dir)
            is_error = "error" in result
            log(f"[step {step}] {block.name} -> {'ERROR' if is_error else 'ok'}")
            trace.append({"step": step, "tool": block.name, "input": block.input, "result": result})
            if block.name == "save_package" and result.get("saved"):
                saved = result
            results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps(result, ensure_ascii=False),
                "is_error": is_error,
            })
        # all results of one turn go back in ONE user message
        messages.append({"role": "user", "content": results})
    else:
        raise AgentError(f"Agent did not finish in {MAX_STEPS} steps.")

    if saved is None:
        raise AgentError("Agent stopped without saving a valid package.")

    trace_file = Path(saved["folder"]) / "trace.json"
    trace_file.write_text(json.dumps({
        "model": MODEL,
        "steps": step,
        "seconds": round(time.time() - started, 1),
        "tool_calls": trace,
        "final_text": final_text,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    return {**saved, "summary": final_text, "steps": step}

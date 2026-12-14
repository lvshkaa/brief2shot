"""Two LLM providers behind one small interface, so the agent loop is the same for both.

Each provider knows how to:
  start(brief)               -> first message list in its own format
  ask(messages)              -> one model call; returns (tool_calls, text)
                                tool_calls = [(call_id, tool_name, arguments_dict_or_None)]
  add_results(messages, res) -> append tool results in its own format

Message formats differ a lot (Claude: content blocks + tool_result in a user message;
OpenAI: role="tool" messages), so they are kept separate and never mixed.
"""

import json
import os

from agent.tools import TOOL_DEFINITIONS

DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"
MAX_TOKENS = 16000


class ProviderError(Exception):
    pass


def first_user_message(brief: str) -> str:
    return f"<brief>\n{brief.strip()}\n</brief>\n\nBuild the production package for this brief."


class ClaudeProvider:
    name = "anthropic"

    def __init__(self, system_prompt: str, client=None):
        self.system = system_prompt
        self.model = os.getenv("BRIEF2SHOT_MODEL") or DEFAULT_CLAUDE_MODEL
        if client is None:
            if not os.getenv("ANTHROPIC_API_KEY"):
                raise ProviderError("ANTHROPIC_API_KEY is not set in .env "
                                    "(or set LLM_PROVIDER=openai and OPENAI_API_KEY).")
            import anthropic
            client = anthropic.Anthropic()
        self.client = client

    def start(self, brief: str) -> list:
        return [{"role": "user", "content": first_user_message(brief)}]

    def ask(self, messages: list):
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=MAX_TOKENS,
            system=self.system,
            tools=TOOL_DEFINITIONS,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
            # if the main model declines, the API retries on a fallback model in the same call
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise ProviderError("The model declined this brief.")
        if response.stop_reason == "max_tokens":
            raise ProviderError("The answer was cut off by max_tokens.")

        # keep the whole content (thinking + tool_use blocks), not just the text
        messages.append({"role": "assistant", "content": response.content})
        calls = [(b.id, b.name, b.input) for b in response.content if b.type == "tool_use"]
        text = "\n".join(b.text for b in response.content if b.type == "text").strip()
        return calls, text

    def add_results(self, messages: list, results: list):
        # all results of one turn go back in ONE user message
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call_id,
             "content": json.dumps(result, ensure_ascii=False), "is_error": "error" in result}
            for call_id, result in results
        ]})


class OpenAIProvider:
    name = "openai"

    def __init__(self, system_prompt: str, client=None):
        self.system = system_prompt
        self.model = os.getenv("BRIEF2SHOT_OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
        if client is None:
            if not os.getenv("OPENAI_API_KEY"):
                raise ProviderError("OPENAI_API_KEY is not set in .env.")
            import openai
            client = openai.OpenAI()
        self.client = client
        # same JSON schemas, wrapped in OpenAI's function format
        self.tools = [
            {"type": "function", "function": {
                "name": t["name"], "description": t["description"],
                "parameters": t["input_schema"], "strict": True,
            }}
            for t in TOOL_DEFINITIONS
        ]

    def start(self, brief: str) -> list:
        return [{"role": "system", "content": self.system},
                {"role": "user", "content": first_user_message(brief)}]

    def ask(self, messages: list):
        response = self.client.chat.completions.create(
            model=self.model,
            max_completion_tokens=MAX_TOKENS,
            messages=messages,
            tools=self.tools,
        )
        choice = response.choices[0]
        answer = choice.message
        if getattr(answer, "refusal", None):
            raise ProviderError("The model declined this brief.")
        if choice.finish_reason == "length":
            raise ProviderError("The answer was cut off by max_completion_tokens.")

        if not answer.tool_calls:
            text = (answer.content or "").strip()
            messages.append({"role": "assistant", "content": text})
            return [], text

        messages.append({
            "role": "assistant",
            "content": answer.content,
            "tool_calls": [
                {"id": c.id, "type": "function",
                 "function": {"name": c.function.name, "arguments": c.function.arguments}}
                for c in answer.tool_calls
            ],
        })
        calls = []
        for c in answer.tool_calls:
            # OpenAI sends arguments as a JSON string
            try:
                args = json.loads(c.function.arguments or "{}")
            except ValueError:
                args = None
            calls.append((c.id, c.function.name, args))
        return calls, (answer.content or "").strip()

    def add_results(self, messages: list, results: list):
        for call_id, result in results:
            messages.append({"role": "tool", "tool_call_id": call_id,
                             "content": json.dumps(result, ensure_ascii=False)})


def make_provider(name: str | None, system_prompt: str, client=None):
    name = (name or os.getenv("LLM_PROVIDER") or "anthropic").strip().lower()
    if name == "anthropic":
        return ClaudeProvider(system_prompt, client)
    if name == "openai":
        return OpenAIProvider(system_prompt, client)
    raise ProviderError(f"Unknown LLM_PROVIDER '{name}'. Use anthropic or openai.")

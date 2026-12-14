# brief2shot — AI Creative Production Agent

Turns an ad brief into a **production package**: concept, timed storyboard, voiceover, on-screen text
and a ready **prompt for an AI video model for every shot**.

**Demo (30 s):** [youtu.be/CAAs4oQ4eBc](https://youtu.be/CAAs4oQ4eBc): the agent run, the package with the cast check, and the same tools inside Claude Code via MCP.

**Example output:** [examples/nord-coffee-steppe-honey-latte-winter-launch](examples/nord-coffee-steppe-honey-latte-winter-launch/package.md)
(a real run on a fictional brief with `gpt-5.4-mini`).
The same brief done by **Claude Code through the MCP server**: [examples/claude-code-mcp](examples/claude-code-mcp/nord-coffee-steppe-honey-latte-launch-reels-15s/package.md).
There the validator caught a meaning error: the latte was marked as visible in a shot that only shows espresso, and Claude fixed it on the next call.

Built to explore how agents work under the hood: a hand-written tool-use loop (Claude API or OpenAI API),
a small RAG layer over the studio's reference notes, and an MCP server that gives the same tools to Claude Code / Claude Desktop.

```
brief.md ──► agent loop (LLM) ──► tools (Python) ──► output/<name>/package.md
                 ▲      │                                   package.json
                 └──────┘ tool_result                        trace.json
```

## Why it is built this way

| Decision | Reason |
|---|---|
| **Model is creative, code is factual** | Platform specs come from `data/platforms.json`; shot timing is summed by `check_timing`. LLMs are bad at arithmetic and outdated on specs. |
| **Two providers, one loop** | `agent/providers.py` hides the message-format differences between Claude (content blocks, `tool_result` in one user message) and OpenAI (`role: tool` messages). Switch with `LLM_PROVIDER`. |
| **Manual agent loop, no framework** | ~100 lines in `agent/agent.py`. Every step is visible: tool calls, parallel results returned in one message, error results fed back so the model fixes its own output. |
| **Validation as a tool** | `save_package` checks shot numbering, durations, platform limits and prompt quality. If it fails, the model gets the list of problems and retries. The run only succeeds with a valid package. |
| **Visual consistency is enforced in code** | A video model does not see the other shots. So the package has a `cast` (characters, product, location) with one exact description each, and `save_package` rejects any shot whose prompt does not repeat those descriptions word for word. In a test run the model failed this check once (it rephrased the location) and fixed it on the next call. |
| **Strict tool schemas** | `strict: true` + `additionalProperties: false`, so tool inputs always match the schema. |
| **RAG with BM25** | Reference notes are chunked by heading and ranked with BM25 — runs offline, no vector DB. `KnowledgeBase.search()` is the only place to change to switch to embeddings. |
| **Same tools over MCP** | `mcp_server.py` (FastMCP) exposes the tools, the package schema as a resource and a starter prompt, so Claude Code can act as the producer itself. |
| **Trace for every run** | `trace.json` stores each tool call with input and result: easy to debug and to evaluate prompts later. |

## Project structure

```
agent/
  agent.py        agent loop + system prompt
  providers.py    Claude and OpenAI behind one interface
  tools.py        tool functions, JSON schemas, validation, markdown export
  knowledge.py    chunking + BM25 search (RAG)
references/       studio notes the agent searches (ad structures, shot grammar, prompt writing, tone)
data/platforms.json  platform specs (aspect ratio, length limits, safe zones)
briefs/           example brief (fictional brand)
mcp_server.py     MCP server (stdio)
run.py            CLI
tests/            32 tests, the agent loop is tested with fake Claude and OpenAI clients
```

## Run it

Python 3.12+.

```bash
pip install -r requirements.txt
cp .env.example .env          # ANTHROPIC_API_KEY, or LLM_PROVIDER=openai + OPENAI_API_KEY
python run.py briefs/coffee_launch.md
```

Output goes to `output/<package-name>/`: `package.md` (for people), `package.json` (for code), `trace.json` (agent steps).

Models: `claude-opus-5-5` (change with `BRIEF2SHOT_MODEL`) or `gpt-5.4-mini` (change with `BRIEF2SHOT_OPENAI_MODEL`).

### Use as an MCP server in Claude Code

```bash
claude mcp add brief2shot -- python /full/path/to/brief2shot/mcp_server.py
```

Then in Claude Code: *"Use the brief2shot production_package prompt for this brief: ..."*

### Tests

```bash
pip install pytest
python -m pytest
```

No API key needed: the agent loop is tested with fake clients for both providers (tool calls, parallel results, broken JSON arguments, error-and-retry, refusal, step limit).

## Ideas for next steps

- Generate a reference image per character/product, then image-to-video for consistency between shots.
- Send each `video_prompt` to a video generation API and assemble an animatic.
- Swap BM25 for multilingual embeddings: keyword search can't match a Russian query to English notes (for now the tool returns a hint and the model retries in English).
- Add the client's brand book as a source.
- Eval set of briefs + rubric to compare prompts and models.

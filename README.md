# brief2shot — AI Creative Production Agent

Turns an ad brief into a **production package**: concept, timed storyboard, voiceover, on-screen text
and a ready **prompt for an AI video model for every shot**.

Built to explore how agents work under the hood: a hand-written tool-use loop on the Claude API,
a small RAG layer over the studio's reference notes, and an MCP server that gives the same tools to Claude Code / Claude Desktop.

```
brief.md ──► agent loop (Claude) ──► tools (Python) ──► output/<name>/package.md
                 ▲      │                                   package.json
                 └──────┘ tool_result                        trace.json
```

## Why it is built this way

| Decision | Reason |
|---|---|
| **Model is creative, code is factual** | Platform specs come from `data/platforms.json`; shot timing is summed by `check_timing`. LLMs are bad at arithmetic and outdated on specs. |
| **Manual agent loop, no framework** | ~100 lines in `agent/agent.py`. Every step is visible: tool calls, parallel results returned in one message, error results fed back so the model fixes its own output. |
| **Validation as a tool** | `save_package` checks shot numbering, durations, platform limits and prompt quality. If it fails, the model gets the list of problems and retries. The run only succeeds with a valid package. |
| **Strict tool schemas** | `strict: true` + `additionalProperties: false`, so tool inputs always match the schema. |
| **RAG with BM25** | Reference notes are chunked by heading and ranked with BM25 — runs offline, no vector DB. `KnowledgeBase.search()` is the only place to change to switch to embeddings. |
| **Same tools over MCP** | `mcp_server.py` (FastMCP) exposes the tools, the package schema as a resource and a starter prompt, so Claude Code can act as the producer itself. |
| **Trace for every run** | `trace.json` stores each tool call with input and result: easy to debug and to evaluate prompts later. |

## Project structure

```
agent/
  agent.py        agent loop + system prompt
  tools.py        tool functions, JSON schemas, validation, markdown export
  knowledge.py    chunking + BM25 search (RAG)
references/       studio notes the agent searches (ad structures, shot grammar, prompt writing, tone)
data/platforms.json  platform specs (aspect ratio, length limits, safe zones)
briefs/           example brief (fictional brand)
mcp_server.py     MCP server (stdio)
run.py            CLI
tests/            21 tests, the agent loop is tested with a fake Claude client
```

## Run it

Python 3.12+.

```bash
pip install -r requirements.txt
cp .env.example .env          # put your ANTHROPIC_API_KEY in .env
python run.py briefs/coffee_launch.md
```

Output goes to `output/<package-name>/`: `package.md` (for people), `package.json` (for code), `trace.json` (agent steps).

Model: `claude-opus-5-5` by default, change with `BRIEF2SHOT_MODEL` in `.env`.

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

No API key needed: the agent loop is tested with a fake client (tool calls, parallel results, error-and-retry, refusal, step limit).

## Ideas for next steps

- Generate a reference image per character/product, then image-to-video for consistency between shots.
- Send each `video_prompt` to a video generation API and assemble an animatic.
- Swap BM25 for embeddings and add the client's brand book as a source.
- Eval set of briefs + rubric to compare prompts and models.

"""MCP server: gives the same tools to Claude Code / Claude Desktop.

Then Claude itself plays the producer: it reads a brief in chat,
searches the references, checks timing and saves the package through these tools.

Run check:   python mcp_server.py   (waits for a client on stdio)
Claude Code: claude mcp add brief2shot -- python "<full path>/mcp_server.py"
"""

import json

from mcp.server.fastmcp import FastMCP

from agent import tools
from agent.knowledge import KnowledgeBase

OUTPUT_DIR = tools.ROOT / "output"
kb = KnowledgeBase(tools.ROOT / "references")
mcp = FastMCP("brief2shot")


@mcp.tool()
def search_references(query: str, top_k: int = 3) -> dict:
    """Search the studio's reference notes: ad structures, hooks, shot grammar, video prompt writing.
    The notes are in English: write the query in English keywords, even if the user writes in another language."""
    return tools.search_references(kb, query, top_k)


@mcp.tool()
def get_platform_spec(platform: str) -> dict:
    """Aspect ratio, resolution, allowed length and safe zone. Platforms: instagram_reels, tiktok,
    youtube_shorts, youtube, tv_spot."""
    return tools.get_platform_spec(platform)


@mcp.tool()
def check_timing(shot_durations: list[float], target_seconds: float) -> dict:
    """Sum shot durations and compare with the target length."""
    return tools.check_timing(shot_durations, target_seconds)


@mcp.tool()
def save_package(package: dict) -> dict:
    """Validate and save a production package. The JSON shape is in the 'package_schema' resource."""
    return tools.save_package(package, OUTPUT_DIR)


@mcp.tool()
def list_packages() -> list[str]:
    """Names of saved packages."""
    return sorted(p.parent.name for p in OUTPUT_DIR.glob("*/package.json"))


@mcp.resource("brief2shot://package_schema")
def package_schema() -> str:
    """JSON schema that save_package expects."""
    return json.dumps(tools.PACKAGE_SCHEMA, indent=2)


@mcp.resource("brief2shot://packages/{name}")
def read_package(name: str) -> str:
    """A saved package as markdown."""
    path = OUTPUT_DIR / tools.make_slug(name) / "package.md"
    if not path.exists():
        return f"No package called '{name}'."
    return path.read_text(encoding="utf-8")


@mcp.prompt()
def production_package(brief: str) -> str:
    """Start a production package from a brief."""
    return (
        "Act as a creative producer. Turn this brief into a production package.\n"
        "Use get_platform_spec, search_references (at least twice), check_timing, "
        "then save_package with the shape from the brief2shot://package_schema resource.\n\n"
        f"<brief>\n{brief}\n</brief>"
    )


if __name__ == "__main__":
    mcp.run()  # stdio transport by default

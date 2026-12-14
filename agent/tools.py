"""Tools the agent can call. Plain Python functions + their JSON schemas.

Rule of the project: the model is creative, but facts and math are done by code.
- platform specs come from data/platforms.json, not from model memory;
- shot timing is summed by check_timing, not "in the model's head";
- save_package validates the result before writing it.

The same functions are used by the agent loop (agent.py) and the MCP server (mcp_server.py).
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLATFORMS_FILE = ROOT / "data" / "platforms.json"

SHOT_SIZES = ["extreme_wide", "wide", "medium", "medium_close_up", "close_up", "extreme_close_up", "insert"]
CAMERA_MOVES = ["static", "pan", "tilt", "dolly_in", "dolly_out", "tracking", "orbit", "crane", "handheld", "zoom", "fpv"]


def load_platforms() -> dict:
    data = json.loads(PLATFORMS_FILE.read_text(encoding="utf-8"))
    data.pop("_note", None)
    return data


PLATFORMS = load_platforms()


# ---------- tool functions ----------

def get_platform_spec(platform: str) -> dict:
    spec = PLATFORMS.get(platform)
    if spec is None:
        return {"error": f"Unknown platform '{platform}'. Known: {', '.join(PLATFORMS)}"}
    return {"platform": platform, **spec}


def check_timing(shot_durations: list, target_seconds: float, tolerance: float = 1.0) -> dict:
    if not shot_durations:
        return {"error": "shot_durations is empty"}
    if any(d <= 0 for d in shot_durations):
        return {"error": "every shot must be longer than 0 seconds"}
    total = round(sum(shot_durations), 2)
    difference = round(total - target_seconds, 2)
    ok = abs(difference) <= tolerance
    if ok:
        message = "Timing fits the target."
    elif difference > 0:
        message = f"Too long by {difference}s. Cut or shorten shots."
    else:
        message = f"Too short by {-difference}s. Add or extend shots."
    return {"total_seconds": total, "target_seconds": target_seconds,
            "difference": difference, "ok": ok, "message": message}


NO_RESULTS_HINT = ("No matches. The notes are in English and the search matches words, "
                   "so write the query in English keywords, e.g. 'hook first seconds'.")


def search_references(kb, query: str, top_k: int = 3) -> dict:
    """Shared by the agent and the MCP server. Empty result comes with a hint instead of a bare []."""
    results = kb.search(query, max(1, min(int(top_k), 5)))
    if not results:
        return {"results": [], "hint": NO_RESULTS_HINT}
    return {"results": results}


def make_slug(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:50] or "package"


def normalize(text: str) -> str:
    """Lowercase, single spaces, no final dot: so 'A Girl  in red.' matches 'a girl in red'."""
    return " ".join(text.lower().split()).rstrip(".")


def check_cast(package: dict) -> list[str]:
    """Consistency rule: a video model does not see other shots, so every shot that shows
    a cast member must repeat that member's description WORD FOR WORD in its video_prompt."""
    errors = []
    by_id = {}
    for member in package.get("cast") or []:
        cid = member.get("id", "")
        if cid in by_id:
            errors.append(f"cast id '{cid}' is used twice")
        if len(member.get("description", "")) < 20:
            errors.append(f"cast '{cid}': description is too short to keep the look consistent")
        by_id[cid] = member

    used = set()
    for s in package.get("storyboard") or []:
        prompt = normalize(s.get("video_prompt", ""))
        for cid in s.get("cast_ids") or []:
            member = by_id.get(cid)
            if member is None:
                errors.append(f"shot {s.get('shot_number')}: unknown cast id '{cid}'")
                continue
            used.add(cid)
            if normalize(member["description"]) not in prompt:
                errors.append(f"shot {s.get('shot_number')}: video_prompt must contain the exact description of "
                              f"'{cid}': \"{member['description']}\"")

    for cid in by_id:
        if cid not in used:
            errors.append(f"cast '{cid}' is not used in any shot (add it to cast_ids or remove it)")
    return errors


def validate_package(package: dict) -> list[str]:
    """Checks the things a JSON schema can't: numbering, timing, platform limits, cast consistency."""
    errors = []
    shots = package.get("storyboard") or []
    if not shots:
        return ["storyboard is empty"]

    numbers = [s.get("shot_number") for s in shots]
    if numbers != list(range(1, len(shots) + 1)):
        errors.append(f"shot_number must go 1..{len(shots)} in order, got {numbers}")

    for s in shots:
        if s.get("duration_seconds", 0) <= 0:
            errors.append(f"shot {s.get('shot_number')}: duration must be > 0")
        if s.get("shot_size") not in SHOT_SIZES:
            errors.append(f"shot {s.get('shot_number')}: unknown shot_size '{s.get('shot_size')}'")
        if s.get("camera_movement") not in CAMERA_MOVES:
            errors.append(f"shot {s.get('shot_number')}: unknown camera_movement '{s.get('camera_movement')}'")
        if len(s.get("video_prompt", "")) < 40:
            errors.append(f"shot {s.get('shot_number')}: video_prompt is too short to be useful")

    platform = package.get("platform")
    spec = PLATFORMS.get(platform)
    if spec is None:
        errors.append(f"unknown platform '{platform}'")
    else:
        if package.get("aspect_ratio") != spec["aspect_ratio"]:
            errors.append(f"aspect_ratio must be {spec['aspect_ratio']} for {platform}")
        target = package.get("target_seconds", 0)
        if not spec["min_seconds"] <= target <= spec["max_seconds"]:
            errors.append(f"target_seconds {target} is outside {spec['min_seconds']}-{spec['max_seconds']}s for {platform}")

    errors += check_cast(package)

    if not errors:
        timing = check_timing([s["duration_seconds"] for s in shots], package.get("target_seconds", 0))
        if not timing["ok"]:
            errors.append("timing: " + timing["message"])
    return errors


def cell(text: str) -> str:
    """Makes text safe for a markdown table cell (no line breaks, no stray pipes)."""
    if not text:
        return "—"
    return text.replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def package_to_markdown(package: dict) -> str:
    c = package["concept"]
    lines = [
        f"# {package['title']}",
        "",
        f"**Platform:** {package['platform']} · {package['aspect_ratio']} · {package['target_seconds']}s",
        f"**Audience:** {package['audience']}",
        f"**Key message:** {package['key_message']}",
        "",
        "## Brief summary",
        package["brief_summary"],
        "",
        "## Concept",
        f"- **Logline:** {c['logline']}",
        f"- **Hook (first 2s):** {c['hook']}",
        f"- **Tone:** {c['tone']}",
        f"- **Visual style:** {c['visual_style']}",
        "",
        "## Cast (same description in every prompt)",
        "",
    ]
    for m in package.get("cast") or []:
        lines.append(f"- **{m['id']}** ({m['kind']}): {m['description']}")
    lines += [
        "",
        "## Storyboard",
        "",
        "| # | Time | Shot | Camera | Description | VO | On-screen text | Sound |",
        "|---|---|---|---|---|---|---|---|",
    ]
    start = 0.0
    for s in package["storyboard"]:
        end = start + s["duration_seconds"]
        lines.append(
            f"| {s['shot_number']} | {start:g}–{end:g}s | {s['shot_size']} | {s['camera_movement']} | "
            f"{cell(s['description'])} | {cell(s['voiceover'])} | {cell(s['on_screen_text'])} | {cell(s['sound'])} |"
        )
        start = end
    lines += ["", "## Video generation prompts", ""]
    for s in package["storyboard"]:
        cast = ", ".join(s.get("cast_ids") or []) or "none"
        lines += [f"**Shot {s['shot_number']}** ({s['duration_seconds']}s) · cast: {cast}",
                  "```", s["video_prompt"], "```", ""]
    if package.get("references_used"):
        lines += ["## References used", ""] + [f"- {r}" for r in package["references_used"]]
    return "\n".join(lines) + "\n"


def save_package(package: dict, output_dir: Path) -> dict:
    errors = validate_package(package)
    if errors:
        return {"error": "Package is not valid, fix and call save_package again.", "problems": errors}
    folder = Path(output_dir) / make_slug(package["title"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "package.json").write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "package.md").write_text(package_to_markdown(package), encoding="utf-8")
    return {"saved": True, "folder": str(folder), "shots": len(package["storyboard"])}


# ---------- schemas for Claude ----------

SHOT_SCHEMA = {
    "type": "object",
    "properties": {
        "shot_number": {"type": "integer"},
        "duration_seconds": {"type": "number"},
        "shot_size": {"type": "string", "enum": SHOT_SIZES},
        "camera_movement": {"type": "string", "enum": CAMERA_MOVES},
        "description": {"type": "string", "description": "What happens in the shot, for the human crew."},
        "voiceover": {"type": "string", "description": "Voiceover line for this shot, empty string if none."},
        "on_screen_text": {"type": "string", "description": "Text on screen, empty string if none."},
        "sound": {"type": "string", "description": "Music / SFX note, empty string if none."},
        "cast_ids": {"type": "array", "items": {"type": "string"},
                     "description": "ids of cast members visible in this shot, empty if none."},
        "video_prompt": {"type": "string", "description": "Self-contained prompt for an AI video model. "
                         "Must contain the exact description of every cast member in cast_ids."},
    },
    "required": ["shot_number", "duration_seconds", "shot_size", "camera_movement", "description",
                 "voiceover", "on_screen_text", "sound", "cast_ids", "video_prompt"],
    "additionalProperties": False,
}

PACKAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "platform": {"type": "string", "enum": list(PLATFORMS)},
        "aspect_ratio": {"type": "string"},
        "target_seconds": {"type": "number"},
        "brief_summary": {"type": "string"},
        "audience": {"type": "string"},
        "key_message": {"type": "string"},
        "concept": {
            "type": "object",
            "properties": {
                "logline": {"type": "string"},
                "hook": {"type": "string"},
                "tone": {"type": "string"},
                "visual_style": {"type": "string"},
            },
            "required": ["logline", "hook", "tone", "visual_style"],
            "additionalProperties": False,
        },
        "cast": {
            "type": "array",
            "description": "Every recurring character, product and location, each with ONE exact visual description.",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "short id, e.g. 'barista'"},
                    "kind": {"type": "string", "enum": ["character", "product", "location"]},
                    "description": {"type": "string", "description": "How it looks, nothing else: no light, no action, and nothing around it "
                                    "(no saucer, table or tools), so it fits every shot. "
                                    "e.g. 'a young woman with a short black bob, round glasses and a red knitted scarf'"},
                },
                "required": ["id", "kind", "description"],
                "additionalProperties": False,
            },
        },
        "storyboard": {"type": "array", "items": SHOT_SCHEMA},
        "references_used": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "platform", "aspect_ratio", "target_seconds", "brief_summary", "audience",
                 "key_message", "concept", "cast", "storyboard", "references_used"],
    "additionalProperties": False,
}

TOOL_DEFINITIONS = [
    {
        "name": "search_references",
        "description": "Search the studio's reference notes (ad structures, shot grammar, "
                       "video prompt writing, brand tone). Use it before writing the concept and the prompts. "
                       "The notes are in English: write the query in English keywords.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "description": "How many chunks to return, 1-5."},
            },
            "required": ["query", "top_k"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "get_platform_spec",
        "description": "Get aspect ratio, resolution, allowed length and text safe zone for a platform.",
        "input_schema": {
            "type": "object",
            "properties": {"platform": {"type": "string", "enum": list(PLATFORMS)}},
            "required": ["platform"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "check_timing",
        "description": "Sum shot durations and compare with the target length. Always use it instead of adding numbers yourself.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shot_durations": {"type": "array", "items": {"type": "number"}},
                "target_seconds": {"type": "number"},
            },
            "required": ["shot_durations", "target_seconds"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "save_package",
        "description": "Validate and save the final production package. If it returns problems, fix them and call it again.",
        "input_schema": {
            "type": "object",
            "properties": {"package": PACKAGE_SCHEMA},
            "required": ["package"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


def run_tool(name: str, args: dict, kb, output_dir: Path) -> dict:
    """Runs a tool by name. Never raises: errors go back to the model as {'error': ...}."""
    try:
        if name == "search_references":
            return search_references(kb, args["query"], args.get("top_k", 3))
        if name == "get_platform_spec":
            return get_platform_spec(args["platform"])
        if name == "check_timing":
            return check_timing(args["shot_durations"], args["target_seconds"])
        if name == "save_package":
            return save_package(args["package"], output_dir)
        return {"error": f"Unknown tool '{name}'"}
    except (KeyError, TypeError, ValueError) as e:
        return {"error": f"Bad arguments for {name}: {e}"}

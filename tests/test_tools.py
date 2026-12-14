import json

from agent.tools import (TOOL_DEFINITIONS, check_timing, get_platform_spec, make_slug, run_tool,
                         save_package, validate_package)


def test_platform_spec():
    spec = get_platform_spec("instagram_reels")
    assert spec["aspect_ratio"] == "9:16"
    assert "error" in get_platform_spec("myspace")


def test_check_timing():
    assert check_timing([3, 4, 4, 4], 15)["ok"] is True
    too_long = check_timing([5, 5, 5, 5], 15)
    assert too_long["ok"] is False and too_long["difference"] == 5
    assert "error" in check_timing([], 15)
    assert "error" in check_timing([3, 0], 15)


def test_valid_package_has_no_errors(good_package):
    assert validate_package(good_package) == []


def test_validation_catches_problems(good_package):
    good_package["aspect_ratio"] = "16:9"
    good_package["storyboard"][1]["shot_number"] = 7
    good_package["storyboard"][2]["video_prompt"] = "short"
    errors = validate_package(good_package)
    assert any("aspect_ratio" in e for e in errors)
    assert any("shot_number" in e for e in errors)
    assert any("too short" in e for e in errors)


def test_validation_catches_bad_timing(good_package):
    good_package["storyboard"][0]["duration_seconds"] = 10
    assert any("timing" in e for e in validate_package(good_package))


def test_save_writes_json_and_markdown(good_package, tmp_path):
    result = save_package(good_package, tmp_path)
    assert result["saved"] is True
    folder = tmp_path / "steppe-honey-latte-launch"
    assert json.loads((folder / "package.json").read_text(encoding="utf-8"))["title"] == good_package["title"]
    md = (folder / "package.md").read_text(encoding="utf-8")
    assert "| 1 | 0–3s |" in md
    assert "Shot 4" in md


def test_save_refuses_invalid_package(good_package, tmp_path):
    good_package["storyboard"] = []
    result = save_package(good_package, tmp_path)
    assert "error" in result
    assert not any(tmp_path.iterdir())


def test_make_slug():
    assert make_slug("Nord Coffee: Winter!") == "nord-coffee-winter"
    assert make_slug("!!!") == "package"


def test_run_tool_never_raises(tmp_path):
    assert "error" in run_tool("nope", {}, kb=None, output_dir=tmp_path)
    assert "error" in run_tool("check_timing", {}, kb=None, output_dir=tmp_path)


def test_tool_schemas_are_strict():
    for tool in TOOL_DEFINITIONS:
        schema = tool["input_schema"]
        assert tool["strict"] is True
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])


def test_markdown_table_survives_newlines_and_pipes(good_package, tmp_path):
    good_package["storyboard"][0]["on_screen_text"] = "Try it this week\n@nord | coffee"
    save_package(good_package, tmp_path)
    md = (tmp_path / "steppe-honey-latte-launch" / "package.md").read_text(encoding="utf-8")
    row = [line for line in md.splitlines() if line.startswith("| 1 |")][0]
    assert "Try it this week<br>@nord \\| coffee" in row

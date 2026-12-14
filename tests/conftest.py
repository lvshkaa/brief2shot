import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

GOOD_PACKAGE = {
    "title": "Steppe Honey Latte Launch",
    "platform": "instagram_reels",
    "aspect_ratio": "9:16",
    "target_seconds": 15,
    "brief_summary": "Launch of a winter drink for students.",
    "audience": "Students 18-30",
    "key_message": "Warm up with a new honey latte",
    "concept": {"logline": "From frozen street to warm cup", "hook": "Frosty breath turns into steam",
                "tone": "warm, playful", "visual_style": "cosy cinematic"},
    "cast": [{"id": "latte", "kind": "product",
              "description": "a honey latte in a white ceramic cup with a cinnamon dusting"}],
    "storyboard": [
        {"shot_number": i + 1, "duration_seconds": d, "shot_size": "close_up", "camera_movement": "dolly_in",
         "description": "desc", "voiceover": "", "on_screen_text": "", "sound": "", "cast_ids": ["latte"],
         "video_prompt": "A barista pours golden honey into A honey latte in a white ceramic cup with a "
                         "cinnamon dusting. Close up, slow dolly in, warm light."}
        for i, d in enumerate([3, 4, 4, 4])
    ],
    "references_used": ["ad_structures.md"],
}


@pytest.fixture
def good_package():
    return copy.deepcopy(GOOD_PACKAGE)

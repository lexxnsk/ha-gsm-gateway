"""Icons: the radio mode picks its icon in code, icons.json holds only valid state keys."""

import json
import re
from pathlib import Path

from custom_components.gsm_gateway.sensor import _mode_icon


def test_mode_icon() -> None:
    assert _mode_icon("EDGE") == "mdi:signal-2g"
    assert _mode_icon("HSPA+") == "mdi:signal-3g"
    assert _mode_icon("LTE") == "mdi:signal-4g"
    assert _mode_icon(None) == "mdi:signal-cellular-3"


def test_icons_json_state_keys_are_valid() -> None:
    icons = json.loads(Path("custom_components/gsm_gateway/icons.json").read_text())
    for platform in icons["entity"].values():
        for entity in platform.values():
            for key in entity.get("state", {}):
                assert re.fullmatch(r"[a-z0-9]+([-_][a-z0-9]+)*", key), key

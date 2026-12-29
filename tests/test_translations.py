"""Every translation file has exactly the keys of the English one."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

DIR = Path(__file__).parent.parent / "custom_components" / "gsm_gateway" / "translations"


def _keys(data: dict, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    for key, value in data.items():
        path = f"{prefix}{key}"
        keys |= _keys(value, f"{path}.") if isinstance(value, dict) else {path}
    return keys


@pytest.mark.parametrize("lang", sorted(p.stem for p in DIR.glob("*.json") if p.stem != "en"))
def test_translation_matches_english(lang: str) -> None:
    english = _keys(json.loads((DIR / "en.json").read_text()))
    assert _keys(json.loads((DIR / f"{lang}.json").read_text())) == english

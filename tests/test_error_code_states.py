"""Guard the error code enums against drifting from the code table and translations."""

from __future__ import annotations

import json
import pathlib

import pytest

from custom_components.rinnai.device import ERROR_CODE_DESCRIPTIONS
from custom_components.rinnai.sensor import (
    ERROR_CODE_STATES,
    ERROR_DESCRIPTION_STATES,
    NO_ERROR_STATE,
    UNKNOWN_ERROR_STATE,
    _error_description_state_key,
)

INTEGRATION_DIR = pathlib.Path(__file__).parent.parent / "custom_components" / "rinnai"
TRANSLATION_FILES = [
    INTEGRATION_DIR / "strings.json",
    *sorted((INTEGRATION_DIR / "translations").glob("*.json")),
]


def test_every_known_code_is_an_enum_option() -> None:
    """Each code the coordinator can describe maps to a sensor option."""
    expected = {_error_description_state_key(code) for code in ERROR_CODE_DESCRIPTIONS}
    expected |= {NO_ERROR_STATE, UNKNOWN_ERROR_STATE}
    assert set(ERROR_CODE_STATES) == expected
    assert set(ERROR_DESCRIPTION_STATES) == expected


@pytest.mark.parametrize("path", TRANSLATION_FILES, ids=lambda p: p.name)
def test_error_states_are_translated(path: pathlib.Path) -> None:
    """Every locale translates exactly the enum options of both sensors."""
    sensors = json.loads(path.read_text(encoding="utf-8"))["entity"]["sensor"]
    assert set(sensors["error_code"]["state"]) == set(ERROR_CODE_STATES)
    assert set(sensors["error_description"]["state"]) == set(ERROR_DESCRIPTION_STATES)


@pytest.mark.parametrize(
    ("raw", "state"),
    [
        ("19", "19"),
        ("41", "41"),
        ("51", "51"),
        ("63", "63"),
        ("66", "66"),
        ("70", "70"),
        ("79", "79"),
        ("FF", "ff"),
    ],
)
def test_manual_codes_are_recognized(raw: str, state: str) -> None:
    """Codes from the RE-series manual (issue #186) are options, not unknown."""
    assert _error_description_state_key(raw) == state
    assert state in ERROR_CODE_STATES
    assert ERROR_CODE_DESCRIPTIONS[raw]


def test_water_leak_description() -> None:
    """Code 79 is described as a water leak."""
    english = json.loads((INTEGRATION_DIR / "strings.json").read_text(encoding="utf-8"))
    states = english["entity"]["sensor"]["error_description"]["state"]
    assert states["79"] == "Water leak detected"

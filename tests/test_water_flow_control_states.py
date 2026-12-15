"""Guard the water flow control enum against drifting from its translations."""

from __future__ import annotations

import json
import pathlib

from custom_components.rinnai.const import WATER_FLOW_CONTROL_STATES

INTEGRATION_DIR = pathlib.Path(__file__).parent.parent / "custom_components" / "rinnai"


def test_water_flow_control_states_are_translated() -> None:
    """Every enum option has a state translation, and vice versa."""
    for filename in ("strings.json", "translations/en.json"):
        strings = json.loads((INTEGRATION_DIR / filename).read_text())
        translated = strings["entity"]["sensor"]["water_flow_control_position"]["state"]
        assert set(translated) == set(WATER_FLOW_CONTROL_STATES.values()), filename

"""Shared pytest fixtures for the Rinnai test suite."""

from __future__ import annotations

import pytest


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Give each test its own temporary Home Assistant config directory.

    pytest-homeassistant points ``hass`` at the shared ``tests/testing_config``
    by default; the end-to-end tests copy the integration into the config dir,
    which must not land in the repository.
    """
    return hass_tmp_config_dir

"""Enable loading the custom integration in Home Assistant."""

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def enable_flashforge(enable_custom_integrations):
    """Allow custom integrations in test instances."""

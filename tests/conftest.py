"""Shared fixtures."""

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    return


@pytest.fixture(autouse=True)
def evaluate_at_once(monkeypatch):
    """Tests check the result of a state change right away: no coalescing."""
    from custom_components.climate_mesh import coordinator

    monkeypatch.setattr(coordinator, "EVAL_DEBOUNCE_SECONDS", 0)

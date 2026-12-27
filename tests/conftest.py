"""Gemeinsame Vorbereitung der Tests."""
import pytest

import custom_components.seuchenampel  # noqa: F401  vor dem gleichnamigen Testordner von Home Assistant laden


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def fetch(monkeypatch):
    """Ersetzt nur den Netzabruf; Rückgabe oder Fehler ist einstellbar."""
    from unittest.mock import AsyncMock

    from tests.helpers import example

    mock = AsyncMock(return_value=example())
    monkeypatch.setattr("custom_components.seuchenampel.survstat.fetch", mock)
    return mock


@pytest.fixture(autouse=True)
def fetch_wastewater(monkeypatch):
    """Ohne Vorgabe ist das Abwasser nicht erreichbar; die Meldezahlen gehen trotzdem."""
    from unittest.mock import AsyncMock

    from custom_components.seuchenampel.wastewater import WastewaterError

    mock = AsyncMock(side_effect=WastewaterError("nicht erreichbar"))
    monkeypatch.setattr("custom_components.seuchenampel.wastewater.fetch", mock)
    return mock


@pytest.fixture
def entry(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain="seuchenampel", title="Seuchenampel", options={"ort": "03403"}, version=1, minor_version=2)
    entry.add_to_hass(hass)
    return entry

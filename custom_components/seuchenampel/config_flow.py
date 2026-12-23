"""Ort bei der Einrichtung wählen; Ort und Schwellen in den Einstellungen ändern."""
from __future__ import annotations

import unicodedata
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import CONF_PLACE, DEFAULT_THRESHOLDS, DOMAIN
from .places import PLACES


def _label(name: str) -> str:
    """„Oldenburg (Landkreis)“: So springt die Liste beim Tippen zum Ortsnamen."""
    for kind in ("Landkreis", "Kreis"):
        if name.startswith(f"{kind} "):
            return f"{name.removeprefix(kind).strip()} ({kind})"
    return name


def _sort_key(label: str) -> str:
    """Umlaute wie Grundbuchstaben einordnen."""
    return unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().casefold()


_PLACE = SelectSelector(
    SelectSelectorConfig(
        options=[
            SelectOptionDict(value=key, label=label)
            for label, key in sorted(
                ((_label(name), key) for key, (name, _) in PLACES.items()), key=lambda pair: _sort_key(pair[0])
            )
        ],
        mode=SelectSelectorMode.DROPDOWN,
    )
)

_LIMIT = NumberSelector(NumberSelectorConfig(min=0.1, max=1000, step=0.1, mode=NumberSelectorMode.BOX))


class SeuchenampelConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="user", data_schema=vol.Schema({vol.Required(CONF_PLACE): _PLACE})
            )
        return self.async_create_entry(title="Seuchenampel", data={}, options=user_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return OptionsFlow()


class OptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = {
                f"{disease}_gelb": "gelb_ueber_rot"
                for disease in DEFAULT_THRESHOLDS
                if user_input[f"{disease}_gelb"] >= user_input[f"{disease}_rot"]
            }
            if not errors:
                return self.async_create_entry(data=user_input)
        current = {
            f"{disease}_{colour}": limit
            for disease, limits in DEFAULT_THRESHOLDS.items()
            for colour, limit in zip(("gelb", "rot"), limits)
        } | dict(self.config_entry.options) | (user_input or {})
        schema = vol.Schema(
            {vol.Required(CONF_PLACE, default=current.pop(CONF_PLACE)): _PLACE}
            | {vol.Required(key, default=value): _LIMIT for key, value in current.items()}
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)

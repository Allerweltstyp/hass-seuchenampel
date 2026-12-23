"""Einrichtung ohne Eingaben, Schwellen in den Einstellungen."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.selector import NumberSelector, NumberSelectorConfig, NumberSelectorMode

from .const import DEFAULT_THRESHOLDS, DOMAIN

_LIMIT = NumberSelector(NumberSelectorConfig(min=0.1, max=1000, step=0.1, mode=NumberSelectorMode.BOX))


class SeuchenampelConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="Seuchenampel", data={})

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
        schema = vol.Schema({vol.Required(key, default=value): _LIMIT for key, value in current.items()})
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)

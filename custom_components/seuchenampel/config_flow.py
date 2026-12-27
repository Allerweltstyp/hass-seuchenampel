"""Ort bei der Einrichtung wählen; Ort, Messstelle und Schwellen in den Einstellungen ändern."""
from __future__ import annotations

import unicodedata
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_PLACE,
    CONF_SITE,
    DEFAULT_THRESHOLDS,
    DEFAULT_WASTEWATER_THRESHOLDS,
    DOMAIN,
    SITE_AUTO,
    SITE_NONE,
    WASTEWATER,
)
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


def _site_selector(sites: list[str], current: str) -> SelectSelector:
    names = sorted({*sites, current} - {SITE_AUTO, SITE_NONE}, key=_sort_key)
    return SelectSelector(
        SelectSelectorConfig(
            options=[SITE_AUTO, SITE_NONE, *names], translation_key=CONF_SITE, mode=SelectSelectorMode.DROPDOWN
        )
    )


def _defaults(thresholds: dict[str, tuple[float, float]], prefix: str = "") -> dict[str, float]:
    return {
        f"{prefix}{disease}_{colour}": limit
        for disease, limits in thresholds.items()
        for colour, limit in zip(("gelb", "rot"), limits)
    }


class OptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        saved = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = user_input | user_input.pop(WASTEWATER)
            wrong = [
                yellow for yellow in user_input
                if yellow.endswith("_gelb") and user_input[yellow] >= user_input[f"{yellow[:-5]}_rot"]
            ]
            # Im aufklappbaren Bereich zeigt Home Assistant Fehler nicht am Feld an
            errors = {
                "base" if key.startswith(WASTEWATER) else key:
                "abwasser_gelb_ueber_rot" if key.startswith(WASTEWATER) else "gelb_ueber_rot"
                for key in wrong
            }
            if not errors:
                # Eine von Hand gewählte Messstelle passt nach einem Ortswechsel meist nicht mehr
                if user_input[CONF_PLACE] != saved[CONF_PLACE] and user_input[CONF_SITE] == saved.get(CONF_SITE):
                    user_input[CONF_SITE] = SITE_AUTO
                return self.async_create_entry(data=user_input)
        current = {CONF_SITE: SITE_AUTO} | dict(saved) | (user_input or {})
        reported = _defaults(DEFAULT_THRESHOLDS)
        wastewater = _defaults(DEFAULT_WASTEWATER_THRESHOLDS, f"{WASTEWATER}_")
        data = getattr(self.config_entry, "runtime_data", None)
        sites = data.wastewater.data["standorte"] if data and data.wastewater.data else []

        def limits(defaults: dict[str, float]) -> dict[vol.Marker, NumberSelector]:
            return {vol.Required(key, default=current.get(key, value)): _LIMIT for key, value in defaults.items()}

        site = {vol.Required(CONF_SITE, default=current[CONF_SITE]): _site_selector(sites, current[CONF_SITE])}
        schema = vol.Schema(
            {vol.Required(CONF_PLACE, default=current[CONF_PLACE]): _PLACE}
            | limits(reported)
            | {vol.Required(WASTEWATER): section(vol.Schema(site | limits(wastewater)), {"collapsed": not errors})}
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)

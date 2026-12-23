"""Karte wird ausgeliefert und automatisch geladen."""
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL


async def test_karte_wird_geladen(hass, entry, fetch, hass_client_no_auth):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    urls = [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if "seuchenampel" in u]
    assert urls == ["/seuchenampel/seuchenampel-card.js?v=1.1.0"]
    client = await hass_client_no_auth()
    response = await client.get(urls[0])
    assert response.status == 200
    assert "seuchenampel-card" in await response.text()


async def test_neu_laden_registriert_nicht_doppelt(hass, entry, fetch):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len([u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if "seuchenampel" in u]) == 1

"""Integração Claro Fibra: dados do modem da Claro no Home Assistant."""

from __future__ import annotations

from aiohttp import DummyCookieJar
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .const import PRESENCA
from .coordinator import ClaroFibraEntry, Coletor
from .modem import Modem

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ClaroFibraEntry) -> bool:
    """Abre a sessão no modem e cria as entidades."""
    modem = Modem(
        async_create_clientsession(hass, cookie_jar=DummyCookieJar()),
        entry.data[CONF_HOST],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    coletor = Coletor(hass, entry, modem)
    try:
        await coletor.async_config_entry_first_refresh()
    except BaseException:
        await modem.sai()
        raise
    entry.runtime_data = coletor
    entry.async_on_unload(async_track_time_interval(hass, coletor.async_mantem, PRESENCA))

    async def _ao_desligar(_: Event) -> None:
        await modem.sai()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _ao_desligar))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ClaroFibraEntry) -> bool:
    """Remove as entidades e encerra a sessão."""
    if descarregou := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.modem.sai()
    return descarregou

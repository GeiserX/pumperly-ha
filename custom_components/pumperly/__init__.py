"""The Pumperly integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import PumperlyApiClient
from .const import CONF_FUEL_TYPES
from .coordinator import PumperlyCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Pumperly from a config entry."""
    session = async_get_clientsession(hass)
    client = PumperlyApiClient(session, entry.data[CONF_URL])

    coordinator = PumperlyCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply changed options to polling and the set of sensors."""
    _remove_dropped_fuel_entities(hass, entry)
    await hass.config_entries.async_reload(entry.entry_id)


def _remove_dropped_fuel_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the sensors of fuels the user no longer tracks.

    Without this they stay in the entity registry as "no longer provided"
    and the user has to delete each one by hand.
    """
    fuels = set({**entry.data, **entry.options}.get(CONF_FUEL_TYPES, []))
    prefixes = [f"{entry.entry_id}_{kind}_" for kind in ("cheapest", "nearest", "average")]
    registry = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        for prefix in prefixes:
            unique_id = reg_entry.unique_id
            if unique_id.startswith(prefix) and unique_id[len(prefix):] not in fuels:
                registry.async_remove(reg_entry.entity_id)
                break


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Pumperly config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

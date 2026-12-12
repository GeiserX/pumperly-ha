"""Tests for editing a Pumperly entry without replacing it."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.pumperly import async_setup_entry
from custom_components.pumperly.config_flow import PumperlyConfigFlow
from custom_components.pumperly.sensor import async_setup_entry as setup_sensors

from .conftest import MOCK_STATION_B7, MOCK_STATS, make_mock_coordinator


@pytest.mark.asyncio
async def test_options_defaults_and_empty_selection() -> None:
    """Prefer saved options and fill missing settings from setup or defaults."""
    entry = make_mock_coordinator(fuel_types=["E5"]).config_entry
    entry.options = {"radius_km": 17}
    flow = PumperlyConfigFlow.async_get_options_flow(entry)
    flow.async_show_form = MagicMock()
    await flow.async_step_init()
    form = flow.async_show_form.call_args.kwargs
    assert form["step_id"] == "init"
    defaults = {str(key): key.default() for key in form["data_schema"].schema}
    assert defaults == {"fuel_types": ["E5"], "radius_km": 17, "station_limit": 5}

    await flow.async_step_init({**defaults, "fuel_types": []})
    assert flow.async_show_form.call_args.kwargs["errors"] == {
        "fuel_types": "no_fuel_types"
    }
    await flow.async_step_init({**defaults, "station_limit": 2.5})
    assert flow.async_show_form.call_args.kwargs["errors"] == {
        "station_limit": "invalid_station_limit"
    }


@pytest.mark.asyncio
async def test_options_reload_updates_requests_and_sensors() -> None:
    """Saving new options reloads the same entry with new polling settings."""
    entry = make_mock_coordinator(fuel_types=["E5"]).config_entry
    entry.options = {}
    hass = MagicMock()
    hass.config_entries.async_forward_entry_setups = AsyncMock()
    client = MagicMock()
    client.async_get_stats = AsyncMock(return_value=MOCK_STATS)
    client.async_get_nearest_stations = AsyncMock(
        side_effect=lambda **params: [MOCK_STATION_B7] * min(params["limit"], 4)
    )

    async def reload_entry(entry_id):
        assert entry_id == entry.entry_id
        await async_setup_entry(hass, entry)

    hass.config_entries.async_reload = AsyncMock(side_effect=reload_entry)
    with patch("custom_components.pumperly.PumperlyApiClient", return_value=client):
        await async_setup_entry(hass, entry)
        original = entry.runtime_data
        entry.async_on_unload.assert_called_once_with(entry.add_update_listener.return_value)
        listener = entry.add_update_listener.call_args.args[0]

        flow = PumperlyConfigFlow.async_get_options_flow(entry)
        flow.async_create_entry = MagicMock(side_effect=lambda **kwargs: kwargs)
        result = await flow.async_step_init(
            {"fuel_types": ["B7"], "radius_km": 23, "station_limit": 2.0}
        )
        entry.options = result["data"]
        await listener(hass, entry)

    hass.config_entries.async_reload.assert_awaited_once_with(entry.entry_id)
    assert entry.runtime_data is not original
    assert entry.data["radius_km"] == 10
    assert isinstance(entry.options["station_limit"], int)
    data = await entry.runtime_data._async_update_data()
    params = client.async_get_nearest_stations.call_args.kwargs
    assert params["fuel"] == "B7"
    assert params["radius_km"] == 23
    assert len(data["stations"]["B7"]) == 2

    add_entities = MagicMock()
    await setup_sensors(hass, entry, add_entities)
    entities = add_entities.call_args.args[0]
    assert [e._fuel_type for e in entities if hasattr(e, "_fuel_type")] == ["B7"] * 3

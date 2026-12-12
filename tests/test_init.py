"""Tests for the Pumperly integration __init__ module."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.pumperly import async_setup_entry, async_unload_entry, PLATFORMS


def test_platforms_contains_sensor() -> None:
    """Test that PLATFORMS includes the sensor platform."""
    from homeassistant.const import Platform
    assert Platform.SENSOR in PLATFORMS


@pytest.mark.asyncio
async def test_async_setup_entry_success() -> None:
    """Test async_setup_entry creates coordinator and forwards platforms."""
    mock_hass = MagicMock()
    mock_hass.config_entries.async_forward_entry_setups = AsyncMock()

    mock_entry = MagicMock()
    mock_entry.data = {"url": "https://pumperly.com"}
    mock_entry.runtime_data = None

    mock_session = MagicMock()
    mock_coordinator = MagicMock()
    mock_coordinator.async_config_entry_first_refresh = AsyncMock()

    with patch(
        "custom_components.pumperly.async_get_clientsession",
        return_value=mock_session,
    ), patch(
        "custom_components.pumperly.PumperlyApiClient",
        return_value=MagicMock(),
    ) as mock_client_cls, patch(
        "custom_components.pumperly.PumperlyCoordinator",
        return_value=mock_coordinator,
    ) as mock_coord_cls:
        result = await async_setup_entry(mock_hass, mock_entry)

    assert result is True
    mock_coord_cls.assert_called_once()
    mock_coordinator.async_config_entry_first_refresh.assert_awaited_once()
    mock_hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
        mock_entry, PLATFORMS
    )
    assert mock_entry.runtime_data is mock_coordinator


@pytest.mark.asyncio
async def test_async_unload_entry_success() -> None:
    """Test async_unload_entry unloads platforms."""
    mock_hass = MagicMock()
    mock_hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    mock_entry = MagicMock()

    result = await async_unload_entry(mock_hass, mock_entry)

    assert result is True
    mock_hass.config_entries.async_unload_platforms.assert_awaited_once_with(
        mock_entry, PLATFORMS
    )


@pytest.mark.asyncio
async def test_async_unload_entry_failure() -> None:
    """Test async_unload_entry returns False on failure."""
    mock_hass = MagicMock()
    mock_hass.config_entries.async_unload_platforms = AsyncMock(return_value=False)
    mock_entry = MagicMock()

    result = await async_unload_entry(mock_hass, mock_entry)

    assert result is False


@pytest.mark.asyncio
async def test_reload_removes_sensors_of_dropped_fuels() -> None:
    """Fuels removed in the options lose their sensors instead of leaving orphans."""
    from types import SimpleNamespace

    from custom_components.pumperly import _async_reload_entry

    mock_hass = MagicMock()
    mock_hass.config_entries.async_reload = AsyncMock()
    entry = MagicMock()
    entry.entry_id = "abc"
    entry.data = {"fuel_types": ["B7", "E5"]}
    entry.options = {"fuel_types": ["E5_PREMIUM"]}

    registered = [
        SimpleNamespace(entity_id=f"sensor.{uid}", unique_id=uid)
        for uid in (
            "abc_cheapest_B7",
            "abc_nearest_E5",
            "abc_average_E5",
            "abc_cheapest_E5_PREMIUM",
            "abc_total_stations",
        )
    ]
    registry = MagicMock()
    with patch("custom_components.pumperly.er") as mock_er:
        mock_er.async_get.return_value = registry
        mock_er.async_entries_for_config_entry.return_value = registered
        await _async_reload_entry(mock_hass, entry)

    removed = sorted(call.args[0] for call in registry.async_remove.call_args_list)
    assert removed == [
        "sensor.abc_average_E5",
        "sensor.abc_cheapest_B7",
        "sensor.abc_nearest_E5",
    ]
    mock_hass.config_entries.async_reload.assert_awaited_once_with("abc")

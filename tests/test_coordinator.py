"""Tests for the Pumperly coordinator - exercises the actual source code."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.pumperly.api import (
    PumperlyApiClient,
    PumperlyConnectionError,
    PumperlyError,
)
from custom_components.pumperly.coordinator import PumperlyCoordinator
from custom_components.pumperly.const import (
    CONF_FUEL_TYPES,
    CONF_RADIUS_KM,
    CONF_STATION_LIMIT,
    DEFAULT_STATION_LIMIT,
    UPDATE_INTERVAL_MINUTES,
)

from .conftest import MOCK_STATION_B7, MOCK_STATS


MOCK_CONFIG_DATA = {
    "latitude": 38.0,
    "longitude": -1.0,
    CONF_RADIUS_KM: 10,
    CONF_FUEL_TYPES: ["B7", "E5"],
    "url": "https://pumperly.example.com",
}

MOCK_CONFIG_DATA_WITH_LIMIT = {
    **MOCK_CONFIG_DATA,
    CONF_STATION_LIMIT: 3,
}


def _make_coordinator(config_data=None, client=None):
    """Create a PumperlyCoordinator with mocked dependencies."""
    mock_hass = MagicMock()
    if client is None:
        client = MagicMock()
    mock_entry = MagicMock()
    mock_entry.entry_id = "test-entry"
    mock_entry.data = config_data or MOCK_CONFIG_DATA
    return PumperlyCoordinator(mock_hass, client, mock_entry)


def test_update_interval() -> None:
    """Verify the update interval is 30 minutes."""
    assert UPDATE_INTERVAL_MINUTES == 30
    coordinator = _make_coordinator()
    assert coordinator.update_interval == timedelta(minutes=30)


def test_default_station_limit() -> None:
    """Verify default station limit is 5."""
    assert DEFAULT_STATION_LIMIT == 5


def test_coordinator_stores_client() -> None:
    """Test coordinator stores the API client reference."""
    client = MagicMock()
    coordinator = _make_coordinator(client=client)
    assert coordinator.client is client


@pytest.mark.asyncio
async def test_async_update_data_success() -> None:
    """Test _async_update_data fetches stats and stations for all fuel types."""
    client = MagicMock()
    client.async_get_stats = AsyncMock(return_value=MOCK_STATS)
    client.async_get_nearest_stations = AsyncMock(return_value=[MOCK_STATION_B7])

    coordinator = _make_coordinator(client=client)
    data = await coordinator._async_update_data()

    assert data["stats"]["stations"] == 1234
    assert data["stats"]["prices"] == 56789
    assert "B7" in data["stations"]
    assert "E5" in data["stations"]
    assert len(data["stations"]["B7"]) == 1
    assert client.async_get_nearest_stations.call_count == 2


@pytest.mark.asyncio
async def test_async_update_data_with_custom_limit() -> None:
    """Test _async_update_data uses custom station limit from config."""
    client = MagicMock()
    client.async_get_stats = AsyncMock(return_value=MOCK_STATS)
    client.async_get_nearest_stations = AsyncMock(return_value=[MOCK_STATION_B7] * 6)

    coordinator = _make_coordinator(config_data=MOCK_CONFIG_DATA_WITH_LIMIT, client=client)
    data = await coordinator._async_update_data()

    assert len(data["stations"]["B7"]) == 3
    assert len(data["price_candidates"]["B7"]) == 6


@pytest.mark.asyncio
async def test_async_update_data_stats_failure_continues() -> None:
    """Test that stats failure doesn't prevent station fetching."""
    client = MagicMock()
    client.async_get_stats = AsyncMock(side_effect=PumperlyError("no stats"))
    client.async_get_nearest_stations = AsyncMock(return_value=[MOCK_STATION_B7])

    coordinator = _make_coordinator(client=client)
    data = await coordinator._async_update_data()

    assert data["stats"] is None
    # Stations should still be fetched
    assert len(data["stations"]["B7"]) == 1


@pytest.mark.asyncio
async def test_async_update_data_connection_error_raises_update_failed() -> None:
    """Test that connection errors on station fetch raise UpdateFailed."""
    client = MagicMock()
    client.async_get_stats = AsyncMock(return_value=MOCK_STATS)
    client.async_get_nearest_stations = AsyncMock(
        side_effect=PumperlyConnectionError("fail")
    )

    coordinator = _make_coordinator(client=client)
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_station_failure_hides_coordinates(caplog) -> None:
    """A failed refresh must not expose the query in logs or errors."""
    session = MagicMock()
    response = session.request.return_value.__aenter__.return_value
    response.status = 500
    info = MagicMock(real_url="?lat=12.34567&lon=23.45678")
    response.raise_for_status = MagicMock(
        side_effect=aiohttp.ClientResponseError(info, (), status=500)
    )
    client = PumperlyApiClient(session, MOCK_CONFIG_DATA["url"])
    coordinator = _make_coordinator(client=client)
    caplog.set_level("DEBUG")
    with pytest.raises(UpdateFailed) as exc:
        await coordinator._async_update_data()
    assert "500" in str(exc.value)
    for value in ("12.34567", "23.45678", "?lat="):
        assert value not in str(exc.value)
        assert value not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [asyncio.TimeoutError(), ValueError(), None])
async def test_optional_stats_unavailable(error) -> None:
    """Timeouts, invalid JSON and missing stats leave prices usable."""
    session = MagicMock()
    response = session.request.return_value.__aenter__.return_value
    response.status = 404 if error is None else 200
    response.raise_for_status = MagicMock()
    response.json.side_effect = error
    client = PumperlyApiClient(session, MOCK_CONFIG_DATA["url"])
    client.async_get_nearest_stations = AsyncMock(return_value=[MOCK_STATION_B7])
    data = await _make_coordinator(client=client)._async_update_data()
    assert data["stats"] is None
    assert data["stations"]["B7"] == [MOCK_STATION_B7]


@pytest.mark.asyncio
async def test_async_update_data_default_station_limit() -> None:
    """Test _async_update_data uses DEFAULT_STATION_LIMIT when not in config."""
    client = MagicMock()
    client.async_get_stats = AsyncMock(return_value=MOCK_STATS)
    client.async_get_nearest_stations = AsyncMock(return_value=[MOCK_STATION_B7] * 50)

    coordinator = _make_coordinator(client=client)
    await coordinator._async_update_data()

    calls = client.async_get_nearest_stations.call_args_list
    assert calls[0].kwargs["limit"] == 50
    assert calls[0].kwargs["sort_by_price"] is True
    assert calls[1].kwargs["limit"] == DEFAULT_STATION_LIMIT
    assert not calls[1].kwargs.get("sort_by_price")

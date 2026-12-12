"""Tests for Pumperly sensor module - exercises the actual source code."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.pumperly.api import PumperlyApiClient

from custom_components.pumperly.sensor import (
    _fuel_label,
    _get_stations,
    _station_props,
    _station_coords,
    _station_extra_attrs,
    _get_currency,
    PumperlyCheapestSensor,
    PumperlyNearestSensor,
    PumperlyAverageSensor,
    PumperlyTotalStationsSensor,
    PumperlyTotalPricesSensor,
    async_setup_entry,
)
from custom_components.pumperly.const import FUEL_ICONS, FUEL_TYPES

from .conftest import (
    MOCK_STATION_B7,
    MOCK_STATION_B7_CHEAP,
    MOCK_STATION_NO_PRICE,
    MOCK_STATION_NO_DISTANCE,
    MOCK_STATION_EMPTY_GEOMETRY,
    make_mock_coordinator,
)


# --- Helper function tests ---


def test_fuel_label_known() -> None:
    """Test known fuel type returns label."""
    assert _fuel_label("B7") == "Diesel B7"
    assert _fuel_label("E5") == "Gasoline E5 (95)"


def test_fuel_label_unknown() -> None:
    """Test unknown fuel type returns the key itself."""
    assert _fuel_label("UNKNOWN_FUEL") == "UNKNOWN_FUEL"


def test_fuel_icons_all_defined() -> None:
    """Test all fuel types have icons."""
    for key in FUEL_TYPES:
        assert key in FUEL_ICONS


def test_get_stations_with_data() -> None:
    """Test _get_stations returns station list from coordinator data."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7]}, "stats": {}}
    )
    result = _get_stations(coordinator, "B7")
    assert len(result) == 1
    assert result[0] is MOCK_STATION_B7


def test_get_stations_none_data() -> None:
    """Test _get_stations returns empty list when coordinator data is None."""
    coordinator = make_mock_coordinator(data=None)
    result = _get_stations(coordinator, "B7")
    assert result == []


def test_get_stations_missing_fuel_type() -> None:
    """Test _get_stations returns empty list for missing fuel type."""
    coordinator = make_mock_coordinator(
        data={"stations": {"E5": [MOCK_STATION_B7]}, "stats": {}}
    )
    result = _get_stations(coordinator, "B7")
    assert result == []


def test_station_props() -> None:
    """Test extracting properties from a station."""
    props = _station_props(MOCK_STATION_B7)
    assert props["name"] == "Test Station"
    assert props["price"] == 1.459


def test_station_props_empty() -> None:
    """Test extracting properties from empty dict."""
    props = _station_props({})
    assert props == {}


def test_station_coords() -> None:
    """Test extracting coordinates from a station."""
    lat, lon = _station_coords(MOCK_STATION_B7)
    assert lat == pytest.approx(38.01)
    assert lon == pytest.approx(-1.01)


def test_station_coords_missing() -> None:
    """Test missing coordinates return None."""
    lat, lon = _station_coords({})
    assert lat is None
    assert lon is None


def test_station_coords_empty_coordinates() -> None:
    """Test empty coordinates list returns None."""
    lat, lon = _station_coords(MOCK_STATION_EMPTY_GEOMETRY)
    assert lat is None
    assert lon is None


def test_station_extra_attrs() -> None:
    """Test building extra state attributes from a station."""
    attrs = _station_extra_attrs(MOCK_STATION_B7)
    assert attrs["station_name"] == "Test Station"
    assert attrs["brand"] == "TestBrand"
    assert attrs["address"] == "123 Fuel St"
    assert attrs["city"] == "TestCity"
    assert attrs["distance_km"] == 1.5
    assert attrs["reported_at"] == "2026-01-01T12:00:00Z"
    assert attrs["latitude"] == pytest.approx(38.01)
    assert attrs["longitude"] == pytest.approx(-1.01)
    assert attrs["station_id"] == "station-1"


def test_station_extra_attrs_empty() -> None:
    """Test extra attrs from station with no properties."""
    attrs = _station_extra_attrs({})
    assert attrs["station_name"] is None
    assert attrs["latitude"] is None


def test_get_currency() -> None:
    """Test currency extraction."""
    assert _get_currency([MOCK_STATION_B7]) == "EUR"


def test_get_currency_empty() -> None:
    """Test currency with no stations returns None."""
    assert _get_currency([]) is None


def test_get_currency_no_currency_field() -> None:
    """Test currency when no station has currency."""
    assert _get_currency([MOCK_STATION_NO_PRICE]) is None


# --- Cheapest Sensor ---


def _station(distance, price, currency, **extra):
    return {
        "properties": {
            "distanceKm": distance,
            "price": price,
            "currency": currency,
            **extra,
        }
    }


@pytest.mark.asyncio
async def test_cheapest_includes_sixth_nearest_on_legacy_server() -> None:
    """An older server ignores sort but honors the requested limit."""
    rows = [_station(i, 1.799, "EUR") for i in range(1, 6)]
    rows.append(_station(6, 1.299, "EUR"))

    async def request(method, path, params=None):
        if path == "/api/stats":
            return {"totals": {}}
        return {"features": rows[:params["limit"]]}

    coordinator = make_mock_coordinator(fuel_types=["B7"])
    coordinator.client = PumperlyApiClient(MagicMock(), "")
    coordinator.client._request = AsyncMock(side_effect=request)
    coordinator.data = await coordinator._async_update_data()
    assert PumperlyCheapestSensor(coordinator, "B7").native_value == 1.299
    assert PumperlyAverageSensor(coordinator, "B7").native_value == 1.799
    assert len(coordinator.data["stations"]["B7"]) == 5
    assert coordinator.client._request.await_count == 2
    params = coordinator.client._request.call_args.kwargs["params"]
    assert params["sort"] == "price"
    assert params["limit"] == 50


@pytest.mark.asyncio
async def test_full_price_page_does_not_hide_nearest() -> None:
    """The closest station might fall outside a full price page."""
    coordinator = make_mock_coordinator(fuel_types=["B7"])
    coordinator.client.async_get_stats = AsyncMock(return_value={"totals": {}})
    ranked = [_station(i, 1.399, "EUR", priceEur=1.399) for i in range(2, 52)]
    nearest = [_station(1, 1.599, "CHF", priceEur=1.699)]
    coordinator.client.async_get_nearest_stations = AsyncMock(side_effect=[ranked, nearest])
    coordinator.data = await coordinator._async_update_data()
    assert PumperlyCheapestSensor(coordinator, "B7").native_value == 1.399
    assert PumperlyNearestSensor(coordinator, "B7").native_value == 1.599
    assert PumperlyAverageSensor(coordinator, "B7").native_value == 1.599


def test_partial_conversions_exclude_unconvertible_stations() -> None:
    rows = [
        _station(1, 1.199, "CHF", priceEur=None),
        _station(2, 1.599, "EUR", priceEur=1.599),
        _station(3, 1.399, "EUR", priceEur=1.399),
        _station(4, 1.099, "CHF"),
    ]
    coordinator = make_mock_coordinator(data={"stations": {"B7": rows}})
    cheapest = PumperlyCheapestSensor(coordinator, "B7")
    assert cheapest.native_value == 1.399
    assert cheapest.native_unit_of_measurement == "EUR"
    average = PumperlyAverageSensor(coordinator, "B7")
    assert average.native_value == 1.149
    assert average.extra_state_attributes == {"station_count": 2, "currency": "CHF"}


def test_zero_is_a_comparable_eur_price() -> None:
    rows = [
        _station(1, 1.199, "CHF", priceEur=None),
        _station(2, 0, "EUR", priceEur=0),
    ]
    coordinator = make_mock_coordinator(data={"stations": {"B7": rows}})
    cheapest = PumperlyCheapestSensor(coordinator, "B7")
    assert cheapest.native_value == 0
    assert cheapest.native_unit_of_measurement == "EUR"


def test_no_conversions_uses_only_nearest_currency() -> None:
    """Ignore cheaper-looking foreign amounts without comparable EUR prices."""
    rows = [
        _station(2, 1.299, "EUR"),
        _station(1, 1.799, "CHF", priceEur=None),
        _station(3, 1.599, "CHF"),
    ]
    coordinator = make_mock_coordinator(data={"stations": {"B7": rows}})
    cheapest = PumperlyCheapestSensor(coordinator, "B7")
    assert cheapest.native_value == 1.599
    assert cheapest.native_unit_of_measurement == "CHF"
    assert cheapest.extra_state_attributes["currency"] == "CHF"
    assert PumperlyNearestSensor(coordinator, "B7").native_unit_of_measurement == "CHF"
    average = PumperlyAverageSensor(coordinator, "B7")
    assert average.native_value == 1.699
    assert average.native_unit_of_measurement == "CHF"
    assert average.extra_state_attributes == {"station_count": 2, "currency": "CHF"}


def test_cheapest_compares_conversions_and_reports_local_amount() -> None:
    rows = [
        _station(1, 1.399, "CHF", priceEur=1.599),
        _station(2, 1.499, "EUR", priceEur=1.499),
    ]
    coordinator = make_mock_coordinator(data={"stations": {"B7": rows}})
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor.native_value == 1.499
    assert sensor.native_unit_of_measurement == "EUR"
    assert sensor.extra_state_attributes["currency"] == "EUR"
    assert sensor.extra_state_attributes["distance_km"] == 2

    rows[0]["properties"]["priceEur"] = 1.449
    assert sensor.native_value == 1.399
    assert sensor.native_unit_of_measurement == "CHF"


def test_cheapest_sensor_native_value() -> None:
    """Test cheapest sensor returns min price."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7, MOCK_STATION_B7_CHEAP]}, "stats": {}}
    )
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor.native_value == 1.299


def test_cheapest_sensor_native_value_empty() -> None:
    """Test cheapest sensor returns None with no stations."""
    coordinator = make_mock_coordinator(data={"stations": {"B7": []}, "stats": {}})
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor.native_value is None


def test_cheapest_sensor_native_value_no_prices() -> None:
    """Test cheapest sensor returns None when stations have no prices."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_NO_PRICE]}, "stats": {}}
    )
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor.native_value is None


def test_cheapest_sensor_unit() -> None:
    """Test cheapest sensor returns currency unit."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7]}, "stats": {}}
    )
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor.native_unit_of_measurement == "EUR"


def test_cheapest_sensor_extra_attrs() -> None:
    """Test cheapest sensor returns cheapest station attributes."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7, MOCK_STATION_B7_CHEAP]}, "stats": {}}
    )
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    attrs = sensor.extra_state_attributes
    assert attrs is not None
    assert attrs["station_name"] == "Cheap Station"


def test_cheapest_sensor_extra_attrs_empty() -> None:
    """Test cheapest sensor returns None attrs with no stations."""
    coordinator = make_mock_coordinator(data={"stations": {"B7": []}, "stats": {}})
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor.extra_state_attributes is None


def test_cheapest_sensor_extra_attrs_no_prices() -> None:
    """Test cheapest sensor returns None attrs when no station has price."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_NO_PRICE]}, "stats": {}}
    )
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor.extra_state_attributes is None


def test_cheapest_sensor_unique_id() -> None:
    """Test cheapest sensor unique_id format."""
    coordinator = make_mock_coordinator()
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor._attr_unique_id == "test-entry-id_cheapest_B7"


def test_cheapest_sensor_icon() -> None:
    """Test cheapest sensor uses fuel-specific icon."""
    coordinator = make_mock_coordinator()
    sensor = PumperlyCheapestSensor(coordinator, "B7")
    assert sensor._attr_icon == "mdi:gas-station"


def test_cheapest_sensor_icon_unknown_fuel() -> None:
    """Test cheapest sensor falls back to default icon for unknown fuel."""
    coordinator = make_mock_coordinator()
    sensor = PumperlyCheapestSensor(coordinator, "UNKNOWN")
    assert sensor._attr_icon == "mdi:gas-station"


# --- Nearest Sensor ---


def test_nearest_sensor_native_value() -> None:
    """Test nearest sensor returns nearest station's price."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7, MOCK_STATION_B7_CHEAP]}, "stats": {}}
    )
    sensor = PumperlyNearestSensor(coordinator, "B7")
    # MOCK_STATION_B7 has distanceKm=1.5, MOCK_STATION_B7_CHEAP has 3.0
    assert sensor.native_value == 1.459


def test_nearest_sensor_reads_api_distance_key() -> None:
    """Regression #26: /api/stations/nearest returns distanceKm, not distance_km."""
    api_station = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [4.87703, 52.36982]},
        "properties": {
            "id": "5585a70c-2853-432e-9615-069fc105c64e",
            "name": "Esso Marnixstraat",
            "fuelType": "E10",
            "currency": "EUR",
            "price": 2.489,
            "reportedAt": "2026-11-06T07:12:28.012Z",
            "distanceKm": 1.444,
        },
    }
    coordinator = make_mock_coordinator(
        data={"stations": {"E10": [api_station]}, "stats": {}}
    )
    sensor = PumperlyNearestSensor(coordinator, "E10")
    assert sensor.native_value == 2.489
    assert sensor.extra_state_attributes["distance_km"] == 1.444


@pytest.mark.parametrize(
    "sensor_cls",
    [PumperlyCheapestSensor, PumperlyNearestSensor, PumperlyAverageSensor],
)
def test_price_sensors_not_monetary_measurement(sensor_cls) -> None:
    """Regression #26: HA forbids device_class monetary with state_class measurement."""
    sensor = sensor_cls(make_mock_coordinator(), "B7")
    assert sensor._attr_state_class == "measurement"
    assert getattr(sensor, "_attr_device_class", None) is None


def test_nearest_sensor_native_value_empty() -> None:
    """Test nearest sensor returns None with no stations."""
    coordinator = make_mock_coordinator(data={"stations": {"B7": []}, "stats": {}})
    sensor = PumperlyNearestSensor(coordinator, "B7")
    assert sensor.native_value is None


def test_nearest_sensor_native_value_no_distance() -> None:
    """Test nearest sensor returns None when no station has distanceKm."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_NO_DISTANCE]}, "stats": {}}
    )
    sensor = PumperlyNearestSensor(coordinator, "B7")
    assert sensor.native_value is None


def test_nearest_sensor_native_value_no_price_on_nearest() -> None:
    """Test nearest sensor returns None when nearest station has no price."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_NO_PRICE]}, "stats": {}}
    )
    sensor = PumperlyNearestSensor(coordinator, "B7")
    # Station has distanceKm but no price
    assert sensor.native_value is None


def test_nearest_sensor_unit() -> None:
    """Test nearest sensor returns currency unit."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7]}, "stats": {}}
    )
    sensor = PumperlyNearestSensor(coordinator, "B7")
    assert sensor.native_unit_of_measurement == "EUR"


def test_nearest_sensor_extra_attrs() -> None:
    """Test nearest sensor returns nearest station attributes."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7, MOCK_STATION_B7_CHEAP]}, "stats": {}}
    )
    sensor = PumperlyNearestSensor(coordinator, "B7")
    attrs = sensor.extra_state_attributes
    assert attrs is not None
    assert attrs["station_name"] == "Test Station"


def test_nearest_sensor_extra_attrs_empty() -> None:
    """Test nearest sensor returns None attrs with no stations."""
    coordinator = make_mock_coordinator(data={"stations": {"B7": []}, "stats": {}})
    sensor = PumperlyNearestSensor(coordinator, "B7")
    assert sensor.extra_state_attributes is None


def test_nearest_sensor_extra_attrs_no_distance() -> None:
    """Test nearest sensor returns None attrs when no station has distance."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_NO_DISTANCE]}, "stats": {}}
    )
    sensor = PumperlyNearestSensor(coordinator, "B7")
    assert sensor.extra_state_attributes is None


def test_nearest_sensor_unique_id() -> None:
    """Test nearest sensor unique_id format."""
    coordinator = make_mock_coordinator()
    sensor = PumperlyNearestSensor(coordinator, "E5")
    assert sensor._attr_unique_id == "test-entry-id_nearest_E5"


# --- Average Sensor ---


def test_average_sensor_native_value() -> None:
    """Test average sensor returns mean price."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7, MOCK_STATION_B7_CHEAP]}, "stats": {}}
    )
    sensor = PumperlyAverageSensor(coordinator, "B7")
    expected = round((1.459 + 1.299) / 2, 3)
    assert sensor.native_value == expected


def test_average_sensor_native_value_single() -> None:
    """Test average sensor with a single station."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7]}, "stats": {}}
    )
    sensor = PumperlyAverageSensor(coordinator, "B7")
    assert sensor.native_value == 1.459


def test_average_sensor_native_value_empty() -> None:
    """Test average sensor returns None with no stations."""
    coordinator = make_mock_coordinator(data={"stations": {"B7": []}, "stats": {}})
    sensor = PumperlyAverageSensor(coordinator, "B7")
    assert sensor.native_value is None


def test_average_sensor_native_value_no_prices() -> None:
    """Test average sensor returns None when stations have no prices."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_NO_PRICE]}, "stats": {}}
    )
    sensor = PumperlyAverageSensor(coordinator, "B7")
    assert sensor.native_value is None


def test_average_sensor_unit() -> None:
    """Test average sensor returns currency unit."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7]}, "stats": {}}
    )
    sensor = PumperlyAverageSensor(coordinator, "B7")
    assert sensor.native_unit_of_measurement == "EUR"


def test_average_sensor_extra_attrs() -> None:
    """Test average sensor returns station count."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_B7, MOCK_STATION_B7_CHEAP]}, "stats": {}}
    )
    sensor = PumperlyAverageSensor(coordinator, "B7")
    attrs = sensor.extra_state_attributes
    assert attrs is not None
    assert attrs["station_count"] == 2


def test_average_sensor_extra_attrs_empty() -> None:
    """Test average sensor returns None attrs when no prices."""
    coordinator = make_mock_coordinator(
        data={"stations": {"B7": [MOCK_STATION_NO_PRICE]}, "stats": {}}
    )
    sensor = PumperlyAverageSensor(coordinator, "B7")
    assert sensor.extra_state_attributes is None


def test_average_sensor_unique_id() -> None:
    """Test average sensor unique_id format."""
    coordinator = make_mock_coordinator()
    sensor = PumperlyAverageSensor(coordinator, "B7")
    assert sensor._attr_unique_id == "test-entry-id_average_B7"


@pytest.mark.parametrize("sensor_type", [PumperlyTotalStationsSensor, PumperlyTotalPricesSensor])
def test_missing_stats_unavailable(sensor_type) -> None:
    """Missing stats are unavailable, while a reported zero is valid."""
    coordinator = make_mock_coordinator(data={"stations": {}, "stats": None})
    coordinator.last_update_success = True
    sensor = sensor_type(coordinator)
    assert sensor.native_value is None
    assert not sensor.available
    coordinator.data["stats"] = {"stations": 0, "prices": 0}
    assert sensor.available
    assert sensor.native_value == 0


# --- Total Stations Sensor ---


def test_total_stations_value() -> None:
    """Test total stations sensor returns station count from stats."""
    coordinator = make_mock_coordinator(
        data={"stations": {}, "stats": {"stations": 1234, "prices": 5678}}
    )
    sensor = PumperlyTotalStationsSensor(coordinator)
    assert sensor.native_value == 1234


def test_total_stations_value_none_data() -> None:
    """Test total stations sensor returns None when data is None."""
    coordinator = make_mock_coordinator(data=None)
    sensor = PumperlyTotalStationsSensor(coordinator)
    assert sensor.native_value is None


def test_total_stations_value_missing_key() -> None:
    """Test total stations sensor returns None when key missing."""
    coordinator = make_mock_coordinator(data={"stations": {}, "stats": {}})
    sensor = PumperlyTotalStationsSensor(coordinator)
    assert sensor.native_value is None


def test_total_stations_unique_id() -> None:
    """Test total stations sensor unique_id format."""
    coordinator = make_mock_coordinator()
    sensor = PumperlyTotalStationsSensor(coordinator)
    assert sensor._attr_unique_id == "test-entry-id_total_stations"


# --- Total Prices Sensor ---


def test_total_prices_value() -> None:
    """Test total prices sensor returns price count from stats."""
    coordinator = make_mock_coordinator(
        data={"stations": {}, "stats": {"stations": 1234, "prices": 5678}}
    )
    sensor = PumperlyTotalPricesSensor(coordinator)
    assert sensor.native_value == 5678


def test_total_prices_value_none_data() -> None:
    """Test total prices sensor returns None when data is None."""
    coordinator = make_mock_coordinator(data=None)
    sensor = PumperlyTotalPricesSensor(coordinator)
    assert sensor.native_value is None


def test_total_prices_unique_id() -> None:
    """Test total prices sensor unique_id format."""
    coordinator = make_mock_coordinator()
    sensor = PumperlyTotalPricesSensor(coordinator)
    assert sensor._attr_unique_id == "test-entry-id_total_prices"


# --- async_setup_entry ---


@pytest.mark.asyncio
async def test_async_setup_entry() -> None:
    """Test sensor platform setup creates correct entities."""
    from unittest.mock import MagicMock, call

    coordinator = make_mock_coordinator(
        data={
            "stations": {"B7": [MOCK_STATION_B7], "E5": []},
            "stats": {"stations": 100, "prices": 500},
        }
    )

    mock_entry = coordinator.config_entry
    mock_hass = MagicMock()
    mock_add_entities = MagicMock()

    await async_setup_entry(mock_hass, mock_entry, mock_add_entities)

    mock_add_entities.assert_called_once()
    entities = mock_add_entities.call_args[0][0]
    # 2 fuel types x 3 sensors each + 2 diagnostic = 8
    assert len(entities) == 8

    # Check types
    cheapest = [e for e in entities if isinstance(e, PumperlyCheapestSensor)]
    nearest = [e for e in entities if isinstance(e, PumperlyNearestSensor)]
    average = [e for e in entities if isinstance(e, PumperlyAverageSensor)]
    total_stations = [e for e in entities if isinstance(e, PumperlyTotalStationsSensor)]
    total_prices = [e for e in entities if isinstance(e, PumperlyTotalPricesSensor)]

    assert len(cheapest) == 2
    assert len(nearest) == 2
    assert len(average) == 2
    assert len(total_stations) == 1
    assert len(total_prices) == 1

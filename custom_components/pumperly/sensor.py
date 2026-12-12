"""Sensor platform for Pumperly."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_FUEL_TYPES, DOMAIN, FUEL_ICONS, FUEL_TYPES
from .coordinator import PumperlyConfigEntry, PumperlyCoordinator, station_distance
from .entity import PumperlyEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PumperlyConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Pumperly sensors from a config entry."""
    coordinator: PumperlyCoordinator = entry.runtime_data

    config = {**entry.data, **entry.options}
    fuel_types: list[str] = config[CONF_FUEL_TYPES]
    entities: list[SensorEntity] = []

    for fuel_type in fuel_types:
        entities.extend(
            [
                PumperlyCheapestSensor(coordinator, fuel_type),
                PumperlyNearestSensor(coordinator, fuel_type),
                PumperlyAverageSensor(coordinator, fuel_type),
            ]
        )

    entities.extend(
        [
            PumperlyTotalStationsSensor(coordinator),
            PumperlyTotalPricesSensor(coordinator),
        ]
    )

    async_add_entities(entities)


def _fuel_label(fuel_type: str) -> str:
    """Return a human-readable label for a fuel type."""
    return FUEL_TYPES.get(fuel_type, fuel_type)


def _get_stations(coordinator: PumperlyCoordinator, fuel_type: str) -> list[dict]:
    """Safely get station list for a fuel type."""
    if coordinator.data is None:
        return []
    return coordinator.data.get("stations", {}).get(fuel_type, [])


def _station_props(station: dict[str, Any]) -> dict[str, Any]:
    """Extract properties from a station feature."""
    return station.get("properties", {})


def _station_coords(station: dict[str, Any]) -> tuple[float | None, float | None]:
    """Extract coordinates from a station feature."""
    coords = station.get("geometry", {}).get("coordinates", [])
    if len(coords) >= 2:
        return coords[1], coords[0]
    return None, None


def _station_extra_attrs(station: dict[str, Any]) -> dict[str, Any]:
    """Build extra state attributes from a station."""
    props = _station_props(station)
    lat, lon = _station_coords(station)
    return {
        "station_name": props.get("name"),
        "currency": props.get("currency"),
        "brand": props.get("brand"),
        "address": props.get("address"),
        "city": props.get("city"),
        "distance_km": props.get("distanceKm"),
        "reported_at": props.get("reportedAt"),
        "latitude": lat,
        "longitude": lon,
        "station_id": props.get("id"),
    }


def _get_currency(stations: list[dict]) -> str | None:
    """Use the nearest priced station's currency for local comparisons."""
    nearest = min(
        (s for s in stations if _station_props(s).get("price") is not None),
        key=station_distance,
        default=None,
    )
    return _station_props(nearest).get("currency") if nearest else None


def _local_prices(stations: list[dict], currency: str | None) -> list[dict]:
    """Keep only stations with a price in the chosen currency."""
    if not currency:
        return []
    return [
        s
        for s in stations
        if _station_props(s).get("currency") == currency
        and _station_props(s).get("price") is not None
    ]


class PumperlyCheapestSensor(PumperlyEntity, SensorEntity):
    """Sensor showing the cheapest station price for a fuel type."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, coordinator: PumperlyCoordinator, fuel_type: str
    ) -> None:
        """Initialize the cheapest sensor."""
        super().__init__(coordinator)
        self._fuel_type = fuel_type
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_cheapest_{fuel_type}"
        )
        self._attr_translation_key = "cheapest"
        self._attr_translation_placeholders = {"fuel": _fuel_label(fuel_type)}
        self._attr_icon = FUEL_ICONS.get(fuel_type, "mdi:gas-station")

    def _cheapest(self) -> dict | None:
        """Rank by available EUR prices, falling back to a single currency."""
        nearby = _get_stations(self.coordinator, self._fuel_type)
        data = self.coordinator.data or {}
        candidates = data.get("price_candidates", {}).get(self._fuel_type, nearby)
        priced = [s for s in candidates if _station_props(s).get("price") is not None]
        comparable = [
            s for s in priced if type(_station_props(s).get("priceEur")) in (int, float)
        ]
        if comparable:
            field = "priceEur"
        else:
            field = "price"
            currency = _get_currency(nearby) or _get_currency(priced)
            comparable = _local_prices(priced + nearby, currency)
        return min(
            comparable,
            key=lambda s: (_station_props(s)[field], station_distance(s)),
            default=None,
        )

    @property
    def native_value(self) -> float | None:
        """Report the winning station's original price."""
        station = self._cheapest()
        return round(_station_props(station)["price"], 3) if station else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the winning station's currency."""
        station = self._cheapest()
        return _station_props(station).get("currency") if station else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return attributes of the cheapest station."""
        station = self._cheapest()
        return _station_extra_attrs(station) if station else None


class PumperlyNearestSensor(PumperlyEntity, SensorEntity):
    """Sensor showing the nearest station price for a fuel type."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, coordinator: PumperlyCoordinator, fuel_type: str
    ) -> None:
        """Initialize the nearest sensor."""
        super().__init__(coordinator)
        self._fuel_type = fuel_type
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_nearest_{fuel_type}"
        )
        self._attr_translation_key = "nearest"
        self._attr_translation_placeholders = {"fuel": _fuel_label(fuel_type)}
        self._attr_icon = "mdi:map-marker-radius"

    def _nearest(self) -> dict | None:
        """Select the closest station with a known distance."""
        stations = _get_stations(self.coordinator, self._fuel_type)
        return min(
            (s for s in stations if _station_props(s).get("distanceKm") is not None),
            key=station_distance,
            default=None,
        )

    @property
    def native_value(self) -> float | None:
        """Return the price of the nearest station."""
        nearest = self._nearest()
        price = _station_props(nearest).get("price") if nearest else None
        return round(price, 3) if price is not None else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the nearest station's currency."""
        nearest = self._nearest()
        return _station_props(nearest).get("currency") if nearest else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return attributes of the nearest station."""
        nearest = self._nearest()
        return _station_extra_attrs(nearest) if nearest else None


class PumperlyAverageSensor(PumperlyEntity, SensorEntity):
    """Sensor showing the average price across fetched stations."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, coordinator: PumperlyCoordinator, fuel_type: str
    ) -> None:
        """Initialize the average sensor."""
        super().__init__(coordinator)
        self._fuel_type = fuel_type
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_average_{fuel_type}"
        )
        self._attr_translation_key = "average"
        self._attr_translation_placeholders = {"fuel": _fuel_label(fuel_type)}
        self._attr_icon = "mdi:chart-line"

    def _prices(self) -> list[float]:
        """Collect nearby prices denominated in the same currency."""
        stations = _get_stations(self.coordinator, self._fuel_type)
        return [
            _station_props(s)["price"]
            for s in _local_prices(stations, self.native_unit_of_measurement)
        ]

    @property
    def native_value(self) -> float | None:
        """Return the average price across comparable stations."""
        prices = self._prices()
        return round(sum(prices) / len(prices), 3) if prices else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the currency unit."""
        stations = _get_stations(self.coordinator, self._fuel_type)
        return _get_currency(stations)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the currency and number of stations used in the average."""
        prices = self._prices()
        if not prices:
            return None
        return {"station_count": len(prices), "currency": self.native_unit_of_measurement}


class _PumperlyStatsSensor(PumperlyEntity, SensorEntity):
    """Diagnostic sensor backed by optional statistics."""

    @property
    def available(self) -> bool:
        """Only report totals supplied by a successful refresh."""
        return self.coordinator.last_update_success and self.native_value is not None


class PumperlyTotalStationsSensor(_PumperlyStatsSensor):
    """Diagnostic sensor showing total stations tracked by the instance."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:gas-station"
    _attr_state_class = SensorStateClass.TOTAL
    _attr_translation_key = "total_stations"

    def __init__(self, coordinator: PumperlyCoordinator) -> None:
        """Initialize the total stations sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_total_stations"
        )

    @property
    def native_value(self) -> int | None:
        """Return total station count."""
        if self.coordinator.data is None:
            return None
        return (self.coordinator.data.get("stats") or {}).get("stations")


class PumperlyTotalPricesSensor(_PumperlyStatsSensor):
    """Diagnostic sensor showing total price records tracked by the instance."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:tag-multiple"
    _attr_state_class = SensorStateClass.TOTAL
    _attr_translation_key = "total_prices"

    def __init__(self, coordinator: PumperlyCoordinator) -> None:
        """Initialize the total prices sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_total_prices"
        )

    @property
    def native_value(self) -> int | None:
        """Return total price record count."""
        if self.coordinator.data is None:
            return None
        return (self.coordinator.data.get("stats") or {}).get("prices")

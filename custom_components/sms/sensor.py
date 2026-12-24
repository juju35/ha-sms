"""The signal, the network and the count of the month. No number, no name, no text."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import SmsEntity
from .hub import SmsConfigEntry, SmsHub


@dataclass(frozen=True, kw_only=True)
class SmsSensorDescription(SensorEntityDescription):
    """A sensor and where its value comes from."""

    value: Callable[[SmsHub], int | str | None]
    more: Callable[[SmsHub], dict[str, Any]] | None = None


SENSORS = (
    SmsSensorDescription(
        key="signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda hub: hub.data.status.signal,
    ),
    SmsSensorDescription(
        key="network",
        device_class=SensorDeviceClass.ENUM,
        options=["2g", "3g", "4g", "5g"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda hub: hub.data.status.network,
        more=lambda hub: {"operator": hub.data.status.operator},
    ),
    SmsSensorDescription(
        key="sent",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value=lambda hub: hub.sent_this_month,
        more=lambda hub: {"limit": hub.limit},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: SmsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensors."""
    async_add_entities(SmsSensor(entry.runtime_data, description) for description in SENSORS)


class SmsSensor(SmsEntity, SensorEntity):
    """A figure of the modem."""

    entity_description: SmsSensorDescription

    def __init__(self, hub: SmsHub, description: SmsSensorDescription) -> None:
        super().__init__(hub, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> int | str | None:
        return self.entity_description.value(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        more = self.entity_description.more
        return more(self.coordinator) if more else None

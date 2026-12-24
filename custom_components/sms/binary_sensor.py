"""Whether the modem is on the network, and whether the alerts go out by SMS."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import SmsEntity
from .hub import SmsConfigEntry, SmsHub


async def async_setup_entry(
    hass: HomeAssistant, entry: SmsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensors."""
    hub = entry.runtime_data
    async_add_entities([ModemSensor(hub), *([BackupSensor(hub)] if hub.internet_entity else [])])


class ModemSensor(SmsEntity, BinarySensorEntity):
    """On while the modem answers and is registered on a network."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub: SmsHub) -> None:
        super().__init__(hub, "modem")

    @property
    def available(self) -> bool:
        """An unplugged modem is what this sensor tells."""
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.data.status.registered


class BackupSensor(SmsEntity, BinarySensorEntity):
    """On while the Internet is down."""

    def __init__(self, hub: SmsHub) -> None:
        super().__init__(hub, "internet_down")

    @property
    def available(self) -> bool:
        """The Internet does not depend on the modem."""
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.down_since is not None

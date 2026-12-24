"""Notify entities: everyone who gets the alerts, the same only while the Internet is down, and each contact."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import SmsEntity
from .hub import Contact, SmsConfigEntry, SmsHub


async def async_setup_entry(
    hass: HomeAssistant, entry: SmsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    hub = entry.runtime_data
    async_add_entities([SmsNotify(hub, "everyone")])
    if hub.internet_entity:
        async_add_entities([SmsBackup(hub, "backup")])
    for contact in hub.contacts:
        async_add_entities([SmsContact(hub, contact)], config_subentry_id=contact.id)


def _text(message: str, title: str | None) -> str:
    return f"{title}: {message}" if title else message


class SmsNotify(SmsEntity, NotifyEntity):
    """Everyone who gets the alerts."""

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        await self.coordinator.async_alert(_text(message, title))


class SmsBackup(SmsNotify):
    """The same, only while the Internet is down: to be put beside the usual way."""

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        if self.coordinator.down_since is not None:
            await super().async_send_message(message, title)


class SmsContact(SmsEntity, NotifyEntity):
    """One person."""

    def __init__(self, hub: SmsHub, contact: Contact) -> None:
        super().__init__(hub, contact.id)
        self._contact = contact
        self._attr_translation_key = None
        self._attr_name = contact.name

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        await self.coordinator.async_alert(_text(message, title), [self._contact])

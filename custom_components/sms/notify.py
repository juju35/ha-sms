"""Notify entities: everyone who gets the alerts, the same only while the Internet is down, and each contact."""

from __future__ import annotations

from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.components.notify import NotifyEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import SmsEntity
from .hub import Contact, SmsConfigEntry, SmsHub


async def async_setup_entry(
    hass: HomeAssistant, entry: SmsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    hub = entry.runtime_data
    found: list[SmsEntity] = [SmsNotify(hub, "everyone")]
    if hub.internet_entity:
        found.append(SmsBackup(hub, "backup"))
    # Not tied to the subentry of the contact: they all belong to the device of the modem, which can only have one.
    found.extend(SmsContact(hub, contact) for contact in hub.contacts)
    # So the entity of a contact that was removed is removed here.
    registry = er.async_get(hass)
    wanted = {entity.unique_id for entity in found}
    for known in er.async_entries_for_config_entry(registry, entry.entry_id):
        if known.domain == NOTIFY_DOMAIN and known.unique_id not in wanted:
            registry.async_remove(known.entity_id)
    async_add_entities(found)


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

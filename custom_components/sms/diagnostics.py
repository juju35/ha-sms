"""Diagnostics: counts and what is set up. No number, name, word, text or port."""

from __future__ import annotations

from collections import Counter
from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_USERS, VERSION
from .hub import SmsConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: SmsConfigEntry) -> dict[str, Any]:
    """The state of the modem, in figures."""
    hub = entry.runtime_data
    status = hub.data.status if hub.data else None
    return {
        "version": VERSION,
        "last_update_success": hub.last_update_success,
        "last_error": str(hub.last_exception) if hub.last_exception else None,
        "network_port": str(entry.data["device"]).startswith("socket:"),
        "signal": status.signal if status else None,
        "network": status.network if status else None,
        "registered": status.registered if status else None,
        "sent": hub.sent_this_month,
        "limit": hub.limit,
        "internet": hub.internet_entity is not None,
        "internet_down": hub.down_since is not None,
        "contacts": len(hub.contacts),
        "commands": len(hub.commands),
        "users": len(entry.options.get(CONF_USERS, ())),
        "messages": dict(Counter(f"{m['way']} {m['kind']} {m['state']}" for m in hub.messages)),
    }

"""The commands of the card, for the users allowed. An unknown modem and a refused one get the same answer."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN
from .hub import SmsHub, tail

SIGNAL_CHANGED = f"{DOMAIN}_changed"


@callback
def async_register(hass: HomeAssistant) -> None:
    """Add the commands."""
    for command in (ws_subscribe, ws_send, ws_test):
        websocket_api.async_register_command(hass, command)


def _hubs(hass: HomeAssistant, connection: websocket_api.ActiveConnection) -> list[SmsHub]:
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED and entry.runtime_data.open_to(connection.user)
    ]


def _shown(hub: SmsHub) -> dict[str, Any]:
    """What the card shows: of a number, its last digits."""
    status = hub.data.status if hub.data else None
    return {
        "id": hub.config_entry.entry_id,
        "title": hub.config_entry.title,
        "connected": hub.last_update_success,
        "signal": status.signal if status else None,
        "network": status.network if status else None,
        "operator": status.operator if status else None,
        "sent": hub.sent_this_month,
        "limit": hub.limit,
        "internet": hub.internet_entity is not None,
        "down_since": hub.down_since,
        "last_test": hub.last_test,
        "contacts": [
            {"id": c.id, "name": c.name, "tail": tail(c.number), "alerts": c.alerts, "commands": c.commands}
            for c in hub.contacts
        ],
        "commands": [
            {
                "id": c.id,
                "name": c.name,
                "word": c.word,
                "confirm": c.confirm,
                "action": c.action,
                "used": hub.used.get(c.id),
            }
            for c in hub.commands
        ],
        "messages": [{k: v for k, v in m.items() if k != "waiting"} for m in hub.messages[-100:]],
    }


@websocket_api.websocket_command({vol.Required("type"): "sms/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Follow the modems the user may see."""

    last: list[dict[str, Any]] | None = None

    @callback
    def send() -> None:
        nonlocal last
        modems = [_shown(hub) for hub in _hubs(hass, connection)]
        if modems == last:
            return
        last = modems
        connection.send_message(websocket_api.event_message(msg["id"], {"modems": modems}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_CHANGED, send)
    connection.send_result(msg["id"])
    send()


def _hub(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> SmsHub | None:
    hub = next((h for h in _hubs(hass, connection) if h.config_entry.entry_id == msg["modem"]), None)
    if hub is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown modem")
    return hub


@websocket_api.websocket_command(
    {
        vol.Required("type"): "sms/send",
        vol.Required("modem"): str,
        vol.Required("contact"): str,
        vol.Required("text"): vol.All(str, vol.Length(min=1, max=765)),
    }
)
@websocket_api.async_response
async def ws_send(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Write to a contact: never to another number."""
    if (hub := _hub(hass, connection, msg)) is None:
        return
    if (contact := hub.contact(msg["contact"])) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown contact")
        return
    try:
        await hub.async_send(contact, msg["text"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_sent", hub.told(err))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): "sms/test", vol.Required("modem"): str})
@websocket_api.async_response
async def ws_test(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Send a test to those who get the alerts."""
    if (hub := _hub(hass, connection, msg)) is None:
        return
    try:
        await hub.async_test()
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_sent", hub.told(err))
        return
    connection.send_result(msg["id"])

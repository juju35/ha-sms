"""The SMS integration: text messages through a modem, commands from allowed numbers, with a bundled card."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from . import websocket
from .const import CARD_FILENAME, DOMAIN, FRONTEND_URL
from .hub import SmsConfigEntry, SmsHub, store_of

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.NOTIFY, Platform.SENSOR]
CARD_PATH = Path(__file__).parent / "frontend" / CARD_FILENAME
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the Lovelace cards and their commands once."""
    await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, str(CARD_PATH.parent), True)])
    await _async_register_card(hass)
    websocket.async_register(hass)
    return True


async def _async_register_card(hass: HomeAssistant) -> None:
    """Add the cards to the dashboard resources. The file hash in the URL makes browsers fetch them after an update."""
    digest = await hass.async_add_executor_job(
        lambda: hashlib.md5(CARD_PATH.read_bytes(), usedforsecurity=False).hexdigest()[:8]
    )
    base_url = f"{FRONTEND_URL}/{CARD_FILENAME}"
    url = f"{base_url}?v={digest}"

    async def register(_event: Event | None = None) -> None:
        resources, mode = _lovelace_resources(hass.data.get("lovelace"))
        if resources is None or mode != "storage":
            # Dashboards in YAML mode: resources can't be edited, load the cards on every page.
            add_extra_js_url(hass, url)
            return
        try:
            if not resources.loaded:
                await resources.async_load()
                resources.loaded = True
            existing = [item for item in resources.async_items() if item.get("url", "").split("?")[0] == base_url]
            if not existing:
                await resources.async_create_item({"res_type": "module", "url": url})
                _LOGGER.info("SMS cards added to dashboard resources: %s", url)
            elif existing[0].get("url") != url:
                await resources.async_update_item(existing[0]["id"], {"res_type": "module", "url": url})
                _LOGGER.info("SMS cards resource updated: %s", url)
            for duplicate in existing[1:]:
                await resources.async_delete_item(duplicate["id"])
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Could not add the SMS cards to dashboard resources (%s). Add %s manually "
                "in Settings > Dashboards > Resources (JavaScript module)",
                err,
                url,
            )
            add_extra_js_url(hass, url)

    if hass.is_running:
        await register()
    else:
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, register)


def _lovelace_resources(lovelace: Any) -> tuple[Any, str]:
    """Lovelace resources collection and its mode (`mode` became `resource_mode` in 2026.2)."""
    return getattr(lovelace, "resources", None), getattr(
        lovelace, "resource_mode", getattr(lovelace, "mode", "storage")
    )


async def async_setup_entry(hass: HomeAssistant, entry: SmsConfigEntry) -> bool:
    """Open a modem."""
    hub = SmsHub(hass, entry)
    await hub.async_start()
    try:
        await hub.async_config_entry_first_refresh()
    except Exception:
        await hub.async_stop()
        raise
    entry.runtime_data = hub
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def changed() -> None:
        async_dispatcher_send(hass, websocket.SIGNAL_CHANGED)

    entry.async_on_unload(hub.async_add_listener(changed))
    # The entry only counts as loaded after this function: the cards are told right after it.
    entry.async_on_state_change(changed)
    entry.async_on_unload(entry.add_update_listener(_async_changed))
    return True


async def _async_changed(hass: HomeAssistant, entry: SmsConfigEntry) -> None:
    """Load again with the new options, contacts and commands: a contact that was removed is no longer obeyed."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SmsConfigEntry) -> bool:
    """Close a modem."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: SmsConfigEntry) -> None:
    """Forget the messages."""
    await store_of(hass, entry.entry_id).async_remove()

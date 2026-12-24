"""Adding a modem, its contacts and its commands."""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.sms.const import DOMAIN

from .common import ALEX, entry_of, setup, until


async def start(hass: HomeAssistant, data: dict) -> dict:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER}, data=data)


async def test_a_modem_is_added(hass: HomeAssistant, modem) -> None:
    result = await start(hass, {"device": modem.url})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {"limit": 100}
    assert (await start(hass, {"device": modem.url}))["reason"] == "already_configured"


async def test_what_is_wrong_is_told(hass: HomeAssistant, modem) -> None:
    assert (await start(hass, {"device": "socket://127.0.0.1:9"}))["errors"] == {"device": "cannot_connect"}
    modem.pin = "1234"
    assert (await start(hass, {"device": modem.url}))["errors"] == {"pin": "pin_needed"}
    assert (await start(hass, {"device": modem.url, "pin": "12"}))["errors"] == {"pin": "invalid_pin"}
    assert (await start(hass, {"device": modem.url, "pin": "9999"}))["errors"] == {"pin": "pin_refused"}


async def test_another_port(hass: HomeAssistant, modem) -> None:
    entry = entry_of(modem.url)
    await setup(hass, entry)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device": "socket://127.0.0.1:9"})
    assert result["errors"] == {"device": "cannot_connect"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device": modem.url})
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"


async def add(hass: HomeAssistant, entry, kind: str, data: dict) -> dict:
    flow = await hass.config_entries.subentries.async_init((entry.entry_id, kind), context={"source": SOURCE_USER})
    return await hass.config_entries.subentries.async_configure(flow["flow_id"], data)


@pytest.mark.parametrize(
    ("typed", "number"), [("+33 6 39 98 00 05", "+33639980005"), ("0033 (6) 39.98.00.06", "+33639980006")]
)
async def test_a_contact_is_added(hass: HomeAssistant, modem, typed: str, number: str) -> None:
    entry = entry_of(modem.url)
    await setup(hass, entry)
    data = {"name": "Kim", "number": typed, "alerts": True, "commands": False}
    assert (await add(hass, entry, "contact", data))["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert any(s.data["number"] == number for s in entry.subentries.values())
    # Loaded again: the contact has its entity.
    await until(lambda: hass.states.get("notify.sms_kim") is not None)
    # Removed: so is its entity.
    kim = next(s.subentry_id for s in entry.subentries.values() if s.data["number"] == number)
    hass.config_entries.async_remove_subentry(entry, kim)
    await hass.async_block_till_done()
    await until(lambda: er.async_get(hass).async_get("notify.sms_kim") is None)
    assert hass.states.get("notify.sms_alerts") is not None


async def test_wrong_contacts_and_commands(hass: HomeAssistant, modem) -> None:
    entry = entry_of(modem.url)
    await setup(hass, entry)
    for number, error in (("0639980001", "invalid_number"), ("hello", "invalid_number"), (ALEX, "already_configured")):
        data = {"name": "Kim", "number": number, "alerts": True, "commands": False}
        assert (await add(hass, entry, "contact", data))["errors"] == {"number": error}
    base = {"name": "Water", "confirm": False}
    result = await add(hass, entry, "command", {**base, "word": "water", "reply": "ok"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    for data, errors in (
        ({"word": "Wàter ", "reply": "ok"}, {"word": "already_configured"}),
        ({"word": "1234", "reply": "ok"}, {"word": "invalid_word"}),
        ({"word": "gate"}, {"base": "nothing_to_do"}),
    ):
        assert (await add(hass, entry, "command", {**base, **data}))["errors"] == errors
    await hass.async_block_till_done()


async def test_a_command_is_changed(hass: HomeAssistant, modem) -> None:
    entry = entry_of(modem.url)
    await setup(hass, entry)
    result = await entry.start_subentry_reconfigure_flow(hass, "alex")
    data = {"name": "Alexandra", "number": ALEX, "alerts": True, "commands": True}
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], data)
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.subentries["alex"].title == "Alexandra"


async def test_options(hass: HomeAssistant, modem) -> None:
    entry = entry_of(modem.url, users=["gone"])
    await setup(hass, entry)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"limit": 30, "internet": "binary_sensor.internet", "users": []}
    )
    await hass.async_block_till_done()
    assert entry.options == {"limit": 30, "internet": "binary_sensor.internet", "users": []}

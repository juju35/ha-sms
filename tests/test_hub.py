"""Who may write, what a word runs, what goes out, and what stays out of the log."""

from __future__ import annotations

import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.sms.diagnostics import async_get_config_entry_diagnostics
from custom_components.sms.hub import same_number, tail

from .common import ALEX, SAM, STRANGER, command, contact, deliver, entry_of, setup, until


@pytest.fixture
async def ran(hass: HomeAssistant) -> list[dict]:
    """The scripts that ran, with what they were given."""
    calls: list[dict] = []
    hass.states.async_set("script.water", "off")
    hass.states.async_set("script.broken", "off")

    async def water(call) -> None:
        calls.append(dict(call.data))

    async def broken(call) -> None:
        raise HomeAssistantError("secret detail")

    hass.services.async_register("script", "water", water)
    hass.services.async_register("script", "broken", broken)
    return calls


WATER = command("water", "Open the water", "WATER OPEN", action="script.water", reply="Open {{ argument }}")


def test_numbers() -> None:
    assert same_number("+33639980001", "0639980001")
    assert same_number(ALEX, ALEX)
    assert not same_number(ALEX, SAM)
    # The same end, another country.
    assert not same_number("+33639980001", "+44639980001")
    assert not same_number("INFO", ALEX)
    assert not same_number("0001", ALEX)
    assert (tail(ALEX), tail("INFO"), tail("38080")) == ("0001", "INFO", "8080")


async def test_a_command_runs_and_answers(hass: HomeAssistant, modem, ran) -> None:
    hub = await setup(hass, entry_of(modem.url, [WATER, command("w", "Water", "WATER", reply="closed")]))
    events = []
    hass.bus.async_listen("sms_received", events.append)
    modem.receive(deliver(ALEX, "Wàter  open now"))
    await until(lambda: modem.sent and hub.messages[-1]["state"] == "delivered")
    assert ran == [{"argument": "NOW", "contact": "Alex"}]
    assert modem.sent == [(ALEX, "Open NOW")]
    assert [(m["way"], m["kind"], m["state"]) for m in hub.messages] == [
        ("in", "command", "received"),
        ("out", "reply", "delivered"),
    ]
    assert events[0].data == {"contact": "Alex", "text": "Wàter  open now", "command": "WATER OPEN"}
    assert hub.used["water"]["contact"] == "alex"
    # Deleted from the modem before it was obeyed.
    assert not modem.stored


async def test_only_allowed_numbers_are_obeyed(hass: HomeAssistant, modem, ran) -> None:
    hub = await setup(hass, entry_of(modem.url, [WATER]))
    modem.receive(deliver(STRANGER, "WATER OPEN"))
    modem.receive(deliver(SAM, "WATER OPEN"))
    await until(lambda: len(hub.messages) == 2)
    await hass.async_block_till_done()
    assert not ran
    assert not modem.sent
    refused, sam = hub.messages
    assert (refused["kind"], refused["contact"], refused["sender"]) == ("refused", None, "9999")
    assert sam["kind"] == "text"


async def test_a_contact_that_was_removed_is_no_longer_obeyed(hass: HomeAssistant, modem, ran) -> None:
    entry = entry_of(modem.url, [WATER])
    hub = await setup(hass, entry)
    hass.config_entries.async_remove_subentry(entry, "alex")
    await hass.async_block_till_done()
    await until(lambda: entry.state is ConfigEntryState.LOADED and entry.runtime_data is not hub)
    modem.receive(deliver(ALEX, "WATER OPEN"))
    await until(lambda: entry.runtime_data.messages)
    await hass.async_block_till_done()
    assert (ran, modem.sent) == ([], [])


async def test_a_confirmation_code_goes_to_the_owner(hass: HomeAssistant, modem, ran) -> None:
    alarm = command("alarm", "Disarm", "DISARM", confirm=True, action="script.water")
    hub = await setup(hass, entry_of(modem.url, [alarm]))
    modem.receive(deliver(ALEX, "DISARM"))
    await until(lambda: len(modem.sent) == 1)
    assert not ran
    code = modem.sent[0][1].split("Reply ")[1][:4]
    # A wrong code: the commands are told.
    modem.receive(deliver(ALEX, "0000"))
    await until(lambda: len(modem.sent) == 2)
    assert "DISARM" in modem.sent[1][1]
    # It cancels the command: the right one comes too late.
    modem.receive(deliver(ALEX, code))
    await until(lambda: len(modem.sent) == 3)
    assert not ran
    modem.receive(deliver(ALEX, "DISARM"))
    await until(lambda: len(modem.sent) == 4)
    code = modem.sent[3][1].split("Reply ")[1][:4]
    modem.receive(deliver(ALEX, code))
    await until(lambda: len(modem.sent) == 5)
    assert len(ran) == 1
    assert modem.sent[4][1] == "Disarm: done."
    # Used once.
    modem.receive(deliver(ALEX, code))
    await until(lambda: len(modem.sent) == 6)
    assert len(ran) == 1
    # Too late.
    modem.receive(deliver(ALEX, "DISARM"))
    await until(lambda: len(modem.sent) == 7)
    code, until_, *asked = hub._waiting["alex"]
    hub._waiting["alex"] = (code, until_ - timedelta(minutes=6), *asked)
    modem.receive(deliver(ALEX, code))
    await until(lambda: len(modem.sent) == 8)
    assert len(ran) == 1
    assert hub.data.connected


async def test_an_old_command_is_not_obeyed(hass: HomeAssistant, modem, ran) -> None:
    """Sent while Home Assistant was stopped: found in the modem at the start."""
    modem.stored[1] = deliver(ALEX, "WATER OPEN", dt_util.utcnow() - timedelta(hours=3))
    hub = await setup(hass, entry_of(modem.url, [WATER]))
    await until(lambda: hub.messages)
    await hass.async_block_till_done()
    assert hub.messages[0]["kind"] == "late"
    assert not ran
    assert not modem.sent


async def test_a_script_that_fails_says_so(hass: HomeAssistant, modem, ran, caplog) -> None:
    broken = command("b", "Gate", "GATE", action="script.broken")
    gone = command("g", "Gone", "GONE", action="script.gone")
    await setup(hass, entry_of(modem.url, [broken, gone]))
    for word, answer in (("GATE", "Gate: it did not work."), ("GONE", "Gone: it did not work.")):
        modem.receive(deliver(ALEX, word))
        await until(lambda answer=answer: modem.sent and modem.sent[-1][1] == answer)
    assert "secret detail" not in caplog.text


async def test_too_many_commands_are_left_without_an_answer(hass: HomeAssistant, modem, ran) -> None:
    hub = await setup(hass, entry_of(modem.url, [WATER]))
    for i in range(23):
        modem.receive(deliver(ALEX, "WATER OPEN"))
        await until(lambda i=i: sum(m["way"] == "in" for m in hub.messages) == i + 1)
        await hass.async_block_till_done()
    await until(lambda: len(modem.sent) == 20)
    assert len(ran) == 20


async def test_a_long_message_comes_in_parts(hass: HomeAssistant, modem) -> None:
    hub = await setup(hass, entry_of(modem.url))
    modem.receive(deliver(ALEX, "two", part=(9, 2, 2)))
    modem.receive(deliver(ALEX, "one ", part=(9, 2, 1)))
    await until(lambda: hub.messages)
    assert hub.messages[0]["text"] == "one two"


async def test_alerts(hass: HomeAssistant, modem) -> None:
    await setup(hass, entry_of(modem.url, [contact("kim", "Kim", STRANGER, alerts=False)]))
    call = hass.services.async_call
    await call(
        "notify", "send_message", {"entity_id": "notify.sms_alerts", "message": "Leak", "title": "Kitchen"}, True
    )
    assert modem.sent == [(ALEX, "Kitchen: Leak"), (SAM, "Kitchen: Leak")]
    await call("notify", "send_message", {"entity_id": "notify.sms_kim", "message": "Hello"}, True)
    assert modem.sent[-1] == (STRANGER, "Hello")
    assert hass.states.get("notify.sms_alerts_without_internet") is None


async def test_the_backup_speaks_only_while_the_internet_is_down(hass: HomeAssistant, modem) -> None:
    hass.states.async_set("binary_sensor.internet", "on")
    hub = await setup(hass, entry_of(modem.url, internet="binary_sensor.internet"))
    target = {"entity_id": "notify.sms_alerts_without_internet", "message": "Leak"}
    await hass.services.async_call("notify", "send_message", target, True)
    assert not modem.sent
    hass.states.async_set("binary_sensor.internet", "unavailable")
    await hass.async_block_till_done()
    assert hub.down_since is None
    hass.states.async_set("binary_sensor.internet", "off")
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.sms_internet_down").state == "on"
    await hass.services.async_call("notify", "send_message", target, True)
    assert len(modem.sent) == 2
    assert all(m["backup"] for m in hub.messages)


async def test_the_limit_of_the_month(hass: HomeAssistant, modem, freezer) -> None:
    hub = await setup(hass, entry_of(modem.url, limit=2))
    alex = hub.contacts[0]
    await hub.async_send(alex, "x" * 200)
    assert hub.sent_this_month == 2
    with pytest.raises(HomeAssistantError):
        await hub.async_send(alex, "again")
    assert len(modem.sent) == 2
    freezer.tick(timedelta(days=32))
    assert hub.sent_this_month == 0


async def test_a_message_the_modem_refuses(hass: HomeAssistant, modem, caplog) -> None:
    hub = await setup(hass, entry_of(modem.url))
    modem.refuse_send = True
    with pytest.raises(HomeAssistantError):
        await hub.async_send(hub.contacts[0], "Leak in the kitchen")
    assert hub.messages[-1]["state"] == "failed"
    modem.refuse_send = False
    await hub.async_test()
    await until(lambda: hub.last_test is not None)
    for secret in ("Leak", "639980001", "Alex"):
        assert secret not in caplog.text


async def test_sensors_and_diagnostics_tell_no_name(hass: HomeAssistant, modem) -> None:
    entry = entry_of(modem.url, [WATER])
    hub = await setup(hass, entry)
    await hub.async_send(hub.contacts[0], "Leak in the kitchen")
    await hass.async_block_till_done()
    get = hass.states.get
    assert (get("sensor.sms_signal").state, get("sensor.sms_network").state) == ("-83", "4g")
    assert (get("sensor.sms_sent_this_month").state, get("binary_sensor.sms_modem").state) == ("1", "on")
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    states = json.dumps([s.as_dict() for s in hass.states.async_all() if s.domain != "notify"], default=str)
    for secret in ("Leak", "0001", "Alex", "WATER", "127.0.0.1"):
        assert secret not in text + states


async def test_the_modem_goes_and_comes_back(hass: HomeAssistant, modem) -> None:
    entry = entry_of(modem.url)
    hub = await setup(hass, entry)
    modem.writer.close()
    await until(lambda: not hub.last_update_success)
    assert hass.states.get("binary_sensor.sms_modem").state == "off"
    await hub.async_refresh()
    assert hub.last_update_success
    assert await hass.config_entries.async_unload(entry.entry_id)
    # The messages are kept, then forgotten with the modem.
    assert await hass.config_entries.async_remove(entry.entry_id)


async def test_no_modem_at_the_start(hass: HomeAssistant, socket_enabled) -> None:
    entry = entry_of("socket://127.0.0.1:9")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_wrong_pin_is_tried_once(hass: HomeAssistant, modem) -> None:
    modem.pin = "1234"
    entry = entry_of(modem.url)
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, data={"device": modem.url, "pin": "0000"})
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    tried = lambda: sum(a.startswith('AT+CPIN="') for a in modem.asked)  # noqa: E731
    assert tried() == 1
    # Neither after a reload, nor when another wrong one is typed: that one alone is tried.
    await hass.config_entries.async_reload(entry.entry_id)
    assert (entry.state, tried()) == (ConfigEntryState.SETUP_ERROR, 1)
    flow = await entry.start_reconfigure_flow(hass)
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"device": modem.url, "pin": "1111"})
    assert (flow["errors"], tried()) == ({"pin": "pin_refused"}, 2)
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"device": modem.url, "pin": "1234"})
    await hass.async_block_till_done()
    assert flow["reason"] == "reconfigure_successful"
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == {"device": modem.url, "pin": "1234"}


async def test_a_card_without_pin_opens_after_a_refusal(hass: HomeAssistant, modem) -> None:
    entry = entry_of(modem.url)
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, data={"device": modem.url, "pin": "0000", "pin_refused": True})
    assert await hass.config_entries.async_setup(entry.entry_id)


async def test_the_test_goes_to_everyone(hass: HomeAssistant, modem) -> None:
    hub = await setup(hass, entry_of(modem.url))
    send, asked = hub.async_send, []

    async def first_fails(contact, text, kind):
        asked.append(contact.id)
        if contact.id == "alex":
            raise HomeAssistantError(translation_domain="sms", translation_key="not_sent")
        return await send(contact, text, kind)

    with patch.object(hub, "async_send", first_fails), pytest.raises(HomeAssistantError):
        await hub.async_test()
    assert asked == ["alex", "sam"]


async def test_the_card(hass: HomeAssistant, modem, hass_ws_client, hass_read_only_access_token) -> None:
    assert await async_setup_component(hass, "websocket_api", {})
    await setup(hass, entry_of(modem.url, [WATER]))
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "sms/subscribe"})
    assert (await client.receive_json())["success"]
    (shown,) = (await client.receive_json())["event"]["modems"]
    assert (shown["network"], shown["signal"], shown["limit"]) == ("4g", -83, 100)
    assert shown["contacts"][0] == {"id": "alex", "name": "Alex", "tail": "0001", "alerts": True, "commands": True}
    assert "639980001" not in json.dumps(shown)

    async def ask(client, kind: str, **more) -> dict:
        await client.send_json_auto_id({"type": f"sms/{kind}", "modem": "modem", **more})
        while (answer := await client.receive_json())["type"] == "event":
            pass
        return answer

    assert (await ask(client, "send", contact="alex", text="Hi"))["success"]
    assert modem.sent == [(ALEX, "Hi")]
    assert (await ask(client, "send", contact=STRANGER, text="Hi"))["error"]["code"] == "not_found"
    assert (await ask(client, "test"))["success"]
    # An error is in the language of Home Assistant.
    hub = hass.config_entries.async_get_entry("modem").runtime_data
    hub._texts = {"component.sms.exceptions.limit_reached.message": "Limite : {limit}"}
    hub.limit = 0
    assert (await ask(client, "send", contact="alex", text="Hi"))["error"]["message"] == "Limite : 0"
    # Another user sees nothing, and may do nothing.
    other = await hass_ws_client(hass, hass_read_only_access_token)
    await other.send_json_auto_id({"type": "sms/subscribe"})
    assert (await other.receive_json())["success"]
    assert (await other.receive_json())["event"] == {"modems": []}
    assert (await ask(other, "send", contact="alex", text="Hi"))["error"]["code"] == "not_found"

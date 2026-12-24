"""A small modem that speaks AT commands over a network port, shared by the tests.

The numbers are reserved for fiction.
"""

from __future__ import annotations

import asyncio
import re
from contextlib import suppress
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sms import pdu
from custom_components.sms.const import DOMAIN

ALEX, SAM, STRANGER = "+33639980001", "+33639980002", "+33639989999"


def _time(when: datetime) -> str:
    when = when.astimezone(dt_util.UTC)
    return "".join(f"{v % 10}{v // 10}" for v in (when.year % 100, *when.timetuple()[1:6])) + "00"


def deliver(sender: str, text: str, when: datetime | None = None, part: tuple[int, int, int] | None = None) -> str:
    """A message as the network gives it: made from the one the encoder sends."""
    header = b""
    if part:
        header = bytes([5, 0, 3, *part])
    data = header + text.encode("utf-16-be")
    first = 0x44 if part else 0x04
    body = bytes([first]) + pdu._address(sender) + bytes([0, 8]) + bytes.fromhex(_time(when or dt_util.utcnow()))
    return "00" + (body + bytes([len(data)]) + data).hex().upper()


def report(reference: int, status: int = 0) -> str:
    """A delivery report."""
    now = _time(dt_util.utcnow())
    return "00" + (bytes([6, reference]) + pdu._address(ALEX) + bytes.fromhex(now * 2) + bytes([status])).hex().upper()


def sent(hexadecimal: str) -> tuple[str, str]:
    """The number and the text of a message to send."""
    data = bytes.fromhex(hexadecimal)[1:]
    digits = "".join(f"{b & 0xF:X}{b >> 4:X}" for b in data[4 : 4 + (data[2] + 1) // 2])[: data[2]]
    rest = data[4 + (data[2] + 1) // 2 :]
    coding, length, body = rest[1], rest[3], rest[4:]
    skip = body[0] + 1 if data[0] & 0x40 else 0
    if coding == 8:
        return f"+{digits}", body[skip:].decode("utf-16-be")
    lead = (skip * 8 + 6) // 7
    return f"+{digits}", pdu._text(pdu._unpack(body[skip:], length - lead, lead * 7 - skip * 8 if skip else 0))


class FakeModem:
    """What the modem holds, and what it was asked to send."""

    def __init__(self) -> None:
        self.url = ""
        self.sent: list[tuple[str, str]] = []
        self.stored: dict[int, str] = {}
        self.asked: list[str] = []
        self.pin: str | None = None
        self.unlocked = False
        self.refuse_send = False
        self.deliver = True
        self.reference = 0
        self.writer: asyncio.StreamWriter | None = None

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.url = f"socket://127.0.0.1:{self.server.sockets[0].getsockname()[1]}"

    async def stop(self) -> None:
        if self.writer:
            self.writer.close()
        self.server.close()

    def say(self, *lines: str) -> None:
        assert self.writer
        self.writer.write("".join(f"\r\n{line}\r\n" for line in lines).encode())

    def receive(self, message: str) -> None:
        """A message comes in: kept, then announced."""
        index = max(self.stored, default=0) + 1
        self.stored[index] = message
        self.say(f'+CMTI: "SM",{index}')

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.writer = writer
        with suppress(asyncio.IncompleteReadError, ConnectionError):
            while True:
                command = (await reader.readuntil(b"\r")).decode().strip("\r\n\x1b")
                self.asked.append(command)
                if command.startswith("AT+CMGS="):
                    writer.write(b"\r\n> ")
                    message = (await reader.readuntil(b"\x1a"))[:-1].decode()
                    if self.refuse_send:
                        self.say("+CMS ERROR: 500")
                        continue
                    assert len(message) // 2 - 1 == int(command[8:])
                    self.sent.append(sent(message))
                    self.reference += 1
                    self.say(f"+CMGS: {self.reference}", "OK")
                    if self.deliver:
                        self.say("+CDS: 25", report(self.reference))
                    continue
                self.say(*self._answer(command))

    def _answer(self, command: str) -> list[str]:
        if command == "AT+CPIN?":
            return ["+CPIN: SIM PIN" if self.pin and not self.unlocked else "+CPIN: READY", "OK"]
        if match := re.match(r'AT\+CPIN="(\d+)"', command):
            self.unlocked = match[1] == self.pin
            return ["OK" if self.unlocked else "+CME ERROR: 16"]
        if command == "AT+CMGL=4":
            lines = [line for i, m in self.stored.items() for line in (f"+CMGL: {i},0,,{len(m) // 2 - 1}", m)]
            return [*lines, "OK"]
        if match := re.match(r"AT\+CMGD=(\d+)", command):
            self.stored.pop(int(match[1]))
            return ["OK"]
        answers = {
            "AT+CSQ": ["+CSQ: 15,99", "OK"],
            "AT+CREG?": ["+CREG: 0,2", "OK"],
            "AT+CEREG?": ["+CEREG: 0,1", "OK"],
            "AT+COPS?": ['+COPS: 0,0,"Example Mobile",7', "OK"],
            "AT+CNMI=2,1,0,1,0": ["+CMS ERROR: 303"],
        }
        return answers.get(command, ["OK"])


def contact(entry_id: str, name: str, number: str, alerts: bool = True, commands: bool = True) -> ConfigSubentryData:
    return ConfigSubentryData(
        data={"name": name, "number": number, "alerts": alerts, "commands": commands},
        subentry_id=entry_id,
        subentry_type="contact",
        title=name,
        unique_id=None,
    )


def command(entry_id: str, name: str, word: str, confirm: bool = False, **more: Any) -> ConfigSubentryData:
    return ConfigSubentryData(
        data={"name": name, "word": word, "confirm": confirm, **more},
        subentry_id=entry_id,
        subentry_type="command",
        title=name,
        unique_id=None,
    )


def entry_of(url: str, subentries: list[Any] | None = None, **options: Any) -> MockConfigEntry:
    """A modem's entry."""
    people = [contact("alex", "Alex", ALEX), contact("sam", "Sam", SAM, commands=False)]
    return MockConfigEntry(
        domain=DOMAIN,
        title="SMS",
        entry_id="modem",
        data={"device": url},
        options={"limit": 100, **options},
        subentries_data=[*people, *(subentries or [])],
    )


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> Any:
    """Add the entry and load it; returns its hub."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id), entry.reason
    await hass.async_block_till_done()
    return entry.runtime_data


async def until(check: Any, timeout: float = 5) -> None:
    """Wait for something that comes over the port."""
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.01)

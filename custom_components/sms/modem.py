"""Talks to a modem with AT commands, over a serial port or a network one (`socket://host:port`)."""

from __future__ import annotations

import asyncio
import logging
import re
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

import serialx

from .pdu import Incoming, PduError, Report, decode

_LOGGER = logging.getLogger(__name__)

BAUDRATE = 115200
TIMEOUT = 15
# The network can take long to accept a message.
SEND_TIMEOUT = 90
# The SIM card needs a moment once unlocked.
PIN_DELAY = 3
FINAL = re.compile(r"^(OK|ERROR|\+CM[ES] ERROR: .*|NO CARRIER)$")
MAX_LINE = 1024

# The access technology of AT+COPS? (3GPP TS 27.007), told as people do.
GENERATIONS = {
    **dict.fromkeys((0, 1, 3, 8), "2g"),
    **dict.fromkeys((2, 4, 5, 6), "3g"),
    **dict.fromkeys((7, 9, 10), "4g"),
    **dict.fromkeys((11, 12, 13), "5g"),
}


class ModemError(Exception):
    """The modem does not answer, or refuses."""


class ModemPinError(ModemError):
    """The SIM card asks for its PIN, or refuses it."""


@dataclass(frozen=True)
class Status:
    """How the modem hears the network."""

    signal: int | None = None
    network: str | None = None
    operator: str | None = None
    registered: bool = False


class Modem:
    """One modem. `received` is given each message or report; `lost` is called when the port closes by itself."""

    def __init__(
        self,
        url: str,
        received: Callable[[Incoming | Report], None] | None = None,
        lost: Callable[[], None] | None = None,
    ) -> None:
        self._url = url
        self._received = received or (lambda _message: None)
        self._lost = lost or (lambda: None)
        self._loop = asyncio.get_running_loop()
        self._port: Any = None
        self._reader: threading.Thread | None = None
        self._lock = asyncio.Lock()
        self._answer: asyncio.Future[list[str]] | None = None
        self._prompt: asyncio.Future[None] | None = None
        self._lines: list[str] = []
        # The next line is the message a « +CDS » or « +CMT » announced.
        self._announced = False
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def connected(self) -> bool:
        """Whether the port is open."""
        return self._port is not None

    async def async_open(self, pin: str | None = None) -> None:
        """Open the port and set the modem up."""

        def connect() -> Any:
            port = serialx.serial_for_url(self._url, baudrate=BAUDRATE, read_timeout=0.5, write_timeout=5)
            port.open()
            return port

        try:
            port = await self._loop.run_in_executor(None, connect)
        except (OSError, ValueError, serialx.SerialException) as err:
            raise ModemError(f"the port cannot be opened ({type(err).__name__})") from None
        self._port = port
        self._reader = threading.Thread(target=self._read, args=(port,), name="sms modem", daemon=True)
        self._reader.start()
        try:
            # A modem that just woke up may miss the first one, or still echo it.
            with suppress(ModemError):
                await self.async_command("ATE0", timeout=3)
            await self.async_command("AT", timeout=5)
            with suppress(ModemError):
                await self.async_command("AT+CMEE=1")
            await self._async_unlock(pin)
            await self.async_command("AT+CMGF=0")
            await self._async_announce()
        except ModemError:
            await self.async_close()
            raise

    async def _async_unlock(self, pin: str | None) -> None:
        state = " ".join(await self.async_command("AT+CPIN?"))
        if "READY" in state:
            return
        if "SIM PIN" not in state or not pin:
            raise ModemPinError("the SIM card asks for a code")
        try:
            # Tried once: three wrong codes lock the card.
            await self.async_command(f'AT+CPIN="{pin}"')
        except ModemError:
            raise ModemPinError("the SIM card refuses the PIN") from None
        await asyncio.sleep(PIN_DELAY)

    async def _async_announce(self) -> None:
        """Ask to be told of the messages and of the reports; else they are read every minute."""
        for how in ("2,1,0,1,0", "2,1,0,2,0", "2,1,0,0,0", "1,1,0,0,0"):
            with suppress(ModemError):
                await self.async_command(f"AT+CNMI={how}")
                return

    def _read(self, port: Any) -> None:
        buffer = b""
        try:
            while self._port is port:
                # What is there, without waiting for more.
                buffer += port.read(MAX_LINE) or b""
                *lines, buffer = re.split(rb"[\r\n]+", buffer)
                for line in lines:
                    if text := line.decode("ascii", "replace").strip():
                        self._loop.call_soon_threadsafe(self._feed, text)
                if buffer.strip() == b">":
                    buffer = b""
                    self._loop.call_soon_threadsafe(self._feed, ">")
                buffer = buffer[-MAX_LINE:]
        except (OSError, serialx.SerialException, AssertionError, TypeError, AttributeError, ValueError):
            pass
        except RuntimeError:
            # The loop is closed: Home Assistant stops.
            return
        with suppress(RuntimeError):
            self._loop.call_soon_threadsafe(self._closed, port)

    def _closed(self, port: Any) -> None:
        if self._port is not port:
            return
        self._port = None
        for waiting in (self._answer, self._prompt):
            if waiting and not waiting.done():
                waiting.set_exception(ModemError("the port was closed"))
        self._lost()

    def _feed(self, line: str) -> None:
        if self._announced:
            self._announced = False
            self._decode(line)
        elif line.startswith(("+CDS:", "+CMT:")):
            self._announced = True
        elif line.startswith(("+CMTI:", "+CDSI:")):
            task = self._loop.create_task(self._async_collect())
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        elif line == ">":
            if self._prompt and not self._prompt.done():
                self._prompt.set_result(None)
        elif self._answer and not self._answer.done():
            if not FINAL.match(line):
                self._lines.append(line)
            elif line == "OK":
                self._answer.set_result(self._lines)
            else:
                self._answer.set_exception(ModemError(f"the modem answered {line}"))
                if self._prompt and not self._prompt.done():
                    self._prompt.cancel()

    def _decode(self, pdu: str) -> None:
        try:
            message = decode(pdu)
        except PduError as err:
            _LOGGER.debug("A message could not be read: %s", err)
            return
        if message is not None:
            self._received(message)

    async def _async_collect(self) -> None:
        with suppress(ModemError):
            await self.async_read_all()

    async def _async_write(self, data: bytes) -> None:
        if (port := self._port) is None:
            raise ModemError("the port is closed")
        try:
            await self._loop.run_in_executor(None, port.write, data)
        except (OSError, serialx.SerialException, AssertionError) as err:
            raise ModemError(f"the port cannot be written to ({type(err).__name__})") from None

    async def _async_ask(self, command: str, data: str | None, timeout: float) -> list[str]:
        self._lines = []
        self._answer = self._loop.create_future()
        self._prompt = self._loop.create_future() if data else None
        try:
            async with asyncio.timeout(timeout):
                await self._async_write(f"{command}\r".encode())
                if self._prompt is not None:
                    await asyncio.wait({self._prompt, self._answer}, return_when=asyncio.FIRST_COMPLETED)
                    if not self._answer.done():
                        await self._async_write(f"{data}\x1a".encode())
                return await self._answer
        except TimeoutError:
            if data:
                # Leaves the message being written, else the next command would be a part of it.
                with suppress(ModemError):
                    await self._async_write(b"\x1b")
            raise ModemError("the modem does not answer") from None
        finally:
            for waiting in (self._answer, self._prompt):
                if waiting and waiting.done() and not waiting.cancelled():
                    waiting.exception()
            self._answer = self._prompt = None

    async def async_command(self, command: str, data: str | None = None, timeout: float = TIMEOUT) -> list[str]:
        """Send a command, and the text it asks for; the lines of the answer."""
        async with self._lock:
            return await self._async_ask(command, data, timeout)

    async def async_send(self, pdu: str, length: int) -> int:
        """Send one part; its reference, that of its report."""
        lines = await self.async_command(f"AT+CMGS={length}", pdu, SEND_TIMEOUT)
        for line in lines:
            if match := re.match(r"\+CMGS: *(\d+)", line):
                return int(match[1])
        raise ModemError("the modem gave no reference")

    async def async_read_all(self) -> None:
        """Read what the modem and the SIM card keep, then delete it there."""
        async with self._lock:
            lines = await self._async_ask("AT+CMGL=4", None, TIMEOUT)
            found = [
                (int(m[1]), lines[i + 1])
                for i, line in enumerate(lines[:-1])
                if (m := re.match(r"\+CMGL: *(\d+),", line))
            ]
            for index, pdu in found:
                # Deleted first: a message is never obeyed twice.
                try:
                    await self._async_ask(f"AT+CMGD={index}", None, TIMEOUT)
                except ModemError as err:
                    _LOGGER.warning("A message could not be deleted from the modem, it is left aside: %s", err)
                    continue
                self._decode(pdu)

    async def async_status(self) -> Status:
        """How the modem hears the network."""
        signal = network = operator = None
        registered = False
        for line in await self.async_command("AT+CSQ"):
            if (m := re.match(r"\+CSQ: *(\d+)", line)) and int(m[1]) <= 31:
                signal = -113 + 2 * int(m[1])
        # The network of the calls, then of the data: some modems only fill in the second one on 4G.
        for name in ("CREG", "CEREG"):
            with suppress(ModemError):
                for line in await self.async_command(f"AT+{name}?"):
                    if m := re.match(rf"\+{name}: *\d+, *(\d+)", line):
                        registered = registered or m[1] in ("1", "5")
        with suppress(ModemError):
            for line in await self.async_command("AT+COPS?"):
                if m := re.match(r'\+COPS: *\d+(?:,\d+,"([^"]*)"(?:,(\d+))?)?', line):
                    operator = m[1] or None
                    network = GENERATIONS.get(int(m[2])) if m[2] else None
        return Status(signal, network, operator, registered)

    async def async_close(self) -> None:
        """Close the port."""
        port, self._port = self._port, None
        reader, self._reader = self._reader, None
        if port is None:
            return

        def close() -> None:
            # The reader stops by itself at its next timeout: the port is not closed under it.
            if reader is not None:
                reader.join(2)
            port.close()

        with suppress(OSError, serialx.SerialException):
            await self._loop.run_in_executor(None, close)

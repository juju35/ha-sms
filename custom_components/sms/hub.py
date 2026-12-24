"""The messages of a modem: who may write, what a word runs, what goes out while the Internet is down."""

from __future__ import annotations

import asyncio
import logging
import re
import secrets
import unicodedata
from collections import deque
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import homeassistant.helpers.issue_registry as ir
from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DEVICE, CONF_NAME, CONF_PIN, STATE_OFF, STATE_ON
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError, TemplateError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.template import Template
from homeassistant.helpers.translation import async_get_translations
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_TIMEOUT,
    CONF_ACTION,
    CONF_ALERTS,
    CONF_COMMANDS,
    CONF_CONFIRM,
    CONF_INTERNET,
    CONF_LIMIT,
    CONF_NUMBER,
    CONF_PIN_REFUSED,
    CONF_REPLY,
    CONF_USERS,
    CONF_WORD,
    CONFIRM_LIFE,
    DEFAULT_LIMIT,
    DOMAIN,
    EVENT_RECEIVED,
    MAX_AGE,
    MAX_ANSWERS,
    MAX_MESSAGES,
    SUBENTRY_COMMAND,
    SUBENTRY_CONTACT,
    UPDATE_INTERVAL,
)
from .modem import Modem, ModemError, ModemPinError, Status
from .pdu import Incoming, PduError, Report, encode

_LOGGER = logging.getLogger(__name__)

type SmsConfigEntry = ConfigEntry[SmsHub]


def tail(number: str) -> str:
    """The last four digits of a number, or a sender's name: all that is shown of an unknown one."""
    digits = re.sub(r"\D", "", number)
    return digits[-4:] if len(digits) > 4 and not re.search(r"[A-Za-z]", number) else number[:11]


def same_number(one: str, other: str) -> bool:
    """Whether two numbers are the same, one of them written the national way perhaps."""
    if re.search(r"[A-Za-z]", one + other):
        return False
    a, b = (re.sub(r"\D", "", n) for n in (one, other))
    if min(len(a), len(b)) < 9:
        return a == b
    return a[-9:] == b[-9:] and (one.startswith("+") != other.startswith("+") or a == b)


def normal(text: str) -> str:
    """A word as it is compared: no accent, no case, single spaces."""
    folded = unicodedata.normalize("NFD", text)
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).upper().split())


@dataclass(frozen=True)
class Contact:
    """A person the home writes to."""

    id: str
    name: str
    number: str
    alerts: bool
    commands: bool


@dataclass(frozen=True)
class Command:
    """What a word asks for."""

    id: str
    name: str
    word: str
    action: str | None
    reply: str | None
    confirm: bool


@dataclass
class SmsData:
    """How the modem is."""

    status: Status = field(default_factory=Status)
    connected: bool = False


class SmsHub(DataUpdateCoordinator[SmsData]):
    """A modem and its messages."""

    config_entry: SmsConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SmsConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self.contacts = [
            Contact(s.subentry_id, s.data[CONF_NAME], s.data[CONF_NUMBER], s.data[CONF_ALERTS], s.data[CONF_COMMANDS])
            for s in entry.subentries.values()
            if s.subentry_type == SUBENTRY_CONTACT
        ]
        self.commands = [
            Command(
                s.subentry_id,
                s.data[CONF_NAME],
                normal(s.data[CONF_WORD]),
                s.data.get(CONF_ACTION),
                s.data.get(CONF_REPLY),
                s.data[CONF_CONFIRM],
            )
            for s in entry.subentries.values()
            if s.subentry_type == SUBENTRY_COMMAND
        ]
        self.limit: int = int(entry.options.get(CONF_LIMIT, DEFAULT_LIMIT))
        self.internet_entity: str | None = entry.options.get(CONF_INTERNET)
        self.messages: list[dict[str, Any]] = []
        # command id → { at, contact }
        self.used: dict[str, dict[str, Any]] = {}
        self.last_test: str | None = None
        # When the Internet went down, or None while it is up.
        self.down_since: str | None = None
        self._count: dict[str, Any] = {"month": "", "sent": 0}
        self._store: Store[dict[str, Any]] = store_of(hass, entry.entry_id)
        self._modem: Modem | None = None
        self._reference = secrets.randbelow(256)
        self._sending = asyncio.Lock()
        # contact id → (code, until, command, argument)
        self._waiting: dict[str, tuple[str, datetime, Command, str]] = {}
        self._answers: dict[str, deque[datetime]] = {}
        # The parts of long messages still to come: (sender, reference) → { part: text }
        self._parts: dict[tuple[str, int], dict[int, str]] = {}
        # reference → the report of a message still being sent
        self._early: dict[int, Report] = {}
        self._texts: dict[str, str] = {}

    # ── Set up ──────────────────────────────────────────────────────────────────────────────────────────────────

    async def async_start(self) -> None:
        """Read what is kept, and follow the Internet."""
        kept = await self._store.async_load() or {}
        self.messages = kept.get("messages", [])
        for message in self.messages:
            # Home Assistant stopped before the modem answered.
            if message["state"] == "sending":
                message["state"] = "failed"
        self.used = kept.get("used", {})
        self.last_test = kept.get("last_test")
        self.down_since = kept.get("down_since") if self.internet_entity else None
        self._count = kept.get("count", self._count)
        self._texts = await async_get_translations(
            self.hass, self.hass.config.language, "exceptions", integrations=[DOMAIN], config_flow=False
        )
        if self.internet_entity:
            self.config_entry.async_on_unload(
                async_track_state_change_event(self.hass, self.internet_entity, self._internet_changed)
            )
            self._internet(self.hass.states.get(self.internet_entity))

    async def async_stop(self) -> None:
        """Close the port and keep the messages."""
        if modem := self._modem:
            self._modem = None
            await modem.async_close()
        await self._store.async_save(self._kept())

    def _kept(self) -> dict[str, Any]:
        return {
            "messages": self.messages,
            "used": self.used,
            "last_test": self.last_test,
            "down_since": self.down_since,
            "count": self._count,
        }

    def open_to(self, user: User | None) -> bool:
        """Whether a user may read and send the messages: the administrators, and the users of the options."""
        return user is not None and (user.is_admin or user.id in self.config_entry.options.get(CONF_USERS, ()))

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(self._kept, 5)
        self.async_update_listeners()

    def told(self, err: HomeAssistantError) -> str:
        """An error in the language of Home Assistant: as a text, it is always in English."""
        return (
            self._say(err.translation_key, **(err.translation_placeholders or {})) if err.translation_key else str(err)
        )

    def _say(self, key: str, **values: str) -> str:
        """A text of the integration in the language of Home Assistant."""
        text = self._texts.get(f"component.{DOMAIN}.exceptions.{key}.message", key)
        for name, value in values.items():
            text = text.replace(f"{{{name}}}", value)
        return text

    # ── The modem ───────────────────────────────────────────────────────────────────────────────────────────────

    async def _async_update_data(self) -> SmsData:
        if self._modem is None or not self._modem.connected:
            await self._async_connect()
        assert self._modem is not None
        try:
            # What came while nobody was told is read here.
            await self._modem.async_read_all()
            status = await self._modem.async_status()
        except ModemError as err:
            await self._modem.async_close()
            raise UpdateFailed(str(err)) from err
        return SmsData(status, True)

    async def _async_connect(self) -> None:
        if self._modem:
            await self._modem.async_close()
        self._modem = Modem(self.config_entry.data[CONF_DEVICE], self._received, self._lost)
        issue = f"pin_{self.config_entry.entry_id}"
        data = self.config_entry.data
        # A PIN refused once is not given again, not even after a restart: three wrong ones lock the SIM card. Without
        # it, the modem still opens when the card no longer asks.
        pin = None if data.get(CONF_PIN_REFUSED) else data.get(CONF_PIN)
        try:
            await self._modem.async_open(pin)
        except ModemPinError as err:
            if pin:
                self.hass.config_entries.async_update_entry(self.config_entry, data={**data, CONF_PIN_REFUSED: True})
            ir.async_create_issue(
                self.hass, DOMAIN, issue, is_fixable=False, severity=ir.IssueSeverity.ERROR, translation_key="pin"
            )
            # Not set up again by itself: each try counts.
            raise ConfigEntryError(str(err)) from err
        except ModemError as err:
            raise UpdateFailed(str(err)) from err
        ir.async_delete_issue(self.hass, DOMAIN, issue)

    @callback
    def _lost(self) -> None:
        self.async_set_update_error(UpdateFailed("the port was closed"))

    # ── The Internet ────────────────────────────────────────────────────────────────────────────────────────────

    @callback
    def _internet_changed(self, event: Event[EventStateChangedData]) -> None:
        self._internet(event.data["new_state"])

    @callback
    def _internet(self, state: Any) -> None:
        if state is None or state.state not in (STATE_ON, STATE_OFF):
            return
        down = state.state == STATE_OFF
        if down == (self.down_since is not None):
            return
        self.down_since = dt_util.utcnow().isoformat() if down else None
        self._changed()

    # ── Sending ─────────────────────────────────────────────────────────────────────────────────────────────────

    @property
    def sent_this_month(self) -> int:
        """How many messages were sent this month: a long one counts for each of its parts."""
        return self._count["sent"] if self._count["month"] == dt_util.now().strftime("%Y-%m") else 0

    def contact(self, contact_id: str) -> Contact | None:
        """A contact by its id."""
        return next((c for c in self.contacts if c.id == contact_id), None)

    async def async_send(self, contact: Contact, text: str, kind: str = "text") -> dict[str, Any]:
        """Send a message to a contact; raises when it does not go."""
        text = text.strip()
        if not text:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="empty")
        self._reference = (self._reference + 1) % 256
        try:
            parts = encode(contact.number, text, self._reference)
        except PduError:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="too_long") from None
        async with self._sending:
            sent = self.sent_this_month
            if sent + len(parts) > self.limit:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="limit_reached",
                    translation_placeholders={"limit": str(self.limit)},
                )
            record = self._record("out", kind, text, contact.id, "sending", backup=self.down_since is not None)
            references: list[int] = []
            self._early.clear()
            record["waiting"] = references
            try:
                if self._modem is None or not self._modem.connected:
                    raise ModemError("the modem is not connected")
                for pdu, length in parts:
                    # Counted before it goes: the operator may bill what the modem says failed.
                    self._count = {"month": dt_util.now().strftime("%Y-%m"), "sent": self.sent_this_month + 1}
                    references.append(reference := await self._modem.async_send(pdu, length))
                    if early := self._early.pop(reference, None):
                        self._report(early)
            except ModemError as err:
                record["state"] = "failed"
                self._changed()
                _LOGGER.warning("A message could not be sent: %s", err)
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="not_sent") from err
            if record["state"] == "sending":
                record["state"] = "sent"
                self._delivered(record)
            self._changed()
            return record

    def _delivered(self, record: dict[str, Any]) -> None:
        """Every part arrived."""
        if record["state"] != "sent" or record["waiting"]:
            return
        record["state"] = "delivered"
        if record["kind"] == "test":
            self.last_test = dt_util.utcnow().isoformat()

    async def async_alert(self, text: str, contacts: list[Contact] | None = None) -> None:
        """Send to several people; raises when it reaches none of them."""
        contacts = [c for c in self.contacts if c.alerts] if contacts is None else contacts
        errors: list[HomeAssistantError] = []
        for contact in contacts:
            try:
                await self.async_send(contact, text, "alert")
            except HomeAssistantError as err:
                errors.append(err)
        if errors and len(errors) == len(contacts):
            raise errors[0]

    async def async_test(self) -> None:
        """Send a test to those who get the alerts."""
        contacts = [c for c in self.contacts if c.alerts]
        if not contacts:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_contact")
        errors: list[HomeAssistantError] = []
        for contact in contacts:
            try:
                await self.async_send(contact, self._say("test"), "test")
            except HomeAssistantError as err:
                errors.append(err)
        # One is enough: a test tells who the alerts do not reach.
        if errors:
            raise errors[0]

    @callback
    def _record(self, way: str, kind: str, text: str, contact: str | None, state: str, **more: Any) -> dict[str, Any]:
        record = {
            "id": secrets.token_hex(4),
            "way": way,
            "kind": kind,
            "text": text,
            "contact": contact,
            "state": state,
            "at": dt_util.utcnow().isoformat(),
            **more,
        }
        self.messages.append(record)
        del self.messages[:-MAX_MESSAGES]
        self._changed()
        return record

    # ── Receiving ───────────────────────────────────────────────────────────────────────────────────────────────

    @callback
    def _received(self, message: Incoming | Report) -> None:
        if isinstance(message, Report):
            self._report(message)
            return
        text = message.text
        if message.reference is not None and message.parts > 1:
            key = (message.sender, message.reference)
            parts = self._parts.setdefault(key, {})
            parts[message.part] = text
            if len(parts) < message.parts:
                # Never more than a few unfinished ones.
                while len(self._parts) > 10:
                    self._parts.pop(next(iter(self._parts)))
                return
            text = "".join(parts[i] for i in sorted(parts))
            del self._parts[key]
        contact = next((c for c in self.contacts if same_number(message.sender, c.number)), None)
        if contact is None:
            # No answer: it would tell that the number is in use, and cost a message.
            self._record("in", "refused", text, None, "received", sender=tail(message.sender))
            return
        self.config_entry.async_create_task(self.hass, self._async_obey(contact, text, message.sent_at), "sms command")

    @callback
    def _report(self, report: Report) -> None:
        if report.pending:
            return
        for message in reversed(self.messages):
            waiting = message.get("waiting") or []
            if report.reference not in waiting or message["state"] not in ("sending", "sent"):
                continue
            waiting.remove(report.reference)
            if not report.delivered:
                message["state"] = "failed"
            else:
                self._delivered(message)
            self._changed()
            return
        # A quick network: the report comes before the reference is known here.
        self._early[report.reference] = report

    def _find(self, text: str) -> tuple[Command, str] | None:
        """The command of a message, the longest word that fits, and what follows it."""
        said = normal(text)
        for command in sorted(self.commands, key=lambda c: -len(c.word)):
            if said == command.word or said.startswith(f"{command.word} "):
                return command, said[len(command.word) :].strip()
        return None

    async def _async_obey(self, contact: Contact, text: str, sent_at: datetime | None) -> None:
        code = normal(text)
        found = self._find(text) if contact.commands else None
        waiting = self._waiting.get(contact.id)
        confirmed = waiting is not None and waiting[0] == code and dt_util.utcnow() < waiting[1]
        # Held by the network or by the modem while Home Assistant was stopped: nobody expects it to act now.
        late = sent_at is not None and dt_util.utcnow() - sent_at > MAX_AGE
        kind = ("late" if late else "command") if found or confirmed else "text"
        self._record("in", kind, text, contact.id, "received")
        self.hass.bus.async_fire(
            EVENT_RECEIVED, {"contact": contact.name, "text": text, "command": found[0].word if found else None}
        )
        if not contact.commands or late:
            return
        if not confirmed and found is None and code.isdigit():
            # A wrong code: the command has to be asked again, codes cannot be tried one after the other.
            self._waiting.pop(contact.id, None)
        if confirmed and waiting:
            del self._waiting[contact.id]
            await self._async_run(contact, waiting[2], waiting[3])
        elif found is None:
            if self.commands and self._may_answer(contact):
                words = ", ".join(c.word for c in self.commands)
                await self._async_reply(contact, self._say("unknown_command", words=words))
        elif found[0].confirm:
            if self._may_answer(contact):
                # A number can be forged, the answer still goes to its owner: only they read the code.
                code = f"{secrets.randbelow(9000) + 1000}"
                self._waiting[contact.id] = (code, dt_util.utcnow() + CONFIRM_LIFE, *found)
                await self._async_reply(contact, self._say("confirm", name=found[0].name, code=code))
        else:
            await self._async_run(contact, *found)

    def _may_answer(self, contact: Contact) -> bool:
        """A forged number, or two machines answering each other, must not empty the plan."""
        answers = self._answers.setdefault(contact.id, deque(maxlen=MAX_ANSWERS))
        now = dt_util.utcnow()
        if len(answers) == MAX_ANSWERS and (now - answers[0]).total_seconds() < 3600:
            _LOGGER.warning("Too many commands in an hour from a contact: left without an answer")
            return False
        answers.append(now)
        return True

    async def _async_run(self, contact: Contact, command: Command, argument: str) -> None:
        if not self._may_answer(contact):
            return
        values = {"argument": argument, "contact": contact.name}
        done = True
        if command.action:
            try:
                async with asyncio.timeout(ACTION_TIMEOUT):
                    await self._async_action(command.action, values)
            except Exception as err:  # noqa: BLE001
                # Whatever a script raises: the one who asked must know it did not work.
                _LOGGER.warning("The command %s failed: %s", command.word, type(err).__name__)
                done = False
        self.used[command.id] = {"at": dt_util.utcnow().isoformat(), "contact": contact.id}
        self._changed()
        await self._async_reply(
            contact, self._answer(command, values) if done else self._say("failed", name=command.name)
        )

    async def _async_action(self, entity_id: str, values: Mapping[str, str]) -> None:
        if self.hass.states.get(entity_id) is None:
            raise HomeAssistantError("no such entity")
        domain, name = entity_id.split(".", 1)
        if domain == "script":
            await self.hass.services.async_call("script", name, dict(values), blocking=True)
            return
        service = "turn_on" if domain == "scene" else "press"
        await self.hass.services.async_call(domain, service, {"entity_id": entity_id}, blocking=True)

    def _answer(self, command: Command, values: Mapping[str, str]) -> str:
        if command.reply:
            try:
                if text := str(Template(command.reply, self.hass).async_render(values, parse_result=False)).strip():
                    return text
            except TemplateError as err:
                _LOGGER.warning("The answer of the command %s could not be written: %s", command.word, err)
        return self._say("done", name=command.name)

    async def _async_reply(self, contact: Contact, text: str) -> None:
        # Told in the messages and in the log already.
        with suppress(HomeAssistantError):
            await self.async_send(contact, text, "reply")


def store_of(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """The messages of a modem."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}", private=True)

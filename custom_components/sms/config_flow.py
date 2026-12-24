"""Config flow: the port of the modem; then the contacts and the commands, one subentry each."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    OptionsFlowWithReload,
    SubentryFlowResult,
)
from homeassistant.const import CONF_DEVICE, CONF_NAME, CONF_PIN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TemplateSelector,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ACTION,
    CONF_ALERTS,
    CONF_COMMANDS,
    CONF_CONFIRM,
    CONF_INTERNET,
    CONF_LIMIT,
    CONF_NUMBER,
    CONF_REPLY,
    CONF_USERS,
    CONF_WORD,
    DEFAULT_LIMIT,
    DOMAIN,
    SUBENTRY_COMMAND,
    SUBENTRY_CONTACT,
)
from .hub import normal, same_number
from .modem import Modem, ModemError, ModemPinError

_LOGGER = logging.getLogger(__name__)

EXAMPLE = {"example": "/dev/serial/by-id/usb-…-if02", "network": "socket://192.0.2.10:3333"}


def _ports() -> list[str]:
    """The serial ports, by the name that stays the same after a restart."""
    folder = Path("/dev/serial/by-id")
    return sorted(str(p) for p in folder.iterdir()) if folder.is_dir() else []


async def _port_schema(hass: HomeAssistant) -> vol.Schema:
    ports = await hass.async_add_executor_job(_ports)
    return vol.Schema(
        {
            vol.Required(CONF_DEVICE): SelectSelector(
                SelectSelectorConfig(options=ports, custom_value=True, mode=SelectSelectorMode.DROPDOWN)
            ),
            vol.Optional(CONF_PIN): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
            ),
        }
    )


async def _async_options_schema(hass: HomeAssistant, current: Mapping[str, Any]) -> vol.Schema:
    kept = current.get(CONF_USERS, [])
    users = {
        user.id: user.name or user.id
        for user in await hass.auth.async_get_users()
        if user.is_active and not user.system_generated and not user.is_admin
    }
    return vol.Schema(
        {
            vol.Required(CONF_LIMIT, default=DEFAULT_LIMIT): NumberSelector(
                NumberSelectorConfig(min=1, max=10000, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Optional(CONF_INTERNET): EntitySelector(
                EntitySelectorConfig(domain="binary_sensor", device_class="connectivity")
            ),
            vol.Optional(CONF_USERS, default=list(kept)): SelectSelector(
                SelectSelectorConfig(
                    options=[SelectOptionDict(value=i, label=users.get(i, i)) for i in dict.fromkeys([*users, *kept])],
                    multiple=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )


class SmsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a modem."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """The limit, the Internet, the users."""
        return SmsOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        """The contacts and the commands."""
        return {SUBENTRY_CONTACT: ContactFlow, SUBENTRY_COMMAND: CommandFlow}

    async def _async_try(self, user_input: dict[str, Any]) -> tuple[str, dict[str, str]]:
        """Talk to the modem; its operator's name, or what is wrong."""
        pin = user_input.get(CONF_PIN)
        if pin and not re.fullmatch(r"\d{4,8}", pin):
            return "", {CONF_PIN: "invalid_pin"}
        modem = Modem(user_input[CONF_DEVICE])
        try:
            await modem.async_open(pin)
            status = await modem.async_status()
        except ModemPinError:
            return "", {CONF_PIN: "pin_refused" if pin else "pin_needed"}
        except ModemError as err:
            _LOGGER.debug("The modem did not answer: %s", err)
            return "", {CONF_DEVICE: "cannot_connect"}
        finally:
            await modem.async_close()
        return status.operator or "SMS", {}

    async def _async_form(self, step: str, shown: Mapping[str, Any] | None, errors: dict[str, str]) -> ConfigFlowResult:
        schema = self.add_suggested_values_to_schema(await _port_schema(self.hass), shown)
        return self.async_show_form(step_id=step, data_schema=schema, errors=errors, description_placeholders=EXAMPLE)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The port, and the PIN of the SIM card."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match({CONF_DEVICE: user_input[CONF_DEVICE]})
            _, errors = await self._async_try(user_input)
            if not errors:
                return self.async_create_entry(title="SMS", data=user_input, options={CONF_LIMIT: DEFAULT_LIMIT})
        return await self._async_form("user", user_input, errors)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Another port, another PIN."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            # The port can only be opened once.
            if entry.state in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_RETRY):
                await self.hass.config_entries.async_unload(entry.entry_id)
            _, errors = await self._async_try(user_input)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=user_input)
            await self.hass.config_entries.async_setup(entry.entry_id)
        shown = user_input or {CONF_DEVICE: entry.data[CONF_DEVICE]}
        return await self._async_form("reconfigure", shown, errors)


class SmsOptionsFlow(OptionsFlowWithReload):
    """The limit, the Internet, the users."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The choices."""
        if user_input is not None:
            return self.async_create_entry(data={**user_input, CONF_LIMIT: int(user_input[CONF_LIMIT])})
        options = self.config_entry.options
        schema = await _async_options_schema(self.hass, options)
        return self.async_show_form(step_id="init", data_schema=self.add_suggested_values_to_schema(schema, options))


class _Flow(ConfigSubentryFlow):
    """Adding and changing work the same way."""

    schema: vol.Schema

    def _check(self, data: dict[str, Any], others: list[Mapping[str, Any]]) -> dict[str, str]:
        raise NotImplementedError

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add."""
        return self._step("user", user_input, None)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Change."""
        return self._step("reconfigure", user_input, self._get_reconfigure_subentry())

    def _step(self, step: str, user_input: dict[str, Any] | None, subentry: Any) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_entry()
        if user_input is not None:
            others = [
                s.data
                for s in entry.subentries.values()
                if s.subentry_type == self._subentry_type and s is not subentry
            ]
            errors = self._check(user_input, others)
            if not errors:
                title = user_input[CONF_NAME]
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
                if subentry is None:
                    return self.async_create_entry(title=title, data=user_input)
                return self.async_update_and_abort(entry, subentry, title=title, data=user_input)
        shown = user_input or (subentry.data if subentry else None)
        return self.async_show_form(
            step_id=step, data_schema=self.add_suggested_values_to_schema(self.schema, shown), errors=errors
        )


class ContactFlow(_Flow):
    """A person."""

    schema = vol.Schema(
        {
            vol.Required(CONF_NAME): TextSelector(),
            vol.Required(CONF_NUMBER): TextSelector(TextSelectorConfig(type=TextSelectorType.TEL)),
            vol.Required(CONF_ALERTS, default=True): BooleanSelector(),
            vol.Required(CONF_COMMANDS, default=False): BooleanSelector(),
        }
    )

    def _check(self, data: dict[str, Any], others: list[Mapping[str, Any]]) -> dict[str, str]:
        number = re.sub(r"[\s.\-()/]", "", data[CONF_NUMBER])
        number = f"+{number[2:]}" if number.startswith("00") else number
        # With the country: a message could go abroad otherwise, or a sender not be known.
        if not re.fullmatch(r"\+[1-9]\d{6,14}", number):
            return {CONF_NUMBER: "invalid_number"}
        if any(same_number(number, other[CONF_NUMBER]) for other in others):
            return {CONF_NUMBER: "already_configured"}
        data[CONF_NUMBER] = number
        return {}


class CommandFlow(_Flow):
    """A word and what it does."""

    schema = vol.Schema(
        {
            vol.Required(CONF_NAME): TextSelector(),
            vol.Required(CONF_WORD): TextSelector(),
            vol.Optional(CONF_ACTION): EntitySelector(
                EntitySelectorConfig(domain=["script", "scene", "button", "input_button"])
            ),
            vol.Optional(CONF_REPLY): TemplateSelector(),
            vol.Required(CONF_CONFIRM, default=False): BooleanSelector(),
        }
    )

    def _check(self, data: dict[str, Any], others: list[Mapping[str, Any]]) -> dict[str, str]:
        word = normal(data[CONF_WORD])
        if not word or len(word) > 40 or not re.search(r"[^\W\d_]", word):
            return {CONF_WORD: "invalid_word"}
        if any(word == normal(other[CONF_WORD]) for other in others):
            return {CONF_WORD: "already_configured"}
        if not data.get(CONF_ACTION) and not data.get(CONF_REPLY):
            return {"base": "nothing_to_do"}
        data[CONF_WORD] = word
        return {}

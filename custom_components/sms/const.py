"""Constants for the SMS integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "sms"
VERSION: Final = "1.0.0"

CONF_LIMIT: Final = "limit"
CONF_INTERNET: Final = "internet"
# The users who see and send the messages in the card, besides the administrators.
CONF_USERS: Final = "users"
DEFAULT_LIMIT: Final = 100

# A contact: a number that gets the alerts, may ask for commands, or both.
SUBENTRY_CONTACT: Final = "contact"
CONF_NUMBER: Final = "number"
CONF_ALERTS: Final = "alerts"
CONF_COMMANDS: Final = "commands"
# A command: a word, what it runs, what it answers.
SUBENTRY_COMMAND: Final = "command"
CONF_WORD: Final = "word"
CONF_ACTION: Final = "action"
CONF_PIN_REFUSED: Final = "pin_refused"
CONF_REPLY: Final = "reply"
CONF_CONFIRM: Final = "confirm"

UPDATE_INTERVAL: Final = timedelta(minutes=1)
# How many messages are kept, and how many a contact may make the home answer in an hour.
MAX_MESSAGES: Final = 200
MAX_ANSWERS: Final = 20
# A command sent longer ago than this is not obeyed.
MAX_AGE: Final = timedelta(minutes=15)
CONFIRM_LIFE: Final = timedelta(minutes=5)
# How long a script started by a command may take before it is told as failed.
ACTION_TIMEOUT: Final = 30

EVENT_RECEIVED: Final = "sms_received"
FRONTEND_URL: Final = "/sms_static"
CARD_FILENAME: Final = "sms-card.js"

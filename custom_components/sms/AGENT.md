# SMS Integration — Agent Context

## Purpose
Text messages through a modem that takes AT commands: alerts, a way out while the Internet is down, commands from the
numbers allowed. Ships its own Lovelace cards, served by the integration.

## Architecture

```
custom_components/sms/
├── __init__.py        # Setup; serves the cards, tells them when a modem loads, changes or unloads
├── pdu.py             # Pure functions: messages and reports in the PDU format (GSM 7 bits, Unicode, long ones)
├── modem.py           # Modem: the port (a reading thread), AT commands one at a time, sending, reading, status
├── hub.py             # SmsHub (entry.runtime_data): contacts, commands, messages, limit, Internet, store
├── websocket.py       # sms/subscribe, send, test
├── entity.py          # The device and the names the entities share
├── notify.py          # Everyone, everyone without Internet, each contact
├── sensor.py          # Signal, network, sent this month
├── binary_sensor.py   # Modem, Internet down
├── config_flow.py     # Port and PIN, reconfigure, options; contacts and commands as subentries
├── diagnostics.py     # Counts and what is set up
├── const.py           # Constants, VERSION
└── frontend/sms-card.js   # Assembled from src/sms-card/, not committed
```

## Rules
- A message is deleted from the modem before it is obeyed: never obeyed twice. Older than `MAX_AGE`: never obeyed.
- A sender can be forged: the confirmation code goes to the number of the contact, never to the sender of the message.
- Each part of a long message counts in the limit, and is counted before it goes.
- A report can come before the reference of its message is known (`_early`).
- Modems differ: `AT+CNMI` is tried from the best way to the least, and what was not announced is read every minute.
- What a script raises is told by its type only: its text may hold anything.
- The texts sent by SMS are the `exceptions` of the translations, in the language of Home Assistant.
- A change of the options, the contacts or the commands loads the entry again (`_async_changed`): a contact that was
  removed must not be obeyed one more time.
- The entities of the contacts are not tied to their subentry: a device can only belong to one.
- `serialx`, not `pyserial`: the library Home Assistant uses. It writes what goes through the port in its debug log,
  so it stays out of the `loggers` of the manifest.
- Tests speak to `tests/common.py::FakeModem`, over `socket://`: no hardware needed.

## Release
The version is in `manifest.json`, `const.py` and `SMS_CARD_VERSION`; see `CLAUDE.md`.

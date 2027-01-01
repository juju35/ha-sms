# Changelog

## 1.1.0 - 2027-01-01

### Features
- **`animations: false`**: stops everything that moves in one card, its animations and its transitions, and keeps its states and its buttons. In YAML and in the visual editor, for the full card and the mini card. Nothing changes without it, and the reduced motion setting of the system still stops them everywhere.

## 1.0.3 - 2027-01-01

### Fixes
- **Integration icon**: a message with a SIM card badge, in the common style of the integrations.

### Performance
- The JavaScript files of the release are minified: they are about a quarter smaller, so dashboards download and read them faster. Nothing else changes.
- The card shows faster the first time after an update, away from home above all: Home Assistant now sends the files of the integration compressed, 40 KB instead of 150 KB

## 1.0.2 - 2026-12-27

### Fixes
- With the classic header (`illustration: false`), a page scrolled to its end no longer moves up when the card is drawn again.

## 1.0.1 - 2026-12-24

### Fixes

- A PIN the SIM card refused is not tried again after a restart or a reload, nor when **Reconfigure** fails: three wrong ones lock the card
- **Reconfigure** works while the integration waits for the right PIN
- Card: a message being written is no longer sent to someone else when a new message comes in, or when another person is picked
- A wrong confirmation code cancels the command that waited for it
- The test goes to every contact, even when one of them cannot be reached
- Card: the errors are in the language of Home Assistant, and the header is easier to read over the hills

### Performance

- The cards are told only when something they show changed

## 1.0.0 - 2026-12-24

### Features

- First version: text messages through a 4G modem or USB stick that takes AT commands, on a serial port or a network one
- Notify entities for everyone, for each person, and one that only speaks while the Internet is down
- Commands by SMS from the numbers allowed, with an answer, an argument and a confirmation code
- Monthly limit, limit of answers per hour, delivery reports and a test
- `custom:sms-card` and `custom:sms-mini-card`, shipped with the integration, for the administrators and the users chosen
- Illustrated mast header, by day and by night, in a storm while the Internet is down

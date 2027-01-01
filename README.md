# ha-sms

<!-- ha-marketplace:exclude-start -->
[![Marketplace](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
[![HACS Validation](https://github.com/juju35/ha-sms/actions/workflows/hacs.yml/badge.svg)](https://github.com/juju35/ha-sms/actions/workflows/hacs.yml)
[![Validate](https://github.com/juju35/ha-sms/actions/workflows/validate.yml/badge.svg)](https://github.com/juju35/ha-sms/actions/workflows/validate.yml)
[![Lint](https://github.com/juju35/ha-sms/actions/workflows/lint.yml/badge.svg)](https://github.com/juju35/ha-sms/actions/workflows/lint.yml)
[![Release](https://img.shields.io/github/v/release/juju35/ha-sms)](https://github.com/juju35/ha-sms/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/juju35/ha-sms/blob/main/LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/julienstep9)
<!-- ha-marketplace:exclude-end -->

<p align="center"><img src="https://raw.githubusercontent.com/juju35/ha-sms/main/custom_components/sms/brand/icon.png" alt="SMS" width="120"></p>

<p align="center">💛 <b>Free and open source.</b> Support my work with a coffee or a <a href="https://github.com/juju35/ha-sms">star on GitHub ⭐</a><br>
<a href="https://buymeacoffee.com/julienstep9"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="36"></a></p>

Home Assistant integration that **sends and receives text messages** through a 4G modem or USB stick, with Lovelace cards included: the alerts that must arrive even **when the Internet is down**, and **commands by SMS** from the numbers you allow, and from no other.

[![Open your Home Assistant instance and open a repository inside the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=juju35&repository=ha-sms&category=integration)

| Card | Type | What it shows |
|---|---|---|
| [SMS](#card) | `custom:sms-card` | A conversation with each person, the commands, the alerts sent while the Internet is down |
| [SMS mini](#mini-card) | `custom:sms-mini-card` | The last message or the last alert on one line, with a zoom to the full card |

| A conversation | The Internet is down |
|---|---|
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-dark.png"><img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card.png" alt="A conversation" width="400"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-backup-dark.png"><img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-backup.png" alt="The Internet is down" width="400"></picture> |

## Features

- **Alerts by SMS**: a notify entity for everyone, one per person
- **A way out when the Internet is down**: `Alerts without Internet` only speaks then. Put it beside your usual notification: nothing is sent, nor paid, the rest of the time
- **Commands**: a word runs a script, a scene or a button and answers what you want, with a template: `STATUS` → *Alarm on. 19.4 °C in the living room.*
- **Only the numbers you allow are obeyed.** A message from another number gets no answer, and is shown apart
- **A confirmation code** for what opens or disarms: a sender can be forged, the code is only read by the owner of the number
- **A monthly limit**, 100 messages by default, and 20 answers an hour per person: a loop does not empty your plan
- **Delivery reports**: sending, sent, delivered or not sent. A test button says whether messages arrive
- **Any alphabet and emoji**; accents that would make a message count double are written plainly
- `custom:sms-card` and `custom:sms-mini-card`, **shipped with the integration** and loaded automatically, with a visual editor
- **Kept to the users you choose**: the administrators only by default; the others see neither the messages nor that there are any
- **Illustrated header**: the mast that carries the messages of a house; a storm while the Internet is down; night with a dark theme
- **Local**: no service, no account. The messages go through your SIM card, and nothing else
- English, French, German, Spanish, Serbian (Cyrillic and Latin), Italian, Dutch, Portuguese, Polish, Romanian, Danish, Swedish, Bulgarian, Russian, Ukrainian, Hungarian, Slovak, Czech, Slovenian, Latvian and Greek

> [!IMPORTANT]
> An SMS can be late or lost, and its sender can be forged. Do not let it be the only way to raise an alarm, and turn the confirmation on for every command that opens, disarms or starts something.

## Prerequisites

- Home Assistant 2025.8 or later
- A 4G modem or USB stick that takes **AT commands** on a serial port: most modules sold for developers do (SIMCom, Quectel…). A stick that shows itself as a network card with a web page (« HiLink ») does not
- A SIM card with SMS. The 2G and 3G networks are being switched off in many countries: take a modem that sends SMS over 4G
- For what depends on the Internet: a `binary_sensor` of the *connectivity* class that is off when it is down, such as the one of the [Ping](https://www.home-assistant.io/integrations/ping/) integration on a public address
- A battery for the modem and Home Assistant, if messages must go out during a power cut

<!-- ha-marketplace:exclude-start -->
## Installation

### Via the Marketplace (recommended)

Click the button below to add the repository directly:

[![Add to the Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=juju35&repository=ha-sms&category=integration)

Then click **Install** and restart Home Assistant.

Or manually:

1. Open **Settings → Marketplace → Add from link** (top right; this needs a GitHub account connected)
2. Add `https://github.com/juju35/ha-sms` — Type: **Integration**
3. Open **SMS** and click **Install**
4. Restart Home Assistant

The cards are **part of the integration**: at startup they are added to the dashboard resources (`/sms_static/sms-card.js`, module). After an install or an update, restart Home Assistant and refresh the browser (clear the companion app cache if needed).

If your dashboards are in YAML mode, the cards are loaded on every page without going through the resources.

### Manual

1. Download `sms.zip` from the [latest release](https://github.com/juju35/ha-sms/releases/latest) (the repository alone does not hold the built cards)
2. Unzip it into `/config/custom_components/sms/`
3. Restart Home Assistant
<!-- ha-marketplace:exclude-end -->

## Configuration

### Integration

[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=sms)

1. **Settings → Devices & services → Add integration → SMS**: the port of the modem, and the PIN of its SIM card if it asks for one. A modem plugged elsewhere works too, through a serial port on the network: `socket://192.0.2.10:3333` (keep that port on your own network: it is not encrypted).
2. **Add a contact**, for each person: a name, a number with its country (`+33…`), whether it gets the alerts, whether it may send commands.
3. **Add a command**, for each word.
4. **Configure** sets the monthly limit, the Internet sensor and who sees the messages.

### Commands

| Field | Description |
|---|---|
| Word to send | One or several words. Capitals, accents and extra spaces do not matter; the longest command that fits wins |
| What it runs | A script, a scene or a button. A script gets `argument` (what follows the word) and `contact` (the name of the person) |
| Answer | A text or a template, written after the script has ended; `argument` and `contact` can be used in it. Empty: *Open the gate: done.* |
| Ask for a confirmation | A code of four digits is sent to the number; sent back within 5 minutes, it runs the command |

`HEATING 19` with this script, for example:

```yaml
script:
  sms_heating:
    fields:
      argument:
        selector:
          text:
    sequence:
      - condition: template
        value_template: "{{ argument | int(0) in range(15, 23) }}"
      - action: climate.set_temperature
        target:
          entity_id: climate.living_room
        data:
          temperature: "{{ argument | int }}"
```

What comes by SMS is a text anyone could have written: check it in the script, as above.

A command that arrives more than 15 minutes after it was sent is not obeyed: those kept by the network while Home Assistant was stopped do not act when it starts again.

### Alerts

```yaml
automation:
  - alias: Leak
    triggers:
      - trigger: state
        entity_id: binary_sensor.kitchen_leak
        to: "on"
    actions:
      - action: notify.mobile_app_phone
        data:
          message: Leak in the kitchen
      - action: notify.send_message
        target:
          entity_id: notify.sms_alerts_without_internet
        data:
          message: Leak in the kitchen
```

### Card

Add the **SMS** card from the card picker: every option is in the visual editor. In YAML:

```yaml
type: custom:sms-card
```

```yaml
type: custom:sms-mini-card
```

Every option, at its default:

```yaml
type: custom:sms-card
title: SMS
show_title: true
show_subtitle: true
show_commands: true
illustration: true
illustration_theme: auto
```

| Option | Type | Default | Description |
|---|---|---|---|
| `modem` | string | the first one | Both: the modem to show, when several are set up (its name or the entry's id) |
| `title` | string | SMS | Both: title of the card |
| `show_title` | boolean | `true` | Both: show the title |
| `show_subtitle` | boolean | `true` | Both: the line under the title |
| `show_commands` | boolean | `true` | Both: the *Commands* tab |
| `illustration` | boolean | `true` | Both: the illustrated header |
| `animations` | boolean | `true` | Both: the animations and the transitions: `false` stops everything that moves in this card, as the reduced motion setting of the system does for all of them |
| `illustration_theme` | string | `auto` | Both: `auto` (Home Assistant's theme), `day` or `night` |
| `zoom` | boolean | `true` | Mini card: the detail button |
| `language` | string | Home Assistant's | Both: force a language of the card |

### Entities

In English; the ids follow the language of Home Assistant.

| Entity | What it gives |
|---|---|
| `notify.sms_alerts` | Everyone who gets the alerts |
| `notify.sms_alerts_without_internet` | The same, only while the Internet is down; with an Internet sensor |
| `notify.sms_<name>` | One person |
| `binary_sensor.sms_modem` | On while the modem answers and is on a network |
| `binary_sensor.sms_internet_down` | On while the Internet is down; with an Internet sensor |
| `sensor.sms_signal` | In dBm: above −90 is good |
| `sensor.sms_network` | `2g`, `3g`, `4g`, `5g`, and the operator |
| `sensor.sms_sent_this_month` | Messages sent, and the limit |

The `sms_received` event is fired for each message of a contact: `contact`, `text`, `command`.

### Diagnostics

**Settings → Devices & services → SMS → ⋮ → Download diagnostics** gives counts and what is set up. The numbers, the names, the words, the texts and the port are left out: the file can be attached to an issue.

## Screenshots

### Animations

A 6-second loop. With `prefers-reduced-motion`, everything stays still.

All is well:

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/banner.gif" alt="header animation" width="400"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/banner-dark.gif" alt="header animation, dark theme" width="400"> |

The Internet is down:

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/banner-backup.gif" alt="header animation, the Internet is down" width="400"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/banner-backup-dark.gif" alt="header animation, the Internet is down, dark theme" width="400"> |

### Card

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card.png" alt="a conversation" width="400"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-dark.png" alt="a conversation, dark theme" width="400"> |

The Internet is down:

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-backup.png" alt="the Internet is down" width="400"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-backup-dark.png" alt="the Internet is down, dark theme" width="400"> |

The commands and the contacts:

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-commands.png" alt="the commands" width="400"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-commands-dark.png" alt="the commands, dark theme" width="400"> |

Classic header (`illustration: false`):

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-classic.png" alt="classic header" width="400"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/card-classic-dark.png" alt="classic header, dark theme" width="400"> |

### Mini card

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/mini-card.png" alt="mini card" width="380"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/mini-card-dark.png" alt="mini card, dark theme" width="380"> |

The Internet is down:

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/mini-card-backup.png" alt="mini card, the Internet is down" width="380"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/mini-card-backup-dark.png" alt="mini card, the Internet is down, dark theme" width="380"> |

Unfolded with its detail button (top right; click it again or anywhere outside the card to go back):

| Light | Dark |
|---|---|
| <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/mini-card-zoom.png" alt="mini card unfolded" width="400"> | <img src="https://raw.githubusercontent.com/juju35/ha-sms/main/screenshots/mini-card-zoom-dark.png" alt="mini card unfolded, dark theme" width="400"> |

## How it works

- **The modem** takes AT commands through its serial port, one at a time. It announces the messages that come in; one that does not is read every minute.
- **A message is deleted from the modem before it is obeyed**: it never runs a command twice.
- **The confirmation code** goes to the number of the contact, never to the sender of the message, which can be forged.
- **The monthly limit** counts each part of a long message.

To debug:

```yaml
logger:
  default: warning
  logs:
    custom_components.sms: debug
```

## Development

The cards' source is split into ES modules under `src/sms-card/` (entry `src/sms-card/index.js`). `npm run build` assembles them into `custom_components/sms/frontend/sms-card.js`, which is not committed: build it before the tests, the screenshots and the release (modules share one scope once assembled, so top-level names stay unique; a new module must be listed in `index.js`).

```bash
npm ci && npm run build
pip install -r requirements_test.txt && pytest
node --test test/*.test.mjs
npm run screenshots   # the stills and the GIFs, light and dark (needs ffmpeg), into screenshots/
```

Python tests live in `tests/` (pytest); the cards' JavaScript tests live in `test/`. The screenshots are rendered by the **Screenshots** workflow on each pull request and committed to its branch by the screenshots bot.

### Releasing

1. Bump the version in `custom_components/sms/manifest.json`, `VERSION` in `custom_components/sms/const.py` and `SMS_CARD_VERSION` in `src/sms-card/core.js`
2. Add a `## <version> - <date>` section at the top of [CHANGELOG.md](https://github.com/juju35/ha-sms/blob/main/CHANGELOG.md)
3. Merge to `main`, then run the **Release** workflow by hand (`gh workflow run release.yml`): it creates the tag and the GitHub release with the changelog sections as notes

## Translations

The integration and the cards follow the language of Home Assistant (the cards' `language` option can force another one). Currently supported:

| Language | Code |
|---|---|
| English | `en` |
| Français | `fr` |
| Deutsch | `de` |
| Español | `es` |
| Српски | `sr` |
| Srpski (latinica) | `sr-Latn` |
| Italiano | `it` |
| Nederlands | `nl` |
| Português (Portugal) | `pt` |
| Polski | `pl` |
| Română | `ro` |
| Dansk | `da` |
| Svenska | `sv` |
| Български | `bg` |
| Русский | `ru` |
| Українська | `uk` |
| Magyar | `hu` |
| Slovenčina | `sk` |
| Čeština | `cs` |
| Slovenščina | `sl` |
| Latviešu | `lv` |
| Ελληνικά | `el` |

Brazilian Portuguese (`pt-BR`): the integration has its own texts; the cards use the European Portuguese ones.

Contributions for additional languages are welcome!

## License

[MIT](https://github.com/juju35/ha-sms/blob/main/LICENSE)

## Support

If you find this project useful, you can support its development:

<a href="https://buymeacoffee.com/julienstep9"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="50"></a>

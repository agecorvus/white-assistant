<div align="center">

# White Assistant

[![Tests](https://github.com/agecorvus/white-assistant/actions/workflows/tests.yml/badge.svg)](https://github.com/agecorvus/white-assistant/actions/workflows/tests.yml)

**A self-hosted personal assistant for your home lab, with voice, memory, a 3D holographic panel and an electronics workshop.**

It runs on your own server, your data stays on it, and it asks before it touches anything.

[Quick start](#quick-start) · [Make it yours](#make-it-yours) · [How it is organised](#how-it-is-organised) · [Security](#security-by-design) · [Status](#project-status)

</div>

![The assistant view: orb, chat and the state of your machines](docs/images/panel-assistant.png)

| 3D workshop | Settings |
|---|---|
| ![Electronics workshop with an Arduino, a breadboard, an LED and a resistor](docs/images/panel-workshop.png) | ![Settings: name, tone, voice, AI and spending limits](docs/images/panel-settings.png) |

*Screenshots of a fresh install with example data.*

---

## What it does

- **Answers without AI whenever it can.** Everyday orders ("how is the server?", "remind me at 8", "restart the media service") are resolved by local rules: instant and free. An AI model is only called when no rule fits, and always within the spending limits you set.
- **Chooses the AI per question.** Claude, Gemini or GPT, from the cheapest to the most capable, with daily and monthly limits in dollars.
- **Looks after your machines.** Small agents (plain Python, no dependencies) report the state of each computer and run a closed list of tasks: services, updates, power, disk space.
- **Remembers in plain text.** Notes, diary, weekly summaries and projects are Markdown files in your Obsidian vault.
- **Speaks and listens at home.** Speech is recognised with Whisper and spoken with Kokoro or Piper, all on your server.
- **Has an electronics workshop.** A 3D bench with a catalogue of 133 parts: Arduino and ESP32 boards, sensors, drones and more. Place parts, wire them, check the circuit for mistakes, generate the code and explode models with the mouse or with your hands in front of a webcam.
- **Watches your screen only if you ask.** Always with a visible indicator, an instant pause and nothing stored.

## Quick start

You need a computer that is always on, with Linux, Docker and Docker Compose.

```bash
git clone https://github.com/agecorvus/white-assistant.git
cd white-assistant
sudo bash scripts/setup/setup.sh
```

The last command creates your `.env` with fresh tokens, and the data folders. Open `.env`, set the [five values below](#make-it-yours), and start it:

```bash
sudo docker compose up -d --build
```

Open `WHITE_URL_PANEL` in a browser and paste the `WHITE_TOKEN` from your `.env`. Try "what can you do?".

## Make it yours

Nothing in this repository belongs to a particular house: everything personal lives in your `.env`, which Git ignores.

| What to change | Setting | Example |
|---|---|---|
| Address the server listens on | `WHITE_IP_LISTEN` | `192.168.1.10` |
| Address you open in the browser | `WHITE_URL_PANEL` | `http://192.168.1.10:8700` |
| Your machines | `MACHINES` | `server=192.168.1.10:22;PC=192.168.1.20:3389` |
| Your network | `NETWORK_LAN` | `192.168.1.0/24` |
| Time zone and city | `TZ`, `WEATHER_CITY` | `Europe/London`, `London` |

Then, whenever you like:

| Optional | Setting |
|---|---|
| Its name, what it calls you, its tone | `WHITE_NAME`, `WHITE_TREATMENT`, `WHITE_TONE` |
| An AI key and its spending limits | `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `LIMIT_DAILY_USD_*` |
| Your existing Obsidian vault | `WHITE_DIR_VAULT` |
| Natural voices | models in `models/voice` |

The [configuration guide](docs/configuration.md) explains each one, and how to add your own commands, tools and workshop parts.

## How it is organised

```
brain/          The brain: FastAPI, rules, tools, memory, spending control
  white/rules/      Orders understood without AI, one file per topic
  white/tools/      What White can do, one file per topic
  white/circuits/   Workshop: parts catalogue, circuit checks, code generator
  tests/            Automated tests
panel/          Web panel: plain JavaScript, no build step
  js/workshop/      3D bench, models, exploded view, hand control
agents/         Small programs for your machines
  status/           State of each machine and its closed list of tasks
  voice/            Microphone and speaker of the server
  camera/  screen/  listen/  watchdog/  pc/
apps/desktop/   Desktop app for Windows and Linux
scripts/        setup/ · maintenance/ · truenas/ · hardware/ · library3d/
library3d/      3D models: a starter set, and how to download the complete library
docs/           Guides
```

[docs/architecture.md](docs/architecture.md) follows an order from the moment you say it to the answer.

Guides: [configuration](docs/configuration.md) · [agents](docs/agents.md) · [voice](docs/voice.md) · [workshop](docs/workshop.md) · [mobile](docs/mobile.md) · [desktop](docs/desktop.md) · [security](docs/security.md) · [robustness](docs/robustness.md) · [scripts](scripts/README.md)

## 3D library

![Some of the models of the library](library3d/preview.jpg)

Thousands of converted 3D models from KiCad, FreeCAD, NASA and PX4, ready for the workshop or for your own projects. [`library3d/`](library3d/) has a starter set and one command to download the rest:

```bash
bash library3d/download.sh
```

These models keep their own licences, listed in that folder.

## Security by design

- **Confirmation first.** Turning machines off, installing, deleting or sending always waits for your "yes".
- **Dry run.** The first time an action would change a machine, White only shows what it would do.
- **Token on every request**, and a different one for the agents.
- **No open ports.** It listens on one address of your network. From outside, use a VPN such as Tailscale.
- **Secrets are never spoken, logged or sent to the AI.** They are masked, and White's own strongbox is encrypted.
- **Text from the web or your files is data, not orders.**

Do not publish the ports on the internet. White can act on your machines, so treat its token like a password.

## Project status

White is used daily in a real home lab in Spanish. This repository is its English, configurable edition, and it is being prepared in the open:

| Part | State |
|---|---|
| Brain, rules, tools, agents, desktop app, scripts | In English |
| Web panel | In English; views, camera, hand tracking, object vision and the assembly simulation checked in a headless browser with a fake camera. Real hands and real speech not yet tried after the translation |
| Documentation | In `docs/` |
| Code layout | Python, JavaScript and CSS split by topic |

Expect changes while this table exists. [CHANGELOG.md](CHANGELOG.md) lists what is new.

## Contributing

Issues and pull requests are welcome. Keep files small and about one topic, avoid new dependencies, add a test, and run:

```bash
sudo docker build --target tests brain/
```

## Licence

[MIT](LICENSE). The libraries in `panel/vendor` keep [their own licences](panel/vendor/README.md).

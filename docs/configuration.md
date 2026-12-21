# Configuration guide

Every setting is in `.env`. After a change, apply it with `sudo docker compose up -d --force-recreate`.

## Required

| Setting | Meaning |
|---|---|
| `WHITE_TOKEN` | Password of the panel and the API, 32 characters or more. `setup.sh` generates it |
| `AGENT_TOKEN` | Password of the agents. It must be different |
| `WHITE_IP_LISTEN` | LAN or VPN address of the server. `127.0.0.1` accepts only the server itself. Never `0.0.0.0` on a machine reachable from the internet |
| `WHITE_URL_PANEL` | Address you open in the browser |
| `MACHINES` | `name=ip:port,port;name=ip:port`. The ports are used to tell whether a machine is up |
| `NETWORK_LAN` | Your network, such as `192.168.1.0/24` |

## Personality and hours

| Setting | Meaning |
|---|---|
| `WHITE_NAME`, `WHITE_TREATMENT` | Its name, and what it calls you |
| `WHITE_TONE` | `white`, `serious` or `humor` |
| `TZ`, `WEATHER_CITY` | Time zone and city |
| `SILENCE` | Quiet hours, such as `23:00-08:00`; only urgent alerts are announced |
| `REPORT_HOUR` | Time of the daily report |
| `FAMILY` | Other people with fewer permissions: `name:token,name:token` |

## AI

White works without any key. To add one without showing it on screen:

```bash
sudo bash scripts/setup/put_key.sh ANTHROPIC_API_KEY
```

| Setting | Meaning |
|---|---|
| `AI_MODE` | `auto` chooses per question. `gemini`, `quick`, `medium` and `powerful` fix the level |
| `LIMIT_DAILY_USD_*`, `LIMIT_MONTHLY_USD_*` | Limits per provider. White stops calling it when one is reached |
| `ALERT_PERCENT` | Share of the limit at which you get a warning |
| `PRICES_EXTRA` | Prices of other models: `model=input/output`, in dollars per million tokens |

You can also ask for a level in the message: "with opus: ..." or "think hard: ...".

## Folders and user

`WHITE_DIR_DATA`, `WHITE_DIR_VAULT`, `WHITE_DIR_MODELS` and `WHITE_DIR_BACKUPS` accept absolute paths. The containers run as `WHITE_UID:WHITE_GID`, which must be able to write in `data/` and in `80-White` inside the vault.

## Voice

Put the models in `models/voice`: `kokoro.onnx` and `voices.bin` for [Kokoro](https://github.com/thewh1teagle/kokoro-onnx), or any Piper voice (`.onnx` with its `.onnx.json`) for [Piper](https://github.com/OHF-Voice/piper1-gpl). `WHITE_VOICE_MOTOR` chooses between them.

To use a microphone and a speaker plugged into the server, look up `getent group audio` for `AUDIO_GID` and start the profile:

```bash
sudo docker compose --profile voice up -d --build
```

`VOICE_SIMULATE=1` listens without carrying out any order, to try it safely.

## Actions on your machines

With `TRIAL_FIRST_TIME=yes` each kind of action is simulated the first time. `PC_MAC` is needed to turn on a PC over the network. `AGENT_SIGNATURE_MANDATORY=yes` rejects agents that do not sign their reports.

## Make it do more

- **A new order without AI:** add a `rule(...)` to the file of its topic in `brain/white/rules/`.
- **A new ability:** add a function with the `@tool` decorator in `brain/white/tools/`; it is found automatically. Use `confirm=True` if it changes something.
- **A new workshop part:** add it to one of the parts files in `brain/white/circuits/`, with the source of its data.
- **Your own look:** `panel/styles.css` and `panel/js` are served as they are, without a build step.

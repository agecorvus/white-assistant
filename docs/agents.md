# Agents

Agents are small programs that run next to the things White looks after. They connect to the brain; the brain never needs an open port on them.

| Agent | Folder | What it does |
|---|---|---|
| Status | `agents/status` | Reports disks, services, containers and network neighbours; runs approved tasks |
| Voice satellite | `agents/voice` | Microphone and speaker in another room ([voice.md](voice.md)) |
| Screen watcher | `agents/screen` | Looks at your screen when you ask, always with a visible indicator |
| Camera | `agents/camera` | Takes photos on request; starts switched off |
| Listener | `agents/listen` | Minimal always-listening program |
| Watchdog | `agents/watchdog` | Checks the brain from outside Docker ([robustness.md](robustness.md#watchdog)) |

## Status agent

Python standard library only. Install it on each Linux machine (Debian or Fedora):

```bash
sudo sh install.sh <machine-name> [services] [--pc] [--admin]
```

On Windows, run `windows/install.bat`. To test a configuration without sending anything:

```bash
python3 status_agent.py --config /etc/white-agent.env --show
```

Main settings: `WHITE_URL`, `AGENT_TOKEN`, `MACHINE`, `DISKS`, `SERVICES`, `DOCKER`, `ZFS`, `ACTIONS`, `TERMINAL`, `INTERVAL`.

### What an agent may do

- A shared token only allows reports. Tasks need the machine's **own** token (panel → Network and agents → Token).
- `ACTIONS` is a closed list. By default it is read-only: `service_status`, `service_log`, `disk_space`, `containers`, `ping`.
- Change actions (restart, install, open an app) and power actions (shut down, restart, suspend) must be added by hand, are confirmed by you and are tried as a dry run first.
- The terminal is off (`TERMINAL=0`). It must also be allowed in the panel, and every command is confirmed.
- Requests are signed (HMAC-SHA256 with a timestamp, 60 second window).

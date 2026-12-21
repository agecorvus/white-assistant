# Architecture

| Piece | Runs on | Purpose |
|---|---|---|
| Brain (`brain/white`) | Docker, port 8700 | API, rules, tools, memory, AI |
| Query instance | Docker, port 8701 | Same image, without any tool that changes something |
| Panel (`panel`) | Browser | Chat, status, workshop, settings |
| Status agents (`agents/status`) | Each machine | Report state and run allowed tasks |
| Watchdog (`agents/watchdog`) | Server, outside Docker | Notices when the brain itself is down |
| Desktop app (`apps/desktop`) | Your PC | Panel in its own window, voice, local commands |

## The path of an order

1. You write or say something. It arrives at `POST /api/message` with your token.
2. `rules/` tries to understand it without AI. Each file holds the orders of one topic.
3. If no rule fits, `spending.py` checks the limits and `ai_choice.py` picks a model.
4. `orchestrator.py` talks to the model and gives it the tools that suit the question.
5. Whether a rule or the AI asked for it, every tool goes through `core.py`, which applies the permissions, the confirmation, the dry run and the action log.

Rules and AI therefore share the same tools and the same safety checks.

## Where data lives

- `data/`: SQLite databases, log and settings. Back it up with `scripts/maintenance/backup_white.py`.
- `vault/`: your Markdown notes. White can read all of them and write only in `80-White`.
- `models/`: voices, Whisper, offline encyclopedia and 3D models. Everything here can be downloaded again.

## Why agents ask instead of being called

Agents connect to the brain, never the other way round, so your machines need no open port. An agent only runs actions of its own closed list, even if the brain asks for something else.

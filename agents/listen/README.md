# Minimal listener (while White is off)

When White is off, only this program runs. It listens to the microphone and waits for the wake word
**"White"** (openWakeWord). "Wake up" / "White, wake up" is a fallback while you have no trained
model; the button (`--now`) and text mode (`--text`) work without any model.

It starts in **simulation** (it does not touch the brain) until you pass `--real`.

```bash
echo "White" | python3 wake_listener.py --text                 # simulation
python3 wake_listener.py --config listen.env --real --now      # real button
```

`listen.env` (mode 600, never committed) holds `LISTEN_URL`, `LISTEN_TOKEN` and `LISTEN_MODEL`.
See [docs/architecture.md](../../docs/architecture.md) for how the on/idle/off states work.

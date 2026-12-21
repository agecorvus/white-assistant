# Screen watcher: White looks at your screen

White looks at the **active window** of your PC to warn you about programming errors and security
slips while you work. To stop it:

- By voice or chat: "stop watching my screen", "don't watch my screen".
- **Ctrl+Alt+P** on Windows, or a click on the indicator at the top right.
- Panel -> "Screen" card -> "Stop looking".

Looking again is only possible from White ("watch my screen" or the panel): the PC can stop it,
never start it.

## What is protected

- **The indicator is always visible** while it looks: "● White is looking" (cyan), "❚❚ private"
  (amber), "○ White is not looking" (grey).
- **Private windows**: password managers, banking, payments, logins, UAC and the locked screen. It
  does not even capture them. If it cannot tell which window is in front (some Wayland desktops), it
  does not capture either. Add your own words with `PRIVATE_WORDS`.
- The capture travels **only over your LAN** to the server, which reads the text with Tesseract and
  throws the image away. Nothing is written to disk or to the log: it stays in memory only and is
  forgotten after 10 minutes or when it stops looking. Passwords, tokens and keys are masked with
  *** before anything else.
- **No AI spend**: the warnings come from local rules. The AI is used only if you ask ("explain
  what is on my screen"), and it counts as any other question.

## Install on Windows 11

1. Python 3 from python.org (tick "Add to PATH"). Nothing else is needed.
2. Copy this folder (`agents/screen`) to the PC, for example to `C:\\White\\screen`.
3. In the panel: Network and agents -> PC -> **Token** (the PC's own token). Copy
   `watcher.env.example` to `watcher.env` and put the token in `AGENT_TOKEN`.
4. Try it without sending anything: `python screen_watcher.py --config watcher.env --try-out`.
5. Double click `begin_watcher.bat`. To start it with Windows: Win+R -> `shell:startup` -> a
   shortcut to `begin_watcher.bat`.

## Install on Fedora

```bash
sudo dnf install python3-tkinter xdotool
```

With KDE on Wayland you need `kdotool` (to know the window) and `spectacle` (already there).
GNOME on Wayland does not tell which window is active: the watcher stays on "unknown window" and
does not capture. To stop it from the keyboard, create a desktop shortcut that runs
`python3 screen_watcher.py --config watcher.env --stop`.

## Files

| File | What it does |
|---|---|
| `screen_watcher.py` | Entry point and options |
| `watcher.py` | The loop: decides whether to capture and tells White |
| `privacy.py` | Windows that are never captured |
| `capture_windows.py`, `capture_linux.py`, `window.py` | Active window and screenshot |
| `images.py` | PNG and change detection |
| `brain_client.py` | Calls to White |
| `indicator.py` | The always-visible indicator |

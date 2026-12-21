# White on the desktop

White in a **small always-on-top square** with the orb. When the PC starts it greets you
("Hello, I'm White. Good morning, Sam, how are you?"), you talk to it and it answers out loud.
"Hey White, open the 3D workshop" opens it **on the other monitor**, in a window of its own
(never a browser tab).

## Install

1. In White's panel: **Settings → Install on your PC → Download the desktop app** (or copy the
   `apps/desktop` folder of this repository to the PC).
2. Unzip it.
3. **Windows 11:** double click `install.bat`. **Linux (Fedora, Debian/Ubuntu):** `bash install.sh`.
4. The first time, set `url` (your server) and `name` in `desktop.ini`.
5. It asks for the **token** once (the `WHITE_TOKEN` of your server's `.env`). It is kept in the
   system's credential store (Windows Credential Manager / GNOME Keyring), never in a file.

The installer adds Python if it is missing (winget, for your user only), creates its
environment, checks that it reaches the server, adds White to your sign-in and starts it. To
update, download and run it again: the settings and the token are kept.

## What you can say

| You say | It does |
|---|---|
| "White" | "Yes?" and listens (10 s after it speaks you don't have to repeat "White") |
| "Hey White, open the 3D workshop" | The workshop in a window on the free monitor |
| "Show me the tasks / reminders / network / log" | A panel window on that section |
| "Enlarge it", "full screen", "get it out of the way", "close it" | On the last window |
| "Move it to the other monitor" | Moves it |
| "Open two workshops, one on each monitor" | Two workshops that pass parts to each other |
| "Open the calculator" | The apps listed in `desktop.ini` (an allow list) |
| "Install VLC" | Searches winget and installs it only after you **type** "yes" (Windows) |
| "Run ipconfig" | Shows the command and runs it on this PC only after you say "yes" |
| Anything else | Goes to the server, as in the panel |

Without a microphone (or with 🎙 off), **press any key** over the orb and type.

## Settings

`%APPDATA%\White\desktop.ini` (Windows) or `~/.config/white/desktop.ini` (Linux). See
[`desktop.ini.example`](desktop.ini.example): server address, your name, language, microphone,
Whisper model, the workshop's monitor and the apps it may open.

Check without opening anything: `python white_desktop.py --try-out`.

## Privacy and safety

- Speech becomes text **on the PC** (faster-whisper); the audio doesn't leave it. The microphone
  is off unless `audio_local = yes`.
- It only takes orders that start with "White" (or right after it has spoken).
- Installing and running commands always ask first. Installing needs a **typed** "yes";
  commands too, unless you set `spoken_yes = yes`.
- The token never reaches the windows: a local proxy on 127.0.0.1 adds it, and that proxy also
  requires a random session cookie and checks the Host header (no other website can use it).

## Tests

```bash
docker run --rm --entrypoint sh -v "$PWD/apps/desktop:/a:ro" python:3.12-slim \
  -c "pip install -q pytest cryptography && cp -r /a /tmp/b && cd /tmp/b && python -m pytest -q -p no:cacheprovider"
```

A portable version for a USB stick: [`usb/README_USB.md`](usb/README_USB.md).

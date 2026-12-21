# Portable White (USB stick)

All of White on a USB stick: plug it into any 64-bit Windows 10/11, open **White.bat** and that's
it. Nothing is installed on the computer.

## Build it

On any machine with Python and internet (from the root of the repository):

```bash
python apps/desktop/usb/prepare_usb.py --app apps/desktop --output /tmp/white-usb
```

Unzip `White-USB.zip` onto the stick.

## First time

1. Put your server's address in `data/desktop.ini` (it is created from the example).
2. Open `White.bat`. It asks for:
   - White's **token** (the `WHITE_TOKEN` of your `.env`; you see it as you paste it);
   - a **White password** (at least 10 characters, twice, hidden).
3. The token is stored **encrypted** in `data/token.encrypted` with that password. If you lose the
   stick, it is useless without it. If you forget the password, delete that file and start over.

## Every time

Open `White.bat`, type the password and the orb appears. Same as on your own PC: voice, small
window, workshop, one window per monitor.

## At home and away

- **At home** (or with Tailscale or another VPN): it goes straight to `url` of `data/desktop.ini`.
- **Away**: if `url` doesn't answer, it uses `url_outside` (your server behind **Cloudflare
  Access**). The browser opens so that you can sign in. You have to create that Access
  application yourself; without it, it doesn't connect from outside.

## What is in it

- `python/`: the official embeddable Python from python.org, with what it needs inside.
- `app/`: White's desktop app.
- `cloudflared.exe`: for Cloudflare Access away from home.
- `data/`: settings, encrypted token and, the first time it listens, the speech model (about 480 MB).

The computer needs Microsoft's WebView2 (included in Windows 11 and almost every Windows 10).

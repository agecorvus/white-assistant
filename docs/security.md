# Security

White can control machines in your home. These protections are part of the design; keep them when you change the code.

## Network

- Do not expose any port to the internet. Use your LAN or a VPN such as Tailscale.
- The whole API needs a bearer token; `/health` is the only exception. Tokens are compared in constant time and rejected requests are logged.
- Containers run read-only, without Linux capabilities and with `no-new-privileges`.

## Confirmation

- Actions that change something wait for your "yes" or the Confirm button. Irreversible ones say so.
- In the panel you can disable a tool, force confirmation on it, or switch to read-only mode.
- With `TRIAL_FIRST_TIME=yes`, a new action is a dry run the first time.
- Protected source files need a second confirmation before White edits them, and editing never deploys by itself.

## Family profiles

`FAMILY=name:token` creates a restricted user: conversation, queries and home tools only. It cannot confirm or undo.

## Secrets

- Keep them in `.env` (permissions 600) or in White's encrypted strongbox (AES-256-GCM). Never commit them.
- Add them with `scripts/setup/strongbox.sh`. No tool returns a secret, and known values are masked in replies and logs.
- White has its own strongbox. Do not connect your password manager to it.

## Untrusted text

Web pages, emails and documents can contain instructions aimed at the model. White flags them, but the real protection is that delicate actions need your confirmation.

## Screen and camera

While White looks at the screen, an indicator is always visible, you can pause at once, it pauses on password and banking windows, and captures are not saved. The camera starts switched off and keeps only the latest frame in memory.

Before publishing your own copy, run `scripts/maintenance/scan_secrets.sh`.

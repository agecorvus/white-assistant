# Using White on your phone

1. Connect the phone to the same LAN or VPN as the server.
2. Open the panel in the browser and enter your token.
3. Choose "Add to Home screen" to install it as an app.

## Microphone

Browsers only allow the microphone over HTTPS. One simple way is `tailscale serve` in front of the panel. While White is speaking, the phone's microphone is paused.

## Family panel

Port 8701 serves a read-only instance for people who should look but not control.

## Telegram

You can also talk to White through your own Telegram bot. Configure it with `scripts/setup/telegram_config.sh token` and then `scripts/setup/telegram_config.sh chat <id>`. White only answers that chat.

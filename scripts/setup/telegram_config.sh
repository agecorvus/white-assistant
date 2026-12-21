#!/usr/bin/env bash
# Saves the Telegram bot token (and the chat id) in the .env without showing them on screen.
# Usage:  sudo bash scripts/setup/telegram_config.sh token            (paste the token when asked)
#         sudo bash scripts/setup/telegram_config.sh chat 123456789
set -euo pipefail
cd "$(dirname "$0")/../.."
case "${1:?Usage: telegram_config.sh token | chat <id>}" in
  token) name=TELEGRAM_TOKEN; read -rsp "Paste the bot token and press Enter: " value; echo ;;
  chat)  name=TELEGRAM_CHAT_ID; value="${2:?The chat id is missing}" ;;
  *) echo "Use \"token\" or \"chat\"." >&2; exit 2 ;;
esac
[[ "$value" =~ ^[A-Za-z0-9:_-]+$ ]] || { echo "That value is not valid." >&2; exit 1; }
if grep -q "^$name=" .env; then sed -i "s|^$name=.*|$name=$value|" .env; else echo "$name=$value" >> .env; fi
chmod 600 .env
echo "$name saved. Apply it with: sudo docker compose up -d --force-recreate"

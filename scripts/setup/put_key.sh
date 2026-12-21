#!/usr/bin/env bash
# Saves an API key in White's .env without showing it on screen, in the shell history or in "ps".
#
# Usage (on the server, from the repository folder):
#   sudo bash scripts/setup/put_key.sh                      # Claude (ANTHROPIC_API_KEY)
#   sudo bash scripts/setup/put_key.sh GEMINI_API_KEY
#   sudo bash scripts/setup/put_key.sh OPENAI_API_KEY
#   sudo bash scripts/setup/put_key.sh ELEVENLABS_API_KEY   # optional voice
#
# It asks for the key with hidden typing, checks that it looks right, writes it to its line of the
# .env (owner kept, permissions 600) and only reports how many characters it has.
# White reads it the next time it restarts.
set -euo pipefail

variable="${1:-ANTHROPIC_API_KEY}"
case "$variable" in
  ANTHROPIC_API_KEY) prefix="sk-ant-" ;;
  OPENAI_API_KEY)    prefix="sk-" ;;
  GEMINI_API_KEY|ELEVENLABS_API_KEY) prefix="" ;;
  *) echo "Only ANTHROPIC_API_KEY, GEMINI_API_KEY, OPENAI_API_KEY or ELEVENLABS_API_KEY." >&2; exit 2 ;;
esac

env_file="$(cd "$(dirname "$0")/../.." && pwd)/.env"
[[ -f "$env_file" ]] || { echo "Cannot find $env_file" >&2; exit 1; }

read -rsp "Paste the key for $variable and press Enter (it will not be shown): " key
echo
key="$(printf '%s' "$key" | tr -d '[:space:]')"
[[ -n "$key" ]] || { echo "Nothing was pasted. The .env is unchanged." >&2; exit 1; }
if [[ -n "$prefix" && "$key" != "$prefix"* ]]; then
  echo "That does not start with \"$prefix\", so it does not look like a $variable. The .env is unchanged." >&2
  exit 1
fi

# The key goes in through standard input, not as an argument (arguments are visible in "ps").
printf '%s' "$key" | python3 -c '
import re, sys
path, variable = sys.argv[1], sys.argv[2]
line = f"{variable}={sys.stdin.read()}"
text = open(path, encoding="utf-8").read()
if re.search(rf"(?m)^{variable}=", text):
    text = re.sub(rf"(?m)^{variable}=.*$", lambda _m: line, text)
else:
    text = text.rstrip("\n") + "\n" + line + "\n"
with open(path, "w", encoding="utf-8") as f:   # same file: keeps owner and permissions
    f.write(text)
' "$env_file" "$variable"
unset key

chmod 600 "$env_file"
echo "Saved in $env_file ($(awk -F= -v v="$variable" '$1==v{print length($2)}' "$env_file") characters)."
echo "White will use it after restarting: sudo docker compose up -d --force-recreate"

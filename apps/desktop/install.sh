#!/usr/bin/env bash
# Installs White on the desktop (Fedora, Debian/Ubuntu), for the current user.
# Windows use the system's WebKitGTK; the token goes to the Secret Service (GNOME Keyring/KWallet).
# Run it again to update: it keeps the ini file and the token.
set -euo pipefail
source_dir="$(cd "$(dirname "$0")" && pwd)"
base="${XDG_DATA_HOME:-$HOME/.local/share}/white"
conf="${XDG_CONFIG_HOME:-$HOME/.config}/white"
app="$base/app"; venv="$base/venv"

echo "== System packages (asks for your sudo password)"
if command -v dnf >/dev/null; then
  sudo dnf install -y python3 python3-gobject webkit2gtk4.1 gtk3 portaudio speech-dispatcher
elif command -v apt-get >/dev/null; then
  sudo apt-get install -y python3 python3-venv python3-gi gir1.2-webkit2-4.1 libportaudio2 speech-dispatcher
fi

echo "== Copy the app"
mkdir -p "$app" "$conf"
cp "$source_dir"/*.py "$source_dir/requirements.txt" "$app/"
cp -r "$source_dir/web" "$app/"

echo "== Environment (uses the system's GObject)"
[ -x "$venv/bin/python" ] || python3 -m venv --system-site-packages "$venv"
"$venv/bin/pip" install --quiet --upgrade pip
"$venv/bin/pip" install --quiet -r "$app/requirements.txt" || {
  echo "The ear failed to install; installing the minimum."; "$venv/bin/pip" install --quiet pywebview keyring; }

echo "== Settings"
if [ ! -f "$conf/desktop.ini" ]; then
  cp "$source_dir/desktop.ini.example" "$conf/desktop.ini"
  sed -i 's/^calculator = cmd:calc.exe/calculator = cmd:gnome-calculator/; s/^notepad = cmd:notepad.exe/editor = cmd:gnome-text-editor/' "$conf/desktop.ini"
  echo "Created $conf/desktop.ini. Set the address of your server (url) and your name in it."
  read -r -p "Edit it now and press Enter to go on. " _
fi

echo "== Token"
"$venv/bin/python" -c "import sys; sys.path.insert(0, '$app'); import credential; sys.exit(0 if credential.read() else 1)" \
  || "$venv/bin/python" "$app/white_desktop.py" --save-token

echo "== Check"
"$venv/bin/python" "$app/white_desktop.py" --try-out || true

echo "== Start with the session"
mkdir -p "$HOME/.config/autostart" "$HOME/.local/share/applications"
for d in "$HOME/.config/autostart" "$HOME/.local/share/applications"; do
  cat > "$d/white.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=White
Comment=White on the desktop
Exec=env GDK_BACKEND=x11 "$venv/bin/python" "$app/white_desktop.py"
Icon=utilities-terminal
X-GNOME-Autostart-enabled=true
DESK
done
echo "Ready. Start it now with: env GDK_BACKEND=x11 \"$venv/bin/python\" \"$app/white_desktop.py\" &"

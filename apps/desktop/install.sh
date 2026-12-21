#!/usr/bin/env bash
# Instala White en el escritorio (Fedora, Debian/Ubuntu), para el usuario actual.
# Ventanas con WebKitGTK del sistema; el token, en el Secret Service (GNOME Keyring/KWallet).
# Se puede repetir para actualizar: conserva el ini y el token.
set -euo pipefail
origen="$(cd "$(dirname "$0")" && pwd)"
base="${XDG_DATA_HOME:-$HOME/.local/share}/white"
conf="${XDG_CONFIG_HOME:-$HOME/.config}/white"
app="$base/app"; venv="$base/venv"

echo "== Paquetes del sistema (pide la contraseña de sudo)"
if command -v dnf >/dev/null; then
  sudo dnf install -y python3 python3-gobject webkit2gtk4.1 gtk3 portaudio speech-dispatcher
elif command -v apt-get >/dev/null; then
  sudo apt-get install -y python3 python3-venv python3-gi gir1.2-webkit2-4.1 libportaudio2 speech-dispatcher
fi

echo "== Copiar la app"
mkdir -p "$app" "$conf"
cp "$origen"/*.py "$origin/requirements.txt" "$app/"
cp -r "$origin/web" "$app/"

echo "== Entorno (usa el GObject del sistema)"
[ -x "$venv/bin/python" ] || python3 -m venv --system-site-packages "$venv"
"$venv/bin/pip" install --quiet --upgrade pip
"$venv/bin/pip" install --quiet -r "$app/requirements.txt" || {
  echo "Falló algo del oído; instalo lo mínimo."; "$venv/bin/pip" install --quiet pywebview keyring; }

echo "== Configuración"
[ -f "$conf/desktop.ini" ] || { cp "$origin/desktop.ini.example" "$conf/desktop.ini"; sed -i 's/^calculadora = cmd:calc.exe/calculator = cmd:gnome-calculator/; s/^bloc de notas = cmd:notepad.exe/editor = cmd:gnome-text-editor/' "$conf/desktop.ini"; }

echo "== Token"
"$venv/bin/python" -c "import sys; sys.path.insert(0, '$app'); import credencial; sys.exit(0 if credencial.leer() else 1)" \
  || "$venv/bin/python" "$app/white_desktop.py" --guardar-token

echo "== Comprobar"
"$venv/bin/python" "$app/white_desktop.py" --probar || true

echo "== Arranque con la sesión"
mkdir -p "$HOME/.config/autostart" "$HOME/.local/share/applications"
for d in "$HOME/.config/autostart" "$HOME/.local/share/applications"; do
  cat > "$d/white.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=White
Comment=White en el escritorio
Exec=env GDK_BACKEND=x11 "$venv/bin/python" "$app/white_desktop.py"
Icon=utilities-terminal
X-GNOME-Autostart-enabled=true
DESK
done
echo "Listo. Arráncalo ya con: env GDK_BACKEND=x11 \"$venv/bin/python\" \"$app/white_desktop.py\" &"

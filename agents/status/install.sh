#!/bin/sh
# Instala el agente de estado (Debian o Fedora; ejecutar como root).
#   sudo sh install.sh pihole "pihole-FTL,tailscaled,my-service"
#   sudo sh install.sh minipc "bot-trading"
#   sudo sh install.sh PC "" --pc     # PC con Fedora: además apagar, reiniciar y elegir sistema
#   sudo sh install.sh pihole "pihole-FTL" --admin   # además: White instala paquetes y reinicia servicios
#   (se pueden juntar: ... --pc --admin)
# Es idempotente: se puede repetir para actualizar el script sin perder la configuración.
set -eu

EQUIPO="${1:?Uso: install.sh <equipo> [servicios] [--pc] [--admin]}"
SERVICIOS="${2:-}"
PC=""
ADMIN=""
for opcion in "${3:-}" "${4:-}"; do
  case "$opcion" in
    --pc) PC="--pc" ;;
    --admin) ADMIN="--admin" ;;
  esac
done
DIR="$(cd "$(dirname "$0")" && pwd)"

if ! command -v python3 >/dev/null; then
  if command -v dnf >/dev/null; then echo "Falta python3 (dnf install python3)"
  else echo "Falta python3 (apt install python3-minimal)"; fi
  exit 1
fi

install -d -m 755 /opt/white-agent
install -m 644 "$DIR/status_agent.py" /opt/white-agent/status_agent.py
# Carpeta donde los bots pueden dejar su JSON de estado (escribible por root y el grupo adm).
install -d -m 775 -g adm /var/lib/white-agent /var/lib/white-agent/extra

if [ ! -f /etc/white-agent.env ]; then
  install -m 600 "$DIR/agent.env.example" /etc/white-agent.env
  sed -i "s/^EQUIPO=.*/EQUIPO=$EQUIPO/; s/^SERVICIOS=.*/SERVICIOS=$SERVICIOS/" /etc/white-agent.env
  echo "Creado /etc/white-agent.env: falta poner AGENT_TOKEN (nano /etc/white-agent.env)."
else
  echo "/etc/white-agent.env ya existe: no lo toco."
fi

install -m 644 "$DIR/white-agent.service" /etc/systemd/system/white-agent.service

if [ "$PC" = "--pc" ]; then
  # Lo único con privilegios: polkit deja al agente turn_off/restart/suspender y
  # arrancar white-choose-boot@windows|fedora (que hace grub2-reboot como root).
  command -v grub2-reboot >/dev/null || { echo "No encuentro grub2-reboot: ¿es Fedora con GRUB?"; exit 1; }
  install -m 755 "$DIR/pc/choose_boot.sh" /opt/white-agent/choose_boot.sh
  install -m 644 "$DIR/pc/white-choose-boot@.service" "/etc/systemd/system/white-choose-boot@.service"
  install -d -m 755 /etc/polkit-1/rules.d
  install -m 644 "$DIR/pc/50-white-agent.rules" /etc/polkit-1/rules.d/50-white-agent.rules
  # grub2-reboot solo vale con GRUB_DEFAULT=saved (lo normal en Fedora).
  if [ -f /etc/default/grub ] && ! grep -q '^GRUB_DEFAULT=saved' /etc/default/grub; then
    echo "AVISO: /etc/default/grub no tiene GRUB_DEFAULT=saved; el cambio a Windows no funcionará."
  fi
  if ! grep -q 'turn_off_machine' /etc/white-agent.env; then
    echo "Para activarlas, añade a ACCIONES de /etc/white-agent.env:"
    echo "  turn_off_machine,restart_machine,suspend_machine,change_system"
  fi
  echo "Parte del PC instalada. Prueba: «prueba a reiniciar el PC en Windows» en White."
fi

if [ "$ADMIN" = "--admin" ]; then
  # PackageKit para instalar sin que el agente sea root, y la regla de polkit que se lo deja.
  if ! command -v pkcon >/dev/null; then
    if command -v apt-get >/dev/null; then apt-get install -y packagekit packagekit-tools
    elif command -v dnf >/dev/null; then dnf install -y PackageKit
    fi
  fi
  install -d -m 755 /etc/polkit-1/rules.d
  install -m 644 "$DIR/admin/52-white-agent-admin.rules" /etc/polkit-1/rules.d/52-white-agent-admin.rules
  if ! grep -q 'install_package' /etc/white-agent.env; then
    echo "Para activarlas, añade a ACCIONES de /etc/white-agent.env:"
    echo "  search_package,install_package,uninstall_package,restart_service"
  fi
  echo "Administración instalada. Prueba: «White, ¿está instalado htop en el pihole?»"
fi
systemctl daemon-reload

if grep -q '^AGENT_TOKEN=.\+' /etc/white-agent.env; then
  systemctl enable --now white-agent.service
  systemctl restart white-agent.service
  sleep 3
  systemctl --no-pager --lines=5 status white-agent.service || true
else
  echo "Cuando pongas el token: systemctl enable --now white-agente"
fi

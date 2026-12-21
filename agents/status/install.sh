#!/bin/sh
# Installs the status agent (Debian or Fedora; run as root).
#   sudo sh install.sh pihole "pihole-FTL,tailscaled,my-service"
#   sudo sh install.sh minipc "my-bot"
#   sudo sh install.sh PC "" --pc     # PC with Fedora: also turn off, restart and choose the system
#   sudo sh install.sh pihole "pihole-FTL" --admin   # also: White installs packages and restarts services
#   (they can be combined: ... --pc --admin)
# Idempotent: run it again to update the agent without losing the configuration.
set -eu

MACHINE="${1:?Usage: install.sh <machine> [services] [--pc] [--admin]}"
SERVICES="${2:-}"
PC=""
ADMIN=""
for option in "${3:-}" "${4:-}"; do
  case "$option" in
    --pc) PC="--pc" ;;
    --admin) ADMIN="--admin" ;;
  esac
done
DIR="$(cd "$(dirname "$0")" && pwd)"

if ! command -v python3 >/dev/null; then
  if command -v dnf >/dev/null; then echo "python3 is missing (dnf install python3)"
  else echo "python3 is missing (apt install python3-minimal)"; fi
  exit 1
fi

install -d -m 755 /opt/white-agent /opt/white-agent/white_agent
install -m 644 "$DIR/status_agent.py" /opt/white-agent/status_agent.py
install -m 644 "$DIR"/white_agent/*.py /opt/white-agent/white_agent/
# Folder where other programs can leave a JSON file with their status (writable by root and group adm).
install -d -m 775 -g adm /var/lib/white-agent /var/lib/white-agent/extra

if [ ! -f /etc/white-agent.env ]; then
  install -m 600 "$DIR/agent.env.example" /etc/white-agent.env
  sed -i "s/^MACHINE=.*/MACHINE=$MACHINE/; s/^SERVICES=.*/SERVICES=$SERVICES/" /etc/white-agent.env
  echo "Created /etc/white-agent.env: AGENT_TOKEN and WHITE_URL are still missing (nano /etc/white-agent.env)."
else
  echo "/etc/white-agent.env already exists: leaving it alone."
fi

install -m 644 "$DIR/white-agent.service" /etc/systemd/system/white-agent.service

if [ "$PC" = "--pc" ]; then
  # The only privileged part: polkit lets the agent turn off/restart/suspend and
  # start white-choose-boot@windows|fedora (which runs grub2-reboot as root).
  command -v grub2-reboot >/dev/null || { echo "I can't find grub2-reboot: is this Fedora with GRUB?"; exit 1; }
  install -m 755 "$DIR/pc/choose_boot.sh" /opt/white-agent/choose_boot.sh
  install -m 644 "$DIR/pc/white-choose-boot@.service" "/etc/systemd/system/white-choose-boot@.service"
  install -d -m 755 /etc/polkit-1/rules.d
  install -m 644 "$DIR/pc/50-white-agent.rules" /etc/polkit-1/rules.d/50-white-agent.rules
  # grub2-reboot only works with GRUB_DEFAULT=saved (the default on Fedora).
  if [ -f /etc/default/grub ] && ! grep -q '^GRUB_DEFAULT=saved' /etc/default/grub; then
    echo "WARNING: /etc/default/grub does not have GRUB_DEFAULT=saved; switching to Windows will not work."
  fi
  if ! grep -q '^ACTIONS=.*turn_off_machine' /etc/white-agent.env; then
    echo "To enable them, add to ACTIONS in /etc/white-agent.env:"
    echo "  turn_off_machine,restart_machine,suspend_machine,change_system"
  fi
  echo "PC part installed. Try it: \"try restarting the PC in Windows\" in White."
fi

if [ "$ADMIN" = "--admin" ]; then
  # PackageKit, to install without the agent being root, and the polkit rule that allows it.
  if ! command -v pkcon >/dev/null; then
    if command -v apt-get >/dev/null; then apt-get install -y packagekit packagekit-tools
    elif command -v dnf >/dev/null; then dnf install -y PackageKit
    fi
  fi
  install -d -m 755 /etc/polkit-1/rules.d
  install -m 644 "$DIR/admin/52-white-agent-admin.rules" /etc/polkit-1/rules.d/52-white-agent-admin.rules
  if ! grep -q '^ACTIONS=.*install_package' /etc/white-agent.env; then
    echo "To enable them, add to ACTIONS in /etc/white-agent.env:"
    echo "  search_package,install_package,uninstall_package,restart_service"
  fi
  echo "Administration installed. Try it: \"White, is htop installed on the $MACHINE?\""
fi
systemctl daemon-reload

if grep -q '^AGENT_TOKEN=.\+' /etc/white-agent.env; then
  systemctl enable --now white-agent.service
  systemctl restart white-agent.service
  sleep 3
  systemctl --no-pager --lines=5 status white-agent.service || true
else
  echo "Once you have set the token: systemctl enable --now white-agent"
fi

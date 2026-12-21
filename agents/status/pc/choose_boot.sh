#!/bin/sh
# Chooses the system of the PC's NEXT boot (Fedora/Windows dual boot).
# Started as root by the unit white-choose-boot@<system>.service, which the
# (unprivileged) agent can only start with those two names (polkit).
# It only changes GRUB's next_entry variable: it lasts one boot and then goes
# back to the usual one (Fedora). Needs GRUB_DEFAULT=saved (the default on Fedora).
set -eu

SYSTEM="${1:-}"
CONF=/etc/white-agent.env

case "$SYSTEM" in
  fedora)
    grub2-editenv - unset next_entry
    echo "Next boot: the usual one (Fedora)."
    exit 0
    ;;
  windows) ;;
  *) echo "Invalid system: \"$SYSTEM\" (windows or fedora)" >&2; exit 2 ;;
esac

# The entry can be set in the configuration; otherwise it is looked up in grub.cfg.
ENTRY="$(sed -n 's/^INPUT_WINDOWS=//p' "$CONF" 2>/dev/null | tr -d "\"'" | head -n1)"
if [ -z "$ENTRY" ]; then
  for CFG in /boot/grub2/grub.cfg /boot/efi/EFI/fedora/grub.cfg; do
    [ -f "$CFG" ] || continue
    ENTRY="$(grep -o "^menuentry '[^']*Windows[^']*'" "$CFG" | head -n1 | sed "s/^menuentry '//; s/'\$//")"
    [ -n "$ENTRY" ] && break
  done
fi
if [ -z "$ENTRY" ]; then
  echo "I can't find the Windows entry in GRUB. Set INPUT_WINDOWS= in $CONF" >&2
  exit 1
fi
grub2-reboot "$ENTRY"
echo "Next boot: $ENTRY."

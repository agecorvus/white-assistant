#!/bin/sh
# Elige el sistema del SIGUIENTE arranque del PC (dual boot Fedora/Windows).
# Lo lanza como root la unidad white-choose-boot@<sistema>.service, que el
# agente (sin privilegios) solo puede arrancar con esos dos nombres (polkit).
# Solo cambia la variable next_entry de GRUB: vale para un arranque y luego
# vuelve al de siempre (Fedora). Necesita GRUB_DEFAULT=saved (lo normal en Fedora).
set -eu

SO="${1:-}"
CONF=/etc/white-agent.env

case "$SO" in
  fedora)
    grub2-editenv - unset next_entry
    echo "Siguiente arranque: el de siempre (Fedora)."
    exit 0
    ;;
  windows) ;;
  *) echo "Sistema no válido: «$SO» (windows o fedora)" >&2; exit 2 ;;
esac

# La entrada se puede fijar en la configuración; si no, se busca en grub.cfg.
ENTRADA="$(sed -n 's/^INPUT_WINDOWS=//p' "$CONF" 2>/dev/null | tr -d "\"'" | head -n1)"
if [ -z "$ENTRADA" ]; then
  for CFG in /boot/grub2/grub.cfg /boot/efi/EFI/fedora/grub.cfg; do
    [ -f "$CFG" ] || continue
    ENTRADA="$(grep -o "^menuentry '[^']*Windows[^']*'" "$CFG" | head -n1 | sed "s/^menuentry '//; s/'\$//")"
    [ -n "$ENTRADA" ] && break
  done
fi
if [ -z "$ENTRADA" ]; then
  echo "No encuentro la entrada de Windows en GRUB. Ponla en INPUT_WINDOWS= de $CONF" >&2
  exit 1
fi
grub2-reboot "$ENTRADA"
echo "Siguiente arranque: $ENTRADA."

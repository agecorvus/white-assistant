# Vigía de pantalla: White mira tu pantalla

White mira la **ventana activa** del PC para avisarte de errores de programación y fallos
de ciberseguridad mientras trabajas (Laboratorio White §11). Para pararlo:

- Por voz o chat: «deja de mirar mi pantalla», «no mires mi pantalla» (o «modo privado»).
- **Ctrl+Alt+P** en Windows, o un clic en el indicador de arriba a la derecha.
- Panel → tarjeta «Pantalla» → «Dejar de mirar».

Volver a mirar solo se puede desde White («mira mi pantalla» o el panel): el PC puede
parar, pero no encender.

## Qué se protege

- **Indicador siempre visible** mientras mira: «● White mira» (cian), «❚❚ privado» (ámbar),
  «○ White no mira» (gris).
- **Ventanas privadas**: gestores de contraseñas, banca, pagos, inicios de sesión, UAC y la
  pantalla bloqueada. Ahí ni siquiera captura. Si no puede saber qué ventana es (algunos
  escritorios Wayland), tampoco captura.
- La captura viaja **solo por la LAN** al TrueNAS, que lee el texto con Tesseract y lo tira.
  Nada se guarda en disco ni en el registro: solo en memoria, y se olvida a los 10 minutos o
  al dejar de mirar. Contraseñas, tokens y claves se tapan con *** antes de nada.
- **Sin gastar IA**: los avisos salen de reglas locales. La IA solo entra si se lo pides
  («explícame lo de mi pantalla»), y cuenta en el gasto como cualquier pregunta.

## Instalar en Windows 11

1. Python 3 de python.org (marca «Add to PATH»). No hace falta nada más.
2. Copia esta carpeta (`agents/screen`) al PC, por ejemplo a `C:\White\pantalla`.
3. En el panel: Red y agentes → PC → **Token** (token propio del equipo). Copia
   `watcher.env.example` a `watcher.env` y pon el token en `AGENT_TOKEN`.
4. Prueba sin enviar nada: `python screen_watcher.py --config watcher.env --probar`.
5. Doble clic en `begin_watcher.bat`. Para que arranque con Windows: Win+R →
   `shell:startup` → acceso directo a `begin_watcher.bat`.

## Instalar en Fedora

```bash
sudo dnf install python3-tkinter xdotool
```

Con KDE en Wayland hace falta `kdotool` (para saber la ventana) y `spectacle` (ya viene).
GNOME en Wayland no deja saber la ventana activa: el vigía se queda en «no sé qué ventana
es» y no captura. Atajo para parar: crea uno en el escritorio que ejecute
`python3 screen_watcher.py --config watcher.env --parar`.

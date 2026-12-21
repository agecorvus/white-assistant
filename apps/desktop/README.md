# White en el escritorio

White en un **cuadrado pequeño siempre encima** con la bola. Al encender el PC te saluda
(«Hola, soy White. Buenos días, Sam, ¿qué tal estás?»), le hablas y contesta en voz alta.
«Oye White, abre el taller 3D» lo abre **en el otro monitor**, en una ventana propia (nunca
una pestaña del navegador).

## Instalar

1. En el panel de White: **Ajustes → Instalar en el PC → Descargar la app de escritorio**.
2. Descomprime el zip.
3. **Windows 11:** doble clic en `instalar.bat`. **Linux (Fedora, Debian/Ubuntu):** `bash install.sh`.
4. Te pide el **token** una vez (el mismo del panel). Se guarda en el almacén de credenciales del
   sistema (Administrador de credenciales de Windows / GNOME Keyring), nunca en un fichero.

El instalador pone Python si falta (winget, solo para tu usuario), crea su entorno, comprueba
que llega al cerebro, deja White en el arranque de sesión y lo arranca. Para actualizar, vuelve
a descargar y ejecutar el instalador: conserva la configuración y el token.

## Qué se le puede decir

| Dices | Hace |
|---|---|
| «White» | «¿Sí?» y escucha (10 s sin tener que repetir «White» después de que hable) |
| «Oye White, abre el taller 3D» | Ventana del taller en el monitor libre |
| «Enséñame las tareas / los recordatorios / la red / el registro» | Ventana del panel en esa sección |
| «Amplíalo», «pantalla completa», «quítalo de en medio», «ciérralo» | Sobre la última ventana |
| «Llévalo al otro monitor» | La pasa al otro monitor |
| «Ábreme la calculadora» | Las apps de `desktop.ini` (lista blanca) |
| Cualquier otra cosa | Va al cerebro como en el panel |

Sin micrófono (o con 🎙 apagado), **pulsa cualquier tecla** sobre la bola y escribe.

## Configuración

`%APPDATA%\White\desktop.ini` (Windows) o `~/.config/white/desktop.ini` (Linux).
Ver `desktop.ini.example`: dirección del cerebro, tu nombre, micrófono, modelo de Whisper,
monitor del taller y las apps que puede abrir.

Comprobar sin abrir nada: `python white_desktop.py --probar`.

## Privacidad

- La voz se convierte en texto **en el PC** (faster-whisper); el audio no sale.
- Solo escucha órdenes que empiezan por «White» (o justo después de que él hable).
- El token no llega a las ventanas: lo añade un proxy local en 127.0.0.1 que además exige una
  cookie de sesión aleatoria y comprueba la cabecera Host (ninguna otra web puede usarlo).

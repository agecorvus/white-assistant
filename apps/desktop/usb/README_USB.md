# White portátil (USB)

White entero en un USB: se enchufa en cualquier Windows 10/11 de 64 bits, se abre
**White.bat** y ya. No instala nada en el ordenador.

## Primera vez

1. Copia la carpeta `White` al USB (o descomprime ahí `White-USB.zip`).
2. Abre `White.bat`. Te pide:
   - el **token** de White (Ajustes del panel; se ve al pegarlo);
   - una **contraseña de White** (mínimo 10 caracteres, dos veces, no se ve).
3. El token se guarda **cifrado** en `data/token.encrypted` con esa contraseña. Si pierdes
   el USB, sin la contraseña no sirve. Si olvidas la contraseña: borra ese fichero y repite.

## Cada vez

Abre `White.bat`, escribe la contraseña y sale la bola. Igual que en tu PC: voz, mini,
taller, ventanas por monitor.

## En casa y fuera de casa

- **En casa** (o con Tailscale): va directo a `url` de `data/desktop.ini`.
- **Fuera**: si `url` no responde, usa `url_outside` (el 8700 por **Cloudflare Access**). Se abre
  el navegador para entrar y **tocas tu llave de seguridad**. Falta configurarlo en Cloudflare
  (se hace contigo); hasta entonces, fuera de casa no conecta.

## Qué lleva

- `python/`: Python oficial portátil de python.org con lo necesario dentro.
- `app/`: la app de escritorio de White.
- `cloudflared.exe`: para Cloudflare Access fuera de casa.
- `datos/`: configuración, token cifrado y, la primera vez que oyes, el modelo de voz (unos 480 MB).

El ordenador necesita el WebView2 de Microsoft (viene con Windows 11 y casi todos los Windows 10).

# Desktop app

The desktop app in `apps/desktop` opens White in its own window on your computer. Installation, options and shortcuts are in [its README](../apps/desktop/README.md).

## Portable USB stick

```bash
python apps/desktop/usb/prepare_usb.py --app apps/desktop --output /tmp/white-usb
```

The token on the stick is encrypted with a password you choose. Copy the output folder to the USB stick.

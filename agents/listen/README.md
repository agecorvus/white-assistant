# Escucha mínima (White apagado)

Con White apagado solo corre esto: oye el micrófono y espera la palabra **«White»** (openWakeWord). «Enciéndete» / «White, enciéndete» queda solo como respaldo mientras no exista el modelo «White»; mientras tanto también sirve el pulsador (`--ya`) o el texto.
Arranca en **simulación** (no toca el cerebro) hasta que se pase `--real`.

```bash
echo "White" | python3 wake_listener.py --texto          # simulación
python3 wake_listener.py --config listen.env --real --ya            # pulsador real
```

`listen.env` (permisos 600, fuera del repo): `LISTEN_URL`, `LISTEN_TOKEN`,
`LISTEN_MODEL` (modelo openWakeWord; «White» puede requerir entrenarlo).
Más en [docs/states.md](../../docs/states.md).

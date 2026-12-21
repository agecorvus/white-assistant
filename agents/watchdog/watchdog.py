#!/usr/bin/env python3
"""Vigilante de White (robustez, sección 9 bis del encargo v5).

«Un comprobador de salud que avisa si el propio White, el panel, la voz o el
agente de algún equipo han dejado de responder, y reinicia lo que pueda con
seguridad.»

Vive FUERA del cerebro (si White se cae, White no puede avisar de sí mismo).
Pensado para la tarea de cron del TrueNAS cada 5 minutos, como root:

    python3 /opt/white/agents/vigilante/vigilante.py --config vigilante.env

Cada pasada:
1. Pide `/salud` a cada servicio (cerebro 8700, consulta 8701 —que sirve el
   panel de solo consulta—, y la voz cuando exista) y mira el estado de su
   contenedor con `docker inspect`.
2. Guarda el estado en `vigilante.json` (en la carpeta de datos de White):
   el cerebro lo lee y lo convierte en avisos («la consulta no responde»,
   «el cerebro estuvo caído de 03:10 a 03:25», «el vigilante no comprueba»).
3. Cada cambio (caído / recuperado / reiniciado) se apunta también en la
   bóveda, `80-White/Vigilante.md`: se ve en Obsidian aunque White esté caído.
4. Solo si `REINICIAR=si`: tras `FALLOS_REINICIO` fallos seguidos, reinicia
   ese contenedor con `docker restart` (no lo crea, no lo para, no toca
   imágenes), como mucho `MAX_REINICIOS_HORA` veces por hora entre todos.
   Por defecto `REINICIAR=no`: solo avisa.

Los agentes de los equipos ya los vigila el cerebro (aviso «Sin noticias del
agente» si uno calla más de 10 minutos); aquí no se repite.

Solo biblioteca estándar.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

VERSION = 1

# servicio = (url de salud, contenedor). La voz se añade cuando exista (fase 6).
SERVICES_DEFAULT = {
    "brain": ("http://192.168.1.10:8700/health", "white-brain"),
    "query": ("http://192.168.1.10:8701/health", "white-query"),
}
NAMES = {"brain": "el cerebro de White", "query": "el panel de consulta", "voice": "la voz"}


def read_config(path: str | None) -> dict:
    """Fichero KEY=valor (como el .env). Las variables de entorno mandan."""
    values: dict[str, str] = {}
    if path and Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                values[k.strip()] = v.strip()
    values.update({k: v for k, v in os.environ.items() if k.startswith("WATCHDOG_") or k in (
        "SERVICES", "STATUS", "NOTE_VAULT", "RESTART", "FAILURES_RESTART", "MAX_RESTARTS_HOUR")})
    services = dict(SERVICES_DEFAULT)
    # SERVICIOS=nombre|url|contenedor,nombre|url|contenedor (sustituye a los de por defecto)
    if values.get("SERVICES"):
        services = {}
        for chunk in values["SERVICES"].split(","):
            portions = [p.strip() for p in chunk.split("|")]
            if len(portions) >= 2 and portions[0]:
                services[portions[0]] = (portions[1], portions[2] if len(portions) > 2 else "")
    return {
        "services": services,
        "status": values.get("STATUS", "/srv/white/data/watchdog.json"),
        "note": values.get("NOTE_VAULT", "/srv/vault/80-White/Watchdog.md"),
        "restart": values.get("RESTART", "no").lower() in ("yes", "sí", "1", "true"),
        "failures_restart": int(values.get("FAILURES_RESTART", "3") or 3),
        "max_restarts_hour": int(values.get("MAX_RESTARTS_HOUR", "2") or 2),
    }


# ---------- comprobaciones (se sustituyen en las pruebas) ----------

def ask_health(url: str, timeout: float = 5.0) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - URL de la LAN, de la config
            if r.status != 200:
                return False, f"HTTP {r.status}"
            data = json.loads(r.read(2000) or b"{}")
            return (True, "") if data.get("ok") else (False, "responde sin «ok»")
    except Exception as exc:  # noqa: BLE001 - cualquier fallo es «no responde»
        return False, f"{type(exc).__name__}: {exc}"[:200]


def status_container(name: str) -> str:
    """running / exited / restarting / unhealthy... o «desconocido»."""
    if not name:
        return ""
    try:
        r = subprocess.run(["docker", "inspect", "-f", "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}",
                            name], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if r.returncode != 0:
        return "no existe"
    status, _, health = r.stdout.strip().partition(" ")
    return "unhealthy" if health.strip() == "unhealthy" else status


def restart_container(name: str) -> tuple[bool, str]:
    try:
        r = subprocess.run(["docker", "restart", "-t", "20", name], capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[:200]


# ---------- una pasada ----------

def _hour(iso: str) -> str:
    return iso[11:16] if iso else "?"


def sweep(cfg: dict, status: dict, now: datetime, health=ask_health, container=status_container,
           restart=restart_container) -> tuple[dict, list[str]]:
    """Comprueba todo y devuelve (estado nuevo, líneas para la bóveda)."""
    now_iso = now.isoformat(timespec="seconds")
    earlier = status.get("services", {})
    hour_back = (now - timedelta(hours=1)).isoformat(timespec="seconds")
    restarts = [r for r in status.get("restarts", []) if r.get("ts", "") >= hour_back]
    outages = [c for c in status.get("outages", [])
              if c.get("until", "") >= (now - timedelta(days=7)).isoformat(timespec="seconds")]
    lines: list[str] = []
    services = {}
    for name, (url, cont) in cfg["services"].items():
        ok, error = health(url)
        est_cont = container(cont)
        if est_cont == "exited" and not ok:
            error = error or "contenedor parado"
        p = earlier.get(name, {})
        s = {"ok": ok, "url": url, "container": cont, "status_container": est_cont,
             "failures": 0 if ok else p.get("failures", 0) + 1, "error": "" if ok else error,
             "since": p.get("since", now_iso) if p.get("ok", True) == ok else now_iso}
        legible = NAMES.get(name, name)
        if not ok and p.get("ok", True):
            lines.append(f"- {now_iso[:16].replace('T', ' ')} ❌ {legible} no responde: {error}")
        if ok and p and not p.get("ok", True):
            outages.append({"service": name, "since": p.get("since", ""), "until": now_iso})
            lines.append(f"- {now_iso[:16].replace('T', ' ')} ✅ {legible} vuelve a responder "
                          f"(caído desde las {_hour(p.get('since', ''))})")
        # Reinicio con seguridad: solo si está permitido, el contenedor existe y no se ha
        # parado a mano (exited = alguien lo paró: no se arranca por su cuenta).
        if (not ok and cfg["restart"] and cont and est_cont not in ("exited", "no existe", "unknown", "")
                and s["failures"] >= cfg["failures_restart"] and len(restarts) < cfg["max_restarts_hour"]):
            fact, output = restart(cont)
            restarts.append({"ts": now_iso, "service": name, "ok": fact, "output": output})
            s["failures"] = 0
            lines.append(f"- {now_iso[:16].replace('T', ' ')} 🔄 reiniciado {cont}: "
                          f"{'okay' if fact else 'falló: ' + output}")
        services[name] = s
    new = {"version": VERSION, "checked": now_iso, "restart": cfg["restart"],
             "services": services, "restarts": restarts, "outages": outages[-50:]}
    return new, lines


def save_json(path: str, data: dict) -> None:
    """Escritura atómica: el cerebro nunca lee un JSON a medias."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".watchdog-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, target)


def note_vault(path: str, lines: list[str]) -> None:
    """Añade al final de la nota (nunca borra). Si la carpeta no existe, no hace nada."""
    if not lines or not path or not Path(path).parent.is_dir():
        return
    note = Path(path)
    fresh = not note.exists()
    with note.open("a", encoding="utf-8") as f:
        if fresh:
            f.write("# Vigilante de White\n\nCambios de estado de White vistos desde fuera "
                    "(agents/vigilante). Lo escribe el vigilante; no hace falta tocarla.\n\n")
        f.write("\n".join(lines) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Vigilante de White")
    ap.add_argument("--config", help="fichero KEY=valor")
    ap.add_argument("--show", action="store_true", help="comprueba y enseña el resultado sin guardar nada")
    args = ap.parse_args(argv)
    cfg = read_config(args.config)
    try:
        previous = json.loads(Path(cfg["status"]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    now = datetime.now().astimezone()
    new, lines = sweep(cfg, previous, now,
                           restart=(lambda c: (False, "modo --mostrar")) if args.show else restart_container)
    if args.show:
        print(json.dumps(new, ensure_ascii=False, indent=1))
        print("\n".join(lines))
        return 0
    save_json(cfg["status"], new)
    note_vault(cfg["note"], lines)
    return 0 if all(s["ok"] for s in new["services"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())

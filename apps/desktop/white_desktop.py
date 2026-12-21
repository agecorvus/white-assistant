"""White en el escritorio: la bola siempre encima y ventanas propias (nunca pestañas).

Uso:
    python white_escritorio.py                  arranca (lo normal; el instalador lo pone al iniciar sesión)
    python white_escritorio.py --guardar-token  guarda el token en el almacén de credenciales
    python white_escritorio.py --probar         comprueba cerebro, token, micrófono y monitores sin abrir nada
    python white_escritorio.py --portatil       versión USB (White.bat): token cifrado con la contraseña de White

Configuración en escritorio.ini (%APPDATA%\\White\\ en Windows, ~/.config/white/ en
Linux); ver escritorio.ini.example. Diseño: docs/app_escritorio.md.
"""

from __future__ import annotations

import argparse
import configparser
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import access  # noqa: E402
import update  # noqa: E402
import credential  # noqa: E402
import portable  # noqa: E402
import monitors  # noqa: E402
import winget  # noqa: E402
from commands import filter_ear, normalize, command_local, program_a_uninstall, program_a_install, greeting  # noqa: E402
from proxy import Proxy  # noqa: E402

CONVERSATION_OPENED = 10   # segundos tras hablar White en los que no hace falta decir «White»
MINI = (280, 330)


def folder_config() -> Path:
    if portable.root():  # White portátil: todo se queda en el USB
        return portable.root() / "data"
    if platform.system() == "Windows":
        return Path(os.environ.get("APPDATA", Path.home())) / "White"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "white"


def read_config(path: Path | None = None) -> dict:
    """escritorio.ini → dict. Sin fichero, valores por defecto."""
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str  # respeta mayúsculas en los nombres de las apps
    path = path or folder_config() / "desktop.ini"
    if path.exists():
        cp.read(path, encoding="utf-8")
    j = cp["white"] if cp.has_section("white") else {}
    monitor = j.get("monitor_workshop", "").strip()
    return {
        "url": j.get("url", "http://192.168.1.10:8700").strip(),
        "url_outside": j.get("url_outside", "").strip(),   # Cloudflare Access (8700) para fuera de casa
        "name": j.get("name", "").strip(),
        "model": j.get("model_whisper", "small").strip(),
        "microphone": j.get("microphone", "").strip() or None,
        "monitor": int(monitor) - 1 if monitor.isdigit() else None,
        # Punto 16: toda la voz va por el TrueNAS. El audio de este PC (micrófono y
        # altavoces) queda APAGADO salvo que se ponga audio_local = si a propósito.
        "audio_local": j.get("audio_local", "no").strip().lower() in ("yes", "sí", "1", "true"),
        "ear": j.get("ear", "yes").strip().lower() not in ("no", "0", "false"),
        "greet": j.get("greet", "yes").strip().lower() not in ("no", "0", "false"),
        "update": j.get("update", "yes").strip().lower() not in ("no", "0", "false"),
        "apps": dict(cp["apps"]) if cp.has_section("apps") else {},
    }


def say_system(text: str) -> None:
    """Voz del sistema cuando la WebView no tiene voces en español. El texto va por stdin o
    como argumento (sin shell): no se puede colar ninguna orden."""
    if platform.system() == "Windows":
        ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "try { $s.SelectVoiceByHints('Male', 'Adult', 0, [Globalization.CultureInfo]'es-ES') } catch {}; "
              "$s.Rate = 0; $s.Speak([Console]::In.ReadToEnd())")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], input=text, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=120)
    elif shutil.which("spd-say"):
        subprocess.run(["spd-say", "-w", "-l", "es", "-t", "male1", "--", text], timeout=120)
    elif shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-v", "es", "--", text], timeout=120)


class App:
    """Lo que decide la app. Las ventanas son de pywebview; `webview` se pasa para poder probar sin él."""

    def __init__(self, cfg: dict, proxy: Proxy, webview=None):
        self.cfg = cfg
        self.proxy = proxy
        self.webview = webview
        self.windows: dict[str, object] = {}   # clave (vista o app) → ventana
        self.monitor_of: dict[str, int] = {}
        self.last: str | None = None          # la ventana a la que se refiere «amplíalo», «ciérralo»…
        self.mini = None
        self.ear = None
        self.muted = False
        self.end_speaks = 0.0
        self.alert_ear = ""
        self.by_install: dict | None = None   # programa encontrado, esperando el «sí» escrito
        self.by_run: str | None = None    # comando del PC esperando el «sí» escrito

    # ---------- estado para la mini ----------

    def status(self) -> dict:
        return {"greeting": greeting(self.cfg["name"]) if self.cfg["greet"] else "",
                "ear": self.ear is not None, "alert": self.alert_ear,
                "audio_local": self.cfg["audio_local"]}

    def conversation_opened(self) -> bool:
        return time.time() - self.end_speaks < CONVERSATION_OPENED

    def speaking(self, yes: bool) -> None:
        if not yes:
            self.end_speaks = time.time()
        if self.ear:
            self.ear.pause(yes or self.muted)

    def say(self, text: str) -> None:
        if not self.cfg["audio_local"]:
            return  # sin altavoces del PC: la voz sale por el TrueNAS
        try:
            say_system(text)
        except Exception:
            pass

    # ---------- órdenes ----------

    def to_hear(self, text: str, seconds: float = 0) -> None:
        """Llega del oído (hilo aparte). Lo que no es para White se ignora en silencio."""
        command = filter_ear(text, self.conversation_opened())
        if command is None:
            self.proxy.notify({"kind": "nothing"})
            return
        if command == "white":
            self.proxy.notify({"kind": "answer", "ear": text, "text": "¿Sí?"})
            return
        self.proxy.notify({"kind": "ear", "text": command})
        r = self.process(command, voice=False, ear=True)  # ya filtrado
        self.proxy.notify({"kind": "answer", "ear": command, "text": r.get("text", "")})

    def process(self, text: str, voice: bool = False, ear: bool = False) -> dict:
        of_voice = voice or ear
        if voice:
            command = filter_ear(text, self.conversation_opened())
            if command is None:
                return {"ignorado": True, "text": ""}
            if command == "white":
                return {"text": "¿Sí?"}
            text = command
        pc_command = self._run_pc(text, of_voice)
        if pc_command is not None:
            return pc_command
        program = self._install_pc(text, of_voice)
        if program is not None:
            return program
        local = command_local(text, self.cfg["apps"])
        if local:
            return self.do_local(local)
        r = self.proxy.message(text, "voice")
        window = (r.get("data") or {}).get("window")
        if window:
            fact = self.launch(window)
            if not fact.get("ok"):
                r["text"] = fact.get("text") or r.get("text", "")
        self._to_workshop(r.get("data") or {})
        return {"text": r.get("text", ""), "pending_items": r.get("pending_items") or [], "via": r.get("via", "")}

    KEYS_WORKSHOP = ("part", "exploded", "several", "alternatives", "simulation")

    def _to_workshop(self, data: dict) -> None:
        """Piezas y despieces pedidos desde la mini: se entregan al taller en uso (o se abre uno)."""
        command = {k: data[k] for k in self.KEYS_WORKSHOP if data.get(k)}
        if not command:
            return
        key = self.last if self.last and self.last.startswith("workshop") and self.last in self.windows else None
        if key is None:
            key = next((k for k in ("workshop", "workshop-left", "workshop-der") if k in self.windows), None)
        if key is None:
            key = "workshop-left"
            self._workshop_side("left")
        self.proxy.to_mailbox(key, {"kind": "command_workshop", "data": command})

    def do_local(self, command: dict) -> dict:
        action = command.get("action")
        if action == "launch":
            return self.launch(command["window"])
        if action == "two_workshops":
            return self.two_workshops()
        if action in ("pass_on", "merge"):
            return self.pass_on_parts(everything=action == "merge")
        if action in ("mute", "listen_to"):
            self.muted = action == "mute"
            if self.ear:
                self.ear.mute = self.muted
                self.ear.pause(self.muted)
            return {"ok": True, "text": ""}
        v = self.windows.get(self.last) if self.last else None
        if v is None:
            return {"ok": False, "text": "No tengo ninguna ventana abierta."}
        try:
            if action == "enlarge":
                v.maximize()
                return {"ok": True, "text": "Fact."}
            if action == "screen_full":
                v.toggle_fullscreen()
                return {"ok": True, "text": "A pantalla completa."}
            if action == "shrink":
                v.minimize()
                return {"ok": True, "text": "La quito de en medio."}
            if action == "close":
                v.destroy()
                return {"ok": True, "text": "Cerrada."}
            if action == "move":
                screens = self._screens()
                target = monitors.other_monitor(self.monitor_of.get(self.last, 0), screens)
                self._place(v, screens[target])
                self.monitor_of[self.last] = target
                return {"ok": True, "text": "Al otro monitor."}
        except Exception as e:
            return {"ok": False, "text": f"No he podido: {type(e).__name__}."}
        return {"ok": False, "text": "No sé hacer eso con la ventana."}

    # ---------- ventanas ----------

    def _screens(self) -> list[dict]:
        try:
            return [monitors.screen(s.x, s.y, s.width, s.height) for s in self.webview.screens] or [monitors.screen()]
        except Exception:
            return [monitors.screen()]

    def _busy(self) -> list[int]:
        busy = [self.monitor_of.get("mini", 0)]
        return busy + [m for k, m in self.monitor_of.items() if k != "mini" and k in self.windows]

    @staticmethod
    def _place(v, p: dict) -> None:
        x, y, width, height = monitors.rect_centered(p)
        v.restore() if hasattr(v, "restore") else None
        v.resize(width, height)
        v.move(x, y)
        v.maximize()

    def launch(self, window: dict) -> dict:
        """{vista, seccion, titulo} o {app}: abre (o trae) la ventana en el monitor libre.
        Con {"vista": "taller", "lado": "izq"|"der"}, el taller de ese lado."""
        if window.get("app"):
            return self._open_app(str(window["app"]))
        if window.get("side") in ("left", "der"):
            return self._workshop_side(window["side"])
        view = str(window.get("view") or "asistente")
        section = str(window.get("section") or "")
        key = f"{view}/{section}" if section else view
        path = f"/?view={view}" + (f"&section={section}" if section else "") + ("&window=workshop" if view == "workshop" else "")
        title = "White · " + str(window.get("title") or view)
        return self._window(key, title, self.proxy.url_input(path))

    # ---------- instalar programas en el PC (winget) ----------

    def _install_pc(self, text: str, of_voice: bool) -> dict | None:
        """«instálame VLC» → busca y propone; «sí» ESCRITO → instala. None si no va con esto."""
        t = normalize(text)
        if self.by_install and t in ("yes", "si instalalo", "forward", "vale instalalo", "instalalo"):
            if of_voice:
                return {"text": "Por seguridad, para instalar escribe «sí» en la ventanita de White."}
            p, self.by_install = self.by_install, None
            if p.get("remove"):
                threading.Thread(target=self._uninstall_ya, args=(p,), daemon=True).start()
                return {"text": f"Desinstalando {p['name']}. Te aviso al acabar."}
            threading.Thread(target=self._install_ya, args=(p,), daemon=True).start()
            return {"text": f"Instalando {p['name']}. Te aviso al acabar."}
        if self.by_install and t in ("no", "cancels", "dejalo", "no lo instales"):
            self.by_install = None
            return {"text": "Vale, no instalo nada."}
        remove = program_a_uninstall(text)
        if remove and winget.available():
            try:
                found = winget.search_installed(remove)
            except (OSError, subprocess.SubprocessError) as e:
                return {"text": f"No he podido mirar los programas: {type(e).__name__}."}
            if not found:
                return {"text": f"No encuentro «{remove}» entre los programas instalados."}
            self.by_install = dict(found[0], remove=True)
            p = found[0]
            return {"text": f"Voy a desinstalar {p['name']} ({p['id']}). Escribe «sí» para quitarlo o «no» para dejarlo."}
        name = program_a_install(text)
        if not name or not winget.available():
            return None   # otro equipo, o no es Windows: lo decide el cerebro
        try:
            found = winget.search(name)
        except (OSError, subprocess.SubprocessError) as e:
            return {"text": f"No he podido buscar en winget: {type(e).__name__}."}
        if not found:
            return {"text": f"No encuentro «{name}» en winget."}
        self.by_install = found[0]
        p = found[0]
        other = ", ".join(h["name"] for h in found[1:3])
        return {"text": f"He encontrado {p['name']} ({p['id']}, versión {p['version']})."
                         + (f" También hay: {other}." if other else "")
                         + " Escribe «sí» para instalarlo o «no» para dejarlo."}

    # ---------- control total del PC (con tu «sí» escrito) ----------

    _RUNS = re.compile(r"^\s*(?:(?:white|white)[, ]+)?(?:ejecuta|ejecutame|lanza|corre)\s+(?:en\s+(?:el\s+)?(?:pc|ordenador|windows)\s+)?"
                          r"(?:(?:el\s+)?comando\s+|powershell\s+|cmd\s+)?(?P<cmd>.+?)\s*$", re.I | re.S)

    def _run_pc(self, text: str, of_voice: bool) -> dict | None:
        """«ejecuta <comando>» → te lo enseña; «sí» (escrito o dicho) → lo ejecuta en este PC y te dice qué salió.
        Tiene permiso total (es tu PC), pero nunca sin tu «sí», escrito o dicho (decisión de Sam; cuando
        haya cámara, el «sí» será verte decirlo)."""
        t = normalize(text)
        if self.by_run and t in ("yes", "si ejecutalo", "ejecutalo", "forward", "vale ejecutalo", "hazlo"):
            cmd, self.by_run = self.by_run, None
            threading.Thread(target=self._run_ya, args=(cmd,), daemon=True).start()
            return {"text": "Ejecutando. Te cuento qué sale."}
        if self.by_run and t in ("no", "cancels", "dejalo", "no lo ejecutes"):
            self.by_run = None
            return {"text": "Vale, no ejecuto nada."}
        m = self._RUNS.match(text or "")
        if not m or len(m["cmd"]) > 500:
            return None
        self.by_run = m["cmd"].strip()
        return {"text": f"Voy a ejecutar en este PC: {self.by_run}\nEscribe «sí» para hacerlo o «no» para cancelar."}

    def _run_ya(self, cmd: str) -> None:
        try:
            if platform.system() == "Windows":
                command = ["powershell", "-NoProfile", "-Command", cmd]
            else:
                command = ["sh", "-c", cmd]
            r = subprocess.run(command, capture_output=True, text=True, timeout=120,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            output = ((r.stdout or "") + (r.stderr or "")).strip()
            text = ("Fact." if r.returncode == 0 else f"Terminó con error ({r.returncode}).") + (f"\n{output[-1200:]}" if output else "")
        except subprocess.TimeoutExpired:
            text = "El comando tardó más de 2 minutos y lo he cortado."
        except (OSError, subprocess.SubprocessError) as e:
            text = f"No he podido ejecutarlo: {type(e).__name__}."
        self.proxy.notify({"kind": "answer", "ear": "", "text": text})

    def _install_ya(self, p: dict) -> None:
        try:
            ok, output = winget.install(p["id"])
        except (OSError, subprocess.SubprocessError) as e:
            ok, output = False, type(e).__name__
        text = (f"{p['name']} instalado. Para quitarlo: «winget uninstall --id {p['id']}» o desde Configuración."
                 if ok else f"No se ha instalado {p['name']}: {output[-200:]}")
        self.proxy.notify({"kind": "answer", "ear": "", "text": text})

    def _uninstall_ya(self, p: dict) -> None:
        try:
            ok, output = winget.uninstall(p["id"])
        except (OSError, subprocess.SubprocessError) as e:
            ok, output = False, type(e).__name__
        text = f"{p['name']} desinstalado." if ok else f"No se ha desinstalado {p['name']}: {output[-200:]}"
        self.proxy.notify({"kind": "answer", "ear": "", "text": text})

    # ---------- dos talleres ----------

    def _workshop_side(self, side: str, only_one: bool = True) -> dict:
        """Abre «taller-izq» o «taller-der» en el monitor de ese lado (o en su mitad si solo hay uno)."""
        screens = self._screens()
        left, der = monitors.sides(screens)
        index = left if side == "left" else der
        rect = monitors.half(screens[index], side) if left == der else None
        key = f"workshop-{side}"
        name = "izquierdo" if side == "left" else "derecho"
        r = self._window(key, f"White · Taller {name}",
                          self.proxy.url_input(f"/?view=workshop&window={key}"), monitor=index, rect=rect)
        if r.get("ok") and not r.get("text") and only_one:
            r["text"] = f"Taller {name} abierto."
        return r

    def two_workshops(self) -> dict:
        a = self._workshop_side("left", False)
        b = self._workshop_side("der", False)
        if not (a.get("ok") and b.get("ok")):
            return {"ok": False, "text": a.get("text") or b.get("text") or "No he podido abrir los talleres."}
        one = len(self._screens()) < 2
        return {"ok": True, "text": "Dos talleres, " + ("uno en cada mitad de la pantalla." if one else
                "uno en cada monitor.") + " Dime «pásala al otro taller» para mover la pieza elegida."}

    def spotlight(self, window: str) -> dict:
        """Una ventana avisa de que el usuario la está usando: las órdenes van a ella."""
        if window in self.windows:
            self.last = window
        return {"ok": True}

    def pass_on_parts(self, everything: bool = False) -> dict:
        """Pasa la pieza elegida (o todas: «junta los talleres») del taller en uso al otro."""
        opened_items = [k for k in ("workshop-left", "workshop-der") if k in self.windows]
        if len(opened_items) < 2:
            return {"ok": False, "text": "Necesito los dos talleres abiertos: dime «ábreme dos talleres»."}
        origin = self.last if self.last in opened_items else "workshop-left"
        target = "workshop-der" if origin == "workshop-left" else "workshop-left"
        if everything:  # juntar: todo va al taller en uso
            origin, target = target, origin
        self.proxy.to_mailbox(origin, {"kind": "send", "a": target, "everything": everything})
        side = "izquierdo" if target == "workshop-left" else "derecho"
        return {"ok": True, "text": ("Junto todo en el taller " if everything else "Al taller ") + side + "."}

    def _open_app(self, name: str) -> dict:
        target = None
        for n, v in self.cfg["apps"].items():
            if n.lower() == name.lower():
                name, target = n, v.strip()
        if not target:
            known_ones = ", ".join(self.cfg["apps"]) or "ninguna (añádelas en escritorio.ini)"
            return {"ok": False, "text": f"No conozco la aplicación «{name}». Conozco: {known_ones}."}
        if target.startswith("cmd:"):
            # Solo lo que el usuario escribió en su ini, sin shell.
            try:
                portions = shlex.split(target[4:], posix=platform.system() != "Windows")
                subprocess.Popen(portions, close_fds=True,
                                 creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
                return {"ok": True, "text": f"Abro {name}."}
            except OSError as e:
                return {"ok": False, "text": f"No he podido abrir {name}: {e.strerror or e}."}
        if not target.startswith(("http://", "https://")):
            return {"ok": False, "text": f"La entrada de {name} en escritorio.ini no es una URL ni cmd:."}
        return self._window("app:" + name, name, target)

    def _window(self, key: str, title: str, url: str, monitor: int | None = None,
                 rect: tuple | None = None) -> dict:
        if self.webview is None:
            return {"ok": False, "text": "Sin ventanas (modo de prueba)."}
        screens = self._screens()
        v = self.windows.get(key)
        if v is not None:
            try:
                v.show()
                v.restore()
                self.last = key
                return {"ok": True, "text": f"Ya estaba abierta: {title.replace('White · ', '')}."}
            except Exception:
                self.windows.pop(key, None)
        free = monitor if monitor is not None else monitors.choose_free(screens, self._busy(), self.cfg["monitor"])
        x, y, width, height = rect or monitors.rect_centered(screens[free])
        v = self.webview.create_window(title, url, x=x, y=y, width=width, height=height,
                                       background_color="#05080c", text_select=True)
        self.windows[key] = v
        self.monitor_of[key] = free
        self.last = key

        def to_close():
            self.windows.pop(key, None)
            self.monitor_of.pop(key, None)
            if self.last == key:
                self.last = next(reversed(self.windows), None) if self.windows else None
        try:
            v.events.closed += to_close
            if rect is None:  # medio monitor (dos talleres en una pantalla): no se maximiza
                v.events.shown += lambda: v.maximize()
        except Exception:
            pass
        return {"ok": True, "text": ""}

    def create_mini(self):
        screens = self._screens()
        x, y = monitors.corner_mini(screens[0], *MINI)
        self.monitor_of["mini"] = 0
        self.mini = self.webview.create_window(
            "White", self.proxy.url_input("/_app/mini.html"), x=x, y=y, width=MINI[0], height=MINI[1],
            frameless=True, easy_drag=False, on_top=True, resizable=False, background_color="#05080c")
        return self.mini

    def start_up_ear(self) -> None:
        if not self.cfg["audio_local"]:
            self.alert_ear = "Audio local desactivado: escríbeme (la voz va por el TrueNAS)."
            return
        if not self.cfg["ear"]:
            self.alert_ear = ""
            return
        try:
            from ear import Ear
            self.ear = Ear(self.to_hear, lambda: self.proxy.notify({"kind": "listening"}),
                             self.cfg["model"], self.cfg["microphone"],
                             to_interrupt=lambda: self.proxy.notify({"kind": "interrupt"}))
            self.ear.start_up()
        except Exception as e:
            self.ear = None
            self.alert_ear = f"Sin micrófono ({type(e).__name__}). Escríbeme: pulsa una tecla."


def try_out(cfg: dict, token: str) -> int:
    print(f"Cerebro: {cfg['url']}")
    print("Token:", "saved" if token else "FALTA (python white_escritorio.py --guardar-token)")
    p = Proxy(cfg["url"], token)
    status, _, _ = p.brain("GET", "/api/status", wait=8)
    print("API con el token:", {200: "okay", 401: "token incorrecto", 403: "token sin permiso", 502: "no llego"}.get(status, status))
    try:
        import webview
        print("pywebview:", getattr(webview, "__version__", "sí"))
    except ImportError:
        print("pywebview: FALTA (pip install pywebview)")
    if not cfg["audio_local"]:
        print("Audio local: desactivado (audio_local = no). No se toca el micrófono ni los altavoces.")
        print("Apps conocidas:", ", ".join(cfg["apps"]) or "none")
        return 0 if status == 200 else 1
    try:
        import sounddevice as sd
        print("Microphone:", sd.query_devices(kind="input")["name"])
        import faster_whisper  # noqa: F401
        print("faster-whisper: sí, modelo", cfg["model"])
    except Exception as e:
        print("Oído: no disponible (se puede escribir en la mini):", type(e).__name__)
    print("Apps conocidas:", ", ".join(cfg["apps"]) or "none")
    return 0 if status == 200 else 1


def restart() -> None:
    """Arranca otra vez la app (ya con el código nuevo) y sale de esta."""
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
                     cwd=str(Path(__file__).resolve().parent))
    os._exit(0)


def watch_upgrades(url: str, token: str) -> None:
    app = Path(__file__).resolve().parent
    while True:
        time.sleep(update.EACH_S)
        if update.update(url, token, app):
            restart()


def main() -> int:
    ap = argparse.ArgumentParser(description="White en el escritorio")
    ap.add_argument("--save-token", action="store_true")
    ap.add_argument("--try_out", action="store_true")
    ap.add_argument("--config", type=Path)
    ap.add_argument("--portable", action="store_true")
    args = ap.parse_args()
    if args.save_token:
        return 0 if credential.save_interactive() else 1
    cfg = read_config(args.config)
    headers = None
    if args.portable:
        if not portable.root():
            print("--portatil se usa desde White.bat (falta WHITE_USB).")
            return 1
        if not portable.file().exists() and not portable.prepare_interactive():
            return 1
        token = portable.open_interactive()
        if not token:
            return 1
        # ¿En casa (LAN o Tailscale) o fuera? Fuera: Cloudflare Access con la llave de seguridad.
        if not access.answers(cfg["url"]):
            if not cfg["url_outside"]:
                print(f"No llego a {cfg['url']} y no hay url_fuera en datos/escritorio.ini (Cloudflare Access).")
                return 1
            exe = access.cloudflared(portable.root())
            if not exe:
                print("Falta cloudflared.exe en el USB para entrar desde fuera.")
                return 1
            cfg["url"] = cfg["url_outside"]
            cache = {"t": access.token_access(cfg["url"], exe)}
            if not cache["t"]:
                print("No he podido entrar por Cloudflare Access.")
                return 1
            headers = lambda: {"cf-access-token": cache["t"]}  # noqa: E731
    else:
        token = credential.read()
    if args.try_out:
        return try_out(cfg, token)
    if not token:
        print("Falta el token: python white_escritorio.py --guardar-token")
        return 1

    if cfg["update"] and not args.portable:
        if update.update(cfg["url"], token, Path(__file__).resolve().parent):
            restart()
        threading.Thread(target=watch_upgrades, args=(cfg["url"], token), daemon=True).start()

    if platform.system() == "Linux" and os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("GDK_BACKEND", "x11")  # en Wayland no se pueden colocar ventanas
    import webview

    proxy = Proxy(cfg["url"], token, headers=headers)
    app = App(cfg, proxy, webview)
    proxy.app = app
    proxy.start_up()
    app.create_mini()
    data = folder_config() / "webview"
    data.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=app.start_up_ear, daemon=True).start()
    webview.start(private_mode=False, storage_path=str(data))
    if app.ear:
        app.ear.stop()
    proxy.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

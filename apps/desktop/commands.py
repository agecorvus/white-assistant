"""Lo que la aplicación decide sola, sin preguntar al cerebro.

- `filtrar_oido`: qué de lo que oye el micrófono es para White (palabra «White» o
  conversación abierta) y qué es ruido o alucinación de Whisper.
- `orden_local`: órdenes sobre las propias ventanas («amplíalo», «ciérralo», «llévalo al
  otro monitor») y abrir las aplicaciones de escritorio.ini sin pasar por el cerebro.
- Dos talleres («ábreme dos talleres, uno en cada monitor»), pasar piezas de uno a otro
  («pásala al otro taller») y juntarlos («junta los talleres»).
- `saludo`: «Hola, soy White. Buenos días, Sam, ¿qué tal estás?».

Todo puro (biblioteca estándar) para probarlo en el TrueNAS.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime


def normalize(text: str) -> str:
    """Igual que en el cerebro: minúsculas, sin tildes ni signos, espacios simples."""
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[¿?¡!.,;:«»\"'()]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# Frases que Whisper se inventa con silencio o ruido (sobre todo en español).
_HALLUCINATIONS = re.compile(
    r"amara\.?org|subtitulos|subtitulado|suscribete|gracias por ver|gracias por su atencion|"
    r"^(gracias|musica|aplausos|risas|silencio)$|^\W*$")

# Cómo puede sonar «White» en la transcripción.
_WHITE = re.compile(r"\b(white|white|guait|uait|juait|wait|whait|huait|guay t|yarvis|jarvi|harvis|charvis|jarbis)\b")


def filter_ear(text: str, conversation_opened: bool) -> str | None:
    """Devuelve la orden para White o None si no va con él.

    Con la conversación abierta (White acaba de hablar) vale cualquier frase; si no,
    tiene que nombrarle. «White» a secas devuelve "white" (la app contesta «¿Sí?»).
    """
    t = normalize(text)
    if len(t) < 2 or _HALLUCINATIONS.search(t):
        return None
    if _WHITE.search(t):
        rest = _WHITE.sub(" ", t)
        rest = re.sub(r"^\s*(oye|hola|eh|ey)\s+", " ", rest)
        rest = re.sub(r"\s+", " ", rest).strip()
        return rest or "white"
    if conversation_opened:
        return t
    return None


def greeting(name: str, now: datetime | None = None) -> str:
    h = (now or datetime.now()).hour
    band = "Buenos días" if 6 <= h < 14 else "Buenas tardes" if 14 <= h < 21 else "Buenas noches"
    who = f", {name}" if name else ""
    return f"Hola, soy White. {band}{who}, ¿qué tal estás?"


_OBJ = r"(?: (?:esta|esa|la|mi|el) (?:pestana|ventana|app|aplicacion|pantalla)(?: actual)?| esto| eso)?"
_ENLARGE = re.compile(r"^(ampli(a|alo|ala|ame)|maximiza(lo|la)?|agranda(lo|la)?|hazlo (mas )?grande|en grande)" + _OBJ + r"$")
_FULL = re.compile(r"^(pon(lo|la|me)? )?(a |en )?pantalla completa$")
_SHRINK = re.compile(r"^(reduce(lo|la)?|hazlo (mas )?pequeno|minimiza(lo|la)?|esconde(lo|la)?|oculta(lo|la)?|quita(lo|la)? de en medio)" + _OBJ + r"$|^(quitalo|quitala) de en medio$|^(minimiza|esconde|oculta) (el|la) \w+( 3d)?$")
_CLOSE = re.compile(r"^(cierra(lo|la|me)?" + _OBJ + r"|cierra (el|la|los|las) \w+( 3d)?)$")
_MOVE = re.compile(r"^(llevalo|llevala|pasalo|pasala|muevelo|muevela|ponlo|ponla) (a|al|en|en el|en la) "
                    r"(otro|otra|segundo|segunda) (monitor|pantalla)$")
_TWO_WORKSHOPS = re.compile(r"^(abre(me)?|pon(me)?|quiero|lanza(me)?) (los )?(2|dos) talleres\b")
_WORKSHOP_SIDE = re.compile(r"^(abre(me)?|pon(me)?|lanza(me)?) (el |un |otro )?taller( 3d)? (en|a|al) (el |la )?"
                          r"(monitor |pantalla |lado )?(de la |del )?(?P<side>izquierd[oa]|derech[oa])$")
_PASS_ON = re.compile(r"^(pasa|lleva|manda|mueve|envia)(la|lo|me)? (esta |esa |la )?(pieza |esto |eso )?"
                    r"(al|a el|para el) (otro taller|taller (de la )?(izquierd[oa]|derech[oa]))$")
_MERGE = re.compile(r"^((junta|une|mezcla)(los|me)? (los )?((2|dos) )?talleres|junta(lo)? todo en (un|el mismo|este) taller)$")
_INSTALL_PC = re.compile(r"^(instala|instalame|ponme|descargame e instala) (el programa |la app |la aplicacion )?"
                          r"(?P<x>[\w .+-]+?)( en (el |mi )?(pc|ordenador))?$")
_UNINSTALL_PC = re.compile(r"^(desinstala|desinstalame|quita|elimina|borra)(me)? (el programa |la app |la aplicacion )?"
                             r"(?P<x>[\w .+-]+?)( del? (el |mi )?(pc|ordenador))?$")
_OPEN = re.compile(r"^(abre(me)?|lanza(me)?|arranca(me)?|pon(me)?)( la (app|aplicacion)( de| del)?)? (?P<x>.+)$")


def name_app(text: str, applications: dict[str, str]) -> str | None:
    """Busca una aplicación de escritorio.ini por su nombre (sin tildes, sin artículos)."""
    x = normalize(text)
    x = re.sub(r"^(el|la|los|las|mi|mis) ", "", x)
    x = re.sub(r" (en|al) (el |la )?(otro|otra|segundo|segunda) (monitor|pantalla)$", "", x)
    for name in applications:
        n = normalize(name)
        if x == n or re.sub(r"^(el|la|los|las) ", "", n) == x:
            return name
    return None


def program_a_install(text: str) -> str | None:
    """«instálame VLC en el PC» → "vlc". Si nombra otro equipo («al pihole»), None: va al cerebro."""
    m = _INSTALL_PC.match(normalize(text))
    if not m or re.search(r"\b(en|al|del|a) ", m["x"] + " "):
        return None
    return m["x"].strip()


def program_a_uninstall(text: str) -> str | None:
    """«desinstala VLC del PC» → "vlc". Si nombra otro equipo, None: va al cerebro."""
    m = _UNINSTALL_PC.match(normalize(text))
    if not m or re.search(r"\b(en|al|del|a) ", m["x"] + " "):
        return None
    return m["x"].strip()


def command_local(text: str, applications: dict[str, str]) -> dict | None:
    """Si la orden es para las ventanas de la app, qué hacer; si no, None (va al cerebro)."""
    t = normalize(text)
    if _TWO_WORKSHOPS.match(t):
        return {"action": "two_workshops"}
    m = _WORKSHOP_SIDE.match(t)
    if m:
        side = "left" if m["side"].startswith("izquierd") else "der"
        return {"action": "launch", "window": {"view": "workshop", "title": "Workshop", "side": side}}
    if _PASS_ON.match(t):
        return {"action": "pass_on"}
    if _MERGE.match(t):
        return {"action": "merge"}
    if _ENLARGE.match(t):
        return {"action": "enlarge"}
    if _FULL.match(t):
        return {"action": "screen_full"}
    if _SHRINK.match(t):
        return {"action": "shrink"}
    if _MOVE.match(t):
        return {"action": "move"}
    m = _OPEN.match(t)
    if m:
        app = name_app(m["x"], applications)
        if app:
            return {"action": "launch", "window": {"app": app, "monitor": "free"}}
    if _CLOSE.match(t) and not re.search(r"\b(puerta|grifo|persiana|ventanas? de casa)\b", t):
        return {"action": "close"}
    return None

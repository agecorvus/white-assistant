"""White looks at the user's screen: a programming and cybersecurity mentor.

How it works:
- The PC agent (`agents/screen/screen_watcher.py`) captures **only the active window**
  every few seconds, if it changed, and sends it over the LAN with its own token.
- Here the text is read with Tesseract (OCR at home, no AI) and checked with local rules:
  terminal errors and typical security mistakes. Alerts go back to the agent, which
  shows them next to its indicator, and to the panel.
- The AI only joins if the user asks ("explain what is on my screen"): the tool
  `read_screen` gives it the text already read, with secrets masked, and the cost counts
  like any other question.

Safeguards (mandatory, see docs/security.md):
- Nothing is saved: neither image nor text touch the disk, the database or the log.
  The last text lives only in memory and expires after 10 minutes.
- Instant pause: "stop looking at my screen", the agent's hotkey or its indicator.
- Private windows (password manager, banking, logins): the agent does not capture,
  and they are also discarded here if the text gives them away.
- Passwords, tokens and keys are masked before anything else (`mask_secrets`).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

EXPIRY_TEXT = 600        # s: the last text read is forgotten after this time
WITHOUT_HEARTBEAT = 30              # s: without news from the agent, it counts as disconnected
MAX_IMAGE = 8 * 1024 * 1024
MAX_ALERTS = 20

# ---------- private windows ----------

# If the window title or the process contains any of these, it is not looked at. The agent checks it
# before capturing; the list lives here so there is only one. Add the words of your own language and
# bank.
PRIVATE = (
    # password managers: out of White's reach
    "bitwarden", "vaultwarden", "keepass", "keepassxc", "1password", "lastpass", "dashlane", "proton pass",
    "nordpass", "enpass", "roboform", "keeper", "password manager", "credential manager",
    # passwords and logins
    "password", "passwd", "log in", "login", "sign in", "authentication", "2fa", "verification code",
    "windows security", "user account control",
    # banking and payments
    "bank", "banking", "my account", "paypal", "revolut", "n26", "wise.com", "card", "secure payment", "checkout", "stripe",
    "coinbase", "binance", "kraken", "metamask", "ledger", "tax agency",
)


def flat(text: str) -> str:
    """Lower case and without accents, to compare."""
    t = (text or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ü", "u"), ("ñ", "n")):
        t = t.replace(a, b)
    return t


def is_private(title: str, process: str = "") -> bool:
    t = flat(f"{title} {process}")
    return any(p in t for p in PRIVATE)


_MANAGERS = re.compile(r"(?i)\b(bitwarden|vaultwarden|keepass(xc)?|1password|lastpass|dashlane|proton pass|nordpass|enpass)\b")
_BANKING = re.compile(r"(?i)(\b[A-Z]{2}\d{2}(?:[ ]?\d{4}){4,7}\b|\b(?:\d{4}[ -]?){3}\d{4}\b|\bcvv\b|\bcvc\b|"
                    r"available balance|latest transactions|recent transactions)")


def seems_private(text: str) -> bool:
    """Second net in the brain: a password manager or banking data in the capture.
    (Looking for "password" alone is no good: it appears in any login code.)"""
    return bool(_MANAGERS.search(text) or _BANKING.search(text))


# ---------- secrets ----------

_SECRETS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
    re.compile(r"\b(sk-(ant-)?[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
               r"glpat-[A-Za-z0-9_\-]{16,}|xox[abps]-[A-Za-z0-9\-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_\-]{30,}|"
               r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,})\b"),
    # key = value (password: x, API_KEY="x", token=x, --password x, -p x in mysql...)
    re.compile(r"(?i)\b((?:[a-z0-9_]*(?:pass(?:word|wd|code)?|secret|token|api[_-]?key|private[_-]?key|"
               r"auth)[a-z0-9_]*)\s*[:=]\s*)(\"[^\"\n]*\"|'[^'\n]*'|[^\s,;]+)"),
    re.compile(r"(?i)(--?(?:password|pass|token|secret)[ =])(\S+)"),
    re.compile(r"(?i)(\b[a-z][a-z0-9+.\-]*://[^:/\s@]+:)([^@\s]+)(@)"),   # user:password@host
]


def cover_secrets(text: str) -> str:
    """Replaces passwords, tokens and keys with *** (before showing or sending anything)."""
    t = _SECRETS[0].sub("*** private key ***", text)
    t = _SECRETS[1].sub("***", t)
    t = _SECRETS[2].sub(lambda m: m.group(1) + "***", t)
    t = _SECRETS[3].sub(lambda m: m.group(1) + "***", t)
    t = _SECRETS[4].sub(lambda m: m.group(1) + "***" + m.group(3), t)
    return t


# ---------- local review (no AI) ----------

@dataclass(frozen=True)
class Rule:
    key: str
    kind: str          # "error" or "security"
    pattern: re.Pattern
    advice: str


def _r(key, kind, pattern, advice, flags=re.I):
    return Rule(key, kind, re.compile(pattern, flags), advice)


RULES = (
    # ----- programming and terminal errors -----
    _r("traceback", "error", r"Traceback \(most recent call last\)",
       "There is a Python error: read the last line of the Traceback, it gives the type and the reason; the line "
       "above it is where it happens in your code."),
    _r("module", "error", r"(ModuleNotFoundError|ImportError): No module named",
       "A Python module is missing: install it in the environment you use (pip install ... inside the venv)."),
    _r("syntax", "error", r"\b(SyntaxError|IndentationError|TabError)\b",
       "Syntax error: look at the line it points to and the one before (parentheses, colon or indentation)."),
    _r("excepcion", "error", r"\b(TypeError|ValueError|KeyError|IndexError|AttributeError|NameError|"
       r"ZeroDivisionError|FileNotFoundError|UnboundLocalError|RecursionError)\b\s*:",
       "Python exception: the message after the colon says which value it did not expect."),
    _r("js", "error", r"\b(Uncaught |Unhandled )?(ReferenceError|TypeError|SyntaxError): .*(is not defined|"
       r"undefined|null|is not a function|Unexpected token)",
       "JavaScript error: check that the variable exists and is not undefined before using it."),
    _r("npm", "error", r"npm (ERR!|error)",
       'npm failed: the first "ERR!" line usually gives the cause (Node version, package or permissions).'),
    _r("compilar", "error", r"(error\[E\d{4}\]|error: expected|error C\d{4}|undefined reference to|"
       r"cannot find symbol|error CS\d{4})",
       "Build error: fix the first one on the list; many of the following come from it."),
    _r("segfault", "error", r"Segmentation fault|core dumped",
       "Segmentation fault: access to invalid memory (null pointer or outside an array)."),
    _r("no_encontrado", "error", r"command not found|is not recognized as an internal",
       "That command is not installed or not in the PATH."),
    _r("permission", "error", r"Permission denied|Access is denied|EACCES",
       "Permission denied: look at the owner and permissions of the file before reaching for sudo; never chmod 777."),
    _r("git", "error", r"(fatal: |error: failed to push|CONFLICT \(content\)|Your branch and .* have diverged)",
       'Git complained: read the "fatal"/"CONFLICT" line; with conflicts, solve them and commit.'),
    _r("docker", "error", r"(Error response from daemon|exited with code [1-9]|OCI runtime create failed)",
       'Docker failed: "docker logs <container>" usually gives the reason.'),
    _r("http5xx", "error", r"\b(500 Internal Server Error|502 Bad Gateway|503 Service Unavailable)\b",
       "The server answers with a 5xx error: look at its logs, it is not the client's fault."),
    # ----- ciberseguridad -----
    _r("chmod777", "safety", r"chmod\s+(-R\s+)?0?777",
       "chmod 777 leaves the file open to anybody: give only the permission it needs (for example 640 or 750)."),
    _r("curl_sh", "safety", r"(curl|wget)[^|\n]*\|\s*(sudo\s+)?(ba|z)?sh\b",
       "Running a script from the internet without reading it is dangerous: download it, read it, then run it."),
    _r("tls_off", "safety", r"(verify\s*=\s*False|rejectUnauthorized\s*:\s*false|InsecureSkipVerify\s*:\s*true|"
       r"curl\s+(-k|--insecure)\b|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*['\"]?0|CURLOPT_SSL_VERIFYPEER,\s*(0|false))",
       "You are disabling the TLS certificate check: anybody in the middle could read or change the "
       "traffic. Fix the certificate (or pass the CA) instead of turning the check off."),
    _r("sql_concat", "safety", r"(SELECT|INSERT|UPDATE|DELETE)\b[^\n]{0,80}(\"\s*\+\s*\w|'\s*\+\s*\w|\{\w+\}|%s'|"
       r"\"\s*\.\s*\$\w|'\s*\.\s*\$\w|\$\{\w+\})",
       "Possible SQL injection: do not put variables in the query with + or f-strings; use parameters "
       "(cursor.execute(sql, (value,)) or prepared statements)."),
    _r("eval", "safety", r"\b(eval|exec)\s*\(\s*(input|request|req\.|params|argv|data|user)",
       "eval/exec with outside data runs whatever anybody sends: use json.loads, ast.literal_eval or a parser."),
    _r("shell_true", "safety", r"(shell\s*=\s*True|os\.system\s*\(|child_process\.exec\s*\(|Runtime\.getRuntime\(\)\.exec)",
       "Launching commands with a shell and variables allows command injection: use a list of arguments without a shell."),
    _r("pickle", "safety", r"(pickle\.loads?|yaml\.load\s*\((?![^)]*SafeLoader)|unserialize\s*\(|"
       r"ObjectInputStream|BinaryFormatter)",
       "Deserializing untrusted data can run code: use JSON or yaml.safe_load."),
    _r("hash_debil", "safety", r"(md5|sha1)\s*\(\s*[^)]*(pass|contrase|pwd)",
       "MD5/SHA1 are no good for passwords: use bcrypt, scrypt or Argon2."),
    _r("key_in_code", "safety", r"(?i)\b(password|passwd|api_?key|secret|token)\s*=\s*['\"][^'\"\s]{4,}['\"]",
       "There is a key written in the code: move it to an environment variable or to a .env outside the repository "
       "(and if it was already pushed, change it)."),
    _r("xss", "safety", r"(\.innerHTML\s*=|dangerouslySetInnerHTML|document\.write\s*\(|\|\s*safe\b|v-html)",
       "Inserting unescaped HTML allows XSS: use textContent or escape the user's data."),
    _r("privileged", "safety", r"(--privileged|privileged:\s*true|/var/run/docker\.sock)",
       "A privileged container, or one with the Docker socket, is almost root on the machine: give it only what it needs."),
    _r("debug_prod", "safety", r"(DEBUG\s*=\s*True|app\.run\([^)]*debug\s*=\s*True)",
       "Debug mode is on: reachable from the network it shows code and lets others run commands. Turn it off."),
    _r("ssh_hostkey", "safety", r"StrictHostKeyChecking[= ]no",
       "Skipping the SSH server's fingerprint opens the door to a man-in-the-middle attack."),
    _r("policy_ps", "safety", r"Set-ExecutionPolicy\s+(Unrestricted|Bypass)",
       "Opening the PowerShell policy completely lets any script run: use RemoteSigned, only for your user."),
    _r("firewall_off", "safety", r"(ufw\s+disable|netsh\s+advfirewall\s+set\s+\w+\s+state\s+off|"
       r"Set-NetFirewallProfile[^\n]*-Enabled\s+False|setenforce\s+0|iptables\s+-F)",
       "You are turning off the firewall (or SELinux): open only the port you need."),
    _r("bind_everything", "safety", r"(0\.0\.0\.0:\d+:\d+|-p\s+\d+:\d+\s)",
       "That port is open to the whole network: if it is only for you, publish it on 127.0.0.1 or the LAN IP."),
)


def review(text: str) -> list[dict]:
    """Errors and security mistakes visible in the text. No AI, 0 tokens."""
    findings = []
    for r in RULES:
        m = r.pattern.search(text)
        if m:
            start = text.rfind("\n", 0, m.start()) + 1
            end = text.find("\n", m.end())
            line = text[start: end if end != -1 else len(text)].strip()[:160]
            findings.append({"key": r.key, "kind": r.kind, "line": cover_secrets(line), "advice": r.advice})
    return findings


# ---------- OCR ----------

def ocr(image: bytes, languages: str = "eng", timeout: int = 25) -> str:
    """Text of an image with Tesseract (in the container, no network). Empty without Tesseract."""
    if not shutil.which("tesseract"):
        return ""
    r = subprocess.run(["tesseract", "stdin", "stdout", "-l", languages, "--psm", "6"],
                       input=image, capture_output=True, timeout=timeout, check=False)
    return r.stdout.decode("utf-8", "replace")


# ---------- status ----------

@dataclass
class _Memory:
    """The last thing seen. Only in memory; it expires."""
    text: str = ""
    app: str = ""
    at: float = 0.0
    fingerprint: str = ""
    alerts: list = field(default_factory=list)
    seen: set = field(default_factory=set)


class Screen:
    def __init__(self, dir_data: Path, reader=ocr):
        # Only whether it looks or not is kept on disk.
        self._path = Path(dir_data) / "screen.json"
        self._reader = reader
        self._lock = threading.Lock()
        self._m = _Memory()
        self.machine = ""
        self.heartbeat = 0.0
        self.pause = ""            # "private" while the agent is in a private window
        # It ALWAYS starts turned off (at startup and after each restart); it is only turned on by
        # hand. What the disk says never turns it on: it is overwritten with "off".
        self.looking = False
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps({"looking": False}))
        except OSError:
            pass

    def _read(self) -> bool:
        try:
            return bool(json.loads(self._path.read_text())["looking"])
        except (OSError, ValueError, KeyError):
            return False

    def put(self, looking: bool) -> None:
        with self._lock:
            self.looking = looking
            if not looking:
                self._m = _Memory()          # when it stops looking, everything seen is forgotten
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps({"looking": looking}))

    def _expire(self) -> None:
        if self._m.at and time.time() - self._m.at > EXPIRY_TEXT:
            self._m = _Memory()

    def status(self) -> dict:
        with self._lock:
            self._expire()
            connected = bool(self.heartbeat) and time.time() - self.heartbeat < WITHOUT_HEARTBEAT
            return {"looking": self.looking, "connected": connected, "machine": self.machine,
                    "pause": self.pause if connected else "", "app": self._m.app,
                    "ago_s": round(time.time() - self._m.at) if self._m.at else None,
                    "alerts": list(self._m.alerts)}

    def beat(self, machine: str, pause: str = "") -> dict:
        """The agent says it is still alive (and whether it is in a private window)."""
        with self._lock:
            self.machine, self.heartbeat = machine, time.time()
            self.pause = pause if pause in ("private", "locked", "shortcut") else ""
            if self.pause:
                self._m.text = ""            # in private nothing is kept at hand
        return {"looking": self.looking}

    def receive(self, machine: str, image: bytes, app: str = "") -> dict:
        """A capture of the active window. Returns the new alerts (for the PC indicator)."""
        self.beat(machine)
        if not self.looking:
            return {"looking": False, "new_items": []}
        if len(image) > MAX_IMAGE:
            return {"looking": True, "new_items": [], "error": "capture too big"}
        text = self._reader(image)
        del image                             # the image is not saved anywhere
        if seems_private(text):
            # In case the agent did not notice from the title: everything is discarded.
            with self._lock:
                self._m.text = ""
            return {"looking": True, "new_items": [], "descartada": True}
        findings = review(text)             # on the unmasked text (so that it sees a key written in the code);
        text = cover_secrets(text)          # the alert only carries the line already masked
        fingerprint = hashlib.sha256(text.encode()).hexdigest()
        with self._lock:
            if not self.looking:
                return {"looking": False, "new_items": []}
            self._m.text, self._m.app, self._m.at = text, app[:60], time.time()
            if fingerprint == self._m.fingerprint:
                return {"looking": True, "new_items": []}
            self._m.fingerprint = fingerprint
            new_items = []
            for h in findings:
                key = (h["key"], h["line"])
                if key in self._m.seen:
                    continue
                self._m.seen.add(key)
                h["at"] = time.strftime("%H:%M:%S")
                new_items.append(h)
            self._m.alerts = (new_items + self._m.alerts)[:MAX_ALERTS]
            if len(self._m.seen) > 500:
                self._m.seen = set(list(self._m.seen)[-200:])
        return {"looking": True, "new_items": new_items}

    def text(self) -> tuple[str, str]:
        """(masked text, app) of the last thing seen, if it is recent and White is looking."""
        with self._lock:
            self._expire()
            if not self.looking or self.pause:
                return "", ""
            return self._m.text, self._m.app

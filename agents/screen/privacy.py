"""Which windows White must never look at. Same list as brain/white/screen.py, plus common banks."""

from __future__ import annotations

# If the window title or the process contains any of these, nothing is captured.
PRIVATE = (
    # password managers: out of White's reach
    "bitwarden", "vaultwarden", "keepass", "keepassxc", "1password", "lastpass", "dashlane", "proton pass",
    "nordpass", "enpass", "roboform", "keeper", "password manager", "credential manager",
    # passwords and logins
    "password", "passwd", "log in", "login", "sign in", "authentication", "2fa", "verification code",
    "windows security", "user account control",
    # banking and payments
    "bank", "banking", "my account", "paypal", "revolut", "n26", "wise.com", "card", "secure payment",
    "checkout", "stripe", "coinbase", "binance", "kraken", "metamask", "ledger", "tax agency",
    # common banks
    "santander", "bbva", "barclays", "hsbc", "lloyds", "natwest", "monzo", "chase", "wells fargo", "citi",
    "capital one", "ing direct", "deutsche", "bnp paribas", "unicredit", "caixabank", "sabadell",
)


def flat(text: str) -> str:
    """Lower case and without accents, to compare."""
    t = (text or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ü", "u"), ("ñ", "n")):
        t = t.replace(a, b)
    return t


def extra_words(value: str) -> tuple[str, ...]:
    """PRIVATE_WORDS of the settings file: your bank or anything else, separated by commas."""
    return tuple(flat(word.strip()) for word in (value or "").split(",") if word.strip())


def is_private(title: str, process: str = "", extra: tuple[str, ...] = ()) -> bool:
    t = flat(f"{title} {process}")
    return any(p in t for p in PRIVATE + extra)

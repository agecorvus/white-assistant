"""Clear messages: every "I can't" says what is missing and how to get it (robustness)."""

import re
from pathlib import Path

from white.gaps import COMPONENTS, KINDS, missing, no_available

from .test_tools import do_white


def test_missing_says_kind_and_how():
    r = missing("I can't turn on the TV", "hardware", "a smart plug")
    assert not r.ok and r.text == "I can't turn on the TV. Hardware is missing: a smart plug."
    assert r.data["missing"] == {"kind": "hardware", "what": "I can't turn on the TV", "how": "a smart plug"}


def test_every_component_has_a_known_kind():
    for name, (what, kind, how) in COMPONENTS.items():
        assert kind in KINDS and what and len(how) > 15, name
        assert no_available(name).data["missing"]["kind"] == kind


def test_without_parts_the_tool_says_what_missing(tmp_path, db):
    j = do_white(tmp_path, db)   # no reminders, devices or fleet connected
    for name, params in [("list_reminders", {}), ("network_devices", {}), ("network_map", {})]:
        res, _ = j.run(name, params, "user", "panel")
        assert not res.ok and "missing" in res.data, name


def test_without_ai_says_what_ago_missing(tmp_path, db):
    j = do_white(tmp_path, db)
    r = j.message("write me a poem about servers", "panel")
    assert "put_key.sh" in r.text and "help" in r.text


def test_no_vague_messages_left():
    root = Path(__file__).resolve().parent.parent / "white"
    vagos = []
    for f in root.rglob("*.py"):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r'Result\("[^"]*(is|are) not available\.?"', line):
                vagos.append(f"{f.name}:{n}")
    assert vagos == []

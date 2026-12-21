from types import SimpleNamespace

import pytest

from white import home as c
from white.tools import houses  # noqa: F401
from white.tools.base import LOG


def test_home_basic_works():
    home = c.generate({})
    assert c.simulate(home)["status"] in ("works", "works with warnings")
    assert c.budget(home)["total"] > 0


def test_two_floors_need_a_staircase():
    home = c.generate({"floors": 2})
    assert any(e["kind"] == "ladder" for e in home["elements"])
    home["elements"] = [e for e in home["elements"] if e["kind"] != "ladder"]
    assert c.simulate(home)["status"] == "does not work"


def test_without_roof_warns_and_room_odd_fails():
    home = c.generate({"roof": False, "rooms": ["living room", "kitchen", "dormitorio", "bathroom"]})
    assert c.simulate(home)["status"] == "works with warnings"
    with pytest.raises(c.ErrorHome):
        c.generate({"rooms": ["piscina"]})
    with pytest.raises(c.ErrorHome):
        c.generate({"floors": 5})


def test_save_and_open(tmp_path):
    home = c.generate({"floors": 2})
    path = c.save(tmp_path, "My house", home)
    assert path.parent == tmp_path / c.FOLDER and path.with_suffix(".md").exists()
    assert c.launch(tmp_path, "my house")["floors"] == 2
    with pytest.raises(c.ErrorHome):
        c.launch(tmp_path, "other")


def test_tools_are_not_control_and_work(tmp_path):
    for n in ("design_home", "save_home", "open_home"):
        assert n in LOG
    ctx = SimpleNamespace(projects=SimpleNamespace(own=tmp_path))
    r = LOG["save_home"].function(ctx, {"name": "Trial"}) if hasattr(LOG["save_home"], "function") else None
    if r is not None:
        assert r.ok
    assert not LOG["design_home"].control

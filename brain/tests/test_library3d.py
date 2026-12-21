"""3D model library: index, search without AI, safe file and notes."""

from white.library3d import Library3D


def mount(tmp_path):
    root = tmp_path / "m"
    for rel in ["sources/kicad-packages3D/Package_TO_SOT_THT.3dshapes/TO-92_Inline.step",
                "converted/kicad-packages3D/Package_TO_SOT_THT.3dshapes/TO-92_Inline.glb",
                "sources/FreeCAD-library/Mechanical Parts/Valves/ball_valve_DN25.stl",
                "sources/FreeCAD-library/Mechanical Parts/Gears/spur_gear_20t.stl",
                "sources/NASA-3D-Resources/3D Models/Cassini/Cassini.glb",
                "sources/NASA-3D-Resources/.git/object.glb"]:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 10)
    (tmp_path / "data").mkdir()
    b = Library3D(root, tmp_path / "data")
    return b, b.index_all()


def test_indexes_it_visible_without_git_ni_step(tmp_path):
    b, n = mount(tmp_path)
    assert n == 4  # not the STEP (its GLB is there), nor what is in .git
    assert b.summary()["categories"] == {"mechanics": 2, "electronics": 1, "space": 1}


def test_looks_up_everyday_words(tmp_path):
    b, _ = mount(tmp_path)
    assert [m["name"] for m in b.search("a valve")] == ["ball_valve_DN25"]
    assert [m["name"] for m in b.search("gears")] == ["spur_gear_20t"]
    assert b.search("transistor to-92")[0]["scale"] == "m"
    assert b.search("cassini")[0]["category"] == "space"
    assert b.search("of the") == [] and b.search("zzz") == []


def test_file_stays_inside_the_library(tmp_path):
    b, _ = mount(tmp_path)
    m = b.search("valve")[0]
    assert b.file(m["id"]).name == "ball_valve_DN25.stl"
    with b._conn() as c:
        c.execute("UPDATE models SET path = '../../etc/passwd' WHERE id = ?", (m["id"],))
    assert b.file(m["id"]) is None
    assert b.file(9999) is None


def test_notes_purpose_the_vault(tmp_path):
    b, _ = mount(tmp_path)
    notes = b.notes()
    assert "3D models/3D model library.md" in notes
    assert "| Valves | FreeCAD-library | 1 | ball_valve_DN25 |" in notes["3D models/Mechanics (3D models).md"]


def test_rule_and_tool(tmp_path, db):
    from .test_orchestrator import mount as mount_white
    j, fake = mount_white(tmp_path, db, [])
    r = j.message("search for a valve model", "panel")
    assert r.via == "rule:model3d" and "3D model library" in r.text  # without a library: says what is missing
    j.library3d, _ = mount(tmp_path)
    r = j.message("find me a 3d model of a gear", "panel")
    assert r.data["models3d"][0]["name"] == "spur_gear_20t" and fake.calls == []


def test_glb_nasa_decompressed_uses_size_automatic():
    from pathlib import Path
    from white.library3d import _info
    f = _info(Path("converted/NASA-3D-Resources/3D Models/Global Hawk/Global Hawk.glb"))
    assert (f["scale"], f["axis"], f["category"]) == ("auto", "y", "space")
    f = _info(Path("converted/kicad-packages3D/Resistor_SMD.3dshapes/R_0603_1608Metric.glb"))
    assert (f["scale"], f["axis"]) == ("m", "z")


def test_rules_of_exploded(tmp_path, db):
    from .test_orchestrator import mount as mount_white
    j, fake = mount_white(tmp_path, db, [])
    cases = {
        "take the satellite apart": ("explode", ""),
        "exploded view": ("explode", ""),
        "put it back together": ("mount", ""),
        "remove the casing": ("launch", ""),
        "show me what is inside the satellite": ("launch", ""),
        "remove this part": ("remove", ""),
        "remove the solar panels": ("remove", "solar panels"),
        "focus the chips on the panel side": ("focus", "chips"),
        "focus the antenna": ("focus", "antenna"),
    }
    for text, (action, what) in cases.items():
        r = j.message(text, "panel")
        assert r.via == "rule:exploded", text
        assert r.data["exploded"] == {"action": action, "what": what}, text
    # It does not steal from other rules or the AI what is not about the workshop.
    assert j.message("remove the silence", "panel").via == "rule:remove_silence"
    assert j.message("remove the reminder 3", "panel").via != "rule:exploded"
    assert fake.calls == []


def test_synonyms_short_ones_only_how_word_entire(tmp_path):
    """"c" (capacitor) or "to" (transistor) cannot match "Scale Models/cap" or "ink"."""
    root = tmp_path / "m"
    for rel in ["sources/FreeCAD-library/Scale Models/Misc/ink.stl",
                "sources/FreeCAD-library/Scale Models/Misc/cap.stl",
                "converted/kicad-packages3D/Capacitor_SMD.3dshapes/C_0603_1608Metric.glb",
                "converted/kicad-packages3D/Package_TO_SOT_THT.3dshapes/TO-220-3_Vertical.glb"]:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 10)
    (tmp_path / "data").mkdir()
    b = Library3D(root, tmp_path / "data")
    b.index_all()
    assert [m["name"] for m in b.search("capacitor")] == ["C_0603_1608Metric"]
    assert [m["name"] for m in b.search("transistor")] == ["TO-220-3_Vertical"]


def test_commands_of_size_and_turn(tmp_path, db):
    from .test_orchestrator import mount as mount_white
    j, fake = mount_white(tmp_path, db, [])
    cases = {
        "make it smaller": ("scale_by", 0.7),
        "make it much smaller": ("scale_by", 0.5),
        "make it bigger": ("scale_by", 1.429),
        "make it twice as big": ("scale_by", 2.0),
        "make it half the size": ("scale_by", 0.5),
        "rotate 90 degrees to the left": ("rotate", -90.0),
        "delete that part from the workshop": ("delete", None),
        "move the part 5 cm to the right": ("move", 5.0),
        "raise it 3 centimetres": ("move", 3.0),
        "rotate 45 degrees on the x axis": ("rotate", 45.0),
    }
    for text, (action, value) in cases.items():
        r = j.message(text, "panel")
        assert r.data["exploded"]["action"] == action, text
        if value is not None:
            assert abs(r.data["exploded"]["value"] - value) < 0.01, text
    assert fake.calls == []


def test_create_model3d_rejects_code_dangerous(tmp_path, db):
    from types import SimpleNamespace
    from white.tools.workshop import create_model3d
    ctx = SimpleNamespace(library3d=object(), cfg=SimpleNamespace(dir_data=tmp_path))
    r = create_model3d(ctx, {"name": "x", "code": "import os\nresultado = 1"})
    assert not r.ok and "import" in r.text
    r = create_model3d(ctx, {"name": "x", "code": "a = 1"})
    assert not r.ok


def test_command_compound_of_workshop(tmp_path):
    """"remove that part and make the other one smaller" is split; a normal sentence is not."""
    # The split is tested with the real API so it does not depend on the Context constructor.
    from fastapi.testclient import TestClient
    from white.main import create_app
    from .conftest import TOKEN, do_config
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        h = {"Authorization": f"Bearer {TOKEN}"}
        r = c.post("/api/message", headers=h, json={"text": "make it smaller and rotate it 90 degrees"}).json()
        assert r["via"] == "rule:workshop_several"
        assert len(r["data"]["several"]) == 2
        r = c.post("/api/message", headers=h, json={"text": "how are you and thanks"}).json()
        assert r["via"] != "rule:workshop_several"

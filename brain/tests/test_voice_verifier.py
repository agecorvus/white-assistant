from white import server_voice as vs


def _clean():
    vs._verif.update({"fingerprint": None, "changes": 0, "last_change": None, "reason": "", "phrases": 0})


def test_same_voice_is_not_a_change():
    _clean()
    vs._note_voice("eleven:sarah")
    vs._note_voice("eleven:sarah")
    assert vs._verif["changes"] == 0 and vs._verif["phrases"] == 2


def test_voice_change_is_recorded():
    _clean()
    vs._note_voice("eleven:sarah")
    vs._note_voice("piper", "ElevenLabs failed")
    e = vs.status_voice()
    assert e["changes"] == 1 and e["current"] == "piper" and e["reason"] == "ElevenLabs failed"
    assert e["last_change"]

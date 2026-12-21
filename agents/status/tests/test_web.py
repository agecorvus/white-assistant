"""Opening pages and apps on a Linux desktop."""

from white_agent.tasks import do_task


def test_linux_open_url_and_app_in_trial():
    cfg = {"ACTIONS": "open_url,open_app,open_workshop", "DOMAINS": "example.com", "APPS": "notes=gedit"}
    ok, txt = do_task(cfg, {"action": "open_url", "params": {"url": "https://example.com"}, "trial": True})
    assert ok and "xdg-open" in txt
    ok, _ = do_task(cfg, {"action": "open_url", "params": {"url": "ftp://example.com"}, "trial": True})
    assert not ok
    ok, txt = do_task(cfg, {"action": "open_app", "params": {"app": "notes"}, "trial": True})
    assert ok and "gedit" in txt
    ok, _ = do_task(cfg, {"action": "open_app", "params": {"app": "other"}, "trial": True})
    assert not ok

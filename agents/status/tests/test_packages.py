"""Installing packages with PackageKit (pkcon is faked)."""

from white_agent import shell
from white_agent.tasks import do_task


class PkconFake:
    """Fakes pkcon: htop available, curl installed."""
    def __init__(self):
        self.installed = {"curl"}
        self.commands = []

    def __call__(self, command, wait=30):
        self.commands.append(command)
        if command[:2] == ["pkcon", "--version"]:
            return True, "1.2.8"
        if command[:3] == ["pkcon", "-p", "resolve"]:
            p = command[3]
            if p not in ("htop", "curl"):
                return True, "Resolving                     [=========================]"
            status = "Installed" if p in self.installed else "Available"
            return True, f"Resolving\n{status}   \t{p}-3.2.2-1.x86_64 (fedora)\tinteractive process viewer"
        if command[:4] == ["pkcon", "-y", "-p", "install"]:
            self.installed.add(command[4])
            return True, "Finished"
        if command[:4] == ["pkcon", "-y", "-p", "remove"]:
            self.installed.discard(command[4])
            return True, "Finished"
        return False, "?"


def test_packages(monkeypatch):
    fake = PkconFake()
    monkeypatch.setattr(shell, "output", fake)
    monkeypatch.setattr(shell, "is_truenas", lambda: False)
    cfg = {"ACTIONS": "search_package,install_package,uninstall_package"}
    ok, text = do_task(cfg, {"action": "search_package", "params": {"package": "htop"}})
    assert ok and "not installed" in text
    ok, text = do_task(cfg, {"action": "install_package", "params": {"package": "htop"}, "trial": True})
    assert ok and text.startswith("I would do: install htop") and "htop" not in fake.installed
    ok, text = do_task(cfg, {"action": "install_package", "params": {"package": "htop"}})
    assert ok and "uninstall_package htop" in text and "htop" in fake.installed
    ok, text = do_task(cfg, {"action": "install_package", "params": {"package": "curl"}})
    assert not ok and "already installed" in text
    ok, text = do_task(cfg, {"action": "install_package", "params": {"package": "nosuchthing"}})
    assert not ok and "not in the repositories" in text
    ok, text = do_task(cfg, {"action": "install_package", "params": {"package": "htop; rm -rf /"}})
    assert not ok and "Invalid" in text
    # Without permission in ACTIONS, nothing.
    ok, _ = do_task({"ACTIONS": "search_package"}, {"action": "uninstall_package", "params": {"package": "curl"}})
    assert not ok and "curl" in fake.installed
    # Never on TrueNAS.
    monkeypatch.setattr(shell, "is_truenas", lambda: True)
    ok, text = do_task(cfg, {"action": "install_package", "params": {"package": "htop"}})
    assert not ok and "install_app" in text

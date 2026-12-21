"""Pruebas del agente de estado (cómo ejecutarlas: ver CLAUDE.md)."""

import json

import status_agent as ag


def test_read_config(tmp_path):
    f = tmp_path / "a.env"
    f.write_text("# comentario\nEQUIPO=pihole\nAGENTE_TOKEN='abc'\nSERVICIOS=a, b\n")
    cfg = ag.read_config(str(f))
    assert cfg["MACHINE"] == "pihole" and cfg["AGENT_TOKEN"] == "abc"
    assert ag.listing(cfg["SERVICES"]) == ["a", "b"]


def test_report_basic(tmp_path):
    inf = ag.report({"DISKS": "/,/no-exists"})
    assert 0 <= inf["cpu"]["usage_pct"] <= 100
    assert 0 < inf["ram"]["usage_pct"] < 100
    assert inf["disks"][1] == {"point": "/no-exists", "error": "no existe"}
    json.dumps(inf)  # se puede enviar tal cual


def test_bot_extras(tmp_path):
    (tmp_path / "bot-btc.json").write_text('{"estado": "ok", "pnl_dia": 1.5}')
    (tmp_path / "broken.json").write_text("{no es json")
    extra = ag.read_extra(str(tmp_path))
    assert extra[0]["name"] == "bot-btc" and extra[0]["pnl_day"] == 1.5
    assert extra[1]["status"] == "JSON ilegible"


def test_service_that_does_not_exist():
    r = ag.measure_services(["service-what-no-exists-white"])
    assert r[0]["status"] != "active"


# ---------- tareas (fase 2 bis) ----------

def test_read_only_by_default():
    assert ag.permitted({}) == list(ag.READING)
    assert "terminal" not in ag.permitted({"ACTIONS": "terminal,restart_service"})
    assert ag.permitted({"ACTIONS": "disk_space,delete", "TERMINAL": "1"}) == ["disk_space", "terminal"]


def test_rejects_what_is_not_in_the_list():
    ok, output = ag.do_task({}, {"action": "restart_service", "params": {"service": "ssh"}})
    assert not ok and "no permite" in output
    ok, output = ag.do_task({}, {"action": "terminal", "params": {"command": "id"}})
    assert not ok
    ok, _ = ag.do_task({}, {"action": "service_status", "params": {"service": "x; reboot"}})
    assert not ok
    ok, _ = ag.do_task({}, {"action": "ping", "params": {"host": "1.1.1.1 && reboot"}})
    assert not ok


def test_disk_space():
    ok, output = ag.do_task({"DISKS": "/"}, {"action": "disk_space", "params": {}})
    assert ok and "GB libres" in output


def test_terminal_trial_does_not_run(tmp_path):
    stamp = tmp_path / "stamp"
    cfg = {"TERMINAL": "1"}
    ok, output = ag.do_task(cfg, {"action": "terminal", "params": {"command": f"touch {stamp}"}, "trial": True})
    assert ok and "Haría" in output and not stamp.exists()
    ok, output = ag.do_task(cfg, {"action": "terminal", "params": {"command": f"touch {stamp} && echo hecho"}})
    assert ok and output == "fact" and stamp.exists()


def test_log():
    r = ag.data_log({"ACTIONS": "disk_space"})
    assert r["capacities"] == ["disk_space"] and r["version"] == ag.VERSION and r["system"]


def test_attend_returns_results(monkeypatch):
    sent = []
    monkeypatch.setattr(ag, "_request", lambda cfg, path, body=None: sent.append((path, body)) or {})
    ag.attend({}, [{"id": 7, "action": "disk_space", "params": {}}, "junk", {"without": "id"}])
    assert len(sent) == 1 and sent[0][0] == "/api/agents/tasks/7/result"
    assert sent[0][1]["ok"] is True


def test_read_arp(tmp_path):
    f = tmp_path / "arp"
    f.write_text(
        "IP address       HW type     Flags       HW address            Mask     Device\n"
        "192.168.1.1      0x1         0x2         AA:BB:CC:00:11:22     *        eno1\n"
        "192.168.1.77     0x1         0x0         00:00:00:00:00:00     *        eno1\n"
        "172.16.0.2       0x1         0x2         02:42:ac:10:00:02     *        br-abc\n"
        "linea rota\n")
    v = ag.read_arp(str(f))
    assert v == [{"ip": "192.168.1.1", "mac": "aa:bb:cc:00:11:22", "interface": "eno1"},
                 {"ip": "172.16.0.2", "mac": "02:42:ac:10:00:02", "interface": "br-abc"}]
    assert ag.read_arp(str(tmp_path / "no-exists")) == []
    assert "neighbors" in ag.report({"ARP": "1"}) and "neighbors" not in ag.report({})


def _fake_midclt(monkeypatch, apps, cpu="0.50%"):
    """Simula midclt y docker stats; apunta lo que se ejecuta."""
    completed = []

    def output(command, wait=30):
        completed.append(command)
        if command[:3] == ["midclt", "call", "app.query"]:
            return True, json.dumps(apps)
        if command[:3] == ["midclt", "call", "app.upgrade_summary"]:
            return True, json.dumps({"upgrade_human_version": "2026.12.0_2.0.44", "changelog": "Arreglos varios"})
        if command[:2] == ["docker", "stats"]:
            return True, f"ix-{apps[0]['name']}-{apps[0]['name']}-1\t{cpu}\nix-otra-1\t90%"
        if command[:4] == ["midclt", "call", "-j", "app.upgrade"]:
            apps[0].update(upgrade_available=False, human_version="2026.12.0_2.0.44")
            return True, "null"
        return False, "orden inesperada"
    monkeypatch.setattr(ag, "_output", output)
    return completed


def _app():
    return [{"name": "cloudflared", "state": "RUNNING", "upgrade_available": True,
             "version": "2.0.43", "human_version": "2026.11.2_2.0.43"}]


def test_check_updates(monkeypatch):
    _fake_midclt(monkeypatch, _app())
    ok, text = ag.do_task({}, {"action": "check_updates"})
    assert ok and "cloudflared" in text and "2026.12.0_2.0.44" in text and "Arreglos varios" in text


def test_update_app_trial_does_not_change_nothing(monkeypatch):
    completed = _fake_midclt(monkeypatch, _app())
    cfg = {"ACTIONS": "update_app"}
    ok, text = ag.do_task(cfg, {"action": "update_app", "params": {"app": "cloudflared"}, "trial": True})
    assert ok and "Haría" in text and "no está en uso" in text and "2.0.43" in text
    assert not any("app.upgrade" in o for o in completed)


def test_update_app_for_real_and_when_busy(monkeypatch):
    cfg = {"ACTIONS": "update_app"}
    task = {"action": "update_app", "params": {"app": "cloudflared"}}
    _fake_midclt(monkeypatch, _app(), cpu="35%")
    ok, text = ag.do_task(cfg, task)
    assert not ok and "en uso" in text
    completed = _fake_midclt(monkeypatch, _app())
    ok, text = ag.do_task(cfg, task)
    assert ok and "de 2026.11.2_2.0.43 a 2026.12.0_2.0.44" in text and "rollback" in text
    assert ["midclt", "call", "-j", "app.upgrade", "cloudflared",
            '{"app_version": "latest", "snapshot_hostpaths": true}'] in completed
    # Sin permiso en ACCIONES, nada.
    assert not ag.do_task({}, task)[0]


# ---------- energía (fase 4, PC) ----------

def _pc(monkeypatch):
    """Simula el PC: registra las órdenes en vez de ejecutarlas."""
    completed = {"output": [], "diferidas": []}
    monkeypatch.setattr(ag, "_output", lambda command, *a, **k: (completed["output"].append(command), (True, ""))[1])
    monkeypatch.setattr(ag, "_deferred", lambda command, wait: completed["diferidas"].append((command, wait)))
    cfg = {"ACTIONS": "turn_off_machine,restart_machine,suspend_machine,change_system", "WAIT_POWER": "3"}
    return cfg, completed


def test_power_trial_does_nothing(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    ok, text = ag.do_task(cfg, {"action": "turn_off_machine", "params": {}, "trial": True})
    assert ok and "turn_off" in text and "3 s" in text
    assert completed["diferidas"] == []
    assert all(o[0] == "loginctl" for o in completed["output"])


def test_real_power_action_is_postponed(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    ok, text = ag.do_task(cfg, {"action": "restart_machine", "params": {}, "trial": False})
    assert ok and "restart" in text
    assert completed["diferidas"] == [(["systemctl", "reboot"], 3.0)]


def test_change_system_chooses_boot_and_restarts(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    ok, text = ag.do_task(cfg, {"action": "change_system", "params": {"system": "windows"}, "trial": False})
    assert ok and "windows" in text
    assert ["systemctl", "start", "white-choose-boot@windows.service"] in completed["output"]
    assert completed["diferidas"] == [(["systemctl", "reboot"], 3.0)]


def test_change_system_rejects_other(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    for wrong in ("macos", "windows; rm -rf /", ""):
        ok, text = ag.do_task(cfg, {"action": "change_system", "params": {"system": wrong}, "trial": False})
        assert not ok and "no válido" in text
    assert completed == {"output": [], "diferidas": []}


def test_change_system_does_not_restart_on_failure(monkeypatch):
    cfg, completed = _pc(monkeypatch)
    monkeypatch.setattr(ag, "_output", lambda command, *a, **k: (False, "Access denied"))
    ok, text = ag.do_task(cfg, {"action": "change_system", "params": {"system": "fedora"}, "trial": False})
    assert not ok and "Access denied" in text
    assert completed["diferidas"] == []


def test_power_outside_the_allowlist(monkeypatch):
    _, completed = _pc(monkeypatch)
    ok, text = ag.do_task({"ACTIONS": "ping"}, {"action": "turn_off_machine", "params": {}, "trial": False})
    assert not ok and "no permite" in text
    assert completed["diferidas"] == []


# ---------- administración: paquetes y apps del catálogo ----------

class PkconFake:
    """Simula pkcon: htop disponible, curl instalado."""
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
    monkeypatch.setattr(ag, "_output", fake)
    monkeypatch.setattr(ag, "_is_truenas", lambda: False)
    cfg = {"ACTIONS": "search_package,install_package,uninstall_package"}
    ok, text = ag.do_task(cfg, {"action": "search_package", "params": {"package": "htop"}})
    assert ok and "no instalado" in text
    ok, text = ag.do_task(cfg, {"action": "install_package", "params": {"package": "htop"}, "trial": True})
    assert ok and text.startswith("Haría: instalar htop") and "htop" not in fake.installed
    ok, text = ag.do_task(cfg, {"action": "install_package", "params": {"package": "htop"}})
    assert ok and "desinstalar_paquete htop" in text and "htop" in fake.installed
    ok, text = ag.do_task(cfg, {"action": "install_package", "params": {"package": "curl"}})
    assert not ok and "ya está instalado" in text
    ok, text = ag.do_task(cfg, {"action": "install_package", "params": {"package": "noexiste"}})
    assert not ok and "no existe" in text
    ok, text = ag.do_task(cfg, {"action": "install_package", "params": {"package": "htop; rm -rf /"}})
    assert not ok and "no válido" in text
    # Sin permiso en ACCIONES, nada.
    ok, _ = ag.do_task({"ACTIONS": "search_package"}, {"action": "uninstall_package", "params": {"package": "curl"}})
    assert not ok and "curl" in fake.installed
    # En el TrueNAS, nunca.
    monkeypatch.setattr(ag, "_is_truenas", lambda: True)
    ok, text = ag.do_task(cfg, {"action": "install_package", "params": {"package": "htop"}})
    assert not ok and "install_app" in text


def test_install_app_ago_snapshot_before(monkeypatch):
    calls = []

    def midclt(*args, wait=60):
        calls.append(args[0])
        if args[0] == "app.available":
            return [{"name": "jellyfin", "train": "community", "latest_app_version": "10.10"}], ""
        if args[0] == "app.query":
            return [{"name": "immich"}], ""
        if args[0] == "docker.config":
            return {"pool": "jellyfin"}, ""
        if args[0] == "zfs.snapshot.create":
            return {"name": "x"}, ""
        return None, "?"
    monkeypatch.setattr(ag, "_midclt", midclt)
    monkeypatch.setattr(ag, "_output", lambda command, wait=30: (True, "{}"))
    cfg = {"ACTIONS": "install_app"}
    ok, text = ag.do_task(cfg, {"action": "install_app", "params": {"app": "jellyfin"}, "trial": True})
    assert ok and "snapshot jellyfin/ix-apps@white-antes-instalar-jellyfin" in text
    assert "zfs.snapshot.create" not in calls
    ok, text = ag.do_task(cfg, {"action": "install_app", "params": {"app": "jellyfin"}})
    assert ok and "Snapshot previo" in text and "zfs.snapshot.create" in calls
    ok, text = ag.do_task(cfg, {"action": "install_app", "params": {"app": "immich"}})
    assert not ok and "ya está instalada" in text


def test_status_by_cgroup_without_unit_is_unknown():
    import status_agent as a
    assert a._status_by_cgroup("service-what-no-exists-xyz") == "unknown"


# ---------- agente de Windows (tareas) ----------

def _win():
    import importlib.util, pathlib
    path = pathlib.Path(__file__).parent / "windows" / "windows_agent.py"
    if not path.exists():
        path = pathlib.Path("/a/windows/windows_agent.py")
    spec = importlib.util.spec_from_file_location("windows_agent", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_windows_without_tasks_accepts_nothing():
    w = _win()
    assert w.permitted({}) == []
    assert w.do_task({}, {"action": "turn_off_machine"})[0] is False


def test_windows_terminal_only_with_permission():
    w = _win()
    assert "terminal" not in w.permitted({"TASKS": "1", "ACTIONS": "ping,terminal"})
    assert "terminal" in w.permitted({"TASKS": "1", "TERMINAL": "1"})


def test_windows_open_app_only_of_the_listing():
    w = _win()
    cfg = {"TASKS": "1", "ACTIONS": "open_app", "APPS": "bloc=notepad.exe"}
    ok, txt = w.do_task(cfg, {"action": "open_app", "params": {"app": "cmd"}})
    assert not ok and "APPS" in txt
    assert w.do_task(cfg, {"action": "open_app", "params": {"app": "bloc"}, "trial": True})[0]


def test_windows_power_in_trial_does_not_run():
    w = _win()
    cfg = {"TASKS": "1", "ACTIONS": "turn_off_machine"}
    ok, txt = w.do_task(cfg, {"action": "turn_off_machine", "trial": True})
    assert ok and "shutdown" in txt


def test_windows_change_system():
    w = _win()
    cfg = {"TASKS": "1", "ACTIONS": "change_system"}
    assert w.do_task(cfg, {"action": "change_system", "params": {"system": "windows"}})[0]
    ok, txt = w.do_task(cfg, {"action": "change_system", "params": {"system": "macos"}})
    assert not ok and "no válido" in txt


# ---------- Wake-on-LAN desde pihole ----------

def test_wol_trial_does_not_send_nothing(monkeypatch):
    def no_socket(*a, **k):
        raise AssertionError("en prueba no se debe abrir ningún socket")
    monkeypatch.setattr(ag.socket, "socket", no_socket)
    cfg = {"ACTIONS": "turn_on_machine"}
    ok, text = ag.do_task(cfg, {"action": "turn_on_machine", "params": {"mac": "aa:bb:cc:dd:ee:ff"}, "trial": True})
    assert ok and "Haría" in text


def test_wol_sends_package_magic(monkeypatch):
    sent = []

    class SocketFake:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def setsockopt(self, *a): pass
        def sendto(self, data, target): sent.append((data, target))

    monkeypatch.setattr(ag.socket, "socket", SocketFake)
    cfg = {"ACTIONS": "turn_on_machine"}
    ok, _ = ag.do_task(cfg, {"action": "turn_on_machine", "params": {"mac": "aa:bb:cc:dd:ee:ff"}, "trial": False})
    assert ok and len(sent) == 1
    data, target = sent[0]
    assert target == ("255.255.255.255", 9)
    assert len(data) == 102
    assert data[:6] == b"\xff" * 6
    assert data[6:] == bytes.fromhex("aabbccddeeff") * 16


def test_wol_rejects_mac_invalid():
    cfg = {"ACTIONS": "turn_on_machine"}
    ok, _ = ag.do_task(cfg, {"action": "turn_on_machine", "params": {"mac": "no-es-mac"}, "trial": True})
    assert not ok


def test_open_url_only_http_and_domains_allowed():
    w = _win()
    cfg = {"TASKS": "1", "ACTIONS": "open_url,open_chrome,open_workshop", "DOMAINS": "example.com",
           "WHITE_URL": "http://192.168.1.10:8700"}
    ok, txt = w.do_task(cfg, {"action": "open_url", "params": {"url": "https://www.example.com/x"}, "trial": True})
    assert ok and txt.startswith("Haría")
    for wrong in ("file:///etc/passwd", "javascript:alert(1)", "https://other.org/", "https://a@example.com/",
                 "https://example.com/\nx", "https://example.com/ x", "https://evil-example.com/"):
        ok, txt = w.do_task(cfg, {"action": "open_url", "params": {"url": wrong}, "trial": True})
        assert not ok, wrong
    ok, txt = w.do_task(cfg, {"action": "open_chrome", "params": {"url": "https://example.com"}, "trial": True})
    assert ok and "Chrome" in txt
    ok, txt = w.do_task(cfg, {"action": "open_workshop", "params": {}, "trial": True})
    assert ok and "192.168.1.10:8700" in txt
    assert txt.endswith("/#workshop"), txt
    ok, txt = w.do_task(cfg, {"action": "open_workshop", "params": {"view": "camera"}, "trial": True})
    assert ok and txt.endswith("/#camera"), txt
    ok, _ = w.do_task({**cfg, "DOMAINS": ""}, {"action": "open_url", "params": {"url": "https://example.com"}, "trial": True})
    assert not ok  # sin DOMINIOS no se abre nada


def test_linux_open_url_and_app_in_trial():
    cfg = {"ACTIONS": "open_url,open_app,open_workshop", "DOMAINS": "example.com", "APPS": "bloc=gedit"}
    ok, txt = ag.do_task(cfg, {"action": "open_url", "params": {"url": "https://example.com"}, "trial": True})
    assert ok and "xdg-open" in txt
    ok, _ = ag.do_task(cfg, {"action": "open_url", "params": {"url": "ftp://example.com"}, "trial": True})
    assert not ok
    ok, txt = ag.do_task(cfg, {"action": "open_app", "params": {"app": "bloc"}, "trial": True})
    assert ok and "gedit" in txt
    ok, _ = ag.do_task(cfg, {"action": "open_app", "params": {"app": "other"}, "trial": True})
    assert not ok

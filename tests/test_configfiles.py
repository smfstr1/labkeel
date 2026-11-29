"""Settings → Configuration files (configfiles.py): the switches written into LabKeel's compose file, the checks
before a save, the password, the old version kept, a file changed meanwhile, and applying a compose file."""
import json
import re
import time

import pytest

import configfiles
import main
import selfupdate
from conftest import PASSWORD

COMPOSE = """\
services:
  labkeel:
    image: labkeel
    environment:
      - LABKEEL_ALLOW_FILE_CHANGES=0   # 1 = upload, edit, move and delete files on the Files page
      - "LABKEEL_ALLOW_ZFS_CHANGES=1"
      - TZ=Europe/London

    volumes:
      - ./data:/data
"""


def test_switches_change_in_place_and_missing_ones_are_added():
    new = configfiles.with_switches(COMPOSE, "labkeel", {"LABKEEL_ALLOW_FILE_CHANGES": True,
                                                        "LABKEEL_ALLOW_ZFS_CHANGES": False,
                                                        "LABKEEL_ALLOW_RESTART": True, "NOT_A_SWITCH": True})
    assert "      - LABKEEL_ALLOW_FILE_CHANGES=1   # 1 = upload" in new           # value changed, note kept
    assert '      - "LABKEEL_ALLOW_ZFS_CHANGES=0"\n' in new                      # quotes kept
    assert "      - TZ=Europe/London\n      - LABKEEL_ALLOW_RESTART=1    # 1 = restart" in new
    assert "NOT_A_SWITCH" not in new
    assert new.replace("FILE_CHANGES=1", "FILE_CHANGES=0").replace("ZFS_CHANGES=0", "ZFS_CHANGES=1").replace(
        "      - LABKEEL_ALLOW_RESTART=1    # 1 = restart and shut down the machine\n", "") == COMPOSE


def test_switches_in_mapping_style():
    text = "services:\n  labkeel:\n    environment:\n      LABKEEL_ALLOW_RESTART: \"0\"\n      TZ: UTC\n"
    new = configfiles.with_switches(text, "labkeel", {"LABKEEL_ALLOW_RESTART": True, "LABKEEL_ALLOW_ZFS_CHANGES": True})
    assert '      LABKEEL_ALLOW_RESTART: "1"\n' in new and '      LABKEEL_ALLOW_ZFS_CHANGES: "1"    #' in new


class R:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


@pytest.fixture
def machine(monkeypatch, config):
    """LabKeel's compose file on the machine, with the machine's files, Docker Compose and systemd stood in for,
    and changes allowed."""
    path = "/srv/labkeel/docker-compose.yml"
    files, cmds = {path: COMPOSE}, []
    info = {"project": "labkeel", "workdir": "/srv/labkeel", "service": "labkeel", "files": [path]}

    def host(args, timeout=30, input=None):
        cmds.append(args)
        if args[0] == "cat":
            return R(0, files[args[-1]]) if args[-1] in files else R(1, err="No such file")
        if args[:2] == ["sh", "-c"]:
            if "mv -f" in args[2]:
                files[args[5]] = input
            else:
                files[args[4]] = input
            return R()
        if args[0] == "rm":
            files.pop(args[-1], None)
            return R()
        if "config" in args:
            text = files[args[args.index("-f") + 1]]
            if "services: [" in text:
                return R(1, err="services must be a mapping")
            return R(0, "".join(ln.strip()[:-1] + "\n" for ln in text.splitlines() if re.fullmatch(r"  \w+:", ln)))
        if args[0] == "systemd-run":
            return R()
        return R(127, err=f"no fake answer for {args}")
    monkeypatch.setattr(selfupdate, "host", host)
    monkeypatch.setattr(selfupdate, "install_info", lambda fresh=False: (info, None))
    monkeypatch.setattr(configfiles, "ALLOWED", True)
    config('{"title": "Test lab"}')
    return files, cmds, path


def test_the_files_on_offer(machine, client):
    got = client.get("/api/config/files").json()
    assert [f["id"] for f in got["files"]][:2] == ["config", "labkeel"] and got["can_change"]
    f = client.get("/api/config/file/labkeel").json()
    assert f["text"] == COMPOSE and f["path"] == machine[2]
    assert client.get("/api/config/file/nope").status_code == 404


def test_a_compose_file_is_checked_on_a_copy(machine, client):
    files, cmds, path = machine
    r = client.post("/api/config/file/labkeel/check", json={"text": "services: [oops]\n"}).json()
    assert r["problems"] == ["services must be a mapping"] and r["changes"]
    r = client.post("/api/config/file/labkeel/check", json={"text": "services:\n  web:\n    image: x\n"}).json()
    assert "isn't in it any more" in r["problems"][0]
    assert files == {path: COMPOSE}                                    # the copies are gone, the file untouched
    assert all("labkeel-check" in c[c.index("-f") + 1] for c in cmds if "config" in c)


def test_saving_asks_for_the_password_keeps_the_old_one_and_applies(machine, client):
    files, cmds, path = machine
    f = client.get("/api/config/file/labkeel").json()
    new = COMPOSE.replace("TZ=Europe/London", "TZ=UTC")
    body = {"text": new, "hash": f["hash"]}
    assert client.post("/api/config/file/labkeel/save", json=body).status_code == 428
    r = client.post("/api/config/file/labkeel/save", json={**body, "password": PASSWORD})
    assert r.status_code == 200 and files[path] == new
    write = next(c for c in cmds if c[:2] == ["sh", "-c"] and "chown" in c[2])
    assert "--reference" in write[2]                                   # keeps your ownership and permissions
    kept = list((main.DATA_DIR / "config-history" / "labkeel").iterdir())
    assert kept and kept[-1].read_text() == COMPOSE and kept[-1].stat().st_mode & 0o777 == 0o600
    # opened before that save: refused rather than lose it
    assert client.post("/api/config/file/labkeel/save", json=body).status_code == 409
    r = client.post("/api/config/file/labkeel/apply", json={}).json()
    assert r["restarting"] and any(c[0] == "systemd-run" and c[-3:] == ["up", "-d", "labkeel"] for c in cmds)


def test_config_json_must_be_json(machine, client):
    f = client.get("/api/config/file/config").json()
    assert json.loads(f["text"]) == {"title": "Test lab"}
    r = client.post("/api/config/file/config/check", json={"text": '{"title": '}).json()
    assert "isn't valid JSON" in r["problems"][0]
    r = client.post("/api/config/file/config/save", json={"text": "[1]", "hash": f["hash"], "password": PASSWORD})
    assert r.status_code == 400 and "one JSON object" in r.json()["error"]
    r = client.post("/api/config/file/config/save", json={"text": '{"title": "Lab"}', "hash": f["hash"], "password": PASSWORD})
    assert r.status_code == 200 and main.load_config()["title"] == "Lab"


def test_changes_are_off_unless_allowed(machine, client, monkeypatch):
    monkeypatch.setattr(configfiles, "ALLOWED", False)
    f = client.get("/api/config/file/labkeel").json()                 # reading is fine
    r = client.post("/api/config/file/labkeel/save", json={"text": COMPOSE, "hash": f["hash"], "password": PASSWORD})
    assert r.status_code == 403 and "LABKEEL_ALLOW_CONFIG_CHANGES" in r.json()["error"]
    assert client.post("/api/config/file/labkeel/apply", json={"password": PASSWORD}).status_code == 403
    assert client.post("/api/config/file/labkeel/check", json={"text": COMPOSE}).status_code == 403


def test_switches_come_back_to_review(machine, client):
    r = client.post("/api/config/switches", json={"set": {"LABKEEL_ALLOW_RESTART": True}}).json()
    assert "+      - LABKEEL_ALLOW_RESTART=1    # 1 = restart and shut down the machine" in r["changes"]
    assert machine[0][machine[2]] == COMPOSE                           # nothing saved until you do


# --------------------------------------------------------------------------- the switches, without the setting
@pytest.fixture
def locked(machine, monkeypatch):
    """Changing files is off; only the set-up page's switches can change, with proof of getting at the server."""
    import security
    monkeypatch.setattr(configfiles, "ALLOWED", False)
    monkeypatch.setattr(security, "FIRST_RUN", {"user": None, "until": 0})
    monkeypatch.setattr(configfiles, "_code", {"code": None, "until": 0.0, "tries": 0})
    return machine


def apply_switches(client, **extra):
    f = client.post("/api/config/switches", json={"set": {"LABKEEL_ALLOW_RESTART": True}}).json()
    return client.post("/api/config/switches/apply", json={"set": f["switches"], "hash": f["hash"],
                                                           "password": PASSWORD, **extra})


def test_switches_need_a_code_from_the_log(locked, client, capsys):
    files, cmds, path = locked
    assert client.get("/api/config/files").json()["switches_by"] == "code"
    assert apply_switches(client).status_code == 403                    # no code asked for yet
    assert client.post("/api/config/switches/code").json()["minutes"] == 15
    code = next(ln for ln in capsys.readouterr().out.splitlines() if "switches in the browser" in ln).split()[-1]
    assert apply_switches(client, code="WRON-GCOD-E123").status_code == 403
    r = apply_switches(client, code=code.lower().replace("-", " "))     # forgiving about case and spacing
    assert r.status_code == 200 and r.json()["restarting"]
    assert "LABKEEL_ALLOW_RESTART=1" in files[path] and files[path].count("\n") == COMPOSE.count("\n") + 1
    assert apply_switches(client, code=code).status_code == 403           # it works once


def test_a_code_dies_after_five_wrong_tries(locked, client, capsys):
    client.post("/api/config/switches/code")
    code = next(ln for ln in capsys.readouterr().out.splitlines() if "switches in the browser" in ln).split()[-1]
    for _ in range(5):
        apply_switches(client, code="NOPE-NOPE-NOPE")
    assert apply_switches(client, code=code).status_code == 403


def test_the_first_account_may_choose_them_while_setting_up(locked, client, monkeypatch):
    import security
    monkeypatch.setattr(security, "FIRST_RUN", {"user": "admin", "until": time.time() + 60})
    assert client.get("/api/config/files").json()["switches_by"] == "first-run"
    assert apply_switches(client).status_code == 200
    monkeypatch.setattr(security, "FIRST_RUN", {"user": "admin", "until": time.time() - 1})   # an hour later
    assert apply_switches(client).status_code == 403


def test_only_the_switches_go_in_that_way(locked, client):
    files, cmds, path = locked
    f = client.get("/api/config/file/labkeel").json()
    r = client.post("/api/config/file/labkeel/save", json={"text": COMPOSE + "# mine\n", "hash": f["hash"], "password": PASSWORD})
    assert r.status_code == 403 and files[path] == COMPOSE

"""Names for datasets and folders, and the sizes of folders kept straight in a pool (Storage → What's using it)."""
import subprocess
import time

import pytest

import main
import zfsmgr

GB = 10 ** 9


def ds(name, refer=1000 * GB, **kw):
    return {"name": name, "type": "filesystem", "used": refer, "refer": refer, "mounted": "yes", "mountpoint": f"/{name}", **kw}


@pytest.fixture
def pool(monkeypatch):
    box = {"ds": [ds("tank2"), ds("tank2/apps", GB)], "out": "", "rc": 0, "ran": []}

    def host(args, timeout=30):
        box["ran"].append(args)
        return subprocess.CompletedProcess(args, box["rc"], box["out"], "")
    monkeypatch.setattr(zfsmgr, "host", host)
    monkeypatch.setattr(zfsmgr, "pool_list", lambda: {"tank2": "ONLINE", "other": "ONLINE"})
    monkeypatch.setattr(zfsmgr, "datasets", lambda pool, fresh=False: box["ds"])
    zfsmgr._folders.clear()
    yield box
    for p in ("tank2", "other"):
        main.forget_datasets(p)
    zfsmgr._folders.clear()


def du(**sizes):
    return "".join(f"{n * GB}\t/tank2{'/' + p.replace('__', '/') if p != 'total' else ''}\0" for p, n in sizes.items())


def measured(client):
    for _ in range(100):
        r = client.get("/api/zfs/pool/tank2/folders").json()
        if not r["running"]:
            return r
        time.sleep(0.02)
    raise AssertionError("never finished")


def rename(client, key, name):
    return client.put("/api/names", json={"kind": "datasets", "key": key, "name": name})


def test_folders_are_listed_by_size_without_datasets(client, pool):
    pool["out"] = du(Movies__Alien=30, Movies=600, apps=1, TV=399, total=1000)
    r = measured(client)
    assert [(x["path"], x["used"]) for x in r["items"]] == [("Movies", 600 * GB), ("TV", 399 * GB)]
    cmd = pool["ran"][0]
    assert cmd[-2:] == ["--", "/tank2"] and "-x" in cmd and cmd[0] == "nice"
    client.get("/api/zfs/pool/tank2/folders")
    assert len(pool["ran"]) == 1  # remembered, not measured on every look
    client.post("/api/zfs/pool/tank2/folders")
    measured(client)
    assert len(pool["ran"]) == 2


def test_one_folder_holding_everything_is_opened_up():
    got = zfsmgr._parse_du(du(Plex__Movies=600, Plex__TV=390, Plex=991, total=1000), "/tank2")
    assert [x["path"] for x in got] == ["Plex/Movies", "Plex/TV"]
    got = zfsmgr._parse_du(du(Plex__Movies=990, Plex=991, total=1000), "/tank2")
    assert [x["path"] for x in got] == ["Plex"]


def test_when_it_cannot_be_measured(client, pool):
    pool["rc"] = 1
    r = measured(client)
    assert r["items"] == [] and "Couldn't measure" in r["error"]


@pytest.mark.parametrize("root", [{"refer": 5}, {"mounted": "no"}, {"mountpoint": "none"}])
def test_nothing_to_measure(client, pool, root):
    pool["ds"][0].update(root)
    assert client.get("/api/zfs/pool/tank2/folders").json() == {"items": [], "measured": None, "running": False, "error": None}
    assert not pool["ran"]


def test_only_admins_see_folders(users, client, pool):
    from fastapi.testclient import TestClient
    users.create("watcher", "viewer", "a-long-viewer-password")
    v = TestClient(main.app, base_url="https://testserver")
    v.post("/api/login", json={"username": "watcher", "password": "a-long-viewer-password"})
    assert v.get("/api/zfs/pool/tank2/folders").status_code == 403
    assert v.post("/api/zfs/pool/tank2/folders").status_code == 403
    assert not pool["ran"]


def test_names_only_change_what_is_shown(client, pool):
    pool["out"] = du(Movies=600, total=1000)
    measured(client)
    pool["ran"].clear()
    assert rename(client, "tank2//Movies", "Films").status_code == 200
    assert rename(client, "tank2/apps", "Apps for the house").status_code == 200
    assert not pool["ran"]  # ZFS and the files weren't touched
    assert client.get("/api/zfs/pool/tank2/folders").json()["items"][0]["display"] == "Films"
    assert rename(client, "tank2//Movies", "Movies").json()["name"] is None


def test_names_are_unique_within_a_pool(client, pool):
    assert rename(client, "tank2//Movies", "Films").status_code == 200
    assert rename(client, "tank2/apps", "films").status_code == 409
    assert rename(client, "other/apps", "Films").status_code == 200


def test_names_go_when_what_they_name_goes(client, pool):
    for k, n in (("tank2/apps", "A"), ("tank2/apps/db", "B"), ("tank2/apps2", "C"), ("tank2//Movies", "D"), ("other/x", "E")):
        rename(client, k, n)
    main.forget_datasets("tank2/apps")
    assert set(main.load_overrides()["datasets"]) == {"tank2/apps2", "tank2//Movies", "other/x"}
    main.forget_datasets("tank2")
    assert set(main.load_overrides()["datasets"]) == {"other/x"}

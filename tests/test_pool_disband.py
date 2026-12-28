"""Disbanding a pool (Storage → a pool → ⋯ → Disband), and giving a pool a name of its own."""
import subprocess

import pytest
from fastapi.testclient import TestClient

import drivecare
import main
import security
import zfsmgr
from conftest import PASSWORD


def ds(name, refer=98_304, mp=None, **kw):
    return {"name": name, "type": "filesystem", "used": refer, "refer": refer, "mounted": "yes", "mountpoint": mp or f"/{name}", **kw}


class Host:
    """A stand-in for the machine: its datasets and snapshots, and what `find` sees in each folder."""

    def __init__(self):
        self.ds, self.snaps, self.files, self.ran, self.find_fails = [ds("tank")], [], {}, [], False

    def host(self, args, timeout=30):
        self.ran.append(args)
        out, rc = "", 0
        if args[0] == "find":
            skip = [args[i + 1] for i, a in enumerate(args) if a == "-path"]
            out = next((f for f in self.files.get(args[1], []) if f not in skip), "")
            rc = 1 if self.find_fails else 0
        return subprocess.CompletedProcess(args, rc, out, "")

    @property
    def destroyed(self):
        return ["zpool", "destroy", "tank"] in self.ran


@pytest.fixture
def box(monkeypatch):
    h = Host()
    monkeypatch.setattr(zfsmgr, "WRITE", True)
    monkeypatch.setattr(zfsmgr, "host", h.host)
    monkeypatch.setattr(zfsmgr, "pool_list", lambda: {"tank": "ONLINE", "backup": "ONLINE"})
    monkeypatch.setattr(zfsmgr, "datasets", lambda pool, fresh=False: h.ds)
    monkeypatch.setattr(zfsmgr, "pool_snapshots", lambda pool, fresh=False: h.snaps)
    monkeypatch.setattr(zfsmgr, "docker_root", lambda: "/var/lib/docker")
    monkeypatch.setattr(zfsmgr, "container_mounts", lambda include_self=False: [])
    monkeypatch.setattr(drivecare, "forget_pool", lambda *a, **k: None)
    with security._lock:
        security._fresh.clear()
    yield h
    main.forget_name("pools", "tank")


URL = "/api/zfs/pool/tank"


def contents(client):
    r = client.get(f"{URL}/contents")
    assert r.status_code == 200, r.text
    return r.json()


def test_an_empty_pool_needs_only_one_question(client, box):
    box.ds = [ds("tank"), ds("tank/new")]
    box.files = {"/tank": ["/tank/new", "/tank/.zfs"]}  # where another dataset is mounted, and ZFS's own folder
    assert contents(client)["empty"] is True
    assert client.post(f"{URL}/destroy", json={"empty": True}).json() == {"ok": True}
    assert box.destroyed


@pytest.mark.parametrize("change", [
    lambda b: b.files.update({"/tank": ["/tank/photo.jpg"]}),
    lambda b: b.files.update({"/tank": ["/tank/an empty folder"]}),
    lambda b: b.snaps.append({"name": "tank@old"}),
    lambda b: b.ds.append(ds("tank/vm", type="volume")),
    lambda b: b.ds.append(ds("tank/away", mounted="no")),
    lambda b: b.ds.append(ds("tank/locked", mp="none")),
    lambda b: b.ds.append(ds("tank/big", refer=5 << 20)),       # more in it than can be seen
    lambda b: setattr(b, "find_fails", True),                   # couldn't look
    lambda b: b.ds.clear(),
], ids=["a file", "a folder", "a snapshot", "a volume", "not mounted", "no folder", "hidden data", "can't look", "nothing read"])
def test_anything_in_it_or_unsure_is_not_empty(client, box, change):
    change(box)
    assert contents(client)["empty"] is False
    r = client.post(f"{URL}/destroy", json={"empty": True})      # and saying it's empty doesn't get round that
    assert r.status_code == 409 and "something in tank" in r.json()["error"]
    assert not box.destroyed


def test_a_folder_with_pattern_letters_is_matched_as_written(client, box):
    box.ds.append(ds("tank/x", mp="/tank/a*[b]"))
    contents(client)
    assert r"/tank/a\*\[b\]" in next(a for a in box.ran if a[:2] == ["find", "/tank"])


def test_data_needs_the_name_and_the_password(client, box):
    box.files = {"/tank": ["/tank/photo.jpg"]}
    assert client.post(f"{URL}/destroy", json={}).status_code == 409
    assert client.post(f"{URL}/destroy", json={"confirm": "backup", "password": PASSWORD}).status_code == 409
    assert client.post(f"{URL}/destroy", json={"confirm": "tank"}).status_code == 428
    r = client.post(f"{URL}/destroy", json={"confirm": "tank", "password": "wrong"})
    assert r.status_code == 403 and r.headers["x-password"] == "wrong"
    assert not box.destroyed
    assert client.post(f"{URL}/destroy", json={"confirm": "tank", "password": PASSWORD}).status_code == 200
    assert box.destroyed


def test_a_password_given_a_moment_ago_does_not_count(client, box):
    for _ in range(2):  # the first one's password carries on for 10 minutes everywhere else
        assert client.post(f"{URL}/destroy", json={"confirm": "tank"}).status_code == 428
        assert client.post(f"{URL}/destroy", json={"confirm": "tank", "password": PASSWORD}).status_code == 200


def test_a_passkey_counts_once_and_not_for_long(client, box, monkeypatch):
    monkeypatch.setattr(security, "_session_key", lambda request: "me")
    security.passkey_given(None)
    assert client.post(f"{URL}/destroy", json={"confirm": "tank"}).status_code == 200
    assert client.post(f"{URL}/destroy", json={"confirm": "tank"}).status_code == 428
    security.passkey_given(None)
    security._fresh["me"] -= security.FRESH_FOR + 1
    assert client.post(f"{URL}/destroy", json={"confirm": "tank"}).status_code == 428


def test_not_while_something_uses_it(client, box, monkeypatch):
    monkeypatch.setattr(zfsmgr, "container_mounts", lambda include_self=False: [("Immich", "/tank/photos")])
    c = contents(client)
    assert c["users"] == ["Immich"] and "Immich is using it" in c["blocked"]
    for body in ({"empty": True}, {"confirm": "tank", "password": PASSWORD}):
        assert client.post(f"{URL}/destroy", json=body).status_code == 409
    assert not box.destroyed


def test_only_an_admin_and_only_when_changes_are_on(anon, client, box, monkeypatch):
    assert anon.get(f"{URL}/contents").status_code == 401
    assert anon.post(f"{URL}/destroy", json={"empty": True}).status_code == 401
    assert not security.viewer_allowed("GET", f"{URL}/contents")
    monkeypatch.setattr(zfsmgr, "WRITE", False)
    assert client.post(f"{URL}/destroy", json={"empty": True}).status_code == 403
    assert not box.destroyed


def test_a_viewer_is_not_offered_changes(users, box, monkeypatch):
    monkeypatch.setattr(drivecare, "snapshot", lambda fresh=False: ([], []))
    users.create("watcher", "viewer", "a-long-viewer-password")
    v = TestClient(main.app, base_url="https://testserver")
    v.post("/api/login", json={"username": "watcher", "password": "a-long-viewer-password"})
    assert v.get("/api/drivecare").json()["zfs"]["write"] is False
    assert v.get(f"{URL}/snapshots").json()["write"] is False
    assert v.get(f"{URL}/contents").status_code == 403
    assert v.post(f"{URL}/destroy", json={"empty": True}).status_code == 403
    assert v.put("/api/names", json={"kind": "pools", "key": "tank", "name": "Media"}).status_code == 403


def test_an_admin_is_offered_changes(client, box, monkeypatch):
    monkeypatch.setattr(drivecare, "snapshot", lambda fresh=False: ([], []))
    assert client.get("/api/drivecare").json()["zfs"]["write"] is True
    assert client.get(f"{URL}/snapshots").json()["write"] is True


# ---- names
def rename(client, name, key="tank"):
    return client.put("/api/names", json={"kind": "pools", "key": key, "name": name})


def test_a_name_only_changes_what_is_shown(client, box):
    assert rename(client, "Media").json()["name"] == "Media"
    assert not box.ran  # nothing was asked of ZFS, so its folders are where they were
    assert main.pool_label("tank") == "Media (tank)" and main.pool_label("backup") == "backup"
    main._storage_cache.update(data={"filesystems": [], "pools": [{"name": "tank"}, {"name": "backup"}], "errors": []}, t=9e12)
    try:
        assert [p["display"] for p in client.get("/api/storage").json()["pools"]] == ["Media", None]
    finally:
        main._storage_cache.update(data=None, t=0)
    assert rename(client, "").json()["name"] is None
    assert main.pool_label("tank") == "tank"


def test_two_pools_cannot_look_the_same(client, box):
    assert rename(client, "Backup").status_code == 409
    assert rename(client, "Media").status_code == 200
    assert rename(client, "media", key="backup").status_code == 409
    assert rename(client, "Media").status_code == 200  # its own name again


def test_disbanding_forgets_the_name(client, box):
    rename(client, "Media")
    assert client.post(f"{URL}/destroy", json={"empty": True}).status_code == 200
    assert main.pool_label("tank") == "tank"

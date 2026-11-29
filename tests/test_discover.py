"""The set-up page's findings (discover.py): software RAID from /proc/mdstat, services worked out from the running
containers, and keeping the ones picked for the Services page."""
import pytest

import apps
import containers
import discover
import main
import upkeep

MDSTAT = """\
Personalities : [raid1] [raid6] [raid5] [raid4]
md0 : active raid1 sdb1[1] sda1[0]
      976630464 blocks super 1.2 [2/2] [UU]
      bitmap: 2/8 pages [8KB], 65536KB chunk

md1 : active raid5 sde[3] sdd[1] sdc[0](F)
      1953260544 blocks super 1.2 level 5, 512k chunk, algorithm 2 [3/2] [_UU]
      [=>...................]  recovery =  8.5% (83035136/976630464) finish=74.9min speed=198520K/sec

md127 : inactive sdf[0](S)
      976631512 blocks super 1.2

unused devices: <none>
"""


def test_raid_arrays_are_read_from_mdstat():
    a = {x["name"]: x for x in discover.raid(MDSTAT)}
    assert a["md0"]["level"] == "raid1" and a["md0"]["devices"] == ["sdb1", "sda1"] and a["md0"]["healthy"]
    assert a["md1"]["failed"] == ["sdc"] and a["md1"]["missing"] == 1 and not a["md1"]["healthy"]
    assert a["md1"]["progress"] == {"what": "recovery", "percent": 8.5}
    assert a["md127"]["state"] == "inactive" and not a["md127"]["healthy"]
    assert discover.raid("Personalities : \nunused devices: <none>\n") == []


def ctr(name, image, ports=(), host_net=False, state="running"):
    return {"id": name[:12].ljust(12, "0"), "name": name, "image": image, "state": state,
            "network_mode": "host" if host_net else "bridge",
            "ports": [{"host": str(h), "container": f"{c}/tcp", "ip": ip} for h, c, ip in ports]}


@pytest.fixture
def machine(monkeypatch, config, tmp_path):
    """Four running containers (one stopped), every web page answering, no picks saved yet."""
    items = [ctr("plex", "lscr.io/linuxserver/plex:latest", host_net=True),
             ctr("photos", "ghcr.io/immich-app/immich-server:release", [(2283, 2283, "0.0.0.0")]),
             ctr("grafana", "grafana/grafana", [(3000, 3000, "0.0.0.0")]),
             ctr("postgres", "postgres:16", [(5432, 5432, "127.0.0.1")]),       # only for this machine
             ctr("old", "nginx", [(8081, 80, "0.0.0.0")], state="exited")]
    monkeypatch.setattr(containers, "state", {"items": items, "error": None})
    monkeypatch.setattr(main, "check_service", lambda s: {"state": "up"})
    monkeypatch.setattr(upkeep, "_path", lambda name: tmp_path / name)
    config('{"services": []}')
    return items


def test_services_are_found_from_containers(machine):
    found = {s["container"]: s for s in discover.found_services()}
    assert set(found) == {"plex", "photos", "grafana"}                 # not the private port, not the stopped one
    assert found["plex"]["url"] == "http://{host}:32400/web" and found["plex"]["known"]   # host network: the app's port
    assert found["photos"]["name"] == "Immich" and found["photos"]["logo"] == "immich"
    assert found["grafana"]["url"] == "http://{host}:3000" and not found["grafana"]["known"]
    assert all(s["answers"] and not s["chosen"] and not s["listed"] for s in found.values())


def test_already_listed_services_are_marked(machine, config):
    config('{"services": [{"name": "Plex", "url": "http://{host}:32400/web"}]}')
    found = {s["container"]: s for s in discover.found_services()}
    assert found["plex"]["listed"] and not found["grafana"]["listed"]


def test_picked_services_go_on_the_services_page(machine, client):
    r = client.post("/api/discover/services", json={"containers": ["grafana", "photos", "not-offered"]})
    assert r.status_code == 200 and r.json()["chosen"] == ["grafana", "Immich"]
    names = {s["name"] for s in client.get("/api/services?fresh=true").json()["items"]}
    assert {"grafana", "Immich"} <= names
    # a picked service whose container has gone is still offered, so it can be switched off
    containers.state["items"] = [c for c in containers.state["items"] if c["name"] != "grafana"]
    found = {s["container"]: s for s in discover.found_services()}
    assert found["grafana"]["chosen"] and found["photos"]["chosen"]
    client.post("/api/discover/services", json={"containers": []})
    assert discover.chosen() == []


def test_the_set_up_page_is_for_admins(machine, client, users):
    assert client.get("/api/discover").status_code == 200
    users.create("vera", "viewer", "a-viewer-password-1")
    from conftest import sign_in
    v = sign_in("vera", "a-viewer-password-1")
    assert v.get("/api/discover").status_code == 403
    assert v.post("/api/discover/services", json={"containers": []}).status_code == 403


def test_apps_catalogue_is_what_finds_them():
    # every app LabKeel can add is one it can recognise running
    assert all(a.get("detect") for a in apps.CATALOGUE if a["id"] != "custom")

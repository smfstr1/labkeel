"""Settings → Servers map: how the map on the Servers page looks (servermap.py), and the page's own parts."""
import re
from pathlib import Path

import pytest

import main
import servermap
from conftest import sign_in

UI = Path(__file__).resolve().parent.parent / "app" / "static"
JS = (UI / "ui" / "map.js").read_text()


@pytest.fixture(autouse=True)
def no_map():
    p = main.DATA_DIR / "map.json"
    p.unlink(missing_ok=True)
    yield
    p.unlink(missing_ok=True)


def test_usual_map_then_saved_and_logged(client):
    d = client.get("/api/map").json()
    assert d == servermap.DEFAULTS
    d.update(look="own", figures=["power", "cpu"], style="dials", symbols={"this": "rack", "a1b2c3d4e5f6": "nas"},
             colours={"swarm": "pink"}, hidden=["a1b2c3d4e5f6", "this", "a1b2c3d4e5f6"], extras=["ups", "router"],
             wide={"this": [0.5, 1], "router": [0.123456, 0]})
    r = client.put("/api/map", json=d)
    assert r.status_code == 200, r.text
    got = client.get("/api/map").json()
    assert got == r.json()
    assert got["figures"] == ["cpu", "power"] and got["extras"] == ["router", "ups"]
    assert got["hidden"] == ["a1b2c3d4e5f6"]                     # this machine is always on the map
    assert got["wide"]["router"] == [0.1235, 0]
    assert client.get("/api/events", params={"q": "map on the Servers page"}).json()


@pytest.mark.parametrize("bad", [
    {"look": "neon"}, {"look": ["simple"]}, {"style": None}, {"size": "xl"}, {"figures": "cpu"}, {"figures": ["cpu", "cpu", "cpu", "cpu", "cpu", "cpu"]},
    {"figures": [["cpu"]]}, {"extras": ["toaster"]}, {"symbols": {"this": "<svg>"}}, {"symbols": {"../x": "nas"}}, {"symbols": ["this"]},
    {"symbols": {"this": ["nas"]}}, {"colours": {"swarm": "red"}}, {"colours": {"this": "blue"}}, {"hidden": ["<b>"]}, {"hidden": [1]},
    {"wide": {"this": [2, 0]}}, {"wide": {"this": [0, -1]}}, {"wide": {"this": [0]}}, {"wide": {"this": "0,0"}}, {"wide": {"this": [True, 0]}},
    {"phone": {"evil": [0, 0]}}, {"phone": {"this": [0, 1000]}}, {"hidden": ["this"] * 201}])
def test_anything_unknown_is_refused(client, bad):
    r = client.put("/api/map", json=bad)
    assert r.status_code == 400 and "map" in r.json()["error"], bad
    assert client.get("/api/map").json() == servermap.DEFAULTS


def test_unknown_keys_are_dropped(client):
    assert "note" not in client.put("/api/map", json={"note": "<script>"}).json()


def test_a_hand_edited_file_never_breaks_the_page(client):
    for text in ('{"look": "neon"}', "[]", "{", '{"wide": {"this": [1e999, 0]}}', '{"symbols": 3}'):
        (main.DATA_DIR / "map.json").write_text(text)
        assert client.get("/api/map").json() == servermap.DEFAULTS, text
    for p in main.DATA_DIR.glob("map.json.damaged-*"):
        p.unlink()


def test_viewers_see_it_and_only_admins_change_it(users, client, anon):
    users.create("watcher", "viewer", "a-long-viewer-password")
    v = sign_in("watcher", "a-long-viewer-password")
    assert v.get("/api/map").status_code == 200
    assert v.put("/api/map", json={"look": "dials"}).status_code == 403
    assert anon.get("/api/map").status_code == 401
    assert client.get("/api/map").json()["look"] == "simple"


def test_the_page_and_the_server_know_the_same_words():
    def keys(name):
        block = re.search(r"^const %s = \{(.*?)^\};" % name, JS, re.S | re.M).group(1)
        return tuple(re.findall(r"^  ([a-z]+): ", block, re.M))
    assert keys("MAP_SYMBOLS") == servermap.SYMBOLS
    assert keys("MAP_EXTRAS") == servermap.EXTRAS
    assert keys("MAP_COLOURS") == servermap.COLOURS
    assert keys("MAP_LOOKS") + ("own",) == servermap.LOOKS
    assert keys("MAP_FIGURES") == servermap.FIGURES
    css = (UI / "ui" / "app.css").read_text()
    for c in servermap.COLOURS:                                   # each in the dark themes and the light ones
        assert css.count(f"  --map-{c}: ") == 3, c


def test_servers_and_clusters_are_one_page():
    html, core = (UI / "index.html").read_text(), (UI / "ui" / "core.js").read_text()
    assert 'id="view-clusters"' not in html and 'data-view="clusters"' not in html
    assert 'v === "clusters"' in core                             # old links and bookmarks still arrive
    for part in ('id="map"', 'id="map-add"', 'href="#settings:map"', 'data-page="map"', 'id="ms-preview"', 'id="nav-more"'):
        assert part in html, part

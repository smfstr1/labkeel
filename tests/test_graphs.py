"""Settings → Overview graphs: how the Overview draws its readings, for each person (graphs.py), and the page's own parts."""
import re
from pathlib import Path

import pytest

import graphs
import main
import security
from conftest import sign_in

UI = Path(__file__).resolve().parent.parent / "app" / "static"
JS, HTML, CSS = (UI / "ui" / "graphs.js").read_text(), (UI / "index.html").read_text(), (UI / "ui" / "app.css").read_text()
WATCHER = ("watcher", "a-long-viewer-password")


@pytest.fixture(autouse=True)
def no_graphs():
    def tidy():
        for p in main.DATA_DIR.glob("graphs.json*"):
            p.unlink()
    tidy()
    yield
    tidy()


def look(**cpu):
    d = graphs.clean({})
    d["tiles"]["cpu"].update(cpu)
    return d


def test_nothing_changes_until_someone_chooses(client):
    d = client.get("/api/graphs").json()
    assert d == {"look": graphs.DEFAULTS, "own": False, "start": graphs.DEFAULTS}
    assert all(t["style"] == "line" for t in d["look"]["tiles"].values()) and d["look"]["history"] == "usual"
    assert client.get("/api/meta").json()["graphs"] == d         # the page has it from the start, so nothing flickers


@pytest.mark.parametrize("style", graphs.CHOICES["style"])
def test_every_style_can_be_saved(client, style):
    new = look(style=style, colour="pink", face="black", red=0, peak=False, trend=True)
    new["history"] = "columns"
    r = client.put("/api/graphs", json=new)
    assert r.status_code == 200, r.text
    assert client.get("/api/graphs").json() == {"look": new, "own": True, "start": graphs.DEFAULTS}


def test_everyone_has_their_own_viewers_included(users, client):
    users.create(WATCHER[0], "viewer", WATCHER[1])
    v = sign_in(*WATCHER)
    client.put("/api/graphs", json=look(style="rev"))
    assert v.get("/api/graphs").json()["own"] is False
    assert v.put("/api/graphs", json=look(style="vu")).status_code == 200
    assert v.get("/api/graphs").json()["look"]["tiles"]["cpu"]["style"] == "vu"
    assert client.get("/api/graphs").json()["look"]["tiles"]["cpu"]["style"] == "rev"
    assert sign_in(*WATCHER).get("/api/graphs").json()["look"]["tiles"]["cpu"]["style"] == "vu"     # on another device too


def test_the_starting_look_is_for_those_who_have_not_chosen(users, client):
    users.create(WATCHER[0], "viewer", WATCHER[1])
    v = sign_in(*WATCHER)
    client.put("/api/graphs", json=look(style="rev"))
    assert client.put("/api/graphs/start", json=look(style="modern")).status_code == 200
    assert v.get("/api/graphs").json()["look"]["tiles"]["cpu"]["style"] == "modern"
    assert client.get("/api/graphs").json()["look"]["tiles"]["cpu"]["style"] == "rev"               # already chose
    assert client.get("/api/events", params={"q": "graphs people start with"}).json()
    assert client.post("/api/graphs/reset", json={}).json() == {"look": look(style="modern"), "own": False, "start": look(style="modern")}


def test_viewers_change_nothing_but_their_own(users, client, anon):
    users.create(WATCHER[0], "viewer", WATCHER[1])
    v = sign_in(*WATCHER)
    assert v.put("/api/graphs/start", json=look(style="rev")).status_code == 403
    assert v.post("/api/graphs/reset", json={}).status_code == 200
    assert not security.viewer_allowed("PUT", "/api/settings") and not security.viewer_allowed("PUT", "/api/map")
    assert not security.viewer_allowed("DELETE", "/api/graphs") and not security.viewer_allowed("POST", "/api/graphs")
    for r in (anon.get("/api/graphs"), anon.put("/api/graphs", json=look()), anon.post("/api/graphs/reset", json={})):
        assert r.status_code == 401
    assert client.put("/api/graphs", json=look(), headers={"origin": "https://evil.example"}).status_code == 403


@pytest.mark.parametrize("bad", [
    {"tiles": []}, {"tiles": {"cpu": "rev"}}, {"tiles": {"ctr": {}}}, {"tiles": {"cpu": {"style": "<svg>"}}}, {"tiles": {"cpu": {"style": ["rev"]}}},
    {"tiles": {"cpu": {"style": None}}}, {"tiles": {"cpu": {"colour": "red"}}}, {"tiles": {"cpu": {"colour": "url(x)"}}}, {"tiles": {"cpu": {"face": "pink"}}},
    {"tiles": {"cpu": {"red": 91}}}, {"tiles": {"cpu": {"red": "90"}}}, {"tiles": {"cpu": {"red": False}}}, {"tiles": {"cpu": {"peak": 1}}},
    {"tiles": {"cpu": {"trend": "yes"}}}, {"history": "pie"}, {"history": None}])
def test_anything_unknown_is_refused(client, bad):
    for path in ("/api/graphs", "/api/graphs/start"):
        r = client.put(path, json=bad)
        assert r.status_code == 400 and "graphs" in r.json()["error"], bad
    assert client.get("/api/graphs").json()["look"] == graphs.DEFAULTS


def test_unknown_keys_are_dropped(client):
    r = client.put("/api/graphs", json={"note": "<script>", "tiles": {"cpu": {"style": "rev", "x": "<b>"}}})
    assert r.json()["look"] == look(style="rev")


def test_a_hand_edited_file_never_breaks_the_page(client):
    for text in ("[]", "{", "3", '{"people": []}', '{"start": {"tiles": 3}}', '{"start": "rev", "people": {"x": 1}}'):
        (main.DATA_DIR / "graphs.json").write_text(text)
        assert client.get("/api/graphs").json() == {"look": graphs.DEFAULTS, "own": False, "start": graphs.DEFAULTS}, text
        assert client.get("/api/meta").status_code == 200


def test_a_removed_account_leaves_nothing_behind(users, client):
    u = users.create(WATCHER[0], "viewer", WATCHER[1])
    sign_in(*WATCHER).put("/api/graphs", json=look(style="vu"))
    uid = (u or users.by_name(WATCHER[0]))["id"]
    assert uid in graphs._load()["people"]
    r = client.post("/api/users/remove", json={"id": uid, "password": "correct-horse-battery-staple"})
    assert r.status_code == 200, r.text
    assert uid not in graphs._load()["people"]


def test_only_so_many_are_kept(client, monkeypatch):
    monkeypatch.setattr(graphs, "MOST", 0)
    assert client.put("/api/graphs", json=look(style="rev")).status_code == 409


def test_the_page_offers_exactly_what_the_server_takes():
    def keys(name):
        return tuple(re.findall(r"^  (\w+):", re.search(r"const %s = \{(.*?)^\};" % name, JS, re.S | re.M).group(1), re.M))
    assert keys("GRAPH_TILES") == graphs.TILES
    assert keys("GRAPH_STYLES") == graphs.CHOICES["style"]
    assert keys("GRAPH_COLOURS") == graphs.CHOICES["colour"]
    assert tuple(re.findall(r'data-gs="history" data-v="(\w+)"', HTML)) == graphs.HISTORY
    for c in graphs.CHOICES["colour"][1:]:
        assert f"--map-{c}:" in CSS
    for f in graphs.CHOICES["face"][1:]:
        assert f".face-{f} {{" in CSS
    usual = re.search(r"const GRAPH_USUAL = \{(.*?)\};", JS).group(1)
    for k, v in graphs.TILE.items():
        assert f"{k}: {str(v).lower() if isinstance(v, bool) else v if isinstance(v, int) else chr(34) + v + chr(34)}" in usual


def test_the_page_has_what_the_script_fills():
    for part in set(re.findall(r'\$\("#(gs-[a-z]+)"\)', JS)):
        assert f'id="{part}"' in HTML, part

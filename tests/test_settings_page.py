"""The Settings page saves each change by itself: what it's sent, what one small change does, and what's written down."""
import re

import servermap
import upkeep


def _html(client):
    html = client.get("/").text
    return html[html.index('id="view-settings"'):html.index("<!-- APPS -->")]


def _log(client):
    return [e["text"] for e in client.get("/api/events?limit=20").json()]


def test_sends_labkeels_own_values_for_put_back(client):
    d = client.get("/api/settings").json()
    assert d["defaults"]["alerts"]["pool_threshold"] == 80 and d["defaults"]["drivecare"]["scrub_days"] == 35
    assert "token" not in d["defaults"]["plex"] and "token" not in d["settings"]["plex"]
    assert client.put("/api/settings", json={}).json()["defaults"] == d["defaults"]


def test_one_change_leaves_everything_else_alone(client):
    before = client.get("/api/settings").json()["settings"]
    try:
        after = client.put("/api/settings", json={"cleanup": {"weekday": 2}}).json()["settings"]
        assert after["cleanup"] == {**before["cleanup"], "weekday": 2}
        assert {k: v for k, v in after.items() if k != "cleanup"} == {k: v for k, v in before.items() if k != "cleanup"}
    finally:
        client.put("/api/settings", json={"cleanup": before["cleanup"]})


def test_log_names_the_alert_but_never_the_address(client):
    a = upkeep.DEFAULTS["alerts"]
    assert upkeep._alert_changes(a, {**a, "updates": False}) == ["turned alerts about container updates off"]
    said = upkeep._alert_changes(a, {**a, "url": "https://hooks.example/secret-part"})
    assert said == ["changed where alerts are sent"]
    assert set(upkeep.ALERT_NAMES) == set(upkeep.ALERT_SWITCHES)


def test_every_setting_on_the_page_is_a_real_one(client):
    html = _html(client)
    names = set(re.findall(r'(?:name|data-virtual|data-back)="([a-z]+\.[a-z_]+)"', html))
    for n in names:
        section, key = n.split(".")
        assert key in upkeep.DEFAULTS[section], n
    # and none has gone missing: only these are changed somewhere else (the Overview) or nowhere on the page
    every = {f"{s}.{k}" for s, v in upkeep.DEFAULTS.items() for k in v}
    assert every - names == {"plex.url", "display.tiles", "display.chart"}


def test_every_switch_says_what_on_and_off_mean(client):
    html = _html(client)
    switches = re.findall(r'data-key="([^"]+)" aria-labelledby="([^"]+)" aria-describedby="([^"]+)"', html)
    assert len(switches) > 20
    for key, title, says in switches:
        assert f'id="{title}"' in html, key
        on, off = re.search(rf'id="{says}" data-on="([^"]+)" data-off="([^"]+)"', html).groups()
        assert on != off, key


def test_no_save_button_and_every_tab_has_a_page(client):
    html = _html(client)
    assert "savebar" not in html and "Save changes" not in html and 'type="submit"' not in html
    tabs = re.findall(r'<a href="#settings:([a-z]+)" data-page="\1">', html)
    assert tabs[0] == "general" and "graphs" in tabs and "map" in tabs
    assert set(tabs) == set(re.findall(r'<section[^>]* data-page="([a-z]+)"', html))


def test_arranging_the_map_is_one_line_in_the_log(client, monkeypatch):
    monkeypatch.setattr(servermap, "_noted", {})
    said = []
    monkeypatch.setattr(upkeep, "log", lambda kind, text: said.append(text))
    try:
        for size in ("s", "l", "m"):
            assert client.put("/api/map", json={**servermap.DEFAULTS, "size": size, "style": "bars"}).status_code == 200
        assert said == ["Changed the map on the Servers page"]
    finally:
        client.put("/api/map", json=servermap.DEFAULTS)

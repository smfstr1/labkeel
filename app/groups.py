"""
The groups on the Containers page: which apps are listed together, and what each group is called.

A Compose project with two or more containers is a group by itself. Dragging an app into a group, or out of one,
only changes where LabKeel lists it: the container keeps running and its compose file isn't touched.

Kept in data/groups.json, the same for everyone who signs in; only admins can change it (security.py stops viewers
changing anything). What's kept:
    names    {group: name}      groups made here ("g" and 8 hex digits), and Compose groups given another name
    members  {container: group} the containers that were moved; "" means on its own, under Apps
A Compose project's group is written "project:<name>".
"""
import re
import secrets
import sys
import threading

from fastapi import APIRouter, Body, HTTPException

import containers

router = APIRouter()
OWN_RE = re.compile(r"^g[0-9a-f]{8}$")
PROJECT_RE = re.compile(r"^project:[^\x00-\x1f:]{1,128}$")
NAME_MAX = 40           # characters in a group's name
MOST = 500              # groups, or moved containers, remembered

_lock = threading.Lock()


def U():
    return sys.modules["upkeep"]


def _is_group(gid):
    return isinstance(gid, str) and bool(OWN_RE.match(gid) or PROJECT_RE.match(gid))


def load():
    """What's saved, leaving out anything that doesn't belong (the file may have been edited by hand)."""
    d = U()._read("groups.json", {})
    d = d if isinstance(d, dict) else {}
    names, members = (d.get(k) if isinstance(d.get(k), dict) else {} for k in ("names", "members"))
    names = {g: _tidy(n) for g, n in names.items() if _is_group(g) and isinstance(n, str) and _tidy(n)}
    members = {c: g for c, g in members.items() if containers.CID_RE.match(c)
               and (g == "" or _is_group(g) and (g in names or g.startswith("project:")))}
    return {"names": names, "members": members}


def _tidy(name):
    return re.sub(r"\s+", " ", name).strip()[:NAME_MAX].strip()


def _projects(items):
    """{container: its Compose project's group}, for the containers that have a project"""
    return {c["name"]: "project:" + c["project"] for c in items if c.get("project")}


def _usual(items, members):
    """{container: the group it's in when nobody has moved it}. A project of one is an app on its own, unless
    it has lost a container to another group or been given one: then it stays a group until it's empty."""
    home, size = _projects(items), {}
    for g in home.values():
        size[g] = size.get(g, 0) + 1
    edited = {home[c] for c, g in members.items() if c in home and g != home[c]} | {g for g in members.values() if g}
    return {c["name"]: home[c["name"]] if c["name"] in home and (size[home[c["name"]]] > 1 or home[c["name"]] in edited)
            else "" for c in items}


def arrange(items):
    """({container: group or ""}, [{id, name}]) for the containers there are now. Empty groups aren't listed."""
    saved = load()
    usual = _usual(items, saved["members"])
    where = {c: saved["members"].get(c, g) for c, g in usual.items()}
    used = sorted({g for g in where.values() if g})
    return where, [{"id": g, "name": saved["names"].get(g) or g.partition(":")[2]} for g in used]


def _name(value, gid=None):
    """A group's name, checked. Two groups that look the same would be easy to mix up."""
    if not isinstance(value, str) or not _tidy(value):
        raise HTTPException(400, "Give the group a name")
    name = _tidy(value)
    if any(g["id"] != gid and g["name"].lower() == name.lower() for g in arrange(containers.state["items"])[1]):
        raise HTTPException(409, "Another group already has that name")
    return name


def _save(d):
    if len(d["members"]) > MOST:        # make room: forget where containers that are gone used to be
        here = {c["name"] for c in containers.state["items"]}
        d["members"] = {c: g for c, g in d["members"].items() if c in here}
    if len(d["names"]) > MOST or len(d["members"]) > MOST:
        raise HTTPException(400, "Too many saved groups")
    U()._write("groups.json", d)


def _move(d, moves):
    """Put containers in groups (d is changed, not saved). Returns the moves that would put them back."""
    items = containers.state["items"]
    here = {c["name"] for c in items}
    back = {}
    for c, g in moves.items():
        if c not in here:
            raise HTTPException(404, f"There's no container called {c[:128]}")
        if g not in ("", None) and not (g in d["names"] if OWN_RE.match(g) else g in _projects(items).values()):
            raise HTTPException(404, "That group isn't there any more")
        back[c] = d["members"].pop(c, None)
        if g is not None:
            d["members"][c] = g
    # one that's where it would be anyway needn't be remembered
    for c in moves:
        g = d["members"].pop(c, None)
        if g is not None and g != _usual(items, d["members"])[c]:
            d["members"][c] = g
    return back


def _shown(c):
    return sys.modules["main"].load_overrides().get("containers", {}).get(c) or c


def _which(cs):
    return ", ".join(map(_shown, cs[:3])) + (f" and {len(cs) - 3} more" if len(cs) > 3 else "")


@router.post("/api/groups/move")
def api_move(body: dict = Body(...)):
    """{"moves": {container: a group, "" for on its own, or null for wherever its compose file puts it}}.
    Answers with the moves that undo it."""
    moves = body.get("moves")
    if not isinstance(moves, dict) or not 0 < len(moves) <= MOST or not all(
            g is None or g == "" or _is_group(g) for g in moves.values()):
        raise HTTPException(400, "moves must say which group each container goes in")
    with _lock:
        d = load()
        back = _move(d, moves)
        _save(d)
        where, groups = arrange(containers.state["items"])
    names = {g["id"]: g["name"] for g in groups}
    for g in dict.fromkeys(where[c] for c in moves):
        cs = [c for c in moves if where[c] == g]
        U().log("container", f"Moved {_which(cs)} " + (f"into the group {names[g]}" if g else "out of its group" if len(cs) == 1 else "out of their groups"))
    return {"ok": True, "undo": back}


@router.post("/api/groups")
def api_new(body: dict = Body(...)):
    """{"name", "containers": [...]}: a new group with these in it."""
    cs = body.get("containers")
    if not isinstance(cs, list) or not 0 < len(cs) <= MOST or not all(isinstance(c, str) for c in cs):
        raise HTTPException(400, "Choose the containers to put in the group")
    with _lock:
        name = _name(body.get("name"))
        d = load()
        # groups made here that have since been emptied (kept until now so that a move could be undone)
        d["names"] = {g: n for g, n in d["names"].items() if not OWN_RE.match(g) or g in d["members"].values()}
        gid = "g" + secrets.token_hex(4)
        d["names"][gid] = name
        back = _move(d, dict.fromkeys(cs, gid))
        _save(d)
    U().log("container", f"Made the group {name} with {_which(list(back))}")
    return {"ok": True, "id": gid, "undo": back}


@router.put("/api/groups/{gid}")
def api_rename(gid: str, body: dict = Body(...)):
    """{"name"}. An empty name gives a Compose project's group its own name back."""
    with _lock:
        was = {g["id"]: g["name"] for g in arrange(containers.state["items"])[1]}.get(gid)
        if was is None:
            raise HTTPException(404, "That group isn't there any more")
        d, project = load(), gid.partition(":")[2]
        name = _name(body.get("name") or project, gid)
        if name == project:
            d["names"].pop(gid, None)
        else:
            d["names"][gid] = name
        _save(d)
    if name != was:
        U().log("container", f"Renamed the group {was} to {name}")
    return {"ok": True, "name": name}

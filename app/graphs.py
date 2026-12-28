"""
How the Overview's graphs look (Settings → Overview graphs): the style, colour and dial of each tile, and how the
history charts are drawn.

Everyone has their own, viewers included, kept with their account so it follows them to every device. An admin can
also choose the look people start with. All of it is in data/graphs.json. It's only how readings are drawn: nothing
here changes what's measured, or any alert.

Everything is checked against fixed lists, so nothing but a known word, number or yes or no is ever kept or sent back.
"""
import sys
import threading

from fastapi import APIRouter, Body, HTTPException, Request

import security

router = APIRouter()

TILES = ("cpu", "mem", "gpu", "net", "power", "storage")
CHOICES = {"style": ("line", "columns", "level", "modern", "rev", "vu", "number"),
           "colour": ("theme", "blue", "teal", "purple", "pink", "grey"),   # not green, amber or red: those mean health
           "face": ("theme", "black", "cream"),
           "red": (0, 70, 80, 90, 95),                                      # where the red zone starts, in %. 0: none
           "peak": (True, False), "trend": (False, True)}
HISTORY = ("usual", "filled", "line", "columns")
TILE = {"style": "line", "colour": "theme", "face": "theme", "red": 90, "peak": True, "trend": False}
DEFAULTS = {"tiles": {t: TILE for t in TILES}, "history": "usual"}
MOST = 500          # accounts remembered (a proxy can sign in people LabKeel has no account for)

_lock = threading.Lock()


def U():
    return sys.modules["upkeep"]


def _bad(what):
    raise HTTPException(400, f"The graphs' {what} isn't something LabKeel knows.")


def _pick(v, allowed, what):
    """`v` if it's one of `allowed`, of the same type: to Python, True is 1 and 0 is False."""
    if not any(type(v) is type(a) and v == a for a in allowed):
        _bad(what)
    return v


def clean(body):
    """A whole look, checked. Anything left out is as it is by default; anything unknown is refused."""
    if not isinstance(body, dict):
        _bad("settings")
    tiles = body.get("tiles", {})
    if not isinstance(tiles, dict) or any(t not in TILES or not isinstance(v, dict) for t, v in tiles.items()):
        _bad("tiles")
    return {"tiles": {t: {k: _pick(tiles.get(t, {}).get(k, usual), CHOICES[k], k) for k, usual in TILE.items()} for t in TILES},
            "history": _pick(body.get("history", "usual"), HISTORY, "history charts")}


def _load():
    """{"start": the look people start with, or None; "people": {account id: their look}}"""
    d = U()._read("graphs.json", {})
    d = d if isinstance(d, dict) else {}
    people = d.get("people")
    return {"start": d.get("start"), "people": people if isinstance(people, dict) else {}}


def _known(look):
    """A saved look, or None if there isn't one or it can't be used (edited by hand, or from another version)."""
    try:
        return clean(look) if look else None
    except HTTPException:
        return None


def view(uid):
    """What the page needs: the look to draw, whether it's this account's own, and the one it would go back to."""
    d = _load()
    start = _known(d["start"]) or clean({})
    own = _known(d["people"].get(uid))
    return {"look": own or start, "own": bool(own), "start": start}


def forget_user(uid):
    """An account was removed: so is its look."""
    with _lock:
        d = _load()
        if d["people"].pop(uid, None) is not None:
            U()._write("graphs.json", d)


def _me(request):
    return security.current_user(request)["id"]


@router.get("/api/graphs")
def api_graphs(request: Request):
    return view(_me(request))


@router.put("/api/graphs")
def api_graphs_save(request: Request, body: dict = Body(...)):
    """Save your own look. Viewers may: it changes nothing for anyone else."""
    new, uid = clean(body), _me(request)
    with _lock:
        d = _load()
        if d["people"].get(uid) != new:
            if uid not in d["people"] and len(d["people"]) >= MOST:
                raise HTTPException(409, "LabKeel is already keeping as many people's graphs as it can.")
            d["people"][uid] = new
            U()._write("graphs.json", d)
    return view(uid)


@router.post("/api/graphs/reset")
def api_graphs_reset(request: Request):
    """Go back to the look everyone starts with."""
    forget_user(_me(request))
    return view(_me(request))


@router.put("/api/graphs/start")
def api_graphs_start(request: Request, body: dict = Body(...)):
    """The look people start with, for everyone who hasn't chosen their own (admins only)."""
    new = clean(body)
    with _lock:
        d = _load()
        if (_known(d["start"]) or clean({})) != new:
            d["start"] = new
            U()._write("graphs.json", d)
            U().log("settings", "Changed the graphs people start with on the Overview")
    return view(_me(request))

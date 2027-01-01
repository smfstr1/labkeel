"""
How the map on the Servers page looks (Settings → Servers map): which figures each machine shows, its symbol and
place, the clusters' colours, and extra things drawn on it (the internet, a router, a switch, a battery backup).

One map for everyone who signs in, kept in data/map.json. Only admins can change it. It's only how the page is
drawn: nothing here touches a machine, a group or a Swarm. The page itself makes sure a machine with a problem is
always shown, even if it's been hidden.

Everything is checked against fixed lists, so nothing but a known word, an id or a number is ever kept or sent back.
"""
import math
import re
import sys
import threading
import time

from fastapi import APIRouter, Body, HTTPException

router = APIRouter()

LOOKS = ("simple", "names", "dials", "detailed", "network", "own")
FIGURES = ("cpu", "memory", "storage", "power", "containers")
CHOICES = {"look": LOOKS, "style": ("text", "bars", "dials"), "size": ("s", "m", "l"),
           "lines": ("curved", "straight", "off"), "areas": ("filled", "outline", "off")}
SYMBOLS = ("server", "tower", "rack", "nas", "mini", "board", "pc", "laptop", "cloud", "vm", "media", "game", "camera", "home")
COLOURS = ("blue", "teal", "purple", "pink", "grey")
EXTRAS = ("internet", "router", "switch", "ups")
DEFAULTS = {"look": "simple", "figures": ["cpu", "memory"], "style": "text", "size": "m", "lines": "curved",
            "areas": "filled", "symbols": {}, "colours": {}, "hidden": [], "extras": [], "wide": {}, "small": {}}
# "wide" is the computer's arrangement, and "small" the phone's: empty until someone arranges it, and until then phones
# follow the computer's. (Up to 0.5.24 phones had other layouts, kept in "phone", whose places mean nothing now.)

# a machine: "this", an agent's id, or "node:<Docker's id>" for one that's only in the Swarm. A cluster: "swarm" or
# a group's id.
MACHINE_RE = re.compile(r"^(this|[0-9a-f]{12}|node:[a-z0-9]{10,40})$")
CLUSTER_RE = re.compile(r"^(swarm|[0-9a-f]{12})$")
MOST = 200              # machines or clusters remembered
MOST_ROWS = 100         # how far down the map something can be put

_lock = threading.Lock()


def U():
    return sys.modules["upkeep"]


def _bad(what):
    raise HTTPException(400, f"The map's {what} isn't something LabKeel knows.")


def _several(v, allowed, what):
    if not isinstance(v, list) or len(v) > len(allowed) or any(not isinstance(x, str) or x not in allowed for x in v):
        _bad(what)
    return [x for x in allowed if x in v]


def _chosen(v, key_re, allowed, what):
    if not isinstance(v, dict) or len(v) > MOST:
        _bad(what)
    for k, x in v.items():
        if not key_re.match(k) or not isinstance(x, str) or x not in allowed:
            _bad(what)
    return dict(v)


def _places(v):
    """{machine or extra: [how far across, 0 to 1; how many rows down]}"""
    if not isinstance(v, dict) or len(v) > MOST:
        _bad("arrangement")
    out = {}
    for k, p in v.items():
        if not (k in EXTRAS or MACHINE_RE.match(k)) or not isinstance(p, list) or len(p) != 2:
            _bad("arrangement")
        if any(isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) for n in p):
            _bad("arrangement")
        if not (0 <= p[0] <= 1 and 0 <= p[1] <= MOST_ROWS):
            _bad("arrangement")
        out[k] = [round(p[0], 4), round(p[1], 4)]
    return out


def clean(body):
    """A whole map, checked. Anything left out is as it is by default; anything unknown is refused."""
    if not isinstance(body, dict):
        _bad("settings")
    out = {}
    for k, usual in DEFAULTS.items():
        v = body.get(k, usual)
        if k in CHOICES:
            if not isinstance(v, str) or v not in CHOICES[k]:
                _bad(k)
            out[k] = v
        elif k == "figures":
            out[k] = _several(v, FIGURES, k)
        elif k == "extras":
            out[k] = _several(v, EXTRAS, k)
        elif k == "symbols":
            out[k] = _chosen(v, MACHINE_RE, SYMBOLS, k)
        elif k == "colours":
            out[k] = _chosen(v, CLUSTER_RE, COLOURS, k)
        elif k == "hidden":
            # this machine runs LabKeel, so it's always on the map
            if not isinstance(v, list) or len(v) > MOST or any(not isinstance(x, str) or not MACHINE_RE.match(x) for x in v):
                _bad(k)
            out[k] = [x for x in dict.fromkeys(v) if x != "this"]
        else:
            out[k] = _places(v)
    return out


def load():
    try:
        return clean(U()._read("map.json", {}))
    except HTTPException:       # edited by hand, or from another version: the usual map rather than an error
        return clean({})


_noted = {}             # who changed the map lately, and when


def _note():
    """The map saves each change by itself, so an afternoon of arranging is one line in the activity log for each
    person every 10 minutes, not one for every nudge. Call with the lock held."""
    who = (sys.modules["security"].ACTOR.get() or {}).get("user")
    if time.time() - _noted.get(who, 0) > 600:
        _noted[who] = time.time()
        U().log("settings", "Changed the map on the Servers page")


@router.get("/api/map")
def api_map():
    return load()


@router.put("/api/map")
def api_map_save(body: dict = Body(...)):
    new = clean(body)
    with _lock:
        if new != load():
            U()._write("map.json", new)
            _note()
    return new

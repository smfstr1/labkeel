"""
Dismissing notices at the top of the Overview.

Each person dismisses for themselves, viewers included: nobody else's page changes, and alerts to a phone are still
sent. A dismissed notice stays one press away, and it comes back by itself when:
  - it gets worse (an amber notice turns red, a pool's state changes, something nearly full passes 95%), or
  - the problem goes away for a while and then happens again.
So dismissing one can't hide the next one.

Kept in data/notices.json as {"people": {account id: {machine: {notice id: {"level", "t", "gone"}}}}}. The machine is
"here", or another server's id when its pages are managed from this LabKeel (machine.py).
"""
import re
import sys
import threading
import time

from fastapi import APIRouter, Body, HTTPException, Request

import security

router = APIRouter()

LEVELS = ("bad", "warn", "info")     # worst first
GONE_AFTER = 10 * 60                 # a problem that's been gone this long is over: the next one is new
ELSEWHERE_FOR = 7 * 86400            # another machine's notices are only seen while its page is open, so these run out
SHOWN = 12                           # the most the Overview lists
MOST = 100                           # kept for one person and one machine
MOST_PEOPLE = 500                    # accounts remembered (a proxy can sign in people LabKeel has no account for)
NEARLY_FULL = 95

_lock = threading.Lock()


def U():
    return sys.modules["upkeep"]


def notice_id(key, title):
    """What tells one of upkeep's problems from another: its key, and for a few kinds how bad it has become."""
    parts = key.split(":")
    kind = parts[2] if parts[0] == "server" and len(parts) > 2 else parts[0]
    if kind in ("disk", "poolspace", "quota"):
        full = re.findall(r"(\d+)%", title)
        if full and int(full[-1]) >= NEARLY_FULL:
            return f"{key}:{NEARLY_FULL}"
    elif kind == "pool":
        return f"{key}:{title.rsplit(' ', 1)[-1]}"   # "...is DEGRADED", then "...is FAULTED"
    return key


def _load():
    d = U()._read("notices.json", {})
    people = d.get("people") if isinstance(d, dict) else None
    return {"people": people if isinstance(people, dict) else {}}


def _kept(d, uid, machine):
    """One person's dismissed notices on one machine. Anything that isn't as it should be (edited by hand) is left out."""
    mine = d["people"].get(uid)
    there = mine.get(machine) if isinstance(mine, dict) else None
    return {k: v for k, v in there.items() if isinstance(v, dict) and v.get("level") in LEVELS} if isinstance(there, dict) else {}


def _rank(level):
    return LEVELS.index(level) if level in LEVELS else len(LEVELS)


def _uid(request):
    return (security.current_user(request) or {}).get("id")


def arrange(request, machine, items, more=0):
    """The answer for the page: what to show, and what this person has dismissed."""
    kept = _kept(_load(), _uid(request), machine)
    shown, away = [], []
    for i in items:
        if not isinstance(i, dict):
            continue
        i = {**i, "id": str(i.get("id") or i.get("title") or "")[:300]}   # an agent before 0.5.22 sends no id
        k = kept.get(i["id"])
        (away if k and _rank(i.get("level")) >= _rank(k["level"]) else shown).append(i)
    return {"items": shown[:SHOWN], "more": max(0, len(shown) - SHOWN) + more, "dismissed": away}


def _target(body):
    """The notice and machine a request is about, checked."""
    nid, on = body.get("id"), body.get("on")
    if not isinstance(nid, str) or not 0 < len(nid) <= 300:
        raise HTTPException(400, "Bad request")
    if on is None:
        return nid, "here"
    if not isinstance(on, str) or on not in sys.modules["servers"]._load()["servers"]:
        raise HTTPException(404, "There's no server with that name here.")
    return nid, on


@router.post("/api/notices/dismiss")
def api_dismiss(request: Request, body: dict = Body(...)):
    """Dismiss one notice, for whoever is signed in. Viewers may: it changes nothing for anyone else."""
    nid, machine = _target(body)
    if machine == "here":
        now = next((i for i in sys.modules["main"].attention_items()[0] if i["id"] == nid), None)
        if not now:
            return {"ok": True}   # it has cleared up since the page was drawn
        level = now["level"]
    else:
        level = body.get("level")
        if level not in LEVELS:
            raise HTTPException(400, "Bad request")
    uid = _uid(request)
    with _lock:
        d = _load()
        if uid not in d["people"] and len(d["people"]) >= MOST_PEOPLE:
            raise HTTPException(409, "LabKeel is already keeping as many people's dismissed notices as it can.")
        kept = _kept(d, uid, machine)
        kept[nid] = {"level": level, "t": time.time()}
        kept = dict(sorted(kept.items(), key=lambda x: x[1].get("t") or 0)[-MOST:])
        mine = d["people"].get(uid)
        d["people"][uid] = {**(mine if isinstance(mine, dict) else {}), machine: kept}
        U()._write("notices.json", d)
    return {"ok": True}


@router.post("/api/notices/restore")
def api_restore(request: Request, body: dict = Body(...)):
    """Put a dismissed notice back."""
    nid, machine = _target(body)
    uid = _uid(request)
    with _lock:
        d = _load()
        kept = _kept(d, uid, machine)
        if kept.pop(nid, None):
            d["people"][uid][machine] = kept
            U()._write("notices.json", d)
    return {"ok": True}


def forget_user(uid):
    """An account was removed: so is what it had dismissed."""
    with _lock:
        d = _load()
        if d["people"].pop(uid, None) is not None:
            U()._write("notices.json", d)


def tick():
    """Once a minute (upkeep.loop): forgets notices whose problem is over, so the next one shows."""
    before = _load()
    if not before["people"]:
        return
    items, complete = sys.modules["main"].attention_items()
    there = {i["id"] for i in items}
    servers = sys.modules["servers"]._load()["servers"]
    now = time.time()
    with _lock:
        d = _load()
        people = {}
        for uid, mine in d["people"].items():
            keep = {}
            for machine in mine if isinstance(mine, dict) else ():
                kept = _kept(d, uid, machine)
                if machine != "here":
                    kept = {k: v for k, v in kept.items() if machine in servers and now - (v.get("t") or 0) < ELSEWHERE_FOR}
                elif complete:   # when something couldn't be read, a missing notice doesn't mean it's fixed
                    for k, v in list(kept.items()):
                        if k in there:
                            kept[k] = {x: y for x, y in v.items() if x != "gone"}
                        elif now - v.setdefault("gone", now) >= GONE_AFTER:
                            del kept[k]
                if kept:
                    keep[machine] = kept
            if keep:
                people[uid] = keep
        if people != before["people"]:
            U()._write("notices.json", {"people": people})

"""
Managing another machine from this LabKeel: choose it in the menu at the top left, and the Overview, Containers and
Storage pages are that machine's, and the Apps page can install apps on it (docs/servers.md).

The page asks for /api/on/<machine>/... instead of /api/..., and this hands the request to that machine's agent the
way remote.py hands over file requests. The agent runs it with its own copy of the very same code (filesapp.py), so
a pool there is looked after by the same checks as a pool here.

What may be asked for is a fixed list, checked here and again on the agent:
  LOOK     reading: figures, containers and their logs, storage. Every agent from 0.5.12 answers these.
  CHANGE   everything that changes the machine. Refused by the agent unless LABKEEL_ALLOW_REMOTE_CHANGES=1 is set on
           that machine; pools also need LABKEEL_ALLOW_ZFS_CHANGES=1 there, and shutting down
           LABKEEL_ALLOW_RESTART=1, the same as on this one.
  APPS     part of CHANGE: installing and removing apps, which can hand a container the whole machine, so it also needs
           LABKEEL_ALLOW_APP_INSTALLS=1 there. Looking through its folders and reading compose files count as this too.
  FOLDERS  part of CHANGE, but with a setting of its own: LABKEEL_ALLOW_FOLDER_CHANGES=1 there lets admins here choose
           which of its folders are on the Files page (folders.py), whether or not anything else is allowed.

Passwords: where a page would ask for yours again, the agent answers "ask first" (428). It's asked for and checked
here, and the request goes again saying so. The password itself never leaves this LabKeel.

Viewers can look at what they can look at on this machine, and change nothing.
"""
import json
import re
import sys

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

import env

router = APIRouter()
CHANGES = env.flag("LABKEEL_ALLOW_REMOTE_CHANGES")  # read on the other machine, by its agent. Off unless turned on.
SINCE = "0.5.12"        # the first agent that answers these
SINCE_APPS = "0.5.19"   # ...and the first that installs apps
SINCE_FOLDERS = "0.5.20"  # ...and the first that can add folders to Files
ANSWER_MAX = 16_000_000  # bytes: the most one answer may be (a long log, a pool with thousands of snapshots)
PREFIX = re.compile(r"/api/on/([0-9a-f]{12})(/.+)")

_Z = "/api/zfs/pool/{pool}"
LOOK = {
    *(("GET", p) for p in (
        "/api/system", "/api/attention", "/api/history", "/api/processes", "/api/gpu", "/api/network/nic/{name}",
        "/api/containers", "/api/containers/{cid}/logs", "/api/containers/{cid}/update", "/api/updates",
        "/api/storage", "/api/drives", "/api/drivecare", "/api/drivecare/candidates", "/api/zfs/cache",
        "/api/apps", "/api/apps/job/{slug}",
        "/api/zfs/free-drives", "/api/zfs/importable", _Z, _Z + "/datasets", _Z + "/folders", _Z + "/snapshots",
        _Z + "/history", _Z + "/contents")),
    # these start a look at something, and change nothing
    ("POST", "/api/drives/refresh"), ("POST", "/api/updates/check"), ("POST", _Z + "/folders"),
}
# changing pools: these need LABKEEL_ALLOW_ZFS_CHANGES=1 on that machine as well
POOLS = {
    *(("POST", p) for p in (
        "/api/pools/{pool}/scrub", "/api/pools/{pool}/clear", "/api/pools/{pool}/members/{guid}/{action}",
        "/api/pools/{pool}/replace", "/api/zfs/cache", "/api/zfs/pools", "/api/zfs/import", "/api/zfs/datasets",
        "/api/zfs/datasets/props", "/api/zfs/datasets/destroy", "/api/zfs/snapshots", "/api/zfs/snapshots/destroy",
        "/api/zfs/snapshots/rollback",
        *(_Z + "/" + x for x in ("props", "trim", "upgrade", "export", "destroy", "add", "attach", "detach", "remove")))),
    ("PUT", _Z + "/schedule"), ("PUT", "/api/zfs/autosnap"),
}
# installing apps: these need LABKEEL_ALLOW_APP_INSTALLS=1 on that machine as well
APPS = {
    ("GET", "/api/apps/folders"), ("GET", "/api/apps/{slug}/files"), ("POST", "/api/apps/preview"),
    ("POST", "/api/apps/add"), ("POST", "/api/apps/{slug}/remove"),
}
# changing which of its folders are on the Files page, and looking for them. This has a setting of its own,
# LABKEEL_ALLOW_FOLDER_CHANGES=1 on that machine, and needs none of the others
FOLDERS = {
    ("GET", "/api/folders"), ("GET", "/api/folders/found"), ("GET", "/api/folders/look"), ("GET", "/api/folders/check"),
    ("POST", "/api/folders/save"),
}
CHANGE = POOLS | APPS | FOLDERS | {
    ("POST", "/api/containers/{cid}/action"), ("POST", "/api/containers/bulk"), ("POST", "/api/containers/{cid}/update"),
    ("POST", "/api/drives/hide"), ("POST", "/api/drives/show"), ("POST", "/api/drives/selftest"),
    ("POST", "/api/groups"), ("POST", "/api/groups/move"), ("PUT", "/api/groups/{gid}"), ("PUT", "/api/names"), ("PUT", "/api/filesystems/visibility"), ("POST", "/api/shutdown"),
}
ROUTES = LOOK | CHANGE
_PATTERNS = [(m, p, re.compile(re.sub(r"\{\w+\}", "[^/]+", p))) for m, p in sorted(ROUTES)]


def S():
    return sys.modules["security"]


def find(method, path):
    """The route a request is for, as (method, template), or None if it isn't one another machine can be asked for.
    A fixed path wins over one with a name in it (/containers/bulk is never a container called "bulk")."""
    if (method, path) in ROUTES:
        return method, path
    return next(((m, p) for m, p, rx in _PATTERNS if m == method and rx.fullmatch(path)), None)


# --------------------------------------------------------------------------- on the other machine
def allows():
    """What this machine lets the LabKeel it reports to do, for the report (agent.py) and the page's buttons."""
    zfs, up, main, apps, folders = (sys.modules[m] for m in ("zfsmgr", "upkeep", "main", "apps", "folders"))
    return {"look": True, "changes": CHANGES, "pools": CHANGES and zfs.WRITE, "apps": CHANGES and apps.ALLOWED, "folders": folders.ALLOWED,
            "shutdown": CHANGES and bool(main.HOST_NS and up.ALLOW_REBOOT)}


def refusal(route):
    """Why this machine won't do that for the LabKeel it reports to, or None. The last word on what's allowed: asked
    by filesapp.call on the machine itself, whatever the other end checked."""
    if route in LOOK:
        return None
    can = allows()
    if route in FOLDERS:
        return None if can["folders"] else "Adding folders from LabKeel is off on this server. " + how("LABKEEL_ALLOW_FOLDER_CHANGES")
    if not can["changes"]:
        return "This server can only be looked at from here. " + how("LABKEEL_ALLOW_REMOTE_CHANGES")
    if route in POOLS and not can["pools"]:
        return "Pool changes are off on this server. " + how("LABKEEL_ALLOW_ZFS_CHANGES")
    if route in APPS and not can["apps"]:
        return "Installing apps from LabKeel is off on this server. " + how("LABKEEL_ALLOW_APP_INSTALLS")
    if route[1] == "/api/shutdown" and not can["shutdown"]:
        return "Shutting down from LabKeel is off on this server. " + how("LABKEEL_ALLOW_RESTART")
    return None


def how(name):
    return f"To allow it, add {name}=1 to the .env file in its labkeel-agent folder, then start its agent again."


# --------------------------------------------------------------------------- on this one
def clean(v, depth=0):
    """An answer from another machine, made safe to put on a page: text can't hold the characters that start a tag
    or end an attribute, so even if that machine were taken over, nothing it sends can become part of this page."""
    if depth > 40:
        return None
    if isinstance(v, str):
        return v.replace("<", "\u2039").replace('"', "\u201d")
    if isinstance(v, list):
        return [clean(x, depth + 1) for x in v]
    if isinstance(v, dict):
        return {clean(k): clean(x, depth + 1) for k, x in v.items()}
    return v


def finish(path, d, can):
    """The few things in an answer that belong to this LabKeel rather than to the machine, and which buttons to offer
    (`can`: what the machine allows, from its report. It has the last word whatever the page shows)."""
    main, metrics = sys.modules["main"], sys.modules["metrics"]
    if not isinstance(d, dict):
        return d
    if path == "/api/system":
        d["refresh_ms"] = main.refresh_ms()  # how often this page refreshes is set here
    elif path == "/api/history" and isinstance(d.get("power"), dict):
        d["power"].update(metrics.costs(d["power"].get("kwh"), d["power"].get("avg_w")))  # and so is the price of power
    elif path == "/api/attention" and isinstance(d.get("items"), list):
        for i in d["items"]:  # its settings aren't on this page, so there's nowhere for those to lead
            if isinstance(i, dict) and not re.match(r"#(overview|containers|storage|pool:)", str(i.get("link") or "")):
                i["link"] = "#overview"
                i["action"] = ""
    elif path == "/api/drivecare":
        d["can_power"] = bool(d.get("can_power")) and bool(can.get("shutdown"))
        if isinstance(d.get("zfs"), dict):
            d["zfs"]["write"] = d["zfs"].get("write") is True and bool(can.get("pools"))
    elif path.startswith("/api/apps/job/"):
        d = sys.modules["apps"].job_from_elsewhere(d)
    elif path == "/api/apps":
        d = sys.modules["apps"].from_elsewhere(d)
        d["storage"]["zfs_write"] = d["storage"]["zfs_write"] and bool(can.get("pools"))
    elif path.startswith("/api/zfs/") and "write" in d:
        d["write"] = d["write"] is True and bool(can.get("pools"))
    return d


def _error(status, text, **kw):
    return JSONResponse({"error": text}, status_code=status, **kw)


def _bad_constant(_):
    raise ValueError("not a number JSON allows")


@router.api_route("/api/on/{sid}/{rest:path}", methods=["GET", "POST", "PUT"])
async def api_on(sid: str, rest: str, request: Request):
    """One request for another machine: /api/on/<id>/containers is /api/containers there."""
    import filesapp
    import remote
    import servers
    path, method = "/api/" + rest, request.method
    route = find(method, path)
    if not remote.SID.fullmatch(sid) or not route:
        raise HTTPException(404, "Not found")
    s = servers._load()["servers"].get(sid)
    if not s:
        raise HTTPException(404, "There's no server with that name here.")
    can = servers.manage(sid, s)
    if not can.get("look"):
        raise HTTPException(409, f"{s.get('name')}'s agent is too old for this. Update it to {SINCE} or later.")
    if path.startswith("/api/apps") and "apps" not in can:
        raise HTTPException(409, f"{s.get('name')}'s agent is too old to install apps. Update it to {SINCE_APPS} or later.")
    if route in FOLDERS and "folders" not in can:
        raise HTTPException(409, f"{s.get('name')}'s agent is too old to have folders added from here. Update it to {SINCE_FOLDERS} or later.")
    body, confirm = None, "no"
    if method != "GET":
        try:
            data = json.loads(await request.body() or b"{}")
        except (ValueError, RecursionError):
            raise HTTPException(400, "Bad request")
        if not isinstance(data, dict):
            raise HTTPException(400, "Bad request")
        # checked here, as on this machine's own pages; the password itself goes no further
        confirm = await run_in_threadpool(S().confirmed, request, data.pop("password", None))
        body = json.dumps(data).encode()
    fw = {**remote.forwarded_for(request), "role": S().role(request)}
    headers = {"content-type": "application/json"} if body is not None else {}
    try:
        for again in (False, True):
            status, hdrs, chunks = await remote.call(sid, method, path, request.url.query, headers, body,
                                                     forwarded={**fw, "confirm": confirm})
            data = await filesapp.read_all(chunks, ANSWER_MAX)
            if status == 428 and not again and S().take_passkey(request):
                confirm = "now"  # a passkey was used a moment ago for just this: it counts once
                continue
            break
    except remote.Unavailable as e:
        return _error(e.status, str(e))
    except ValueError:
        return _error(502, f"{s.get('name')} sent back more than expected.")
    if status == 428:
        return _error(428, "Enter your dashboard password to confirm this.")
    if status == 401 or not (200 <= status < 300 or 400 <= status < 600):
        return _error(502, f"{s.get('name')} gave an answer that wasn't expected ({status}).")
    if route[1].endswith("/logs") and status == 200:
        return Response(data, media_type="text/plain; charset=utf-8",
                        headers={"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"})
    try:
        out = clean(json.loads(data, parse_constant=_bad_constant))
    except (ValueError, RecursionError):
        return _error(502, f"{s.get('name')} gave an answer that couldn't be read.")
    if status == 200 and route[1] in ("/api/apps/preview", "/api/apps/{slug}/files"):
        out = sys.modules["apps"].files_as_written(out, json.loads(data))
    if status == 200:
        out = finish(path, out, can)
        if path == "/api/attention" and isinstance(out, dict) and isinstance(out.get("items"), list):
            more = out.get("more")  # what this person has dismissed is kept here, not on that machine
            out = sys.modules["notices"].arrange(request, sid, out["items"], more if type(more) is int and more > 0 else 0)
    return JSONResponse(out, status_code=status)

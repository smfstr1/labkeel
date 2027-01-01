"""
LabKeel: the web app.

How the code fits together
--------------------------
serve.py       starts everything: HTTPS on LabKeel's port, passing connections to this app.
main.py        (this file) the FastAPI app itself: config.json, the names you've given things (overrides.json),
               running commands on the host, the "needs attention" list on the Overview, and the page's own files.
system.py      the live readings: CPU, memory, network and temperature.
storage.py     filesystems and pools for the Storage page, and drive health (SMART).
browse.py      the file browser's reading side: listings, previews and downloads, and which paths are allowed.
services.py    the Services page: whether each service is up, its logo and its phone app.
env.py         the settings from docker-compose.yml (LABKEEL_... environment variables).
security.py    sign-in, sessions, the password-again check for big changes, and the page headers.
accounts.py    the accounts and their Argon2id password hashes; also `python accounts.py` for the command line.
passkeys.py    signing in (and confirming) with a passkey instead of the password.
tls.py         the HTTPS certificate: your own, Tailscale's, or one made here.
db.py          the SQLite database (activity log, update checks) and its migrations.
upkeep.py      settings, scheduled restarts, alerts, Docker clean-up and the activity log.
metrics.py     GPU and power readings, and the history behind the Overview charts.
power.py       the hardware found here, and what each part draws: measured, or estimated.
containers.py  Docker containers: the list, their figures, logs, and start, stop, pause and remove.
groups.py      the Containers page's groups: which apps are listed together (data/groups.json).
updates.py     whether a newer image is out for each container (asks the registries).
ctrupdate.py   updating a container to its newest image, with a way back if it doesn't start.
majorup.py     moving an app to a new major version, with a copy of its data to go back to.
selfupdate.py  LabKeel updating itself, from Settings.
composefile.py bringing your docker-compose.yml up to date with a new version (new settings, new names).
apps.py        the Apps page: adding popular apps (or your own compose file) in a couple of clicks.
discover.py    the set-up page: what's on this machine (pools, RAID, drives) and services to add.
configfiles.py Settings → Advanced: compose files and config.json, checked, kept and applied.
servers.py     other machines, each running LabKeel's agent (agent.py) and reporting in to this one.
servermap.py   how the map on the Servers page looks: symbols, figures, colours and places (data/map.json).
graphs.py      how the Overview's graphs look, for each person: gauges, lines, colours (data/graphs.json).
notices.py     dismissing what's at the top of the Overview, for each person (data/notices.json).
remote.py      asking them for things: requests handed to their agents, which run filesapp.py. Files, and:
machine.py     managing one from here (its Overview, Containers and Storage), and what that may do.
filesapp.py    LabKeel's own routes, run from inside (by an agent, or for this machine's side of a copy).
crosscopy.py   copying and moving files and folders between machines, checked file by file.
drivecare.py   the pools' drives: failing drives, replacing them, scrubs and SMART self-tests.
zfsmgr.py      pool and dataset management, snapshots, scheduled scrubs and TRIMs.
fileops.py     changing files from the file browser: uploads, moves, copies, the Bin.
thumbs.py      small copies of pictures for the Files page, made by a locked-down process of their own
               (thumbworker.py), and each account's pinned folders.
version.py     LabKeel's version, from the VERSION file.
healthcheck.py Docker's health check.
static/        the pages (index.html is the dashboard's markup; login.html, setup.html, account.html), fonts,
               and ui/: the dashboard's scripts (format.js and core.js shared, then one file per page, loaded
               in order) and styles (app.css).

The other modules reach this one (and each other) through small helpers such as M() that look the
module up in sys.modules when called, rather than importing it, because they're imported from the
bottom of this file and a plain import would be circular.

Background threads (started in lifespan): system.system_sampler, containers.poller and
storage.smart_poller, plus each module's own loop. They read the host every few seconds while a page
is open and slow right down when nobody is looking.

Everything the dashboard remembers is in the data folder (LABKEEL_DATA_DIR, /data in the container):
settings.json, state.json, labkeel.db (activity log and update checks, see db.py), overrides.json (names you've given things),
drivecare.json, zfs.json, trash.json, moves.json, uploads.json, passkeys.json, revoked.json,
pins.json, map.json, groups.json, thumbs/ (small copies of pictures), session.key, history.db (charts), app-icon.png and tls/ (certificates).
"""
import asyncio
import gzip
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

import env
from version import VERSION

# --------------------------------------------------------------------------- config
CONFIG_PATH = env.text("LABKEEL_CONFIG_FILE", "/config/config.json")
BROWSE_ROOT = Path(env.text("LABKEEL_FILES_DIR", "/browse"))
HOST_NS = env.flag("LABKEEL_HOST_COMMANDS", True)  # run df/zpool/lsblk inside the host mount namespace
STATIC = Path(__file__).parent / "static"



@asynccontextmanager
async def lifespan(_app):
    """Start-up and shut-down. The background threads keep the readings fresh (they call blocking tools and
    Docker's blocking SDK, so threads suit them); work that's mostly waiting on the network runs as asyncio
    tasks, which are cancelled cleanly when LabKeel stops."""
    for fn in (system_sampler, containers.poller, smart_poller):
        threading.Thread(target=fn, daemon=True, name=fn.__name__).start()
    upkeep.lock_down()
    passkeys.settle()
    upkeep.start()
    metrics.start()
    drivecare.start()
    zfsmgr.start()
    fileops.start()
    selfupdate.resume()  # finish reporting an update that replaced the previous LabKeel
    folders.resume()  # and the same for a change to the folders on the Files page
    majorup.resume()  # put an app back if LabKeel stopped while moving it to a new major version
    tasks = [asyncio.create_task(t(), name=t.__module__ + "." + t.__name__) for t in BACKGROUND_TASKS]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


BACKGROUND_TASKS = []  # async functions run for as long as LabKeel does (modules add theirs below)
app = FastAPI(title="LabKeel", docs_url=None, redoc_url=None, openapi_url=None,  # no API description published
              lifespan=lifespan)


_config = {"sig": None, "data": {}, "deny": None}


def load_config():
    """config.json (your services, drive labels, file-browser deny list). Read again only when the file
    changes, since it's consulted for every name in a folder listing. Shared: don't change what this
    returns. A broken file gives {"_error": "..."}, which the page shows as a banner."""
    try:
        st = os.stat(CONFIG_PATH)
        sig = (st.st_mtime_ns, st.st_size, st.st_ino)
    except OSError:
        sig = None
    if sig != _config["sig"]:
        try:
            with open(CONFIG_PATH) as f:
                data = json.load(f)
            if not isinstance(data, dict):
                data = {"_error": "config.json should hold one { ... } object"}
        except FileNotFoundError:
            data = {}
        except json.JSONDecodeError as e:
            data = {"_error": f"config.json is not valid JSON: {e}"}
        _config.update(sig=sig, data=data, deny=None)
    return _config["data"]


_stuck = set()  # commands that wouldn't die when killed (stuck inside the kernel on a failing drive)


def host_cmd(args, timeout=15, input=None):
    """Run a command, inside the host's mount namespace when available. Gives up after `timeout`
    seconds: the command is killed, and if it can't even be killed (a zpool stuck on a dead drive
    sits in the kernel where kill can't reach it until the drive answers), it's left behind rather
    than holding this thread forever. `input`: text for the command to read (writing a file, say)."""
    return run_bounded((["nsenter", "-t", "1", "-m", "--"] + args) if HOST_NS else args, timeout, input)


def run_bounded(cmd, timeout=15, input=None):
    """subprocess.run(capture_output, text, timeout) that can't hang on a child that won't die. A program that
    isn't installed comes back as exit code 127, as from the machine's own shell (or nsenter), not as an error."""
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, "", f"{cmd[0]}: command not found")
    try:
        out, err = p.communicate(input, timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        try:
            p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            _stuck.add(p)  # kept so it's reaped if it ever finishes
            for o in (p.stdout, p.stderr):
                try:
                    o.close()
                except Exception:
                    pass
        raise subprocess.TimeoutExpired(cmd, timeout)
    finally:
        for q in list(_stuck):
            if q.poll() is not None:
                _stuck.discard(q)
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


# --------------------------------------------------------------------------- sign-in
import containers  # noqa: E402
import security  # noqa: E402

app.middleware("http")(security.guard)
app.add_middleware(security.Compress)
app.add_middleware(security.BodyLimit)  # counts bytes even for chunked uploads
app.add_middleware(security.ProxyHeaders)  # outermost: who's really on the other end (see security.py)
app.include_router(security.router)
app.include_router(containers.router)


# --------------------------------------------------------------------------- display names (and which filesystems Storage shows)
DATA_DIR = Path(env.text("LABKEEL_DATA_DIR", "/data"))
_ov_lock = threading.Lock()
MAX_OVERRIDES = 500  # per kind: far more than any homelab has, small enough that the file stays tiny


_overrides = {"sig": None, "data": {}}


def load_overrides():
    """overrides.json: the names you've given containers, services, drives and pools, and which filesystems
    are shown on Storage. {"containers": {name: display name}, "services": ..., "drives": {serial: ...},
    "filesystems": {mount: "shown" | "hidden"}}. Read again only when the file changes (the container
    list asks for it every few seconds). Shared: don't change what this returns."""
    p = DATA_DIR / "overrides.json"
    try:
        st = p.stat()
        sig = (st.st_mtime_ns, st.st_size, st.st_ino)
    except OSError:
        sig = None
    if sig != _overrides["sig"]:
        try:
            data = json.loads(p.read_text())
        except (OSError, ValueError):
            data = {}
        _overrides.update(sig=sig, data=data if isinstance(data, dict) else {})
    return _overrides["data"]


def _overrides_for_change():
    """A private copy of the overrides to change and save (call with _ov_lock held)."""
    return json.loads(json.dumps(load_overrides()))


def _save_overrides(ov):
    """Save overrides.json (call with _ov_lock held)."""
    try:
        upkeep._write("overrides.json", ov)  # written whole to a temporary file first, so it's never half-saved
    except OSError as e:
        raise HTTPException(500, f"Couldn't save to {DATA_DIR}: {e}")


def forget_name(kind, key):
    """Drop the name given to something that's gone for good, so whatever takes its place doesn't inherit it."""
    with _ov_lock:
        ov = _overrides_for_change()
        if (ov.get(kind) or {}).pop(key, None) is not None:
            _save_overrides(ov)


def forget_datasets(name):
    """The same for a dataset (or a whole pool) and everything inside it, folders included."""
    with _ov_lock:
        ov = _overrides_for_change()
        names = ov.get("datasets") or {}
        gone = [k for k in names if k == name or k.startswith(name + "/")]
        for k in gone:
            del names[k]
        if gone:
            _save_overrides(ov)


def pool_label(name):
    """A pool as alerts and lists write it: "Media (tank)" once it's been given a name, else just "tank"."""
    own = load_overrides().get("pools", {}).get(name)
    return f"{own} ({name})" if own else name


@app.put("/api/names")
def api_rename(body: dict = Body(...)):
    """Give a container, service, drive, pool or dataset a name of your own (an empty name goes back to the real one).
    It only changes what LabKeel shows: a pool or dataset keeps its ZFS name and its folders, so nothing using it
    notices. "datasets" also covers a folder kept straight in a pool, as <pool>//<folder>."""
    kind, key, name = body.get("kind"), body.get("key"), body.get("name") or ""
    if kind not in ("containers", "services", "drives", "pools", "datasets"):
        raise HTTPException(400, "kind must be containers, services, drives, pools or datasets")
    if not isinstance(key, str) or not key or len(key) > (600 if kind == "datasets" else 200):
        raise HTTPException(400, "Bad key")
    if not isinstance(name, str):
        raise HTTPException(400, "The name has to be text")
    name = re.sub(r"\s+", " ", name).strip()[:60]
    with _ov_lock:
        ov = _overrides_for_change()
        section = ov.setdefault(kind, {})
        if kind == "pools" and name:  # two pools that look the same would be easy to mix up
            others = {*zfsmgr.pool_list(), *section, *section.values()} - {key, section.get(key)}
            if name.lower() in {o.lower() for o in others}:
                raise HTTPException(409, "Another pool already has that name")
        if kind == "datasets" and name:
            pool = key.split("/")[0]
            if "/" in key and name == (key.split("//", 1)[1] if "//" in key else key.rsplit("/", 1)[-1]):
                name = ""  # its real name
            elif name.lower() in {v.lower() for k, v in section.items() if k != key and k.split("/")[0] == pool}:
                raise HTTPException(409, "Something else in this pool already has that name")
        if name and key not in section and len(section) >= MAX_OVERRIDES:
            raise HTTPException(400, "Too many saved names")
        if name and name != key:
            section[key] = name
        else:
            section.pop(key, None)
        _save_overrides(ov)
    _svc_cache["t"] = 0  # the services list carries display names: rebuild it
    return {"ok": True, "name": name if name and name != key else None}



@app.put("/api/filesystems/visibility")
def api_fs_visibility(body: dict = Body(...)):
    """Show or hide one filesystem on the Storage page."""
    mount, visible = str(body.get("mount") or ""), body.get("visible")
    if not mount.startswith("/") or len(mount) > 512 or not isinstance(visible, bool):
        raise HTTPException(400, "mount and visible are required")
    with _ov_lock:
        ov = _overrides_for_change()
        section = ov.setdefault("filesystems", {})
        if mount not in section and len(section) >= MAX_OVERRIDES:
            raise HTTPException(400, "Too many saved choices")
        section[mount] = "shown" if visible else "hidden"
        _save_overrides(ov)
    return {"ok": True}

# --------------------------------------------------------------------------- needs attention
_attn = {"t": 0.0, "data": ([], False)}


def _eta(text):
    """zpool's '1 days 02:03:04' (time to go) as '26 h 3 min'."""
    if not text:
        return None
    d = re.match(r"(?:(\d+) days? )?(\d+):(\d\d):\d\d", text)
    if not d:
        return text
    mins = int(d.group(1) or 0) * 1440 + int(d.group(2)) * 60 + int(d.group(3))
    return f"{mins // 60} h {mins % 60} min" if mins >= 60 else f"{max(mins, 1)} min"


@app.get("/api/attention")
def api_attention(request: Request):
    """Everything that needs you right now, worst first: for the top of the Overview. What this person has dismissed
    is listed apart."""
    return notices.arrange(request, "here", attention_items()[0])


def attention_items():
    """Everything that needs someone right now, worst first, and whether all of it could be read. Each has an `id` that
    stays the same while it's the same problem, which is what dismissing one goes by (notices.py)."""
    if time.time() - _attn["t"] < 8:
        return _attn["data"]
    items, complete = [], True
    try:
        pools = drivecare.snapshot()[0]
    except Exception:
        pools, complete = [], False
    known = drivecare._load().get("known") or {}
    case_pools = set()
    for c in drivecare.open_cases():
        name = drivecare.case_name(c, known)
        case_pools.add(c["pool"])
        if c["stage"] == "replacing":
            sc = (next((p for p in pools if p["name"] == c["pool"]), None) or {}).get("scan") or {}
            prog = f"{sc['percent']:.0f}% done" if sc.get("percent") is not None else "starting"
            items.append({"id": f"case:{c['guid']}:replacing", "level": "info", "title": f"Rebuilding pool {pool_label(c['pool'])}",
                          "detail": f"Replacing {name}: {prog}" + (f", about {_eta(sc.get('eta'))} to go" if sc.get("eta") else ""),
                          "link": f"#storage:replace={c['guid']}", "action": "Follow"})
        else:
            title = {"failed": f"{name} has failed", "offline": f"{name} is offline, ready to swap",
                     "failing": f"{name} is failing"}[c["stage"]]
            detail = c.get("reason") or ""
            if c["stage"] != "failing":
                detail += f". Pool {pool_label(c['pool'])} has no redundancy until it's replaced."
            items.append({"id": f"case:{c['guid']}:{c['stage']}", "level": "warn" if c["stage"] == "failing" else "bad", "title": title, "detail": detail,
                          "link": f"#storage:replace={c['guid']}", "action": "Replace"})
    s = upkeep.load_settings()
    a = {**s["alerts"], **{k: True for k in ("drives", "pools", "disk_space", "pool_space", "containers", "services")}}
    try:
        conds = upkeep._conditions(a)
    except Exception:
        conds, complete = {}, False
    links = {"drive": "#storage:drive=", "pool": "#storage", "disk": "#storage", "container": "#containers", "service": "#services"}
    for key, (lvl, title, detail) in conds.items():
        kind, _, ref = key.partition(":")
        if kind in ("pool", "poolspace", "quota"):  # straight to the pool's own page
            pool = ref.split(":")[0].split("/")[0]
            link = f"#pool:{urllib.parse.quote(pool, safe='')}" + ("/datasets" if kind == "quota" else "")
        elif kind == "server":  # that machine's own page, whatever is wrong on it
            link = f"#server:{urllib.parse.quote(ref.split(':')[0], safe='')}"
        else:
            link = links.get(kind, "#overview") + (urllib.parse.quote(ref, safe="") if kind == "drive" else "")
        items.append({"id": notices.notice_id(key, title), "level": lvl, "title": title, "detail": detail, "link": link})
    for p in pools:
        ex = p.get("expand") or {}
        if ex.get("state") == "running":
            items.append({"id": f"widen:{p['name']}", "level": "info", "title": f"Widening pool {pool_label(p['name'])}",
                          "detail": ", ".join(x for x in (f"{ex['percent']:.0f}% done" if ex.get("percent") is not None else "",
                                                          f"about {_eta(ex['eta'])} to go" if ex.get("eta") else "") if x),
                          "link": f"#pool:{urllib.parse.quote(p['name'], safe='')}"})
        sc = p.get("scan") or {}
        if p["name"] in case_pools or sc.get("state") not in ("running", "paused"):
            continue
        what = "Rebuilding" if sc.get("kind") == "resilver" else "Scrubbing"
        prog = f"{sc['percent']:.0f}% done" if sc.get("percent") is not None else ""
        items.append({"id": f"scan:{p['name']}:{sc.get('kind')}", "level": "info", "title": f"{what} pool {pool_label(p['name'])}" + (" (paused)" if sc["state"] == "paused" else ""),
                      "detail": ", ".join(x for x in (prog, f"about {_eta(sc.get('eta'))} to go" if sc.get("eta") and sc["state"] == "running" else "") if x),
                      "link": "#storage"})
    g = metrics.last_stall(30 * 60)
    if g:
        mins = (time.time() - g["end"]) / 60
        items.append({"id": f"stall:{int(g['end'])}", "level": "warn", "title": f"The server slowed down {'just now' if mins < 1 else f'{mins:.0f} min ago'}",
                      "detail": g["detail"], "link": "#overview:history", "action": "See graphs"})
    req, pkgs = upkeep.reboot_required()
    if req:
        items.append({"id": "restart", "level": "info", "title": "Updates are waiting for a restart",
                      "detail": f"{len(pkgs)} package{'s' if len(pkgs) != 1 else ''}, including {', '.join(pkgs[:3])}" if pkgs else "",
                      "link": "#settings:server"})
    if tls.state.get("error") and tls.state.get("mode") == "tailscale":
        items.append({"id": "certificate", "level": "warn", "title": "The HTTPS certificate isn't renewing", "detail": tls.state["error"], "link": "#settings:security"})
    try:
        items += majorup.attention()
    except Exception:
        complete = False
    order = {"bad": 0, "warn": 1, "info": 2}
    items.sort(key=lambda i: order.get(i["level"], 3))
    _attn.update(t=time.time(), data=(items, complete))
    return items, complete


# --------------------------------------------------------------------------- misc
@app.get("/api/health")
def api_health():
    """For Docker's health check (healthcheck.py): answers as soon as the app is up, no sign-in needed."""
    return {"ok": True}


def data_not_kept():
    """True when LabKeel runs in a container whose data folder isn't mounted from the machine: then the
    history, settings, activity log and update checks are thrown away on every rebuild."""
    if not containers.SELF_ID:
        return False
    want = str(DATA_DIR.resolve())
    try:
        with open("/proc/self/mountinfo") as f:
            mounts = {ln.split()[4] for ln in f if len(ln.split()) > 4}
    except OSError:
        return False
    return want not in mounts


@app.get("/api/meta")
def api_meta(request: Request):
    """What the page needs once at start: the title, the file browser's top folders (and which can be changed),
    whether sign-in is on, who's signed in, and the refresh rate."""
    u = security.current_user(request)
    viewer = bool(u and u["role"] != "admin")
    roots = []
    if BROWSE_ROOT.exists() and not viewer:
        roots = sorted(e.name for e in BROWSE_ROOT.iterdir() if e.is_dir())
    cfg = load_config()
    root = BROWSE_ROOT.resolve() if BROWSE_ROOT.exists() else BROWSE_ROOT
    return {"title": cfg.get("title") or HOST_INFO["hostname"], "version": VERSION, "file_roots": roots, "config_error": cfg.get("_error"),
            "auth": security.enabled(), "refresh_ms": refresh_ms(), "file_write": fileops.WRITE and not viewer,
            "user": {"name": u["name"], "role": u["role"], "via": u.get("via"), "source": u.get("source")} if u else None,
            "file_writable": {r: _writable(root / r, root) for r in roots},
            "layout": {k: upkeep.load_settings()["display"].get(k) for k in ("tiles", "chart")},
            "graphs": graphs.view(u["id"]) if u else None,
            "data_not_kept": data_not_kept()}


@app.get("/")
def index(request: Request):
    """The dashboard page itself."""
    return security.page("index.html", request)


# --------------------------------------------------------------------------- the phone app (add to home screen)
def _icon_path():
    """The home-screen icon in use: yours from Settings, or the built-in one."""
    own = DATA_DIR / "app-icon.png"
    return own if own.is_file() else STATIC / "app-icon.png"


@app.get("/app-icon.png")
def app_icon():
    """The home-screen icon: yours if you've chosen one in Settings, otherwise the built-in one."""
    p = _icon_path()
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest")
def manifest():
    """The web app manifest, so 'Add to Home Screen' makes a proper app with the dashboard's name and icon."""
    title = load_config().get("title") or HOST_INFO.get("hostname") or "LabKeel"
    v = int(_icon_path().stat().st_mtime)
    return JSONResponse({"name": f"{title} · LabKeel" if title != "LabKeel" else title, "short_name": title[:12],
                         "start_url": "/", "scope": "/", "display": "standalone",
                         "background_color": "#16202a", "theme_color": "#16202a",  # the dark theme's page colour
                         "icons": [{"src": f"/app-icon.png?v={v}", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                                   {"src": f"/app-icon.png?v={v}", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]},
                        media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


def _png_size(data: bytes):
    """(width, height) from a PNG's header, or None if it isn't a PNG."""
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


@app.put("/api/app-icon")
async def set_app_icon(request: Request):
    """A square PNG (the page makes one from whatever picture you choose), 180 to 1024 pixels."""
    data = await request.body()
    size = _png_size(data)
    if not size:
        raise HTTPException(400, "That isn't a PNG image")
    w, h = size
    if w != h or not 180 <= w <= 1024:
        raise HTTPException(400, "The icon needs to be square, between 180 and 1024 pixels")
    tmp = DATA_DIR / "app-icon.png.tmp"
    tmp.write_bytes(data)
    tmp.replace(DATA_DIR / "app-icon.png")
    upkeep.log("settings", "Changed the home-screen icon")
    return {"ok": True}


@app.delete("/api/app-icon")
def reset_app_icon():
    """Back to the built-in home-screen icon."""
    try:
        (DATA_DIR / "app-icon.png").unlink()
        upkeep.log("settings", "Went back to the built-in home-screen icon")
    except FileNotFoundError:
        pass
    return {"ok": True, "custom": False}


@app.get("/api/app-icon")
def app_icon_info():
    """Whether a home-screen icon of your own is set."""
    return {"custom": (DATA_DIR / "app-icon.png").is_file()}


FONT_RE = re.compile(r"^[a-z0-9-]+\.(woff2|txt)$")


UI_RE = re.compile(r"^[a-z0-9-]+\.(js|css)$")


_ui_gz = {}  # name -> ((mtime, size), the file gzipped): each one is compressed once, not on every visit


@app.get("/ui/{name}")
def ui_file(name: str, request: Request):
    """The dashboard's own scripts and styles (static/ui). Pages link them as /ui/<name>?v=<content hash>,
    so a browser can keep each one for good and still gets the new one the moment it changes. Sent gzipped
    (about a quarter of the size) to browsers that take it."""
    p = STATIC / "ui" / name
    if not UI_RE.fullmatch(name) or not p.is_file():
        raise HTTPException(404, "Not found")
    kind = "text/javascript; charset=utf-8" if name.endswith(".js") else "text/css; charset=utf-8"
    headers = {"Cache-Control": "private, max-age=31536000, immutable", "Vary": "Accept-Encoding"}
    if "gzip" not in (request.headers.get("accept-encoding") or "").lower():
        return FileResponse(p, media_type=kind, headers=headers)
    st = p.stat()
    sig = (st.st_mtime_ns, st.st_size)
    hit = _ui_gz.get(name)
    if not hit or hit[0] != sig:
        hit = _ui_gz[name] = (sig, gzip.compress(p.read_bytes(), 9, mtime=0))
    return Response(hit[1], media_type=kind, headers={**headers, "Content-Encoding": "gzip"})


@app.get("/assets/{name}")
def assets(name: str):
    """Bundled fonts (and their licences); no outside requests needed."""
    if not FONT_RE.fullmatch(name) or not (STATIC / "fonts" / name).is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(STATIC / "fonts" / name, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.exception_handler(StarletteHTTPException)
async def http_exc(request: Request, exc: StarletteHTTPException):
    """Errors come back as {"error": "..."} JSON. An unknown page address goes to the dashboard instead."""
    path = request.scope["path"]  # (request.url is put together from the Host header too)
    # an unknown page address (e.g. /files instead of /#files) goes to the dashboard rather than an error
    if exc.status_code == 404 and request.method == "GET" and not path.startswith(("/api/", "/assets/", "/ui/")):
        return RedirectResponse("/", status_code=303)
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, exc: RequestValidationError):
    """A request that isn't the shape a route expects: {"error": "..."} like every other error, naming the first
    problem. What was sent isn't repeated back (FastAPI's own answer did, and choked on JSON nested very deep)."""
    first = (exc.errors() or [{}])[0]
    where = ".".join(str(x) for x in first.get("loc", ()) if x not in ("body", "query", "path"))
    msg = str(first.get("msg") or "not what was expected")[:200]
    return JSONResponse({"error": f"Bad request ({where}: {msg})" if where else f"Bad request ({msg})"}, status_code=422)


# --------------------------------------------------------------------------- the other modules
# Imported last: they use what's defined above (through M()), so this file has to be complete first.
import tls  # noqa: E402  (the HTTPS certificate)
import upkeep  # noqa: E402  (settings, restart schedule, alerts, clean-up, activity log)
import metrics  # noqa: E402  (GPU, power and history)
import drivecare  # noqa: E402  (replacing drives, scrubs, self-tests)
import zfsmgr  # noqa: E402  (pools, datasets, snapshots)
import zfscache  # noqa: E402  (the ZFS memory cache and its limit)
import nics  # noqa: E402  (one network card in detail)
import fileops  # noqa: E402  (changing files from the file browser)
import passkeys  # noqa: E402  (signing in with Face ID, Touch ID, Windows Hello, a phone or a security key)
import system  # noqa: E402  (CPU, memory and network readings)
import storage  # noqa: E402  (filesystems, pools and drive health)
import browse  # noqa: E402  (the file browser's reading side)
import services  # noqa: E402  (the Services page's checks)
# the readings and lists the other modules reach through M() (main.<name>) live in those four: kept reachable here
HOST_INFO, live_interval, refresh_ms, system_sampler = system.HOST_INFO, system.live_interval, system.refresh_ms, system.system_sampler
_sys, _sys_lock, _viewing = system._sys, system._sys_lock, system._viewing
_drives, _smart_event, smart_poller, visible_drives = storage._drives, storage._smart_event, storage.smart_poller, storage.visible_drives
_storage_cache, _storage_raw, _fs_hidden_by_default, api_storage = (storage._storage_cache, storage._storage_raw,
                                                                    storage._fs_hidden_by_default, storage.api_storage)
_hidden_part, _is_private, _writable, private_paths, safe_path = (browse._hidden_part, browse._is_private, browse._writable,
                                                                  browse.private_paths, browse.safe_path)
_svc_cache, api_services, app_links, check_service, find_container = (services._svc_cache, services.api_services, services.app_links,
                                                                       services.check_service, services.find_container)
app.include_router(system.router)
import groups  # noqa: E402  (which apps the Containers page lists together)
app.include_router(groups.router)
app.include_router(storage.router)
app.include_router(browse.router)
import thumbs  # noqa: E402  (small copies of pictures, and pinned folders)
app.include_router(thumbs.router)
app.include_router(services.router)
app.include_router(upkeep.router)
app.include_router(metrics.router)
app.include_router(drivecare.router)
app.include_router(zfsmgr.router)
app.include_router(zfscache.router)
app.include_router(nics.router)
app.include_router(fileops.router)
app.include_router(passkeys.router)
import updates  # noqa: E402  (is a newer image out for each container?)
app.include_router(updates.router)
BACKGROUND_TASKS.append(updates.scheduler)
import selfupdate  # noqa: E402  (updating LabKeel itself, from Settings)
import ctrupdate  # noqa: E402  (updating a container to its newest image, with a way back)
app.include_router(ctrupdate.router)
app.include_router(selfupdate.router)
BACKGROUND_TASKS.append(selfupdate.scheduler)
import composefile  # noqa: E402  (bringing your docker-compose.yml up to date after an update)
app.include_router(composefile.router)
import apps  # noqa: E402  (the Apps page: adding popular apps in a couple of clicks)
app.include_router(apps.router)
import discover  # noqa: E402  (the set-up page: what's on this machine, and services to add)
app.include_router(discover.router)
import configfiles  # noqa: E402  (Settings → Advanced: compose files and config.json)
app.include_router(configfiles.router)
import servers  # noqa: E402  (other machines, each reporting in through LabKeel's agent)
app.include_router(servers.router)
import clusters  # noqa: E402  (groups of servers, and Docker Swarm)
app.include_router(clusters.router)
import servermap  # noqa: E402  (how the Servers page's map looks)
app.include_router(servermap.router)
import graphs  # noqa: E402  (how the Overview's graphs look, for each person)
app.include_router(graphs.router)
import notices  # noqa: E402  (dismissing what's at the top of the Overview, for each person)
app.include_router(notices.router)
import remote  # noqa: E402  (their files, through their agents)
app.include_router(remote.router)
import machine  # noqa: E402  (managing one of them from here)
app.include_router(machine.router)
import crosscopy  # noqa: E402  (copying and moving between machines)
app.include_router(crosscopy.router)
crosscopy.load()
import folders  # noqa: E402  (adding folders to the Files page, from the page)
app.include_router(folders.router)
import majorup  # noqa: E402  (moving an app to a new major version, with a way back)
app.include_router(majorup.router)
BACKGROUND_TASKS.append(majorup.scheduler)

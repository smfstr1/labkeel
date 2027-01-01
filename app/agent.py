"""
LabKeel's agent: runs on another machine and reports it to your main LabKeel (the hub), which shows it on its
Servers page, and its files on the Files page. See docs/servers.md.

It uses the same readings as LabKeel itself (figures, containers, filesystems, pools, drive health) and sends
them every few seconds. It only connects out, so it needs no open port.

The hub hands it requests (a few are always waiting at the hub, remote.py), and it runs them with LabKeel's own code
(filesapp.py). Only two kinds, each on a fixed list, and everything that changes this machine is off to start with:
  - Files, in the folders mounted under /browse here. They only read, unless LABKEEL_ALLOW_FILE_CHANGES=1 is set here.
  - This machine's Overview, Containers and Storage pages, and its apps (machine.py). They only read, unless
    LABKEEL_ALLOW_REMOTE_CHANGES=1 is set here.

Settings (agent.compose.yml passes them in):
  LABKEEL_HUB         the hub's address, https://homelab:8787
  LABKEEL_JOIN_CODE   the one-time code from the hub (Add a server); not needed once joined
  LABKEEL_HUB_KEY     the hub's certificate key, sha256:..., shown beside the code. With it, the agent knows it's
                      talking to your LabKeel even when its certificate is self-signed.
  LABKEEL_DATA_DIR    where it keeps its token (/data)
  LABKEEL_ALLOW_FILE_CHANGES   1 = the hub's Files page may change files in the folders under /browse here
  LABKEEL_ALLOW_REMOTE_CHANGES 1 = the hub may change this machine: start, stop and update containers, and so on
  LABKEEL_ALLOW_ZFS_CHANGES    1 = ...and its pools and datasets
  LABKEEL_ALLOW_RESTART        1 = ...and shut it down (when swapping a drive)
  LABKEEL_ALLOW_APP_INSTALLS   1 = ...and install and remove apps, whose containers can have full control of it
  LABKEEL_ALLOW_FOLDER_CHANGES 1 = the hub may choose which of this machine's folders are on its Files page

  python agent.py            run
  python agent.py --health   Docker's health check: did the last report get through?
"""
import asyncio
import base64
import hashlib
import http.client
import json
import os
import secrets
import socket
import ssl
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import env

DATA = Path(env.text("LABKEEL_DATA_DIR", "/data"))
STATE = DATA / "agent.json"       # {"hub", "id", "token", "name", "hub_key"}; readable by root only
HEALTH = DATA / "agent-health.json"
HUB = env.text("LABKEEL_HUB").strip().rstrip("/")
CODE = env.text("LABKEEL_JOIN_CODE").strip()
HUB_KEY = env.text("LABKEEL_HUB_KEY").strip()
TIMEOUT = 20


def say(text):
    print(f"[agent] {text}", flush=True)


class Refused(Exception):
    """The hub answered, but no: wrong code, or this agent's token isn't valid there any more."""


class Untrusted(Exception):
    """The hub's certificate isn't the one this agent was given: maybe not your LabKeel."""


# --------------------------------------------------------------------------- talking to the hub
def key_of_der(der):
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    cert = x509.load_der_x509_certificate(der)
    spki = cert.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return "sha256:" + base64.urlsafe_b64encode(hashlib.sha256(spki).digest()).decode().rstrip("=")


_tls = {}                    # the two ways of checking the hub, each made once (making one reads every trusted certificate)
_trust = {"pinned": False}   # how the hub was trusted last time: by its key (a self-signed certificate) or the usual way


def _context(usual):
    ctx = _tls.get(usual)
    if ctx is None:
        if usual:
            ctx = ssl.create_default_context()
        else:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE  # its key is checked by hand in _connect, before anything is sent  # nosec B501
        _tls[usual] = ctx
    return ctx


def _connect(hub, pinned, timeout=TIMEOUT):
    """An HTTPS connection to the hub that's been checked: either its certificate is trusted the usual way
    (a Tailscale or Let's Encrypt one, say), or its key is the one this agent was given. Returns
    (connection, the hub's key now). Nothing is sent before the check, and the connection never reconnects by
    itself (that would skip the check): a new one always comes from here.

    Whichever way worked last time is tried first, so a hub with a self-signed certificate costs one handshake."""
    u = urlsplit(hub)
    if u.scheme != "https" or not u.hostname:
        raise Untrusted(f"LABKEEL_HUB must be an https:// address, not {hub!r}.")
    port = u.port or 443
    other = None
    for usual in ((False, True) if _trust["pinned"] and pinned else (True, False)):
        conn = http.client.HTTPSConnection(u.hostname, port, timeout=timeout, context=_context(usual))
        conn.auto_open = 0
        try:
            conn.connect()
        except ssl.SSLCertVerificationError:
            conn.close()
            continue
        key = key_of_der(conn.sock.getpeercert(binary_form=True))
        if usual or (pinned and key == pinned):
            _trust["pinned"] = not usual
            return conn, key
        conn.close()
        other = key
    raise Untrusted("The hub's certificate isn't trusted and its key isn't the one this agent was given "
                    f"(it has {other}). If the hub really did change it, join again with a new code from it.")


KEEP_OPEN = 3  # seconds a connection with nothing to do is kept for the next request (the hub closes them after 5)
_STALE = (http.client.RemoteDisconnected, http.client.NotConnected, ConnectionResetError, BrokenPipeError, ssl.SSLEOFError)


class Link:
    """One connection to the hub, used again for the next request while the hub keeps it open: a file request's
    answer goes back on the connection the request came in on, without a new handshake."""

    def __init__(self, state):
        self.state, self.conn, self.key, self.since = state, None, None, 0.0

    def get(self, timeout):
        """(connection, the hub's key, whether it was used before)."""
        c, self.conn = self.conn, None
        if c is not None and c.sock is not None and time.monotonic() - self.since < KEEP_OPEN:
            c.sock.settimeout(timeout)
            return c, self.key, True
        if c is not None:
            c.close()
        c, self.key = _connect(self.state["hub"], self.state.get("hub_key"), timeout)
        return c, self.key, False

    def put(self, conn, response):
        """Keep the connection for next time if its answer was read to the end and the hub didn't close it."""
        if response.isclosed() and not response.will_close and conn.sock is not None:
            self.conn, self.since = conn, time.monotonic()
        else:
            conn.close()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None


def _headers(state, token=None):
    h = {"User-Agent": f"LabKeel-agent/{version()}"}
    if token:
        h["Authorization"] = f"Bearer {state['id']}.{token}"
    return h


def post(state, path, body, token=None, timeout=TIMEOUT, link=None):
    payload = json.dumps(body, default=str)
    headers = {"Content-Type": "application/json", **_headers(state, token)}
    for again in (False, True):
        if link:
            conn, key, used = link.get(timeout)
        else:
            (conn, key), used = _connect(state["hub"], state.get("hub_key"), timeout), False
        try:
            conn.request("POST", path, body=payload, headers=headers)
            r = conn.getresponse()
            data = r.read(1_000_000)
        except _STALE:
            conn.close()
            if used and not again:
                continue  # the hub had just closed the connection kept from before: once more, on a new one
            raise
        except BaseException:
            conn.close()
            raise
        if link:
            link.put(conn, r)
        else:
            conn.close()
        break
    try:
        out = json.loads(data or b"{}")
    except (ValueError, RecursionError):
        out = {}
    if not isinstance(out, dict):
        out = {}
    if r.status in (401, 403):
        raise Refused(out.get("error") or f"refused ({r.status})")
    if r.status >= 400:
        err = RuntimeError(out.get("error") or f"HTTP {r.status}")
        err.status = r.status
        raise err
    if key != state.get("hub_key"):
        state["hub_key"] = key  # a trusted certificate with a new key (renewed): recognise that from now on
        save(state)
    return out


def load():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save(state):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:  # the token's never readable by others
        f.write(json.dumps(state))
    tmp.replace(STATE)


def version():
    try:
        from version import VERSION
        return VERSION
    except Exception:
        return "unknown"


# --------------------------------------------------------------------------- what's reported
def _num(x):
    return round(x, 2) if isinstance(x, float) else x


def report():
    """This machine, as the hub's Servers page shows it."""
    import apps
    import containers
    import machine
    import main
    with main._sys_lock:
        cur = dict(main._sys.get("current") or {})
    system = {"cpu": {k: (cur.get("cpu") or {}).get(k) for k in ("percent", "temp", "load")},
              "memory": cur.get("memory"), "uptime": cur.get("uptime"),
              "network": {k: (cur.get("network") or {}).get(k) for k in ("rx_rate", "tx_rate")}}
    try:
        stg = main._storage_raw()
    except Exception as e:
        stg = {"filesystems": [], "pools": [], "error": str(e)}
    fss = [{k: f.get(k) for k in ("source", "type", "mount", "size", "used", "free", "percent")}
           for f in stg.get("filesystems") or [] if not main._fs_hidden_by_default(f)]
    pools = [{k: p.get(k) for k in ("name", "health", "percent", "used", "usable", "errors", "scan")}
             for p in stg.get("pools") or []]
    ctrs = []
    for c in containers.state.get("items") or []:
        st = c.get("stats") or {}
        ctrs.append({"name": c.get("name"), "image": c.get("image"), "state": c.get("state"), "health": c.get("health"),
                     "exit_code": c.get("exit_code"), "uptime": c.get("uptime"), "restarts": c.get("restarts"),
                     "project": c.get("project"), "cpu": st.get("cpu"), "mem": st.get("mem"),
                     "ports": sorted({p.get("host") for p in c.get("ports") or [] if p.get("host")})})
    drives = [{"name": d.get("label") or (d.get("device") or "").replace("/dev/", ""), "model": d.get("model"),
               "status": d.get("status"), "temp": d.get("temp"), "issues": (d.get("issues") or [])[:5]}
              for d in main._drives.get("items") or []]
    try:
        live = main.metrics.live()
    except Exception:
        live = {"power": {}, "gpu": {"items": []}}
    try:
        app_count = apps.counts()
    except Exception:
        app_count = None
    gpus = [{k: g.get(k) for k in ("name", "util", "temp", "mem_used", "mem_total", "power")} for g in live["gpu"]["items"]]
    return {"version": version(), "host": main.HOST_INFO, "system": system,
            "power": {"total": live["power"].get("total")} if live["power"].get("available") else {},
            "containers": ctrs, "filesystems": fss, "pools": pools, "drives": drives, "gpus": gpus,
            "files": files_info(), "manage": machine.allows(), "apps": apps.reported(), "app_count": app_count, "error": containers.state.get("error") or stg.get("error")}


def files_info():
    """The folders this machine shares with the Files page (mounted under /browse), and whether it allows changes."""
    import fileops
    import main
    root = main.BROWSE_ROOT
    try:
        real = root.resolve()
        names = sorted(e.name for e in root.iterdir() if e.is_dir() and not main._hidden_part(e.name))[:200]
    except OSError:
        return {"write": fileops.WRITE, "roots": []}
    return {"write": fileops.WRITE, "roots": [{"name": n, "writable": main._writable(real / n, real)} for n in names]}


def new_events(state):
    """What's been changed here since the last report, for the hub's activity log too (oldest first): every change to
    files, and anything else someone did from the hub (those carry their name)."""
    import db
    try:
        rows = db.events(limit=100)
    except Exception:
        return []
    top = max((r["id"] for r in rows), default=0)
    last = state.get("events_sent")
    if last is None or last > top:  # first time (or the database was reset): only what happens from now on
        state["events_sent"] = top
        return []
    return [{"id": r["id"], "text": r["text"], "user": r["user"], "kind": r["kind"]} for r in reversed(rows)
            if r["id"] > last and (r["kind"] == "files" or r["user"])]


def follow(settings):
    """Take up the hub's settings that agents share (servers.for_agents): update checks and drive limits. They go
    through the same checks as the Settings page, and anything else sent is ignored."""
    import storage
    import upkeep
    if not isinstance(settings, dict):
        return
    mine = {k: settings[k] for k in ("updates", "drivecare") if isinstance(settings.get(k), dict)}
    if "drivecare" in mine:
        mine["drivecare"] = {k: v for k, v in mine["drivecare"].items() if k in storage.DRIVE_LIMITS}
    if "updates" in mine:   # not moving apps to new major versions: only LabKeel's own machine does that (majorup.py)
        mine["updates"] = {k: v for k, v in mine["updates"].items() if k in ("enabled", "hours")}
    cur = upkeep.load_settings()
    try:
        new = upkeep._clean(mine, cur)
    except Exception:
        return  # not settings this version knows
    if new != cur:
        upkeep._write("settings.json", new)
        if new["drivecare"] != cur["drivecare"]:
            storage._smart_event.set()  # judge the drives again with the new limits


def _look_for_updates():
    """Look for newer container images now and then, as LabKeel does (updates.scheduler, in a loop of its own)."""
    import updates
    asyncio.run(updates.scheduler())


def _start_readings():
    import containers
    import drivecare
    import fileops
    import folders
    import machine
    import main
    import metrics
    import upkeep
    import zfsmgr
    upkeep.lock_down()
    for fn in (main.system_sampler, containers.poller, main.smart_poller, _look_for_updates):
        threading.Thread(target=fn, daemon=True, name=fn.__name__).start()
    metrics.start()
    drivecare.start()  # the drives in the pools, and a replacement as it rebuilds
    if machine.allows()["pools"]:
        zfsmgr.start()  # the snapshots, scrubs and TRIMs scheduled from the hub
    folders.resume()  # started again by a change to the folders it shares: say how it went
    fileops.start()  # the Bin's clear-out, unfinished uploads, and moves between drives here


# --------------------------------------------------------------------------- requests from the hub
WORKERS = 10      # requests the hub can have this machine working on at once
WAIT_FOR = 45     # seconds to wait for the hub's answer to a wait (it answers within 25)
RUN = secrets.token_hex(8)  # this start of the agent, so the hub can drop the waits an earlier one left behind
_workers = []
_link_state = {"up": None, "fails": 0}  # the file connection, as last said in the log
_link_lock = threading.Lock()


def sharing():
    """What this machine shares with the hub's Files page, in a sentence for the log."""
    f = files_info()
    if not f["roots"]:
        return ("Sharing no folders with the hub's Files page. Add some there with Add a folder, or in agent.local.yml "
                "(copy agent.local.example.yml).")
    names = ", ".join(r["name"] for r in f["roots"][:8]) + (" and more" if len(f["roots"]) > 8 else "")
    how = "changes allowed" if f["write"] else "read only; LABKEEL_ALLOW_FILE_CHANGES=1 in agent.local.yml allows changes"
    return f"Sharing {len(f['roots'])} folder{'s' if len(f['roots']) != 1 else ''} with the hub's Files page: {names} ({how})."


def managing():
    """What the hub may do with this machine itself, in a sentence for the log."""
    import machine
    can = machine.allows()
    pick = " It can choose which folders here are on its Files page." if can["folders"] else ""
    if not can["changes"]:
        return ("The hub can look at this machine, not change it. LABKEEL_ALLOW_REMOTE_CHANGES=1 in the .env file here "
                "allows changes." + pick)
    also = [w for k, w in (("pools", "change its pools"), ("apps", "install apps"), ("shutdown", "shut it down")) if can[k]]
    return "The hub can manage this machine's containers" + "".join(f", and {w}" for w in also) + "." + pick


def _link_went(up, why=""):
    """Say when the file connection comes up, and why it can't (the first time, then now and then)."""
    with _link_lock:
        st = _link_state
        if up:
            if st["up"] is not True:
                say("Taking requests from the hub.")
            st.update(up=True, fails=0)
            return
        st["fails"] += 1
        if st["up"] is not False or st["fails"] % 100 == 0:
            say(f"Can't take requests from the hub: {why}. Trying again.")
        st["up"] = False


def _channel(state):
    """Keep WORKERS threads waiting for requests from the hub (remote.py)."""
    if not _workers:
        say(sharing())
        say(managing())
    alive = [t for t in _workers if t.is_alive()]
    _workers[:] = alive
    for _ in range(WORKERS - len(alive)):
        t = threading.Thread(target=_work, args=(state,), daemon=True, name="files")
        t.start()
        _workers.append(t)


def _work(state):
    pause = 1
    link = Link(state)
    while state.get("token"):
        try:
            req = post(state, "/api/agent/wait", {"run": RUN}, token=state["token"], timeout=WAIT_FOR, link=link)
            pause = 1
            _link_went(True)
        except Refused:
            return  # removed on the hub: the report loop says so, and starts these again once joined
        except Untrusted:
            time.sleep(300)
            continue
        except Exception as e:
            _link_went(False, "the hub doesn't take them yet (update LabKeel there to 0.2.2 or later)"
                       if getattr(e, "status", None) == 404 else f"{type(e).__name__}: {e}")
            time.sleep(pause)
            pause = min(60, pause * 2)
            continue
        if req.get("id"):
            try:
                _serve(state, req, link)
            except Exception as e:
                say(f"A request ({req.get('method')} {req.get('path')}) failed: {type(e).__name__}: {e}")


def _fetch_body(state, cid, size, link):
    conn, _, _ = link.get(120)
    try:
        conn.request("GET", f"/api/agent/body/{cid}", headers=_headers(state, state["token"]))
        r = conn.getresponse()
        data = r.read(size + 1)
    except BaseException:
        conn.close()
        raise
    link.put(conn, r)
    if r.status != 200 or len(data) != size:
        raise RuntimeError(f"couldn't fetch the request's body ({r.status})")
    return data


def _working(state, cid, started):
    if started.is_set():
        return
    try:
        post(state, f"/api/agent/working/{cid}", {}, token=state["token"])
    except Exception:
        pass


def _serve(state, req, link=None):
    """Run one request with LabKeel's own code (filesapp.py) and send the answer back as it comes."""
    link = link or Link(state)
    cid = str(req["id"])
    body = None
    if isinstance(req.get("body"), str):
        body = base64.b64decode(req["body"])
    elif isinstance(req.get("stream"), int):
        if not 0 <= req["stream"] <= 64 * 1024 * 1024:  # one upload piece at most (fileops.CHUNK_MAX)
            raise ValueError("request body too big")
        body = _fetch_body(state, cid, req["stream"], link)
    started = threading.Event()
    timer = threading.Timer(5, _working, args=(state, cid, started))  # a slow one: tell the hub it's on its way
    timer.daemon = True
    timer.start()
    try:
        asyncio.run(_answer(state, req, cid, body, started, link))
    finally:
        timer.cancel()


async def _answer(state, req, cid, body, started, link):
    import filesapp
    fw = req.get("forwarded") if isinstance(req.get("forwarded"), dict) else {}
    given = fw
    fw = {"user": fw.get("user"), "via": str(fw.get("via") or "the hub")[:64], "session": str(fw.get("session") or "")[:64]}
    if (str(req.get("method")), str(req.get("path"))) not in filesapp.FILE_ROUTES:
        # managing this machine: who's asking, and whether they've given their password again. Anything unclear is a no
        fw["role"] = "admin" if given.get("role") == "admin" else "viewer"
        fw["confirm"] = given["confirm"] if given.get("confirm") in ("yes", "now") else "no"
    status, hdrs, chunks = await filesapp.call(str(req.get("method")), str(req.get("path")), str(req.get("query") or ""),
                                               req.get("headers") if isinstance(req.get("headers"), dict) else {}, body,
                                               forwarded=fw)
    started.set()
    conn = r = None
    try:
        conn = await asyncio.to_thread(_reply_open, state, cid, status, hdrs, link)
        async for c in chunks:
            await asyncio.to_thread(conn.send, b"%x\r\n" % len(c) + c + b"\r\n")
        await asyncio.to_thread(conn.send, b"0\r\n\r\n")
        r = await asyncio.to_thread(conn.getresponse)
        r.read(10000)
    finally:
        await chunks.aclose()
        if conn and r is not None:
            link.put(conn, r)
        elif conn:
            conn.close()


def _reply_open(state, cid, status, hdrs, link):
    conn, _, _ = link.get(130)  # a new connection is checked before anything is sent, as ever
    conn.putrequest("POST", f"/api/agent/reply/{cid}", skip_accept_encoding=True)
    for k, v in {**_headers(state, state["token"]), "Content-Type": "application/octet-stream",
                 "Transfer-Encoding": "chunked", "X-LabKeel-Status": str(int(status)),
                 "X-LabKeel-Headers": json.dumps(hdrs)}.items():
        conn.putheader(k, v)
    conn.endheaders()
    return conn


def _healthy(ok, note=""):
    try:
        HEALTH.write_text(json.dumps({"t": time.time(), "ok": ok, "note": note}))
    except OSError:
        pass


# --------------------------------------------------------------------------- run
def _code_id(code):
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()[:16]


def join(state):
    if not (HUB and CODE):
        raise Refused("Not joined yet: start the agent with LABKEEL_HUB and LABKEEL_JOIN_CODE from your LabKeel "
                      "(Servers, + and then A server).")
    state.update(hub=HUB, hub_key=HUB_KEY or None)
    got = post(state, "/api/agent/join", {"code": CODE, "report": report()})
    state.update(id=got["id"], token=got["token"], name=got.get("name"), joined_with=_code_id(CODE))
    save(state)
    say(f"Joined {HUB} as {state['name']}.")
    return got.get("interval") or 10


def run():
    _healthy(True, "starting")
    _start_readings()
    time.sleep(3)  # the first readings
    state = load()
    if CODE and state.get("joined_with") != _code_id(CODE):
        state = {}  # a new code (a different LabKeel, or joining again after being removed): join with it
    interval, failures = 10, 0
    while True:
        try:
            if not state.get("token"):
                interval = join(state)
            rep = report()
            rep["events"] = new_events(state)
            got = post(state, "/api/agent/report", rep, token=state["token"])
            if rep["events"]:
                state["events_sent"] = rep["events"][-1]["id"]
                save(state)
            follow(got.get("settings"))
            _channel(state)
            interval = max(5, min(300, int(got.get("interval") or interval)))
            if failures:
                say(f"Reporting to {state['hub']} again.")
            failures = 0
            _healthy(True)
        except Refused as e:
            say(f"The hub said no: {e}")
            _healthy(False, str(e))
            if not state.get("token"):
                # a join code only works once: trying it again won't help, so wait to be given a new one
                say("Waiting for a new join code: start the agent again with the command from your LabKeel.")
                while True:
                    time.sleep(3600)
            time.sleep(300)  # its token was refused (removed on the hub?): keep asking now and then
            continue
        except Untrusted as e:
            say(str(e))
            _healthy(False, str(e))
            time.sleep(300)
            continue
        except (OSError, http.client.HTTPException, RuntimeError, socket.timeout) as e:
            failures += 1
            if failures in (1, 10) or failures % 60 == 0:
                say(f"Couldn't reach the hub ({type(e).__name__}: {e}). Trying again every {interval} s.")
            _healthy(False, str(e))
        time.sleep(interval)


def health():
    """Exit 0 if a report got through in the last 2 minutes (or the agent only just started)."""
    try:
        h = json.loads(HEALTH.read_text())
    except (OSError, ValueError):
        return 1
    return 0 if h.get("ok") and time.time() - h["t"] < 120 else 1


if __name__ == "__main__":
    if "--health" in sys.argv:
        sys.exit(health())
    say(f"LabKeel agent {version()} starting")
    run()

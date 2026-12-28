"""
What's on this machine, for the set-up page (it opens straight after the first account is made, and from
Settings → General later): a few checks, the ZFS pools, software RAID arrays (mdadm) and drives, and services
worth adding to the Services page, worked out from the running containers and their ports.

Nothing here changes the machine. The one thing it writes is the services you pick, kept in
data/found_services.json (config.json is never rewritten) and shown on the Services page beside config.json's
own and the Apps page's.

The same findings in a terminal, with nothing else needed:
    docker exec -it labkeel python discover.py
"""
import importlib
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, Body

import composefile
import containers
import env
import metrics
import storage
import tls

router = APIRouter()
FILE = "found_services.json"
LOCAL_ONLY = ("127.", "::1")  # a port published only to the machine itself can't be opened from a browser


def M():
    return sys.modules["main"]


def U():
    return sys.modules["upkeep"]


def A():
    return sys.modules["apps"]


# --------------------------------------------------------------------------- the machine
def machine():
    """The first step's checks: [{"state": good | warn | info, "name", "found", "note"}]."""
    out = []

    def add(state, name, found, note=""):
        out.append({"state": state, "name": name, "found": found, "note": note})

    items = containers.state.get("items") or []
    if containers.state.get("error"):
        add("warn", "Docker", "Can't be reached", "Containers, apps and services need Docker's socket mounted into LabKeel.")
    else:
        running = sum(c.get("state") == "running" for c in items)
        add("good", "Docker", f"{len(items)} containers, {running} running")
    add("good" if M().HOST_NS else "warn", "Commands on this machine", "On" if M().HOST_NS else "Off",
        "" if M().HOST_NS else "ZFS, drive details, updates and editing compose files need LabKeel's compose set-up "
                               "(privileged, pid: host).")
    pools = storage._storage_raw()["pools"]
    add("good" if pools else "info", "ZFS", ", ".join(p["name"] for p in pools) or "No pools")
    arrays = raid()
    add("good" if arrays else "info", "Software RAID (mdadm)", ", ".join(a["name"] for a in arrays) or "None")
    drives = storage.visible_drives()
    unread = sum(1 for d in drives if d.get("unreadable"))
    add("warn" if unread else "good" if drives else "info", "Drives", f"{len(drives)} found" + (f", {unread} without a health reading" if unread else ""))
    gpus = metrics.fresh_gpus()
    add("good" if gpus else "info", "Graphics card", ", ".join(g.get("name") or "GPU" for g in gpus) or "None found")
    cert = tls.public_state()
    kinds = {"tailscale": "Tailscale certificate", "custom": "Your own certificate", "self-signed": "LabKeel's own certificate"}
    mode, off = cert.get("mode"), tls.MODE == "off"
    add("warn" if cert.get("error") or off else "good" if mode else "info", "HTTPS",
        kinds.get(mode, "Off" if off else "Not started yet"), cert.get("error") or "")
    return out


# --------------------------------------------------------------------------- software RAID
def raid(text=None):
    """Software RAID arrays from /proc/mdstat: [{"name", "state", "level", "devices", "failed", "missing",
    "progress": {"what", "percent"} or None, "healthy"}]. An empty list when there are none."""
    if text is None:
        try:
            text = Path("/proc/mdstat").read_text()
        except OSError:
            return []
    arrays = []
    for line in text.splitlines():
        head = re.match(r"^(md\S+) : (\S+)\s*(.*)$", line)
        if head:
            words = head.group(3).split()
            member = re.compile(r"^(\S+?)\[\d+\]")
            arrays.append({"name": head.group(1), "state": head.group(2),
                           "level": next((w for w in words if re.fullmatch(r"raid\d+|linear", w)), None),
                           "devices": [member.match(w).group(1) for w in words if member.match(w)],
                           "failed": [member.match(w).group(1) for w in words if member.match(w) and "(F)" in w],
                           "missing": 0, "progress": None})
        elif arrays:
            a = arrays[-1]
            count = re.search(r"\[(\d+)/(\d+)\]", line)
            if count:
                a["missing"] = int(count.group(1)) - int(count.group(2))
            step = re.search(r"(recovery|resync|reshape|check)\s*=\s*([\d.]+)%", line)
            if step:
                a["progress"] = {"what": step.group(1), "percent": float(step.group(2))}
    for a in arrays:
        a["healthy"] = a["state"] == "active" and not a["missing"] and not a["failed"]
    return arrays


# --------------------------------------------------------------------------- services
def chosen():
    """The services picked on the set-up page."""
    return U()._read(FILE, {"services": []}).get("services") or []


def service_entries():
    """For the Services page, beside config.json's and the Apps page's."""
    return [dict(s) for s in chosen()]


def _web_port(c, app):
    """The port on this machine where a container's web page is, or None. A known app's own web port is
    preferred; otherwise its first port published for everyone over TCP."""
    want = next((p["container"] for p in (app or {}).get("ports", []) if p.get("web")), None)
    if c.get("network_mode") == "host":
        return want  # its ports are the machine's own, but only a known app says which is the web page
    tcp = [p for p in c.get("ports") or [] if str(p.get("container", "")).endswith("/tcp") and p.get("host")
           and not str(p.get("ip") or "").startswith(LOCAL_ONLY)]
    if want:
        tcp = [p for p in tcp if p["container"] == f"{want}/tcp"]
    return int(tcp[0]["host"]) if tcp else None


def _listed():
    """Names and container names already on the Services page (from config.json or the Apps page), lower case."""
    out = set()
    for s in (M().load_config().get("services") or []) + A().service_entries():
        if isinstance(s, dict) and s.get("enabled", True):
            out |= {str(s.get("name", "")).lower(), str(s.get("container", "")).lower()}
    return out - {""}


def found_services():
    """Services worth adding: [{"name", "url", "container", "logo", "group", "known", "listed", "chosen",
    "answers"}], one for each running container with a web page, plus the ones picked before."""
    known = {img: a for a in A().CATALOGUE for img in a.get("detect", [])}
    listed, picked = _listed(), {s["container"]: s for s in chosen()}
    out = []
    for c in sorted(containers.state.get("items") or [], key=lambda c: c["name"]):
        if c.get("state") != "running" or (containers.SELF_ID or "").startswith(c["id"]):
            continue
        app = known.get(A()._repo(c.get("image")))
        port = _web_port(c, app)
        if not port:
            continue
        https = port in (443, 8443) or bool((app or {}).get("https"))
        url = f"{'https' if https else 'http'}://{{host}}:{port}{(app or {}).get('web_path', '')}"
        out.append({"name": app["name"] if app else c["name"], "url": url, "container": c["name"],
                    "logo": app["id"] if app else None, "group": app.get("category") if app else "Found",
                    "known": bool(app), "listed": c["name"].lower() in listed or (app or {}).get("name", "").lower() in listed})
    out += [dict(s, known=False, listed=False) for name, s in picked.items() if name not in {f["container"] for f in out}]
    with ThreadPoolExecutor(max_workers=16) as ex:
        states = list(ex.map(lambda s: M().check_service({"url": s["url"]})["state"], out))
    for s, st in zip(out, states):
        s.update(answers=st in ("up", "degraded"), chosen=s["container"] in picked)
    return out


def save_services(containers_wanted):
    """Keep exactly these (by container name) from what found_services() offers. Returns the names now chosen."""
    offer = {s["container"]: s for s in found_services()}
    keep = [{k: offer[n][k] for k in ("name", "url", "container", "logo", "group") if offer[n].get(k)}
            for n in containers_wanted if n in offer]
    for s in keep:
        if s["url"].startswith("https"):  # LabKeel's own check of an HTTPS page: just that it answers
            s["check"] = {"type": "tcp", "host": "{host}", "port": int(s["url"].split(":")[2].split("/")[0]), "tls": True}
    U()._write(FILE, {"services": keep})
    M()._svc_cache["t"] = 0  # the Services page shows them straight away
    return [s["name"] for s in keep]


# --------------------------------------------------------------------------- LabKeel's switches
def switches():
    """What LabKeel may change on the machine, each off unless turned on in docker-compose.yml."""
    return [{"name": n, "on": env.flag(n), "note": note} for n, _, note in composefile.LISTED]


# --------------------------------------------------------------------------- the API (admins only)
@router.get("/api/discover")
def api_discover():
    drives = storage.visible_drives()
    return {"machine": machine(), "pools": storage._storage_raw()["pools"], "raid": raid(),
            "drives": [{k: d.get(k) for k in ("device", "model", "capacity", "kind", "temp", "status", "pools", "mounts", "label")}
                       for d in drives],
            "power": dict(metrics.power), "services": found_services(), "services_saved": U()._read(FILE, None) is not None, "switches": switches()}


@router.post("/api/discover/services")
def api_save_services(body: dict = Body(...)):
    wanted = body.get("containers")
    names = save_services([n for n in wanted if isinstance(n, str)] if isinstance(wanted, list) else [])
    U().log("settings", "Services page: " + (f"showing {', '.join(names)} from the set-up page" if names
                                             else "no services from the set-up page"))
    return {"ok": True, "chosen": names}


# --------------------------------------------------------------------------- in a terminal
if __name__ == "__main__":
    importlib.import_module("main")  # sets up the other modules
    try:
        containers.poll_once(viewing=False)
    except Exception as e:
        containers.state["error"] = str(e)
    try:
        storage._drives["items"] = storage._smart_scan()
    except Exception:
        pass  # no drive health here: machine() says so
    marks = {"good": "ok  ", "warn": "!!  ", "info": "--  "}
    print("This machine")
    for c in machine():
        print(f"  {marks[c['state']]}{c['name']}: {c['found']}" + (f"\n        {c['note']}" if c["note"] else ""))
    print("\nPools and arrays")
    for p in storage._storage_raw()["pools"]:
        print(f"  ZFS {p['name']}: {p['health']}, {p.get('scan') or 'no scrub yet'}")
    for a in raid():
        print(f"  RAID {a['name']} ({a['level']}): {'healthy' if a['healthy'] else 'needs a look'}, {', '.join(a['devices'])}")
    print("\nServices found (add them on the set-up page, in your browser)")
    for s in found_services():
        print(f"  {s['name']}: {s['url'].replace('{host}', '<this machine>')}" + ("  (answering)" if s["answers"] else ""))

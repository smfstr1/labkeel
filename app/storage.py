"""
Storage: the filesystems (df) and ZFS pools for the Storage page, and every drive's health (SMART), read by a
background thread (smart_poller) every LABKEEL_DRIVE_CHECK_SECONDS, plus taking drives off the dashboard.
Pools themselves are managed in zfsmgr.py, and their drives looked after in drivecare.py.
"""
import json
import re
import subprocess
import sys
import threading
import time

import psutil
from fastapi import APIRouter, Body, HTTPException, Request

import drivecare
import env
import security
import upkeep

router = APIRouter()
SMART_INTERVAL = env.number("LABKEEL_DRIVE_CHECK_SECONDS", 600, minimum=10)  # seconds between drive health checks


def M():
    """The main module, looked up when needed (importing it here would be circular)."""
    return sys.modules["main"]


FS_EXCLUDE = ["tmpfs", "devtmpfs", "squashfs", "overlay", "efivarfs", "nsfs", "proc", "sysfs",
              "cgroup2", "fuse.snapfuse", "fuse.lxcfs", "ramfs", "autofs"]
_storage_cache = {"data": None, "t": 0}


def _df():
    """Mounted filesystems from the host's df, skipping virtual ones (tmpfs, overlay, snaps and so on)."""
    args = ["df", "-B1", "-P", "-T"] + sum((["-x", t] for t in FS_EXCLUDE), [])
    r = M().host_cmd(args)
    out = []
    for line in r.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 7:
            continue
        try:
            size, used, avail = int(parts[2]), int(parts[3]), int(parts[4])
        except ValueError:
            continue
        mnt = " ".join(parts[6:])
        if size == 0 or mnt.startswith(("/var/lib/docker", "/snap/", "/run/", "/sys/", "/proc/")):
            continue
        out.append({"source": parts[0], "type": parts[1], "mount": mnt, "size": size, "used": used,
                    "free": avail, "percent": round(used / (used + avail) * 100, 1) if used + avail else 0})
    if not out and r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "df failed")
    return out


def _zpools():
    """Each ZFS pool's size, usable space, health, latest scrub and errors, for the Storage page."""
    r = M().host_cmd(["zpool", "list", "-H", "-p", "-o", "name,size,alloc,free,frag,cap,health"])
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip()
        if "no pools available" in msg or not msg:
            return []
        raise RuntimeError(msg)
    rows = [f for f in (ln.split("\t") for ln in r.stdout.strip().splitlines()) if len(f) >= 7]
    if not rows:
        return []
    # zpool list reports raw capacity (parity included for RAIDZ); zfs list gives usable space. One call for every pool.
    usable = {}
    try:
        zl = M().host_cmd(["zfs", "list", "-H", "-p", "-o", "name,used,available"] + [f[0] for f in rows])
        for ln in zl.stdout.splitlines():
            n, u, a = (ln.split("\t") + ["", "", ""])[:3]
            usable[n] = (int(u), int(a))
    except Exception:
        pass
    # drive care reads the status text anyway: use its copy if it's recent
    snap = drivecare._snap
    status = {p["name"]: p.get("status_text") or "" for p in snap["data"][0]} if snap["data"] and time.time() - snap["t"] < 15 else {}

    def num(x):
        try:
            return int(x)
        except ValueError:
            return None
    pools = []
    for f in rows:
        name = f[0]
        st = status.get(name)
        if st is None:
            st = M().host_cmd(["zpool", "status", "-P", name]).stdout
        scan = re.search(r"^\s*scan:\s*(.+(?:\n\s{2,}(?!config:).+)*)", st, re.M)
        errs = re.search(r"^errors:\s*(.+)$", st, re.M)
        used, avail = usable.get(name, (None, None))
        size = (used + avail) if used is not None else None
        pools.append({"name": name, "usable": size, "used": used, "avail": avail,
                      "percent": round(used / size * 100, 1) if size else None,
                      "size": num(f[1]), "alloc": num(f[2]), "free": num(f[3]),
                      "frag": num(f[4]), "cap": num(f[5]), "health": f[6],
                      "scan": re.sub(r"\s+", " ", scan.group(1)).strip() if scan else None,
                      "errors": errs.group(1).strip() if errs else None, "status": st.strip()})
    return pools


def _fs_hidden_by_default(f):
    """ZFS datasets are hidden on Storage unless they hold at least 1 GB (their pool shows the space anyway)."""
    if f["type"] != "zfs":
        return False
    return "/" not in f["source"] or f["used"] < 1e9  # pool root, or a dataset using under 1 GB


def _with_visibility(data):
    """Marks each filesystem shown or hidden (your choice where you've made one, otherwise the default), and adds
    the names you've given your pools and datasets."""
    choice = M().load_overrides().get("filesystems", {})
    inside = M().load_overrides().get("datasets", {})
    fs = []
    for f in data["filesystems"]:
        c = choice.get(f["mount"])
        fs.append(dict(f, hidden=(c == "hidden") if c else _fs_hidden_by_default(f), hidden_choice=c,
                       display=inside.get(f["source"]) if f["type"] == "zfs" else None))
    names = M().load_overrides().get("pools", {})
    pools = [dict(p, display=names.get(p["name"])) for p in data["pools"]]
    return {**data, "filesystems": fs, "pools": pools}


@router.get("/api/storage")
def api_storage():
    """Filesystems and pools, for the Storage page."""
    return _with_visibility(_storage_raw())


def _storage_raw():
    """Filesystems and pools, read at most every 15 s however many pages ask. Falls back to the container's own
    view of the disks if df can't run on the host."""
    if _storage_cache["data"] and time.time() - _storage_cache["t"] < 15:
        return _storage_cache["data"]
    data = {"filesystems": [], "pools": [], "errors": []}
    try:
        data["filesystems"] = _df()
    except Exception as e:
        data["errors"].append(f"Filesystems: {e}")
        for p in psutil.disk_partitions(all=False):  # fallback: container view
            try:
                u = psutil.disk_usage(p.mountpoint)
                data["filesystems"].append({"source": p.device, "type": p.fstype, "mount": p.mountpoint,
                                            "size": u.total, "used": u.used, "free": u.free, "percent": u.percent})
            except OSError:
                pass
    try:
        data["pools"] = _zpools()
    except FileNotFoundError:
        pass
    except Exception as e:
        if "not found" not in str(e) and "No such file" not in str(e):
            data["errors"].append(f"ZFS: {e}")
    _storage_cache.update(data=data, t=time.time())
    return data


# --------------------------------------------------------------------------- drive health (SMART)
_drives = {"items": [], "error": None, "updated": 0, "refreshing": False}
_smart_event = threading.Event()


def _lsblk_usage():
    """serial -> {'mounts': [...], 'pools': [...], 'path': '/dev/x'} from the host's lsblk."""
    try:
        r = M().host_cmd(["lsblk", "-J", "-o", "NAME,PATH,SERIAL,FSTYPE,LABEL,MOUNTPOINTS,TYPE"], timeout=10)
        tree = json.loads(r.stdout).get("blockdevices", [])
    except Exception:
        return {}
    out = {}

    def walk(node, acc):
        for m in node.get("mountpoints") or []:
            if m and m not in acc["mounts"]:
                acc["mounts"].append(m)
        if node.get("fstype") == "zfs_member" and node.get("label") and node["label"] not in acc["pools"]:
            acc["pools"].append(node["label"])
        if node.get("fstype") in ("LVM2_member", "linux_raid_member") and node.get("fstype") not in acc["other"]:
            acc["other"].append(node["fstype"])
        for ch in node.get("children") or []:
            walk(ch, acc)

    for d in tree:
        if d.get("type") != "disk":
            continue
        acc = {"mounts": [], "pools": [], "other": [], "path": d.get("path")}
        walk(d, acc)
        if d.get("serial"):
            out[d["serial"].strip()] = acc
        if d.get("path"):
            out["path:" + d["path"]] = acc      # for a drive that won't say its serial number
    return out


DRIVE_LIMITS = {"nvme_hot": 70, "hdd_hot": 55, "wear_warn": 70, "wear_bad": 90}


def _self_test(j):
    """What the drive says about its own self-tests: one running now, and the latest result."""
    out = {}
    ata = (j.get("ata_smart_data") or {}).get("self_test") or {}
    status = ata.get("status") or {}
    if status:
        out["running"] = (int(status.get("value") or 0) >> 4) == 0xF
        if out["running"] and status.get("remaining_percent") is not None:
            out["percent"] = 100 - int(status["remaining_percent"])
        out["minutes"] = {"short": (ata.get("polling_minutes") or {}).get("short"), "long": (ata.get("polling_minutes") or {}).get("extended")}
    table = (((j.get("ata_smart_self_test_log") or {}).get("standard") or {}).get("table") or [])
    if table:
        e = table[0]
        st = e.get("status") or {}
        text = st.get("string") or ""
        out["last"] = {"type": (e.get("type") or {}).get("string"), "result": text, "hours": e.get("lifetime_hours"),
                       "passed": bool(st.get("passed")), "failed": st.get("passed") is False and not re.search(r"abort|interrupt|progress", text, re.I)}
    nv = j.get("nvme_self_test_log")
    if nv:
        op = int(((nv.get("current_self_test_operation") or {}).get("value")) or 0)
        out["running"] = op != 0
        if out["running"] and nv.get("current_self_test_completion_percent") is not None:
            out["percent"] = int(nv["current_self_test_completion_percent"])
        rows = nv.get("table") or []
        if rows:
            e = rows[0]
            res = e.get("self_test_result") or {}
            v = int(res.get("value") or 0)
            out["last"] = {"type": (e.get("self_test_code") or {}).get("string"), "result": res.get("string"),
                           "hours": e.get("power_on_hours"), "passed": v == 0, "failed": v in (5, 6, 7)}  # others: stopped early, not failed
    return out or None


def _parse_smart(j, limits=None):
    """One drive's smartctl JSON, reduced to what the page shows, with a verdict (good, warn or bad) and the
    reasons for it. `limits` are the temperature and wear thresholds from Settings → Drive care."""
    lim = {**DRIVE_LIMITS, **(limits or {})}
    dev = j.get("device") or {}
    d = {
        "device": dev.get("name"), "protocol": dev.get("protocol"),
        "model": j.get("model_name") or j.get("model_family") or j.get("scsi_model_name"),
        "serial": j.get("serial_number"),
        "firmware": j.get("firmware_version"),
        "capacity": (j.get("user_capacity") or {}).get("bytes") or j.get("nvme_total_capacity"),
        "passed": (j.get("smart_status") or {}).get("passed"),
        "temp": (j.get("temperature") or {}).get("current"),
        "power_on_hours": (j.get("power_on_time") or {}).get("hours"),
        "power_cycles": j.get("power_cycle_count"),
        "rotation": j.get("rotation_rate"),
        "form_factor": (j.get("form_factor") or {}).get("name"),
    }
    nv = j.get("nvme_smart_health_information_log")
    if nv:
        d.update(kind="nvme", wear=nv.get("percentage_used"), spare=nv.get("available_spare"),
                 spare_threshold=nv.get("available_spare_threshold"), media_errors=nv.get("media_errors"),
                 unsafe_shutdowns=nv.get("unsafe_shutdowns"), critical_warning=nv.get("critical_warning"),
                 written=(nv.get("data_units_written") or 0) * 512000,
                 read=(nv.get("data_units_read") or 0) * 512000)
    else:
        d["kind"] = "hdd" if (d["rotation"] or 0) > 0 else "ssd"
    attrs = {a.get("id"): a for a in ((j.get("ata_smart_attributes") or {}).get("table") or [])}
    for key, aid in (("reallocated", 5), ("pending", 197), ("uncorrectable", 198), ("crc_errors", 199)):
        if aid in attrs:
            d[key] = (attrs[aid].get("raw") or {}).get("value")
    if d["kind"] == "ssd":
        for aid in (231, 233, 177, 202):  # vendor-specific life left / wear levelling
            if aid in attrs and attrs[aid].get("value") is not None:
                d["life_left"] = attrs[aid]["value"]
                break
    if 241 in attrs:  # total LBAs written (most SATA SSDs)
        d["written"] = ((attrs[241].get("raw") or {}).get("value") or 0) * (j.get("logical_block_size") or 512)

    issues, level = [], "good"

    def flag(msg, lvl):
        nonlocal level
        issues.append(msg)
        if lvl == "bad" or (lvl == "warn" and level == "good"):
            level = lvl
    if d["passed"] is False:
        flag("SMART overall-health test FAILED", "bad")
    if d.get("critical_warning"):
        flag(f"NVMe critical warning flag {d['critical_warning']}", "bad")
    if (d.get("media_errors") or 0) > 0:
        flag(f"{d['media_errors']} media/data-integrity errors", "bad")
    if d.get("spare") is not None and d.get("spare_threshold") is not None and d["spare"] <= d["spare_threshold"]:
        flag("Available spare below threshold", "bad")
    if (d.get("uncorrectable") or 0) > 0:
        flag(f"{d['uncorrectable']} offline-uncorrectable sectors", "bad")
    if (d.get("pending") or 0) > 0:
        flag(f"{d['pending']} pending (unstable) sectors", "warn")
    if (d.get("reallocated") or 0) > 0:
        flag(f"{d['reallocated']} reallocated sectors", "warn")
    if (d.get("crc_errors") or 0) > 0:
        flag(f"{d['crc_errors']} interface CRC errors (check cable)", "warn")
    if d.get("wear") is not None:
        if d["wear"] >= lim["wear_bad"]:
            flag(f"{d['wear']}% of rated endurance used", "bad")
        elif d["wear"] >= lim["wear_warn"]:
            flag(f"{d['wear']}% of rated endurance used", "warn")
    hot = lim["nvme_hot"] if d["kind"] == "nvme" else lim["hdd_hot"]
    if d["temp"] is not None and d["temp"] >= hot:
        flag(f"Running hot ({d['temp']}°C)", "warn")
    d["self_test"] = _self_test(j)
    if ((d["self_test"] or {}).get("last") or {}).get("failed"):
        flag(f"Its last self-test failed ({d['self_test']['last'].get('result')})", "bad")
    d["issues"], d["status"], d["hot_at"] = issues, level, hot
    d["wear_warn"], d["wear_bad"] = lim["wear_warn"], lim["wear_bad"]
    return d


def _smart_scan():
    """Every drive's health, from smartctl in this container. Drives that are asleep (standby) aren't woken up:
    their last reading is kept."""
    r = subprocess.run(["smartctl", "--scan-open", "-j"], capture_output=True, text=True, timeout=30)
    devices = (json.loads(r.stdout or "{}").get("devices")) or []
    usage = _lsblk_usage()
    labels = (M().load_config().get("drive_labels") or {})
    previous = {d.get("device"): d for d in _drives["items"]}
    try:
        limits = {k: upkeep.load_settings()["drivecare"][k] for k in DRIVE_LIMITS}
    except Exception:
        limits = None
    items = []
    for dev in devices:
        name, dtype = dev.get("name"), dev.get("type")
        if not name:
            continue
        args = ["smartctl", "-j", "-a", "-n", "standby"] + (["-d", dtype] if dtype else []) + [name]
        by_path = usage.get("path:" + name) or {}

        def unread(why):
            """A drive that's there but can't be read: what's on it still counts (it may be mounted)."""
            return {"device": name, "status": "unknown", "unreadable": True, "issues": [why], "dtype": dtype,
                    "mounts": by_path.get("mounts", []), "pools": by_path.get("pools", []), "block_path": by_path.get("path"),
                    "label": labels.get(name)}
        try:
            p = subprocess.run(args, capture_output=True, text=True, timeout=60)
            j = json.loads(p.stdout or "{}")
        except subprocess.TimeoutExpired:
            items.append(unread("It didn't answer within a minute when asked for its health. It may be an empty card "
                                "reader or enclosure, or a drive that's failing to respond."))
            continue
        except Exception as e:
            items.append(unread(f"Its health couldn't be read: {e}"))
            continue
        msgs = " ".join(m.get("string", "") for m in ((j.get("smartctl") or {}).get("messages") or []))
        if "STANDBY" in msgs.upper() and not j.get("serial_number"):
            old = dict(previous.get(name) or {"device": name, "status": "unknown", "issues": []})
            old["standby"] = True
            items.append(old)
            continue
        d = _parse_smart(j, limits)
        d["standby"], d["dtype"] = False, dtype
        if not any(d.get(k) is not None for k in ("serial", "model", "capacity", "passed", "temp", "power_on_hours")):
            # it answered, but said nothing about itself: that isn't "healthy"
            items.append(unread("It's there, but gave no health reading. It may be an empty card reader or enclosure, "
                                "or a drive that doesn't report its health."))
            continue
        u = usage.get((d.get("serial") or "").strip()) or by_path
        d["mounts"], d["pools"], d["block_path"] = u.get("mounts", []), u.get("pools", []), u.get("path")
        d["label"] = labels.get(d.get("serial") or "") or labels.get(name) or labels.get(u.get("path") or "")
        items.append(d)
    items.sort(key=lambda x: (x.get("label") is None, x.get("label") or "", x.get("device") or ""))
    return items


def smart_poller():
    """Background thread: re-reads drive health every LABKEEL_DRIVE_CHECK_SECONDS seconds (10 minutes), or straight away
    when something sets _smart_event (Re-check drives, a drive change, new limits)."""
    while True:
        _drives["refreshing"] = True
        try:
            _drives.update(items=_smart_scan(), error=None, updated=time.time())
        except FileNotFoundError:
            _drives.update(error="smartctl isn't installed in this container, so drive health can't be read", updated=time.time())
        except Exception as e:
            _drives.update(error=f"{type(e).__name__}: {e}", updated=time.time())
        _drives["refreshing"] = False
        _smart_event.wait(SMART_INTERVAL)
        _smart_event.clear()


def drive_key(d):
    return d.get("serial") or d.get("device") or ""


def drive_in_use(d):
    """Mounted somewhere, or part of a ZFS pool: such a drive is always shown."""
    return bool(d.get("mounts") or d.get("pools"))


_hidden_lock = threading.Lock()


def hidden_drives():
    """Drives taken off the dashboard (Storage → a drive → Remove from the dashboard): [{"key", "name", "at"}]."""
    v = upkeep._read("hidden_drives.json", [])
    return [h for h in v if isinstance(h, dict) and isinstance(h.get("key"), str)] if isinstance(v, list) else []


def visible_drives():
    """The drives the dashboard shows, checks and alerts about: all but the ones you removed. A removed drive that
    has since been mounted or joined a pool comes back by itself (and is taken off the removed list)."""
    hidden = {h["key"] for h in hidden_drives()}
    if not hidden:
        return list(_drives["items"])
    back = {drive_key(d) for d in _drives["items"] if drive_key(d) in hidden and drive_in_use(d)}
    if back:
        with _hidden_lock:
            upkeep._write("hidden_drives.json", [h for h in hidden_drives() if h["key"] not in back])
        hidden -= back
    return [d for d in _drives["items"] if drive_key(d) not in hidden]


@router.get("/api/drives")
def api_drives():
    """Every drive's health, with the names you've given them. "hidden" lists the ones removed from the dashboard."""
    names = M().load_overrides().get("drives", {})
    items = [dict(d, display=names.get(drive_key(d))) for d in visible_drives()]
    return {**_drives, "items": items, "hidden": hidden_drives()}


@router.post("/api/drives/hide")
def api_drive_hide(request: Request, body: dict = Body(...)):
    """Take a drive off the dashboard: it's no longer shown, checked or alerted about. Only for a drive that
    isn't mounted and isn't in a pool. Nothing on the drive is touched."""
    security.require_admin(request)
    key = body.get("drive")
    d = next((x for x in _drives["items"] if isinstance(key, str) and key and drive_key(x) == key), None)
    if not d:
        raise HTTPException(404, "That drive isn't there any more. Refresh the page.")
    if drive_in_use(d):
        where = ("mounted at " + ", ".join(d["mounts"][:3])) if d.get("mounts") else ("part of the pool " + ", ".join(d["pools"][:3]))
        raise HTTPException(409, f"That drive is in use ({where}), so it stays on the dashboard.")
    name = M().load_overrides().get("drives", {}).get(key) or d.get("label") or (d.get("block_path") or d.get("device") or key).replace("/dev/", "")
    with _hidden_lock:
        cur = [h for h in hidden_drives() if h["key"] != key]
        if len(cur) >= 200:
            raise HTTPException(409, "That's as many removed drives as LabKeel keeps. Show some again first.")
        upkeep._write("hidden_drives.json", cur + [{"key": key, "name": str(name)[:80], "at": int(time.time())}])
    upkeep.log("drive", f"Removed the drive {name} from the dashboard (nothing on it was touched)")
    return {"ok": True}


@router.post("/api/drives/show")
def api_drive_show(request: Request, body: dict = Body(default={})):
    """Put removed drives back on the dashboard: one ({"drive": key}) or all of them ({"all": true})."""
    security.require_admin(request)
    key = body.get("drive")
    with _hidden_lock:
        cur = hidden_drives()
        keep = [] if body.get("all") is True else [h for h in cur if h["key"] != key]
        if len(keep) == len(cur):
            raise HTTPException(404, "That drive isn't on the removed list.")
        upkeep._write("hidden_drives.json", keep)
    n = len(cur) - len(keep)
    upkeep.log("drive", f"Put {n} removed drive{'s' if n != 1 else ''} back on the dashboard")
    return {"ok": True}


@router.post("/api/drives/refresh")
def api_drives_refresh():
    """Re-check drive health now (Storage → Re-check drives)."""
    _smart_event.set()
    return {"ok": True}


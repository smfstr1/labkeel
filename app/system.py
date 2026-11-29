"""
The live readings: CPU, memory, network and temperature, taken by a background thread (system_sampler)
while a dashboard page is open, plus the machine's name, OS and CPU model (HOST_INFO). /api/system hands
them to the page, with the last few minutes for the small Overview graphs.
"""
import os
import re
import socket
import sys
import threading
import time
from collections import deque

import psutil
from fastapi import APIRouter

import metrics
import nics
import upkeep
import zfscache

router = APIRouter()


def M():
    """The main module, looked up when needed (importing it here would be circular)."""
    return sys.modules["main"]


SPARK_WINDOW = 300  # seconds of history behind the small Overview graphs
_sys_lock = threading.Lock()
_sys = {"history": deque(maxlen=1200), "current": {}}
_viewing = {"t": 0.0}


def refresh_ms():
    """How often the page refreshes the live figures (Settings → Display), in milliseconds."""
    try:
        return int(upkeep.setting("display", "refresh_ms", 2000))
    except Exception:
        return 2000


def live_interval(idle=2.0):
    """Seconds between readings: the Settings choice while a dashboard page is open, otherwise
    no faster than `idle`, so a closed dashboard costs next to nothing."""
    fast = refresh_ms() / 1000
    return fast if time.time() - _viewing["t"] < 15 else max(fast, idle)


_phys = {"t": 0.0, "nics": {}}


def _is_physical(nic):
    """A real network card (not a bridge or tunnel). Cards don't come and go often: checked once a minute."""
    if time.time() - _phys["t"] > 60:
        _phys.update(t=time.time(), nics={})
    hit = _phys["nics"].get(nic)
    if hit is None:
        hit = _phys["nics"][nic] = os.path.exists(f"/sys/class/net/{nic}/device")
    return hit


_kinds = {"t": 0.0, "nics": {}}


def _nic_kind(nic):
    """Wi-Fi, Ethernet, Tailscale and so on, for the Network panel's list. Rechecked once a minute."""
    if time.time() - _kinds["t"] > 60:
        _kinds.update(t=time.time(), nics={})
    if nic not in _kinds["nics"]:
        _kinds["nics"][nic] = nics.kind(nic)
    return _kinds["nics"][nic]


def _skip_nic(nic):
    """Virtual network cards (loopback, Docker bridges, VPN plumbing) that aren't listed or counted."""
    return nic == "lo" or nic.startswith(("veth", "br-", "docker", "virbr", "cali", "flannel", "cni"))


def _host_info():
    """The machine's name, Ubuntu version, kernel and CPU model, read once at start-up."""
    info = {"hostname": socket.gethostname(), "os": None, "kernel": os.uname().release, "cpu_model": None}
    try:
        with open("/proc/sys/kernel/hostname") as f:
            info["hostname"] = f.read().strip() or info["hostname"]
    except OSError:
        pass
    try:
        r = M().host_cmd(["cat", "/etc/os-release"], timeout=5)
        m = re.search(r'^PRETTY_NAME="?([^"\n]+)', r.stdout, re.M)
        info["os"] = m.group(1) if m else None
    except Exception:
        pass
    try:
        with open("/proc/cpuinfo") as f:
            m = re.search(r"^model name\s*:\s*(.+)$", f.read(), re.M)
            model = re.sub(r"\((?:R|TM)\)|\bCPU\b", "", m.group(1), flags=re.I) if m else None
            info["cpu_model"] = re.sub(r"\s+", " ", model).strip() if model else None
    except OSError:
        pass
    info["cores_physical"] = psutil.cpu_count(logical=False)
    info["cores_logical"] = psutil.cpu_count(logical=True)
    return info


HOST_INFO = _host_info()


_temp = {"t": 0.0, "v": None}


def _cpu_temp():
    """CPU package temperature. Reading the sensors touches dozens of files, so at most every 2 s."""
    if time.time() - _temp["t"] < 2:
        return _temp["v"]
    v = None
    try:
        temps = psutil.sensors_temperatures()
        for key in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
            for t in temps.get(key, []):
                if key != "coretemp" or t.label.startswith("Package") or not t.label:
                    v = round(t.current, 1)
                    break
            if v is not None:
                break
    except Exception:
        pass
    _temp.update(t=time.time(), v=v)
    return v


def slow_after():
    """Seconds of missing readings that count as the server slowing down (Settings → Alerts)."""
    try:
        return max(5, int(upkeep.setting("alerts", "slow_secs") or 10))
    except Exception:
        return 10


def system_sampler():
    """Background thread: CPU, memory and network readings, at the page's refresh rate while a page is open
    (every 2 s otherwise). Keeps the last few minutes for the small Overview graphs, and notices when the
    machine was too busy to take a reading on time (a stall: see metrics.on_stall)."""
    psutil.cpu_percent(percpu=True)
    prev_t, prev_io = time.time(), psutil.net_io_counters(pernic=True)
    prev_m, prev_ct = time.monotonic(), psutil.cpu_times()
    boot = psutil.boot_time()
    nic_up, nic_t = {}, 0.0
    while True:
        want = live_interval(2.0)
        time.sleep(want)
        try:
            per_core = psutil.cpu_percent(percpu=True)
            now = time.time()
            # a reading that comes far later than asked for means the machine was too busy to run us
            mono, ct = time.monotonic(), psutil.cpu_times()
            if (mono - prev_m) - want >= slow_after():
                threading.Thread(target=metrics.on_stall, args=(prev_t, now, prev_ct, ct), daemon=True).start()
            prev_m, prev_ct = mono, ct
            io = psutil.net_io_counters(pernic=True)
            if now - nic_t > 10:  # whether each card is up: every 10 s is plenty
                try:
                    nic_up, nic_t = {k: v.isup for k, v in psutil.net_if_stats().items()}, now
                except Exception:
                    nic_up = {}
            dt = max(now - prev_t, 0.001)
            nics_, tot_rx, tot_tx = [], 0.0, 0.0
            for name, c in io.items():
                if _skip_nic(name):
                    continue
                p = prev_io.get(name)
                rx = max(0.0, (c.bytes_recv - p.bytes_recv) / dt) if p else 0.0
                tx = max(0.0, (c.bytes_sent - p.bytes_sent) / dt) if p else 0.0
                phys = _is_physical(name)
                if phys:
                    tot_rx += rx
                    tot_tx += tx
                nics_.append({"name": name, "physical": phys, "kind": _nic_kind(name), "up": nic_up.get(name, True), "rx_rate": rx, "tx_rate": tx,
                             "rx_total": c.bytes_recv, "tx_total": c.bytes_sent})
            prev_t, prev_io = now, io
            vm, sw = psutil.virtual_memory(), psutil.swap_memory()
            mem_used, mem_free, mem_pct, arc = zfscache.memory(vm)  # the ZFS cache isn't "used": it's given back on request
            cpu = sum(per_core) / max(len(per_core), 1)
            current = {
                "time": now,
                "cpu": {"percent": round(cpu, 1), "per_core": per_core, "temp": _cpu_temp(),
                        "load": os.getloadavg()},
                "memory": {"total": vm.total, "used": mem_used, "available": mem_free,
                           "cached": getattr(vm, "cached", 0) + getattr(vm, "buffers", 0),
                           "percent": mem_pct, "swap_total": sw.total, "swap_used": sw.used,
                           "zfs_cache": arc and arc["size"], "zfs_cache_limit": arc and arc["limit"]},
                "network": {"rx_rate": tot_rx, "tx_rate": tot_tx, "interfaces": nics_},
                "uptime": now - boot,
            }
            try:  # GPU load too, so its small graph survives a page reload like the others
                gpus = [round(g["util"]) if g.get("util") is not None else None for g in metrics.fresh_gpus(now)]
            except Exception:
                gpus = []
            with _sys_lock:
                _sys["current"] = current
                pw = metrics.power.get("total")  # the Power card's line, so it survives a reload too
                _sys["history"].append({"t": round(now, 2), "cpu": round(cpu, 1), "mem": mem_pct,
                                        "rx": round(tot_rx), "tx": round(tot_tx), "gpu": gpus,
                                        "pw": round(pw, 1) if pw is not None else None})
        except Exception as e:  # keep sampling no matter what
            print("system sampler error:", e, flush=True)


@router.get("/api/system")
def api_system(history: bool = False, since: float | None = None):
    """Live figures. `since`: also every reading taken after that moment (within the last few minutes),
    so a page that was in the background, or just reloaded, fills its small graphs without gaps."""
    _viewing["t"] = time.time()
    with _sys_lock:
        out = {"host": HOST_INFO, **_sys["current"], **metrics.live(), "refresh_ms": refresh_ms(),
               "gaps": metrics.recent_gaps(SPARK_WINDOW)}
        if history or since is not None:
            cut = time.time() - SPARK_WINDOW
            out["history"] = [h for h in _sys["history"] if h["t"] >= cut and (since is None or h["t"] > since)]
    return out


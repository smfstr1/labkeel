"""
Where the machine's power goes. LabKeel finds the hardware by itself and adds up every part:

Measured:   the CPU and memory (Intel/AMD RAPL energy counters), graphics cards (nvidia-smi, or the card's own
            sensor for AMD and Intel), and the whole machine where a server has a built-in power meter.
Estimated:  what has no sensor: each drive (by its type and how busy it is), memory without a counter, the
            motherboard and fans, and what the power supply loses as heat.

Every part says which it is, so the page never passes an estimate off as a reading. metrics.py calls
Machine.read() for each sample. Nothing here changes the machine.
"""
import re
import sys
import time
from pathlib import Path

import psutil

import env

POWERCAP = Path(env.text("LABKEEL_POWERCAP_DIR", "/sys/class/powercap"))
SYS = Path("/sys")

# ---- Typical watts, for the parts that can't be measured ----
# Drives: (idle, busy). Hard drives are from WD Red Plus data sheets; the SSD figures are typical ones.
DRIVE_W = {"nvme": (1.0, 5.0), "ssd": (0.5, 2.5), "hdd": (3.3, 5.0), "hdd7200": (4.6, 8.0), "hdd2.5": (0.8, 2.0)}
ASLEEP_W = 0.5        # a hard drive that has spun down
MODULE_W = 2.0        # a memory module
SAS_CARD_W = 10.0     # a SAS storage card (HBA)
# The kind of case (SMBIOS chassis type): (name, motherboard watts, watts a fan, fans to assume if none report)
SMALL, DESKTOP, RACK = ("Small machine", 5.0, 1.0, 1), ("Desktop or tower", 15.0, 1.5, 3), ("Rack server", 25.0, 5.0, 4)
CASES = {**dict.fromkeys((8, 9, 10, 11, 14, 30, 31, 32, 33, 34, 35, 36), SMALL), **dict.fromkeys((17, 23, 25, 28, 29), RACK)}
PSU_EFFICIENCY = 0.87  # a typical 80 PLUS supply at a home server's light load


def _text(path):
    """A small file's text, or None if it isn't there or can't be read."""
    try:
        return path.read_text().strip()
    except (OSError, ValueError):
        return None


def _int(path):
    """A number from a file, or None."""
    try:
        return int(_text(path) or "")
    except ValueError:
        return None


def _some(n, thing):
    """'1 fan', '3 fans'."""
    return f"{n} {thing}{'' if n == 1 else 's'}"


# --------------------------------------------------------------------------- finding the sensors
def energy_counters(powercap=POWERCAP, sys_dir=SYS):
    """[(file, kind, size)]: the energy counters to turn into watts. `kind` is cpu, dram or gpu; `size` is where the
    counter starts again from 0 (0 = never)."""
    out = []
    for z in sorted(powercap.glob("intel-rapl:*")):  # AMD's are named like this too
        name, size = _text(z / "name") or "", _int(z / "max_energy_range_uj")
        kind = "cpu" if name.startswith("package") else "dram" if name == "dram" else None
        if kind and size and _int(z / "energy_uj") is not None:
            out.append((z / "energy_uj", kind, size))
    for h in sorted(sys_dir.glob("class/hwmon/hwmon*")):
        if _text(h / "name") in ("i915", "xe"):  # Intel cards; the first is the whole card, where there are two
            out += [(f, "gpu", 0) for f in sorted(h.glob("energy*_input"))[:1]]
    return out


def watt_sensors(sys_dir=SYS):
    """[(file, kind)]: sensors that give watts directly. `kind` is gpu (AMD cards) or machine (a server's meter)."""
    out = []
    for h in sorted(sys_dir.glob("class/hwmon/hwmon*")):
        name = _text(h / "name")
        # AMD graphics built into the CPU have no power cap, and are already in the CPU's figure
        kind = "gpu" if name == "amdgpu" and (h / "power1_cap").exists() else "machine" if name == "power_meter" else None
        file = next((f for f in (h / "power1_average", h / "power1_input") if _int(f) is not None), None)
        if kind and file:
            out.append((file, kind))
    return out


# --------------------------------------------------------------------------- finding the rest of the hardware
def memory_modules():
    """How many memory modules are fitted: from the BIOS (dmidecode), else a guess of one for every 16 GB."""
    try:
        n = len(re.findall(r"^\s*Size: \d+", sys.modules["main"].host_cmd(["dmidecode", "-t", "17"]).stdout, re.M))
    except Exception:
        n = 0
    return n or max(1, round(psutil.virtual_memory().total / 16 / 2**30))


def board(sys_dir=SYS):
    """(description, watts) for the motherboard, its fans and any SAS cards."""
    chassis = _int(sys_dir / "class/dmi/id/chassis_type")
    name, watts, fan_w, usual = SMALL if chassis is None else CASES.get(chassis, DESKTOP)  # no BIOS: a Raspberry Pi, say
    fans = sum(1 for f in sys_dir.glob("class/hwmon/hwmon*/fan*_input")
               if (_int(f) or 0) > 0 and _text(f.parent / "name") != "amdgpu")  # a card's fan is in the card's figure
    cards = sum(1 for c in sys_dir.glob("bus/pci/devices/*/class") if (_text(c) or "").startswith("0x0107"))
    found = [name, _some(fans, "fan") if fans else f"{_some(usual, 'fan')} assumed"] + ([_some(cards, "SAS card")] if cards else [])
    return ", ".join(found), watts + (fans or usual) * fan_w + cards * SAS_CARD_W


def virtual():
    """True in a virtual machine: its drives and motherboard aren't real, so they aren't estimated."""
    return bool(re.search(r"^flags\s*:.*\bhypervisor\b", _text(Path("/proc/cpuinfo")) or "", re.M))


def drives(health, sys_dir=SYS):
    """The drives fitted now: [{"name", "kind", "asleep", "busy_ms"}]. `health` is storage.py's SMART readings, which
    add the speed, size and whether it's asleep. A drive SMART can't read still counts."""
    known = {str(d.get(k)).replace("/dev/", ""): d for d in health for k in ("device", "block_path") if d.get(k)}
    out = []
    for b in sorted(sys_dir.glob("block/*")):
        # only real drives: not loop devices, RAID arrays, CD drives, empty card readers, or a disk on another machine
        if not (b / "device").exists() or b.name.startswith(("sr", "fd")) or "boot" in b.name \
                or not _int(b / "size") or _int(b / "hidden") or "/session" in str((b / "device").resolve()):
            continue
        d = known.get(b.name) or known.get(re.sub(r"n\d+$", "", b.name)) or {}  # SMART says nvme0 for nvme0n1
        if b.name.startswith("nvme"):
            kind = "nvme"
        elif not _int(b / "queue/rotational"):
            kind = "ssd"
        elif str(d.get("form_factor") or "").startswith("2.5"):
            kind = "hdd2.5"
        else:
            kind = "hdd7200" if (d.get("rotation") or 0) >= 7200 else "hdd"
        stat = (_text(b / "stat") or "").split()
        out.append({"name": b.name, "kind": kind, "asleep": bool(d.get("standby")) and kind.startswith("hdd"),
                    "busy_ms": int(stat[9]) if len(stat) > 9 else 0})
    return out


def drive_watts(kind, busy, asleep=False):
    """One drive's estimated watts. `busy` is the share of the time it was reading or writing, 0 to 1."""
    if asleep and not busy:
        return ASLEEP_W
    idle, full = DRIVE_W[kind]
    return idle + (full - idle) * min(1.0, max(0.0, busy))


# --------------------------------------------------------------------------- adding it up
class Machine:
    """This machine's hardware, found when it's made (metrics.py makes a new one now and then, for anything that
    changed), and what it's drawing each time read() is called."""

    def __init__(self):
        self.counters, self.sensors = energy_counters(), watt_sensors()
        self.modules, self.board, self.virtual = memory_modules(), board(), virtual()
        self.cpu = sys.modules["main"].HOST_INFO.get("cpu_model") or ""
        self.before = {}  # each counter's last (time, value)

    def _rate(self, key, value, size=0):
        """How fast a counter is going up, a second, or None the first time."""
        now, old = time.monotonic(), self.before.get(key)
        self.before[key] = (now, value)
        if not old or now <= old[0]:
            return None
        up = value - old[1]
        return (up + size if up < 0 else up) / (now - old[0])  # below the last value: it started again from 0

    def measure(self):
        """Watts from the sensors since the last call: {"cpu": 41.2, "dram": 3.1, ...}, with only the kinds it has."""
        out = {}
        for file, kind, size in self.counters:
            v = _int(file)
            w = self._rate(file, v, size) if v is not None else None
            if w is not None and 0 <= w / 1e6 < 5000:  # ignore nonsense after suspend and so on
                out[kind] = out.get(kind, 0.0) + w / 1e6
        for file, kind in self.sensors:
            v = _int(file)
            if v:
                out[kind] = out.get(kind, 0.0) + v / 1e6
        return out

    def read(self, gpus=(), health=()):
        """{"available", "total", "measured", "parts"}: what the machine is drawing, in watts. `gpus` is nvidia-smi's
        readings, `health` the drives' SMART readings. Each part is {"name", "detail", "w", "measured"}."""
        got, parts = self.measure(), []

        def add(name, w, measured, detail=""):
            parts.append({"name": name, "detail": detail, "w": w, "measured": measured})

        found, kinds, drive_w = drives(health), {}, 0.0  # read every time, so how busy they are is up to date
        for d in found:
            busy = (self._rate(d["name"], d["busy_ms"]) or 0) / 1000
            drive_w += drive_watts(d["kind"], busy, d["asleep"])
            label = {"nvme": "NVMe drive", "ssd": "SSD"}.get(d["kind"], "hard drive")
            kinds[label] = kinds.get(label, 0) + 1
        asleep = sum(d["asleep"] for d in found)

        cards = [g["power"] for g in gpus if g.get("power") is not None]
        if cards:
            got["gpu"] = got.get("gpu", 0.0) + sum(cards)
        if not got:  # nothing here reports its power, so any total would be a guess
            return {"available": False, "total": None, "measured": None, "parts": []}

        if "cpu" in got:
            add("CPU", got["cpu"], True, self.cpu)
        elif "machine" not in got:
            add("CPU", None, True, "Not reported by this machine, so not in the total")
        if "dram" in got:
            add("Memory", got["dram"], True)
        if "gpu" in got:
            add("GPUs", got["gpu"], True, ", ".join(g["name"] for g in gpus if g.get("name")))
        measured = sum(p["w"] or 0 for p in parts)
        if "machine" in got:  # a real reading of everything: what the parts above don't explain is the rest
            add("Everything else", max(0.0, got["machine"] - measured), True, "From the machine's own power meter")
            measured = max(got["machine"], measured)
        elif not self.virtual:
            if "dram" not in got:
                add("Memory", self.modules * MODULE_W, False, _some(self.modules, "module"))
            if found:
                add("Drives", drive_w, False, ", ".join(_some(n, k) for k, n in kinds.items()) + (f" ({asleep} asleep)" if asleep else ""))
            add("Motherboard and fans", self.board[1], False, self.board[0])
            inside = sum(p["w"] or 0 for p in parts)
            add("Power supply losses", inside / PSU_EFFICIENCY - inside, False, f"At a typical {PSU_EFFICIENCY:.0%} efficiency")
        return {"available": True, "total": sum(p["w"] or 0 for p in parts), "measured": measured, "parts": parts}

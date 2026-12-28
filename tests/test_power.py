"""Power (power.py): finding the hardware, measuring what has a sensor, estimating the rest, and the history's totals.
The hardware is a made-up /sys in a temporary folder; nothing is read from the real machine."""
import json
import sqlite3
import time

import pytest

import metrics
import power
import upkeep


def put(root, files):
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"{text}\n")


def drive(root, name, rotational=0, busy=0, size=1000):
    put(root, {f"block/{name}/size": size, f"block/{name}/queue/rotational": rotational, f"block/{name}/device/model": "x",
               f"block/{name}/stat": f"1 2 3 4 5 6 7 8 0 {busy} 11"})


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A tower with one CPU, a memory counter, two fans, two NVMe drives and a hard drive."""
    put(tmp_path, {"cap/intel-rapl:0/name": "package-0", "cap/intel-rapl:0/energy_uj": 0, "cap/intel-rapl:0/max_energy_range_uj": 10**9,
                   "cap/intel-rapl:0:0/name": "core", "cap/intel-rapl:0:0/energy_uj": 0, "cap/intel-rapl:0:0/max_energy_range_uj": 10**9,
                   "cap/intel-rapl:0:1/name": "dram", "cap/intel-rapl:0:1/energy_uj": 0, "cap/intel-rapl:0:1/max_energy_range_uj": 10**9,
                   "class/dmi/id/chassis_type": 7,
                   "class/hwmon/hwmon0/name": "nct6775", "class/hwmon/hwmon0/fan1_input": 900, "class/hwmon/hwmon0/fan2_input": 700,
                   "class/hwmon/hwmon0/fan3_input": 0})
    for n, spin in (("nvme0n1", 0), ("nvme1n1", 0), ("sda", 1)):
        drive(tmp_path, n, spin)
    clock = {"t": 100.0}
    monkeypatch.setattr(power.time, "monotonic", lambda: clock["t"])
    found = power.drives
    monkeypatch.setattr(power, "drives", lambda health: found(health, tmp_path))
    monkeypatch.setattr(power, "memory_modules", lambda: 4)

    def machine(virtual=False):
        m = power.Machine.__new__(power.Machine)
        m.counters, m.sensors = power.energy_counters(tmp_path / "cap", tmp_path), power.watt_sensors(tmp_path)
        m.modules, m.board, m.virtual, m.cpu, m.before = 4, power.board(tmp_path), virtual, "A CPU", {}
        m.read()
        clock["t"] += 10
        return m
    return tmp_path, machine


def parts(r):
    return {p["name"]: p for p in r["parts"]}


def test_every_part_is_counted_with_nothing_typed_in(pc):
    root, machine = pc
    m = machine()
    put(root, {"cap/intel-rapl:0/energy_uj": 400_000_000, "cap/intel-rapl:0:1/energy_uj": 60_000_000})   # over 10 s
    r = m.read([{"power": 12.0}, {"power": None}])
    p = parts(r)
    assert p["CPU"]["w"] == pytest.approx(40) and p["Memory"]["w"] == pytest.approx(6) and p["GPUs"]["w"] == 12
    assert r["measured"] == pytest.approx(58) and p["CPU"]["detail"] == "A CPU"
    assert p["Drives"]["w"] == pytest.approx(1 + 1 + 3.3) and p["Drives"]["detail"] == "2 NVMe drives, 1 hard drive"
    assert p["Motherboard and fans"]["w"] == 15 + 2 * 1.5                       # the stopped fan isn't counted
    inside = 58 + 5.3 + 18
    assert r["total"] == pytest.approx(inside / power.PSU_EFFICIENCY)
    assert [n for n, x in p.items() if not x["measured"]] == ["Drives", "Motherboard and fans", "Power supply losses"]


def test_a_counter_that_starts_again_still_reads_right(pc):
    root, machine = pc
    put(root, {"cap/intel-rapl:0/energy_uj": 900_000_000})
    m = machine()
    put(root, {"cap/intel-rapl:0/energy_uj": 100_000_000})                      # past 1e9 and round to here: 200 J in 10 s
    assert parts(m.read())["CPU"]["w"] == pytest.approx(20)


def test_drives_draw_more_when_busy_and_less_asleep(pc):
    root, machine = pc
    m = machine()
    drive(root, "sda", 1, busy=5000)                                            # busy for 5 of the 10 seconds
    health = [{"device": "/dev/sda", "rotation": 7200}]
    assert parts(m.read((), health))["Drives"]["w"] == pytest.approx(2 + (4.6 + 8.0) / 2)
    assert power.drive_watts("hdd", 0, asleep=True) == power.ASLEEP_W
    assert power.drive_watts("nvme", 7) == 5.0                                  # never more than flat out


def test_only_real_drives_are_counted(tmp_path):
    for n in ("sda", "sr0", "mmcblk0", "mmcblk0boot0", "nvme0n1"):
        drive(tmp_path, n, rotational=int(n == "sda"))
    drive(tmp_path, "sdb", size=0)                                              # an empty card reader
    put(tmp_path, {"block/loop0/size": 5, "block/md0/size": 5})                 # no device behind them
    got = {d["name"]: d for d in power.drives([{"device": "/dev/sda", "form_factor": "2.5 inches", "standby": True}], tmp_path)}
    assert {n: d["kind"] for n, d in got.items()} == {"sda": "hdd2.5", "mmcblk0": "ssd", "nvme0n1": "nvme"}
    assert got["sda"]["asleep"]


def test_memory_is_estimated_when_it_has_no_counter(pc):
    root, machine = pc
    put(root, {"cap/intel-rapl:0:1/name": "uncore"})
    p = parts(machine().read())
    assert p["Memory"] == {"name": "Memory", "detail": "4 modules", "w": 8.0, "measured": False}


def test_a_servers_own_meter_wins(pc):
    root, machine = pc
    put(root, {"class/hwmon/hwmon1/name": "power_meter", "class/hwmon/hwmon1/power1_average": 180_000_000})
    m = machine()
    put(root, {"cap/intel-rapl:0/energy_uj": 500_000_000})
    r = m.read()
    assert r["total"] == r["measured"] == pytest.approx(180) and all(p["measured"] for p in r["parts"])
    assert parts(r)["Everything else"]["w"] == pytest.approx(130)


def test_amd_and_intel_cards_are_measured_but_not_built_in_graphics(tmp_path):
    put(tmp_path, {"class/hwmon/hwmon0/name": "amdgpu", "class/hwmon/hwmon0/power1_average": 9_000_000,
                   "class/hwmon/hwmon1/name": "amdgpu", "class/hwmon/hwmon1/power1_average": 30_000_000, "class/hwmon/hwmon1/power1_cap": 1,
                   "class/hwmon/hwmon2/name": "xe", "class/hwmon/hwmon2/energy1_input": 5, "class/hwmon/hwmon2/energy2_input": 5})
    assert [(f.parent.name, k) for f, k in power.watt_sensors(tmp_path)] == [("hwmon1", "gpu")]
    assert [(f.name, k) for f, k, _ in power.energy_counters(tmp_path / "cap", tmp_path)] == [("energy1_input", "gpu")]


def test_no_guessing_without_a_sensor_or_in_a_virtual_machine(pc):
    root, machine = pc
    m = machine(virtual=True)
    assert list(parts(m.read([{"power": 20.0}]))) == ["CPU", "Memory", "GPUs"]
    for f in root.glob("cap/*/energy_uj"):
        f.unlink()
    m = machine()
    assert m.read() == {"available": False, "total": None, "measured": None, "parts": []}
    r = m.read([{"power": 20.0}])                                               # a card but no CPU reading: it says so
    assert r["available"] and parts(r)["CPU"]["w"] is None


def test_history_adds_up_the_totals(client):
    client.put("/api/settings", json={"power": {"price": 0.25}})
    now = int(time.time()) // 60 * 60
    with metrics._db_lock:
        c = metrics.db()
        c.execute("DELETE FROM m1")
        c.executemany("INSERT INTO m1 (k, t, v) VALUES (?, ?, ?)",
                      [(k, now - i * 60, w) for i in range(1, 31) for k, w in (("p_total", 100.0), ("p_meas", 60.0))])
        c.commit()
    d = client.get("/api/history?range=hour").json()
    assert d["power"]["kwh"] == 0.05 and d["power"]["avg_w"] == 100 and d["power"]["cost"] == 0.0125
    assert d["series"]["p_meas"][0][1] == 60
    with metrics._db_lock:
        metrics.db().execute("DELETE FROM m1")
        metrics.db().commit()


def test_older_history_keeps_the_figures_it_showed(monkeypatch, tmp_path):
    """Rows from before 0.5.4 get a total made with the allowance that was set then."""
    import main
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(metrics, "_db", None)
    monkeypatch.setitem(upkeep._settings_cache, "data", None)
    (tmp_path / "settings.json").write_text(json.dumps({"power": {"rest_w": 25}}))
    old = sqlite3.connect(tmp_path / "history.db")
    old.execute("CREATE TABLE m1 (k TEXT NOT NULL, t INTEGER NOT NULL, v REAL NOT NULL, PRIMARY KEY (k, t)) WITHOUT ROWID")
    old.execute("INSERT INTO m1 VALUES ('p_meas', 60, 70)")
    old.commit()
    old.close()
    assert metrics.db().execute("SELECT v FROM m1 WHERE k = 'p_total'").fetchall() == [(95.0,)]
    metrics.db().close()
    upkeep._settings_cache["data"] = None


def test_the_allowance_is_gone_and_the_price_stays(client):
    s = client.put("/api/settings", json={"power": {"rest_w": 40, "price": 0.3}}).json()
    assert "rest_w" not in client.get("/api/settings").json()["settings"]["power"], s
    assert client.get("/api/settings").json()["settings"]["power"]["price"] == 0.3
    assert set(client.get("/api/discover").json()["power"]) == {"available", "total", "measured", "parts"}

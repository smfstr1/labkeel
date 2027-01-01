"""
Moving an app to a new major version (Immich 3 to 4, say) from start to finish, with a way back.

updates.py notices that a new major version is out. This does what its release notes would have you do by hand, for a
project started by Docker Compose:

  1. work out the change: which line of the compose file or .env names the version, and whether anything else has to
     change first (RECIPES). Docker Compose reads the files before and after, and if anything but those images would
     differ, nothing is changed
  2. download the new images, while the app keeps running
  3. stop the app and copy its data, so there's something to go back to
  4. save the files and start the app, and watch that it stays up (and passes its health checks)
  5. if it doesn't: put the data, the files and the images back as they were, and start the old version again

What's been done so far is kept in data/major.json, so if LabKeel or the machine goes down half way, the app is put
back when LabKeel starts again (resume).

With Settings → Containers → "Move apps to new major versions" on, this happens by itself at the time chosen there.
It only goes ahead without asking when LabKeel knows what that version needs (RECIPES). Anything else is a question: a
dialog on the page and an alert, once per version. LabKeel can't read release notes, so it says so rather than guess.

Admins only, password again to start one or to turn the setting on. Only for apps on this machine, never LabKeel itself.
"""
import asyncio
import contextvars
import hashlib
import json
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import PurePosixPath

import httpx
from fastapi import APIRouter, Body, HTTPException, Request

import apps
import containers
import ctrupdate
import folders
import selfupdate
import updates
from version import USER_AGENT

router = APIRouter()
STORE = "major.json"
PULL_TIMEOUT = 3600
COPY_TIMEOUT = 4 * 3600
STOP_TIMEOUT = 300
SETTLE = 60                # seconds everything must have stayed up before the new version counts as working
WATCH_MOST = 45 * 60       # the most to wait for that: a big library can take a while to convert
MOST_RESTARTS = 5          # a container that restarts this often isn't going to work
BIG = 20 * 10**9           # a folder bigger than this is taken for your files (films, photos), not the app's own data
WINDOW = 2 * 3600          # the automatic ones start within this long after the time chosen
_lock = threading.RLock()  # the store
_jobs = {}                 # project -> how its upgrade is going (what the page shows)
_checked = {}              # (project, version) -> when it was last looked into, and what was found


class Cant(Exception):
    """LabKeel can't do this one; the message says why, for the page."""


def M():
    return sys.modules["main"]


def U():
    return sys.modules["upkeep"]


def host(args, timeout=30, input=None):
    return selfupdate.host(args, timeout, input)


# --------------------------------------------------------------------------- what's kept
def _load():
    d = U()._read(STORE, {})
    d = d if isinstance(d, dict) else {}
    for k in ("asked", "skipped", "failed", "copies"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    return d


def _change(fn):
    with _lock:
        d = _load()
        fn(d)
        U()._write(STORE, d)
        return d


# --------------------------------------------------------------------------- which apps have one waiting
def waiting():
    """{project: {"major": 4, "ids": [container IDs]}} for every Compose project here with a new major version."""
    status = updates.api_updates()["containers"]
    out = {}
    for c in containers.state.get("items") or []:
        m = (status.get(c["id"]) or {}).get("major")
        if not m or c["id"] == (containers.SELF_ID or "")[:12] or not c.get("project") or c["project"] in apps.OWN_NAMES:
            continue
        e = out.setdefault(c["project"], {"major": m, "ids": [], "notes": None})
        e["major"] = max(e["major"], m)
        e["ids"].append(c["id"])
        e["notes"] = e["notes"] or status[c["id"]].get("notes")
    return out


def title(project, images, moved=()):
    """What to call it: the catalogue's name for an app it knows, else its image's, else the project's own."""
    repos = {apps._repo(i) for i in images}
    for a in apps.CATALOGUE:
        if repos & ({apps._repo(a.get("image", ""))} | set(a.get("detect") or ())):
            return a["name"]
    if moved:
        project = _split(sorted(moved)[0])[0].rsplit("/", 1)[-1]
    return project.replace("-", " ").replace("_", " ").strip().capitalize() or project


# --------------------------------------------------------------------------- the files
def _args(info, files=None, env=None):
    out = ["docker", "compose", "-p", info["project"], "--project-directory", info["workdir"]]
    for e in env if env is not None else info["env"]:
        out += ["--env-file", e]
    for f in files or info["files"]:
        out += ["-f", f]
    return out


def _info(project):
    """The project as it was started: its folder, compose files and .env, and its containers."""
    cl = containers.dclient()
    cs = cl.containers.list(all=True, filters={"label": f"com.docker.compose.project={project}"})
    if not cs:
        raise Cant("Its containers aren't there any more.")
    try:
        info = ctrupdate.compose_info(cs[0])
    except ctrupdate.Refused as e:
        raise Cant(str(e)) from e
    labels = (cs[0].attrs.get("Config") or {}).get("Labels") or {}
    env = [f for f in (labels.get("com.docker.compose.project.environment_file") or "").split(",") if f]
    if not env:
        usual = f"{info['workdir'].rstrip('/')}/.env"
        env = [usual] if host(["test", "-f", usual], 10).returncode == 0 else []
    if not all(selfupdate._SAFE_PATH.match(f) for f in env):
        raise Cant("Its .env file has a name LabKeel won't pass to a command.")
    return {**info, "env": env}, cs


def _resolve(info, files=None, env=None):
    """The whole project as Docker Compose reads it."""
    r = host(_args(info, files, env) + ["config", "--format", "json"], 60)
    if r.returncode != 0:
        raise Cant(f"Docker Compose can't read its files: {selfupdate._err(r)[0]}")
    try:
        d = json.loads(r.stdout)
        if not isinstance(d["services"], dict):
            raise TypeError
        return d
    except (ValueError, KeyError, TypeError) as e:
        raise Cant("Docker Compose's answer about its files couldn't be read.") from e


def _read(path):
    r = host(["cat", "--", path], 15)
    if r.returncode != 0:
        raise Cant(f"Couldn't read {path}: {selfupdate._err(r)[0]}")
    return r.stdout


_IMAGE = re.compile(r"""^(\s*(?:-\s+)?image:\s*)(["']?)([^"'\s#]+)\2(\s*(?:#.*)?)$""")
_VAR = re.compile(r"\$\{([A-Za-z_]\w*)(?::?-([^}]*))?\}|\$([A-Za-z_]\w*)")


def _split(ref):
    name, _, digest = ref.partition("@")
    if ":" in name.rsplit("/", 1)[-1]:
        name, tag = name.rsplit(":", 1)
        return name, tag, digest
    return name, "latest", digest


def edit(texts, envs, moves):
    """New text for the files that name these versions. `texts` and `envs` are {path: text}, `moves` {old: new image}.
    Returns ({path: new text}, {variables changed}). Changes as little as it can: one tag in one line."""
    out, used = {**texts, **envs}, set()
    for old, new in moves.items():
        (_, tag, _), (_, to, _) = _split(old), _split(new)
        for path in texts:
            lines = out[path].split("\n")
            for n, line in enumerate(lines):
                m = _IMAGE.match(line.rstrip("\r"))
                if not m:
                    continue
                end = "\r" if line.endswith("\r") else ""
                if m[3] == old:
                    lines[n] = f"{m[1]}{m[2]}{new}{m[2]}{m[4]}{end}"
                    continue
                name = _split(old)[0]
                if "$" not in m[3] or not m[3].startswith(name + ":"):
                    continue
                for v in _VAR.finditer(m[3]):
                    var, default = v[1] or v[3], v[2]
                    rx = re.compile(rf"""^(\s*(?:export\s+)?{re.escape(var)}\s*=\s*)(["']?){re.escape(tag)}\2(\s*(?:#.*)?)$""", re.M)
                    hits = [p for p in envs if rx.search(out[p])]
                    if hits:
                        for p in hits:
                            out[p] = rx.sub(lambda g: f"{g[1]}{g[2]}{to}{g[2]}{g[3]}", out[p])
                        used.add(var)
                    elif default == tag and not any(re.search(rf"^\s*(?:export\s+)?{re.escape(var)}\s*=", out[p], re.M) for p in envs):
                        lines[n] = line.replace(v[0], v[0].replace(f"-{default}", f"-{to}"))
            out[path] = "\n".join(lines)
    return {p: t for p, t in out.items() if t != {**texts, **envs}[p]}, used


def _same(before, after, moves, used):
    """Whether `after` is `before` with only those images changed. A variable that holds the version may also be handed
    to the containers (env_file), so that one may differ."""
    a, b = json.loads(json.dumps(before)), json.loads(json.dumps(after))
    for d in (a, b):
        for s in d["services"].values():
            s["image"] = moves.get(s.get("image"), s.get("image"))
            for v in used:
                if isinstance(s.get("environment"), dict):
                    s["environment"].pop(v, None)
    return a == b


def _put(path, text, source):
    """Write a file with the owner and permissions of `source`: whole, then swapped in."""
    new = f"{PurePosixPath(path).parent}/.{PurePosixPath(path).name}.labkeel-new"
    r = host(["sh", "-c", 'rm -f -- "$1" && cp -p -- "$3" "$1" && cat > "$1" && mv -f -- "$1" "$2"', "sh", new, path, source], 30, input=text)
    if r.returncode != 0:
        host(["rm", "-f", "--", new], 10)
        raise OSError(f"couldn't write {path}: {selfupdate._err(r)[0]}")


def _try_out(info, new):
    """How Docker Compose would read the project with these new texts, from copies beside the real files."""
    made, names = [], {}
    try:
        for path, text in new.items():
            copy = f"{PurePosixPath(path).parent}/.{PurePosixPath(path).name}.labkeel-check"
            made.append(copy)
            r = host(["sh", "-c", 'rm -f -- "$1" && umask 077 && cat > "$1"', "sh", copy], 15, input=text)
            if r.returncode != 0:
                raise Cant(f"Couldn't write next to {path}: {selfupdate._err(r)[0]}")
            names[path] = copy
        return _resolve(info, [names.get(f, f) for f in info["files"]], [names.get(f, f) for f in info["env"]])
    finally:
        if made:
            host(["rm", "-f", "--", *made], 10)


# --------------------------------------------------------------------------- what LabKeel knows about a version
def _tag_exists(image):
    async def go():
        async with httpx.AsyncClient(timeout=updates.TIMEOUT, follow_redirects=True, headers={"User-Agent": USER_AGENT},
                                     transport=updates._transport()) as http:
            return await updates.remote_digest(http, updates.parse_ref(image))
    try:
        asyncio.run(go())
        return True
    except (updates.CheckFailed, httpx.HTTPError):
        return False


VCHORD = re.compile(r"(vectorchord|v)(\d+)\.(\d+)\.(\d+)")


def _immich_4(images):
    """Immich 3 to 4 (https://immich.app/blog/v4-migration): the version, and a database image with VectorChord 0.4 or
    newer. PostgreSQL itself can stay as it is (14 to 19 all work), so it does."""
    moves, ask, notes, found = {}, [], [], False
    for image in images.values():
        name, tag, _ = _split(image)
        last = name.rsplit("/", 1)[-1]
        if not (name.endswith("immich-app/postgres") or last in ("vchord-postgres", "pgvecto-rs", "pgvector", "postgres")):
            continue
        found = True
        m = VCHORD.search(tag) if "vectorchord" in tag or last == "vchord-postgres" else None
        if m is None:
            ask.append("Immich 4 needs a database with VectorChord 0.4 or newer, and LabKeel can't tell whether yours has it.")
        elif (int(m[2]), int(m[3])) < (0, 4):
            new = f"{name}:{tag[:m.start()]}{m[1]}0.4.3{tag[m.end():]}"
            if _tag_exists(new):
                moves[image] = new
                notes.append("Its database moves to the image Immich 4 needs (VectorChord 0.4). PostgreSQL stays on the same version.")
            else:
                ask.append("Immich 4 needs a database with VectorChord 0.4 or newer. Yours is older, and LabKeel couldn't "
                           "find the newer image for it.")
    if not found:
        ask.append("Immich 4 needs a database with VectorChord 0.4 or newer, and LabKeel can't see where your database is.")
    notes.append("The Immich app on your phones needs to be version 3 or newer.")
    return {"moves": moves, "ask": ask, "notes": notes}


# (image, from, to): what else that version needs, and the folders inside its containers that hold what it converts.
# Only these are ever done without asking. Add one only after reading that version's release notes.
RECIPES = {
    ("immich-server", 3, 4): {"needs": _immich_4, "data": ("/var/lib/postgresql/data", "/var/lib/postgresql"),
                              "left": "Your photos and videos stay where they are, and aren't copied."},
}


def _recipe(images, frm, to):
    for image in images:
        r = RECIPES.get((_split(image)[0].rsplit("/", 1)[-1], frm, to))
        if r:
            return r
    return None


# --------------------------------------------------------------------------- its data
def _inside(a, b):
    return a == b or a.startswith(b.rstrip("/") + "/")


def _data(cs, only=None):
    """(the folders to copy: [{path, size}], what's left out: [sentences]). Never one another app uses too: putting that
    back would undo the other app's work as well."""
    mine = {c.id for c in cs}
    theirs = []
    for c in containers.dclient().containers.list(all=True):
        if c.id not in mine and c.id != containers.SELF_ID and ((c.attrs.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.project") not in apps.OWN_NAMES:
            theirs += [m.get("Source") or "" for m in c.attrs.get("Mounts") or []]
    inner = [ln.split()[1].replace("\\040", " ") for ln in _read("/proc/self/mounts").splitlines() if len(ln.split()) > 1]
    want, left = {}, []
    for c in cs:
        for m in c.attrs.get("Mounts") or []:
            src = m.get("Source") or ""
            if m.get("Type") not in ("bind", "volume") or not m.get("RW") or not selfupdate._SAFE_PATH.match(src):
                continue
            if only and m.get("Destination") not in only:
                continue
            if m["Type"] == "bind" and apps._bad_dir(src):
                if not src.startswith(("/etc", "/proc", "/sys", "/dev", "/run", "/var/run")):
                    left.append(f"{src} isn't copied: it's a whole drive, or the system's.")
                continue
            want[src] = m.get("Name") or src
    out = []
    for src in sorted(want):
        if any(src != o and _inside(src, o) for o in want) or host(["test", "-d", src], 10).returncode != 0:
            continue
        shown = want[src]
        if any(t and (_inside(t, src) or _inside(src, t)) for t in theirs):
            left.append(f"{shown} isn't copied: another app uses it too.")
            continue
        if any(t != src and _inside(t, src) for t in inner):
            left.append(f"{shown} isn't copied: another drive or dataset is mounted inside it.")
            continue
        r = host(["du", "-sx", "-B1", "--", src], 180)
        try:
            size = int(r.stdout.split()[0])
        except (ValueError, IndexError):
            left.append(f"{shown} isn't copied: LabKeel couldn't tell how big it is.")
            continue
        if size > BIG and not only:
            left.append(f"{shown} isn't copied: it's {_size(size)}.")
            continue
        out.append({"path": src, "size": size})
    return out, left


def _size(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit in ("bytes", "KB", "MB") else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def _room(data):
    """None, or why there's no room for the copies. Each goes beside the folder it's a copy of."""
    need = {}
    for d in data:
        up = str(PurePosixPath(d["path"]).parent)
        r = host(["df", "-B1", "--output=target,avail", "--", up], 15)
        try:
            target, avail = r.stdout.strip().splitlines()[-1].rsplit(None, 1)
            e = need.setdefault(target, [0, int(avail)])
        except (ValueError, IndexError):
            return f"LabKeel couldn't tell how much room there is in {up}."
        e[0] += d["size"]
    for target, (size, avail) in need.items():
        if avail < size * 1.1 + 10**9:
            return f"There isn't room in {target} for a copy of its data: it needs {_size(size * 1.1 + 10**9)}, and {_size(avail)} is free."
    return None


# --------------------------------------------------------------------------- the plan
def plan(project):
    """Everything about moving this project to the newest major version, without changing anything. Raises Cant."""
    w = waiting().get(project)
    if not w:
        raise Cant("There's no new major version waiting for it.")
    info, cs = _info(project)
    before = _resolve(info)
    images = {n: s.get("image") or "" for n, s in before["services"].items()}
    status = updates.api_updates()["containers"]
    moves, pulls, froms, ask = {}, {}, set(), []
    for c in cs:
        st = status.get(c.id[:12]) or {}
        svc = ((c.attrs.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.service")
        if not st.get("major") or svc not in images:
            continue
        ref = images[svc]
        if ref != ((c.attrs.get("Config") or {}).get("Image") or ""):
            raise Cant("Its compose file has changed since it was last started. Run docker compose up -d in its folder first.")
        if st["major"] != w["major"]:
            ask.append("Its containers have different new versions waiting.")
        if st.get("crosses"):
            pulls[ref] = ref
            froms.add(st.get("major_from") or 0)
        else:
            name, tag, _ = _split(ref)
            v = updates.parse_version(tag)
            if not v or not st.get("major_tag"):
                raise Cant("LabKeel can't tell which version it's on.")
            froms.add(v[1])
            moves[ref] = f"{name}:{st['major_tag']}"
            if v[2]:
                ask.append(f"It's set to exactly {tag}. LabKeel would change that to {st['major_tag']}, which also gets every later version {w['major']} update.")
    if not (moves or pulls):
        raise Cant("LabKeel couldn't match its containers to its compose file.")
    frm = froms.pop() if len(froms) == 1 else 0
    name = title(project, images.values(), [*moves, *pulls])
    recipe = _recipe([*moves, *pulls], frm, w["major"])
    notes = []
    if recipe:
        extra = recipe["needs"](images)
        moves.update(extra["moves"])
        ask += extra["ask"]
        notes += extra["notes"]
    else:
        ask.append(f"LabKeel doesn't know what {name} {w['major']} changes. Read its release notes: if they ask for anything beyond the new version number, do that first.")
    new, files = {}, {}
    if moves:
        texts, envs = {f: _read(f) for f in info["files"]}, {f: _read(f) for f in info["env"]}
        files = {**texts, **envs}
        new, used = edit(texts, envs, moves)
        for f in new:
            if host(["test", "-L", f], 10).returncode == 0:
                raise Cant(f"{f} is a link to another file, which LabKeel won't replace.")
        after = _try_out(info, new) if new else before
        want = {n: moves.get(i, i) for n, i in images.items()}
        if {n: s.get("image") or "" for n, s in after["services"].items()} != want or not _same(before, after, moves, used):
            raise Cant("The version is written in a way LabKeel won't change. Change it by hand in its compose file or .env.")
    data, left = _data(cs, recipe["data"] if recipe else None)
    if recipe:
        if not data:
            ask.append("LabKeel couldn't find its database's folder, so it can't make a copy to go back to.")
        left = [*left, recipe["left"]]
    elif left:
        ask.append("Not all of its data can be copied first, so going back might not bring everything back.")
    room = _room(data)
    if room:
        raise Cant(room)
    return {"project": project, "name": name, "from": frm or None, "major": w["major"], "notes_url": w["notes"], "ask": ask,
            "notes": notes, "left": left, "data": data, "size": sum(d["size"] for d in data), "info": info,
            "moves": moves, "pulls": sorted({*moves.values(), *pulls}), "crosses": sorted(pulls),
            "files": {f: {"old": files[f], "new": t} for f, t in new.items()},
            "running": sorted({((c.attrs.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.service") for c in cs if c.status in ("running", "restarting")} - {None}),
            "old_images": {(c.attrs.get("Config") or {}).get("Image"): c.attrs.get("Image") for c in cs},
            "names": sorted(c.name for c in cs)}


def shown(p):
    """A plan, as the page gets it: never the files' text, which can hold passwords."""
    return {**{k: p[k] for k in ("project", "name", "from", "major", "notes_url", "ask", "notes", "left", "size")},
            "folders": [d["path"] for d in p["data"]], "files": sorted(p["files"]),
            "changes": sorted(f"{_split(a)[1]} → {_split(b)[1]}" for a, b in p["moves"].items())}


# --------------------------------------------------------------------------- doing it
def busy():
    if any(j["state"] == "running" for j in _jobs.values()):
        return "Another app is being moved to a new version. Wait for that to finish, then try again."
    return folders.busy()


def _compose(info, *args, timeout=ctrupdate.UP_TIMEOUT):
    r = host(_args(info) + list(args), timeout)
    if r.returncode != 0:
        raise RuntimeError(selfupdate._err(r)[0])


def _copy(src, dst, timeout=COPY_TIMEOUT):
    """Everything in one folder into another, with its owners, permissions and links. Instant where the file system can
    share the blocks (--reflink)."""
    r = host(["cp", "-a", "--reflink=auto", "--", f"{src}/.", dst], timeout)
    if r.returncode != 0:
        raise RuntimeError(selfupdate._err(r)[0])


def _watch(p, say):
    """Wait for the new version to prove itself. Returns None if it's fine, else why not."""
    t0, steady, told = time.time(), None, False
    while time.time() - t0 < WATCH_MOST:
        time.sleep(3)
        now = {}
        for c in containers.dclient().containers.list(all=True, filters={"label": f"com.docker.compose.project={p['project']}"}):
            now[((c.attrs.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.service")] = c
        good = True
        for svc in p["running"]:
            c = now.get(svc)
            if c is None:
                return f"its {svc} container disappeared"
            st = c.attrs.get("State") or {}
            n = c.attrs.get("RestartCount", 0)
            if n >= MOST_RESTARTS:
                return f"{c.name} keeps restarting"
            if st.get("Status") in ("exited", "dead") and time.time() - t0 > 20:
                return f"{c.name} stopped (exit code {st.get('ExitCode')})"
            health = (st.get("Health") or {}).get("Status")
            good = good and st.get("Status") == "running" and health in (None, "healthy")
        mark = tuple(sorted((s, c.attrs.get("RestartCount", 0)) for s, c in now.items()))
        if not good:
            steady = None
        elif steady is None or steady[1] != mark:
            steady = (time.time(), mark)
        elif time.time() - steady[0] >= SETTLE:
            return None
        if not told and time.time() - t0 > 120:
            told = True
            say("Still waiting for it. It may be converting its data, which can take a while")
    return "it wasn't ready in time"


def _put_back(j, say):
    """Undo whatever had been done, from the journal. Raises if it can't."""
    info = j["info"]
    if j["phase"] in ("edited", "started"):
        for f, t in j["files"].items():
            now = _read(f)
            if now == t["old"]:
                continue
            if hashlib.sha256(now.encode()).hexdigest() != hashlib.sha256(t["new"].encode()).hexdigest():
                raise RuntimeError(f"{f} has been edited since, so LabKeel left it")
    # only once it's stopped: the data mustn't be in use while it's put back
    _compose(info, "stop", "-t", "90", timeout=STOP_TIMEOUT)
    if j["phase"] == "started":
        for d in j["data"]:
            if host(["test", "-f", d["copy"] + ".complete"], 10).returncode != 0:
                raise RuntimeError(f"the copy of {d['path']} isn't complete")
        for d in j["data"]:
            r = host(["find", d["path"], "-mindepth", "1", "-delete"], COPY_TIMEOUT)
            if r.returncode != 0:
                raise RuntimeError(f"couldn't clear {d['path']}: {selfupdate._err(r)[0]}")
            _copy(d["copy"], d["path"])
        say("Put its data back")
    if j["phase"] in ("edited", "started"):
        for f, t in j["files"].items():
            _put(f, t["old"], f)
    cl = containers.dclient()
    for ref in j["crosses"]:
        if j["old_images"].get(ref):
            cl.api.tag(j["old_images"][ref], *_split(ref)[:2], force=True)
    if j["running"]:
        _compose(info, "up", "-d", "--no-build", *j["running"])
    _tidy(j["data"])


def _tidy(data):
    """Remove copies LabKeel made: only ever a folder with the name it gives them."""
    for d in data:
        if re.search(r"\.labkeel-before-v\d+-\d{14}$", d.get("copy") or ""):
            host(["rm", "-rf", "--", d["copy"], d["copy"] + ".complete"], COPY_TIMEOUT)


def run(p):
    """The upgrade itself (in a thread). The journal is saved before each step that would need undoing."""
    job, proj, name, major = _jobs[p["project"]], p["project"], p["name"], p["major"]
    say = lambda text: job["steps"].append({"t": time.time(), "text": text})  # noqa: E731
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    j = {k: p[k] for k in ("project", "name", "major", "info", "files", "crosses", "old_images", "running", "names")}
    j["data"] = [{**d, "copy": f"{d['path'].rstrip('/')}.labkeel-before-v{major}-{stamp}"} for d in p["data"]]
    j["phase"] = "downloading"

    def phase(x):
        j["phase"] = x
        _change(lambda d: d.update(job=j))
    end = {}
    try:
        phase("downloading")
        say(f"Downloading {name} {major}")
        for ref in p["pulls"]:
            r = host(["docker", "pull", "-q", "--", ref], PULL_TIMEOUT)
            if r.returncode != 0:
                raise RuntimeError(f"the download failed: {selfupdate._err(r)[0]}")
        phase("stopped")
        say("Stopping it")
        for n in p["names"]:
            U().mark_stopped_on_purpose(n, True)
        _compose(j["info"], "stop", "-t", "90", timeout=STOP_TIMEOUT)
        if j["data"]:
            say(f"Copying its data ({_size(p['size'])}), so there's a way back")
        for d in j["data"]:
            r = host(["mkdir", "-m", "700", "--", d["copy"]], 15)
            if r.returncode != 0:
                raise RuntimeError(f"couldn't copy its data: {selfupdate._err(r)[0]}")
            _copy(d["path"], d["copy"])
            r = host(["sh", "-c", 'chown --reference="$1" "$2" && chmod --reference="$1" "$2" && sync -f "$2" && : > "$2.complete"', "sh", d["path"], d["copy"]], 600)
            if r.returncode != 0:
                raise RuntimeError(f"couldn't finish copying its data: {selfupdate._err(r)[0]}")
        phase("edited")
        for f, t in j["files"].items():
            if _read(f) != t["old"]:
                raise RuntimeError(f"{f} changed while this was running")
            _put(f, t["new"], f)
        phase("started")
        say(f"Starting version {major}")
        _compose(j["info"], "up", "-d", "--no-build", *j["running"])
        containers.refresh_soon()
        say("Checking it works")
        problem = _watch(j, say)
        if problem:
            raise RuntimeError(problem)
        say(f"{name} is on version {major}")
        end.update(state="done", detail=None)
        _change(lambda d: (d.pop("job", None), d["failed"].pop(proj, None), d["asked"].pop(proj, None),
                           d["copies"].update({proj: {
                               "major": major, "name": name, "t": time.time(),
                               # with any kept from a version before that, so they can all be deleted together
                               "size": p["size"] + ((d["copies"].get(proj) or {}).get("size") or 0),
                               "data": [*((d["copies"].get(proj) or {}).get("data") or []), *j["data"]]}} if j["data"] else {})))
        U().log("update", f"Moved {name} to version {major}")
        after = [*p["notes"]]
        if j["data"]:
            after.append("A copy of its data from before is kept beside it. Delete it from the app's panel once you're happy.")
        _tell(f"{name} is now on version {major}", " ".join(after) or "Everything is running.", "white_check_mark")
    except Exception as e:
        why = str(e)
        say(f"Problem: {why}. Going back to the version before")
        try:
            if j["phase"] != "downloading":
                _put_back(j, say)
            else:
                cl = containers.dclient()
                for ref in j["crosses"]:
                    if j["old_images"].get(ref):
                        cl.api.tag(j["old_images"][ref], *_split(ref)[:2], force=True)
            end.update(state="failed", detail=why, back=True)
            say("Back on the version before")
            _failed(j, why)
        except Exception as e2:
            end.update(state="failed", detail=f"{why}; then going back failed too: {e2}", back=False)
            _stuck(j, why, e2)
    finally:
        for n in p["names"]:
            U().mark_stopped_on_purpose(n, False)
        try:
            for ref in {*p["moves"], *p["pulls"]}:
                updates.recheck(ref)
        except Exception as e:
            say(f"Couldn't check for updates again ({type(e).__name__})")
        job.update(end or {"state": "failed", "detail": "it stopped"})
        job["finished"] = time.time()
        _checked.pop((proj, major), None)
        containers.refresh_soon()


def _failed(j, why):
    _change(lambda d: (d.pop("job", None), d["failed"].update({j["project"]: {"major": j["major"], "t": time.time(), "why": why}})))
    U().log("error", f"Moving {j['name']} to version {j['major']} failed ({why}), so it was put back as it was")
    _tell(f"{j['name']} {j['major']} didn't work", f"{why[:1].upper()}{why[1:]}. It's back on the version before, with its data as it was. "
          "LabKeel won't try this version again by itself.", "warning")


def _stuck(j, why, e):
    copies = ", ".join(d["copy"] for d in j["data"]) or "none"
    _change(lambda d: (d.pop("job", None), d["failed"].update({j["project"]: {
        "name": j["name"], "major": j["major"], "t": time.time(), "why": f"{why}. Going back failed too: {e}", "stuck": [d["copy"] for d in j["data"]]}})))
    U().log("error", f"Moving {j['name']} to version {j['major']} failed ({why}), and going back failed too ({e}). Copies of its data: {copies}")
    _tell(f"{j['name']} needs you", f"Moving it to version {j['major']} failed ({why}), and LabKeel couldn't put it back: {e}. "
          f"The copies of its data are kept: {copies}", "rotating_light", urgent=True)


def _tell(title_, text, tag, urgent=False):
    if urgent or U().load_settings()["alerts"].get("updates"):
        U().notify(title_, text, tag, urgent=urgent)


def start(p, by=None):
    with _lock:
        why = busy()
        if why:
            raise Cant(why)
        _jobs[p["project"]] = {"state": "running", "started": time.time(), "by": by, "major": p["major"], "name": p["name"],
                               "steps": [], "detail": None, "finished": None}
    U().log("update", f"Moving {p['name']} to version {p['major']}")
    ctx = contextvars.copy_context()  # so the log lines say who asked
    threading.Thread(target=ctx.run, args=(run, p), daemon=True, name=f"major-{p['project']}").start()


def resume():
    """At start-up: an upgrade LabKeel was in the middle of is undone, so the app isn't left stopped or half moved."""
    j = _load().get("job")
    if not isinstance(j, dict):
        return

    def go():
        why = "LabKeel or the machine stopped part way"
        _jobs[j["project"]] = job = {"state": "running", "started": time.time(), "by": None, "major": j["major"], "name": j["name"],
                                     "steps": [], "detail": None, "finished": None}
        say = lambda text: job["steps"].append({"t": time.time(), "text": text})  # noqa: E731
        say(f"{why}. Putting {j['name']} back as it was")
        for attempt in range(5):   # Docker may still be starting
            try:
                if j["phase"] != "downloading":
                    _put_back(j, say)
                _failed(j, why)
                job.update(state="failed", detail=why, back=True)
                break
            except Exception as e:
                if attempt == 4:
                    _stuck(j, why, e)
                    job.update(state="failed", detail=f"{why}; going back failed: {e}", back=False)
                else:
                    time.sleep(20)
        for n in j["names"]:
            U().mark_stopped_on_purpose(n, False)
        job["finished"] = time.time()
    threading.Thread(target=go, daemon=True, name="major-resume").start()


# --------------------------------------------------------------------------- by itself
def look(project, major, fresh=False):
    """What's known about moving this project: {"state": ready | ask | cant, ...}. Worked out at most every 6 hours."""
    got = _checked.get((project, major))
    if got and not fresh and time.time() - got["t"] < 6 * 3600:
        return got
    try:
        p = plan(project)
        got = {"state": "ask" if p["ask"] else "ready", "plan": shown(p), "t": time.time()}
    except Cant as e:
        got = {"state": "cant", "why": str(e), "t": time.time()}
    _checked[(project, major)] = got
    return got


def in_window(now, at):
    """Whether `now` (a datetime) is within WINDOW of the time of day `at` ("03:00"), past midnight included."""
    h, m = (int(x) for x in at.split(":"))
    return (now.hour * 3600 + now.minute * 60 - h * 3600 - m * 60) % 86400 < WINDOW


def tick(now=None):
    """(Blocking.) Ask about what needs an answer, and start one that doesn't, if it's time."""
    s = U().load_settings()["updates"]
    if not (s["enabled"] and s["major"]):
        return
    d = _load()
    for project, w in sorted(waiting().items()):
        major = w["major"]
        if d["skipped"].get(project) == major or (d["failed"].get(project) or {}).get("major") == major:
            continue
        found = look(project, major)
        if found["state"] != "ready":
            _ask(project, w, found, d)
            continue
        if in_window(now or datetime.now(U().tz()), s["major_time"]) and not busy():
            p = plan(project)        # worked out again just before: things may have changed since
            if not p["ask"]:
                start(p)
                return               # one at a time


def _ask(project, w, found, d):
    if (d["asked"].get(project) or {}).get("major") == w["major"]:
        return
    name = (found.get("plan") or {}).get("name") or title(project, [c.get("image") or "" for c in containers.state["items"] if c.get("project") == project])
    _change(lambda x: x["asked"].update({project: {"major": w["major"], "t": time.time()}}))
    U().log("update", f"{name} {w['major']} is out, and needs an answer before LabKeel moves to it")
    why = found["why"] if found["state"] == "cant" else found["plan"]["ask"][0]
    _tell(f"{name} {w['major']} needs you", f"{why} Open LabKeel to answer.", "question")


async def scheduler():
    await asyncio.sleep(updates.START_DELAY + 30)
    while True:
        try:
            await asyncio.to_thread(tick)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            await asyncio.to_thread(U().log, "error", f"Looking at new major versions failed: {type(e).__name__}: {e}")
        await asyncio.sleep(300)


def attention():
    """What the Overview says at the top: a question that's waiting, or an app LabKeel couldn't put back."""
    d, out = _load(), []
    on = U().load_settings()["updates"]
    for project, f in d["failed"].items():
        if "stuck" in f:
            out.append({"id": f"major:{project}:{f['major']}:stuck", "level": "bad", "title": f"{f.get('name') or project} needs you",
                        "detail": f"Moving it to version {f['major']} failed, and LabKeel couldn't put it back. {f['why']}", "link": "#containers"})
    for project, w in waiting().items() if on["enabled"] and on["major"] else ():
        n = w["major"]
        if (d["asked"].get(project) or {}).get("major") == n and d["skipped"].get(project) != n and project not in d["failed"]:
            name = (((_checked.get((project, n)) or {}).get("plan")) or {}).get("name") or title(project, [])
            out.append({"id": f"major:{project}:{n}", "level": "info", "title": f"{name} {n} is out",
                        "detail": "LabKeel needs an answer before it moves to it.", "link": "#containers", "action": "Answer"})
    return out


# --------------------------------------------------------------------------- the page
@router.get("/api/major")
def api_major():
    """Every app with a new major version, where it's got to, and the copies kept from before."""
    d, s, out = _load(), U().load_settings()["updates"], {}
    w = waiting()
    for project, e in w.items():
        got = _checked.get((project, e["major"])) or {}
        fail = d["failed"].get(project) or {}
        out[project] = {"major": e["major"], "state": got.get("state"), "why": got.get("why"), "plan": got.get("plan"),
                        "skipped": d["skipped"].get(project) == e["major"],
                        "asked": (d["asked"].get(project) or {}).get("major") == e["major"],
                        "failed": fail if fail.get("major") == e["major"] else None}
    jobs = {k: v for k, v in _jobs.items() if v["state"] == "running" or time.time() - (v["finished"] or 0) < 600}
    copies = {k: {**{x: v.get(x) for x in ("major", "name", "t", "size")}, "folders": [x["copy"] for x in v.get("data") or []]} for k, v in d["copies"].items()}
    return {"on": bool(s["enabled"] and s["major"]), "time": s["major_time"], "apps": out, "jobs": jobs, "copies": copies}


def _waiting(project):
    w = waiting().get(project)
    if not w:
        raise HTTPException(404, "There's no new major version waiting for that app.")
    return w


@router.post("/api/major/{project}/plan")
def api_plan(project: str):
    """Work out what moving it would take. Changes nothing."""
    got = look(project, _waiting(project)["major"], fresh=True)
    return {k: got.get(k) for k in ("state", "why", "plan")}


@router.post("/api/major/{project}/start")
def api_start(project: str, request: Request, body: dict = Body(default={})):
    """Move it now. `major` is the version the person was shown."""
    w = _waiting(project)
    if body.get("major") != w["major"]:
        raise HTTPException(409, "A newer version has come out since. Look at it again first.")
    sec = sys.modules["security"]
    sec.confirm_password(request, body.get("password"))
    try:
        p = plan(project)
        start(p, (sec.ACTOR.get() or {}).get("user"))
    except Cant as e:
        raise HTTPException(409, str(e)) from e
    _change(lambda d: (d["skipped"].pop(project, None), d["failed"].pop(project, None)))
    return {"ok": True}


@router.post("/api/major/{project}/skip")
def api_skip(project: str, body: dict = Body(default={})):
    """Leave this version alone (or, with skip false, stop leaving it alone)."""
    w = _waiting(project)
    skip = body.get("skip") is not False
    _change(lambda d: d["skipped"].update({project: w["major"]}) if skip else d["skipped"].pop(project, None))
    name = ((_checked.get((project, w["major"])) or {}).get("plan") or {}).get("name") or title(project, [])
    U().log("update", f"{'Staying on the version before' if skip else 'No longer skipping'} {name} {w['major']}")
    return {"ok": True}


@router.post("/api/major/{project}/tidy")
def api_tidy(project: str, request: Request, body: dict = Body(default={})):
    """Delete the copy of its data kept from before."""
    c = _load()["copies"].get(project)
    if not c:
        raise HTTPException(404, "There's no copy to delete.")
    sys.modules["security"].confirm_password(request, body.get("password"))
    _tidy(c["data"])
    left = [d["copy"] for d in c["data"] if host(["test", "-e", d["copy"]], 10).returncode == 0]
    if left:
        raise HTTPException(500, f"Couldn't delete {', '.join(left)}.")
    _change(lambda d: d["copies"].pop(project, None))
    U().log("update", f"Deleted the copy of {c['name']}'s data from before version {c['major']}")
    return {"ok": True}

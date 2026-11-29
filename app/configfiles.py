"""
Settings → Configuration files: LabKeel's own docker-compose.yml, config.json, and the compose file of each app
added on the Apps page, read and changed in the browser. The set-up page's switches are changed here too.

Admins can read them. Changing them is off unless LABKEEL_ALLOW_CONFIG_CHANGES=1, because a compose file can
give a container the whole machine (and LabKeel's own holds the switches for everything else). Every save:

  1. is checked first: config.json must be JSON; a compose file must be one Docker Compose reads
     (`docker compose config`, run on a copy beside it), and LabKeel's own must still have LabKeel in it
  2. asks for the password again, and goes in the activity log
  3. is refused if the file changed since it was opened, and keeps the old one in
     data/config-history/<file> (the last 10 of each)
  4. replaces the file whole, keeping its owner and permissions

Saving restarts nothing. Apply does: `docker compose up -d` for an app, and for LabKeel itself the same, run on
the machine outside LabKeel's own container (as an update is, see selfupdate.py), since it replaces it.
config.json needs no applying: LabKeel reads it again when it changes.
"""
import difflib
import hashlib
import json
import os
import re
import sys
import threading
import time
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Body, HTTPException, Request

import composefile
import env
import selfupdate

router = APIRouter()
ALLOWED = env.flag("LABKEEL_ALLOW_CONFIG_CHANGES")
NOT_ALLOWED = ("Changing these files from here is off. To turn it on, set LABKEEL_ALLOW_CONFIG_CHANGES=1 in "
               "docker-compose.yml on the machine, then run docker compose up -d in LabKeel's folder.")
KEEP = 10             # old versions kept of each file
MAX_SIZE = 500_000    # characters: these are settings files
_lock = threading.Lock()


def M():
    return sys.modules["main"]


def U():
    return sys.modules["upkeep"]


# --------------------------------------------------------------------------- which files
def files():
    """The files that can be opened, by id: {"name", "path", "kind": "json" | "compose", "on": "here" (inside
    LabKeel's container) or "host" (read and written with commands run on the machine)}."""
    out = {"config": {"name": "config.json", "path": str(M().CONFIG_PATH), "kind": "json", "on": "here"}}
    info, _ = selfupdate.install_info()
    if info:
        out["labkeel"] = {"name": PurePosixPath(info["files"][0]).name, "path": info["files"][0], "kind": "compose",
                          "on": "host", "project": info["project"], "dir": info["workdir"], "more": info["files"][1:],
                          "service": info["service"]}
    if M().HOST_NS:
        for slug, a in sys.modules["apps"].added().items():
            out[f"app-{slug}"] = {"name": f"{slug}/compose.yaml", "path": f"{a['dir']}/compose.yaml", "kind": "compose",
                                  "on": "host", "project": slug, "dir": a["dir"], "more": []}
    for fid, f in out.items():
        f["id"] = fid
    return out


def _file(fid):
    f = files().get(fid)
    if not f:
        raise HTTPException(404, "There's no such file here.")
    return f


def _compose(f, first=None):
    """docker compose for this file's project, reading `first` in place of the file itself (to check a copy)."""
    args = ["docker", "compose", "-p", f["project"], "--project-directory", f["dir"]]
    for p in [first or f["path"], *f["more"]]:
        args += ["-f", p]
    return args


# --------------------------------------------------------------------------- reading, checking, writing
def read(f):
    if f["on"] == "here":
        p = Path(f["path"])
        return p.read_text() if p.exists() else ""
    r = selfupdate.host(["cat", "--", f["path"]], 15)
    if r.returncode != 0:
        raise HTTPException(502, f"Couldn't read {f['path']}: {selfupdate._err(r)[0]}")
    return r.stdout


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def changes(old, new):
    """The difference, as diff lines ("+added", "-removed", " unchanged", "@@ where")."""
    return list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=2))[2:]


def _beside(path, what):
    p = PurePosixPath(path)
    return f"{p.parent}/.{p.name}.labkeel-{what}"


def problems(f, text):
    """What's wrong with this text for this file: a list of sentences, empty if nothing. Changes nothing."""
    if len(text) > MAX_SIZE:
        return ["It's too long for a settings file."]
    if f["kind"] == "json":
        try:
            ok = isinstance(json.loads(text), dict)
        except ValueError as e:
            return [f"It isn't valid JSON: {e}."]
        return [] if ok else ["It should be one JSON object, in { }."]
    copy = _beside(f["path"], "check")
    try:
        w = selfupdate.host(["sh", "-c", 'cat > "$1"', "sh", copy], 15, input=text)
        if w.returncode != 0:
            return [f"Couldn't write a copy to check: {selfupdate._err(w)[0]}"]
        r = selfupdate.host(_compose(f, copy) + ["config", "--services"], 30)
        if r.returncode != 0:
            said = ((r.stderr or "") + (r.stdout or "")).replace(copy, f["path"]).strip().splitlines()
            return said[-3:] or ["Docker Compose couldn't read it."]
        if f["id"] == "labkeel" and f["service"] not in r.stdout.split():
            return [f"LabKeel's own service ({f['service']}) isn't in it any more."]
        return []
    finally:
        selfupdate.host(["rm", "-f", "--", copy], 10)


def _keep(f, text):
    """Keep the old version in data/config-history/<id>/, the newest KEEP of them, readable by LabKeel only (an
    app's compose file can hold passwords)."""
    folder = M().DATA_DIR / "config-history" / f["id"]
    folder.mkdir(parents=True, exist_ok=True)
    name = folder / f"{time.strftime('%Y-%m-%d-%H%M%S')}-{PurePosixPath(f['path']).name}"
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        out.write(text)
    for old in sorted(folder.iterdir())[:-KEEP]:
        old.unlink()


def _write(f, text):
    if f["on"] == "here":
        p = Path(f["path"])
        new = p.with_name(f".{p.name}.labkeel-new")
        new.write_text(text)
        if p.exists():
            os.chmod(new, p.stat().st_mode & 0o7777)
        os.replace(new, p)
        return
    new = _beside(f["path"], "new")
    r = selfupdate.host(["sh", "-c", 'cat > "$1" && chown --reference="$2" "$1" && chmod --reference="$2" "$1" '
                                     '&& mv -f -- "$1" "$2"', "sh", new, f["path"]], 20, input=text)
    if r.returncode != 0:
        selfupdate.host(["rm", "-f", "--", new], 10)
        raise HTTPException(502, f"Couldn't save {f['path']}: {selfupdate._err(r)[0]}")


def save(f, text, was):
    """Save, if the file is still as it was when opened (`was` is its fingerprint then). Returns the changes."""
    with _lock:
        old = read(f)
        if fingerprint(old) != was:
            raise HTTPException(409, f"{f['name']} has changed since you opened it. Open it again to see how.")
        bad = problems(f, text)
        if bad:
            raise HTTPException(400, " ".join(bad))
        _keep(f, old)
        _write(f, text)
    if f["id"] == "config":
        M()._svc_cache["t"] = 0
    return changes(old, text)


def apply(f):
    """Start what the saved compose file now says. LabKeel's own runs on the machine, as it replaces LabKeel."""
    if f["kind"] != "compose":
        return {"ok": True}
    if f["id"] == "labkeel":
        r = selfupdate.host(["systemd-run", "--unit", f"labkeel-apply-{int(time.time())}", "--collect", "--description",
                             "LabKeel applying its compose file", "/usr/bin/env", *_compose(f), "up", "-d", f["service"]], 30)
        if r.returncode != 0:
            raise HTTPException(502, f"Couldn't restart LabKeel: {selfupdate._err(r)[0]}")
        return {"ok": True, "restarting": True}
    r = selfupdate.host(_compose(f) + ["up", "-d"], 300)
    if r.returncode != 0:
        raise HTTPException(502, f"docker compose up didn't work: {selfupdate._err(r)[0]}")
    return {"ok": True}


# --------------------------------------------------------------------------- LabKeel's switches
def with_switches(text, service, wanted):
    """LabKeel's compose file with these switches ({name: True/False}) set: a line that's there gets its new
    value in place; a missing one is added at the end of the environment section, with its note."""
    notes = {n: note for n, _, note in composefile.LISTED}
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += nl
    try:
        where = composefile.find_env(lines, service)
    except composefile.CantTidy as e:
        raise HTTPException(409, f"LabKeel can't change its switches in this file: {e}") from e
    as_list = where["style"] == "list"
    at = {key: first for first, _, key in where["entries"]}
    added = []
    for name, on in wanted.items():
        if name not in notes:
            continue
        v = "1" if on else "0"
        if name in at:
            value = r"[^\s#\"']*" if as_list else r"[^\s#]*"
            sep = r"\s*=\s*" if as_list else r"[\"']?\s*:\s*"
            lines[at[name]] = re.sub(rf"({re.escape(name)}{sep}){value}", lambda m: m.group(1) + (v if as_list else f'"{v}"'),
                                     lines[at[name]], count=1)
        else:
            entry = f"- {name}={v}" if as_list else f'{name}: "{v}"'
            added.append(f"{' ' * where['indent']}{entry}    # {notes[name]}{nl}")
    end = where["entries"][-1][1] + 1 if where["entries"] else where["key"] + 1
    lines[end:end] = added
    return "".join(lines)


# --------------------------------------------------------------------------- the API (admins only)
def _text(body):
    text = body.get("text")
    if not isinstance(text, str):
        raise HTTPException(400, "Nothing to save.")
    return text


def _allowed(request=None, body=None):
    """Changing files is on (LABKEEL_ALLOW_CONFIG_CHANGES), and, for a save or apply, the password again."""
    if not ALLOWED:
        raise HTTPException(403, NOT_ALLOWED)
    if request is not None:
        sys.modules["security"].confirm_password(request, body.get("password"))


@router.get("/api/config/files")
def api_files():
    info, why = selfupdate.install_info()
    return {"files": [{k: f[k] for k in ("id", "name", "path", "kind")} for f in files().values()],
            "can_change": ALLOWED, "why_not": None if ALLOWED else NOT_ALLOWED,
            "compose_missing": None if info else why}


@router.get("/api/config/file/{fid}")
def api_file(fid: str):
    f = _file(fid)
    text = read(f)
    return {"id": fid, "name": f["name"], "path": f["path"], "kind": f["kind"], "text": text, "hash": fingerprint(text)}


@router.post("/api/config/file/{fid}/check")
def api_check(fid: str, body: dict = Body(...)):
    """Problems and changes, before saving. Off with changes off: checking a compose file writes a copy beside it."""
    f, text = _file(fid), _text(body)
    _allowed()
    return {"problems": problems(f, text), "changes": changes(read(f), text)}


@router.post("/api/config/file/{fid}/save")
def api_save(fid: str, request: Request, body: dict = Body(...)):
    f, text = _file(fid), _text(body)
    _allowed(request, body)
    done = save(f, text, body.get("hash"))
    added, removed = sum(1 for d in done if d[:1] == "+"), sum(1 for d in done if d[:1] == "-")
    U().log("settings", f"Changed {f['path']} ({added} lines added, {removed} removed). The old one is kept in "
                        f"LabKeel's data folder, config-history/{fid}.")
    return {"ok": True, "applies": f["kind"] == "compose", "hash": fingerprint(text)}


@router.post("/api/config/file/{fid}/apply")
def api_apply(fid: str, request: Request, body: dict = Body(default={})):
    f = _file(fid)
    _allowed(request, body)
    U().log("settings", "Restarting LabKeel with its saved compose file" if fid == "labkeel"
            else f"Applying {f['path']} (docker compose up -d)")
    return apply(f)


@router.post("/api/config/switches")
def api_switches(body: dict = Body(...)):
    """LabKeel's compose file with the switches changed, to review and save like any other change."""
    f = _file("labkeel")
    text = read(f)
    raw = body.get("set")
    wanted = {str(k): bool(v) for k, v in raw.items()} if isinstance(raw, dict) else {}
    new = with_switches(text, f["service"], wanted)
    return {"id": "labkeel", "name": f["name"], "path": f["path"], "kind": "compose", "text": new, "hash": fingerprint(text),
            "changes": changes(text, new)}

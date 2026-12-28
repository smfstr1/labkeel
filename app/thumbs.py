"""
Small copies of pictures for the Files page: thumbnails in the list and picture view, and a larger size for the preview
and the full-screen viewer, so a phone doesn't download every photo in full.

The picture is opened with the same checks as any other file (browse.open_checked), every time, even when its small copy
is already made. It's read by a separate, locked-down process (thumbworker.py). Copies are kept in the data folder
(thumbs/), up to 200 MB, and go after 30 days without being looked at.

Also the folders each account has pinned (pins.json).
"""
import hashlib
import os
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import Response

import browse

router = APIRouter()
SIDES = {"s": 320, "l": 1600}
KINDS = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp")
MAX_FILE = 100 * 1024 * 1024
MAX_ANSWER = 4 * 1024 * 1024
KEEP_BYTES, KEEP_DAYS = 200 * 1024 * 1024, 30
WORKER = Path(__file__).with_name("thumbworker.py")
_slots = threading.BoundedSemaphore(2)  # two pictures at a time, so opening a big folder doesn't take over the machine
_bad = OrderedDict()                    # pictures that couldn't be read, so they aren't tried again on every visit
_lock = threading.Lock()
_tidied = 0.0


def M():
    """The main module, looked up when needed (importing it here would be circular)."""
    return sys.modules["main"]


def _make(fd, side):
    """The small copy of the open picture, or None if it can't be read."""
    os.lseek(fd, 0, os.SEEK_SET)
    p = subprocess.Popen([sys.executable, "-I", str(WORKER), str(side)], stdin=fd, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, cwd="/", env={"LANG": "C.UTF-8"})
    timer = threading.Timer(25, p.kill)  # it has its own limit on working time; this covers waiting on a slow drive
    timer.start()
    try:
        data = p.stdout.read(MAX_ANSWER + 1)
    finally:
        p.kill()
        p.stdout.close()
        p.wait()
        timer.cancel()
    # only ever a WebP picture, whatever the worker was talked into
    return data if len(data) <= MAX_ANSWER and data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None


def tidy(folder):
    """Drop copies nobody has looked at for a while, then the oldest until they fit."""
    found = []
    with os.scandir(folder) as it:
        for e in it:
            try:
                st = e.stat(follow_symlinks=False)
                found.append((st.st_mtime, st.st_size, e.path))
            except OSError:
                pass
    total, cut = sum(x[1] for x in found), time.time() - KEEP_DAYS * 86400
    for mtime, size, path in sorted(found):
        if mtime >= cut and total <= KEEP_BYTES:
            break
        try:
            os.unlink(path)
            total -= size
        except OSError:
            pass


def _keep(path, data):
    """Save a copy for next time (if it can't be saved, it's just made again)."""
    global _tidied
    tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        tmp.replace(path)
        with _lock:
            due = time.time() - _tidied > 600
            if due:
                _tidied = time.time()
        if due:
            tidy(path.parent)
    except OSError:
        tmp.unlink(missing_ok=True)


@router.get("/api/files/thumb")
def api_thumb(path: str, size: str = "s"):
    """A small copy of a picture (size "s" for lists, "l" for previews), as WebP. 415 if it can't be made."""
    if size not in SIDES:
        raise HTTPException(400, "The size is s or l")
    fd, p, st = browse.open_checked(path)
    try:
        if p.suffix.lower() not in KINDS or st.st_size > MAX_FILE:
            raise HTTPException(415, "No thumbnail for this kind of file")
        # changes when the picture does, so an old copy is never shown for a new picture
        key = hashlib.sha256(f"{p}\0{st.st_dev}\0{st.st_ino}\0{st.st_mtime_ns}\0{st.st_size}\0{size}".encode()).hexdigest()
        kept = M().DATA_DIR / "thumbs" / f"{key}.webp"
        try:
            data = kept.read_bytes()
            os.utime(kept)
        except OSError:
            if key in _bad:
                raise HTTPException(415, "This picture can't be read")
            if not _slots.acquire(timeout=20):
                raise HTTPException(429, "Busy with other pictures. Try again in a moment.")
            try:
                data = _make(fd, SIDES[size])
            finally:
                _slots.release()
            if data is None:
                with _lock:
                    _bad[key] = True
                    while len(_bad) > 5000:
                        _bad.popitem(last=False)
                raise HTTPException(415, "This picture can't be read")
            _keep(kept, data)
    finally:
        os.close(fd)
    return Response(data, media_type="image/webp",
                    headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff",
                             "Content-Security-Policy": "sandbox"})


# --------------------------------------------------------------------------- pinned folders
MAX_PINS = 30
_pins_lock = threading.Lock()


def _pins():
    d = M().upkeep._read("pins.json", {})
    return d if isinstance(d, dict) else {}


def _who(request):
    u = M().security.current_user(request)
    return u["id"] if u else "0" * 16


@router.get("/api/files/pins")
def api_pins(request: Request):
    """The folders this account has pinned, on any machine: {m: machine id ("" for this one), path}."""
    return {"items": _pins().get(_who(request)) or []}


@router.put("/api/files/pins")
def api_set_pins(request: Request, body: dict = Body(...)):
    """Replace this account's pinned folders. They're only shortcuts: opening one is checked like any other folder."""
    items = body.get("items")
    if not isinstance(items, list) or len(items) > MAX_PINS:
        raise HTTPException(400, f"Up to {MAX_PINS} folders can be pinned")
    out = []
    for x in items:
        m, path = (x.get("m"), x.get("path")) if isinstance(x, dict) else (None, None)
        if not isinstance(m, str) or not isinstance(path, str) or not path or len(path) > 4096 or "\0" in path \
                or not (m == "" or M().remote.SID.fullmatch(m)):
            raise HTTPException(400, "That can't be pinned")
        if {"m": m, "path": path} not in out:
            out.append({"m": m, "path": path})
    with _pins_lock:
        d = _pins()
        d[_who(request)] = out
        M().upkeep._write("pins.json", d)
    return {"items": out}


def forget_user(uid):
    """An account was removed: so are its pins."""
    with _pins_lock:
        d = _pins()
        if d.pop(uid, None) is not None:
            M().upkeep._write("pins.json", d)

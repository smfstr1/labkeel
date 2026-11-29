"""
The file browser's reading side: which paths can be shown (inside the browsable folders, nothing on the deny list,
none of LabKeel's own files), folder listings, previews, downloads, checksums and folder sizes. Changing files
(uploads, moves, the Bin) is fileops.py.
"""
import fnmatch
import hashlib
import mimetypes
import os
import re
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

import containers
import fileops
import tls

router = APIRouter()
# names the file browser never shows (config.json → files.deny replaces this list): keys and secrets
DEFAULT_DENY = [".ssh", ".gnupg", ".aws", ".kube", ".password-store", ".env", "*.env",
                "*.pem", "*.key", "id_rsa*", "id_ed25519*", "id_ecdsa*", ".docker", ".git-credentials"]


def M():
    """The main module, looked up when needed (importing it here would be circular)."""
    return sys.modules["main"]


def _deny_re():
    """The file browser's deny list (config.json → files.deny, or DEFAULT_DENY) as one compiled pattern,
    rebuilt only when config.json changes. Lower-case: ".SSH" or "ID_RSA" on a case-insensitive disk
    are the same files."""
    cfg = M()._config
    M().load_config()  # refreshes _config (and clears the compiled pattern) if the file changed
    if cfg["deny"] is None:
        pats = (cfg["data"].get("files") or {}).get("deny", DEFAULT_DENY)
        if not isinstance(pats, list):
            pats = DEFAULT_DENY
        cfg["deny"] = re.compile("|".join(fnmatch.translate(str(p).lower()) for p in pats) or r"(?!)")
    return cfg["deny"]


def _denied(name):
    """True for a name on the deny list (keys, .env files and the like): hidden and never served."""
    return bool(_deny_re().match(name.lower()))


def private_from_mounts(mounts, labels, alone_in_project, browse_root="/browse", data="/data",
                        config="/config/config.json", certs="/certs"):
    """Host folders/files that belong to the dashboard itself, as paths under the file browser.
    Its compose file holds the password and its data folder the session key, so the browser hides them."""
    binds = [m for m in mounts if m.get("Type") == "bind" and m.get("Source") and m.get("Destination")]
    browse = [(m["Source"].rstrip("/") or "/", m["Destination"]) for m in binds
              if m["Destination"].startswith(browse_root.rstrip("/") + "/")]
    config_dir = os.path.dirname(config.rstrip("/"))  # config.json is often mounted as a folder (./config:/config)
    own = {m["Source"] for m in binds if m["Destination"] in (data, config, certs)
           or (config_dir not in ("", "/") and m["Destination"].rstrip("/") == config_dir)}
    files = [f.strip() for f in (labels.get("com.docker.compose.project.config_files") or "").split(",") if f.strip()]
    own.update(files)
    workdir = labels.get("com.docker.compose.project.working_dir")
    if workdir:
        own.add(f"{workdir.rstrip('/')}/.env")  # compose reads variables (like LABKEEL_ADMIN_PASSWORD_HASH) from here
        if alone_in_project:  # the dashboard has a folder of its own: hide all of it
            own.add(workdir)
    out = set()
    for host in own:
        host = host.rstrip("/") or "/"
        for src, dest in browse:
            if src == "/" or host == src or host.startswith(src + "/"):
                out.add(dest + host[len(src):] if src != "/" else dest + host)
    return sorted(out)


_private = {"t": 0.0, "paths": frozenset(), "ok": False}


def private_paths():
    """The dashboard's own files as they appear in the file browser. If Docker can't be asked right
    now, the last answer is kept (and if there's never been one, files aren't served at all) rather
    than briefly treating nothing as private."""
    if time.time() - _private["t"] < 300:
        if not _private["ok"]:
            raise HTTPException(503, "The file browser can't tell which folders are the dashboard's own right now "
                                     "(Docker isn't answering), so it's closed for a moment. Try again shortly.")
        return _private["paths"]
    found, ok, m = set(), True, M()
    try:
        if containers.SELF_ID and containers.docker is not None:
            c = containers.dclient().containers.get(containers.SELF_ID)
            labels = (c.attrs.get("Config") or {}).get("Labels") or {}
            proj = labels.get("com.docker.compose.project")
            alone = bool(proj) and len(containers.dclient().containers.list(all=True, filters={"label": f"com.docker.compose.project={proj}"})) <= 1
            for q in private_from_mounts(c.attrs.get("Mounts") or [], labels, alone, str(m.BROWSE_ROOT), str(m.DATA_DIR),
                                         str(m.CONFIG_PATH), str(tls.USER_CERTS)):
                found.add(Path(q))
                try:
                    found.add(Path(q).resolve())
                except (OSError, RuntimeError):
                    pass
    except Exception:
        ok = False
    for q in (m.load_config().get("files") or {}).get("hide") or []:  # extra folders to hide, as /browse/... paths
        if isinstance(q, str) and q.startswith("/"):
            found.add(Path(q))
    if ok:
        _private.update(t=time.time(), paths=frozenset(found), ok=True)
    elif _private["ok"]:
        _private["t"] = time.time() - 270  # keep the last good answer, ask again in 30 s
    else:
        _private.update(t=time.time() - 285, ok=False)  # ask again in 15 s
        return private_paths()
    return _private["paths"]


def _is_private(p: Path):
    """Whether a path is, or is inside, one of the dashboard's own folders or files."""
    priv = private_paths()
    return bool(priv) and (p in priv or any(q in priv for q in p.parents))


SNAPDIR = ".zfs"  # ZFS snapshot folders: old copies of everything, the dashboard's own files included
# the temporary names fileops uses while it works: .dash-upload-<id>.part, .dash-edit-<id>.tmp,
# .dash-moving-<id> (and a copy's "name.dash-moving-<id>")
WORKING_RE = re.compile(r"\.(.+\.)?dash-(upload|moving|edit)-[0-9a-f]{8,24}(\.part|\.tmp)?")


def _hidden_part(part):
    # also the dashboard's own work in progress: half-uploaded files, copies being made, edits being saved
    """A name the file browser never shows or touches: ZFS snapshot folders, the Bin, the dashboard's own
    half-finished work, and names on the deny list."""
    return part in (SNAPDIR, ".dashboard-trash") or bool(WORKING_RE.fullmatch(part)) or _denied(part)


def safe_path(rel: str) -> Path:
    """A path from the page (relative to the browsable folders), checked and resolved: inside BROWSE_ROOT,
    nothing hidden or private on the way there, and it exists. Raises 400, 403 or 404 otherwise."""
    root = M().BROWSE_ROOT.resolve()
    if rel is not None and not isinstance(rel, str):
        raise HTTPException(400, "Bad path")
    rel = (rel or "").strip().lstrip("/")
    if len(rel) > 4096 or "\x00" in rel:
        raise HTTPException(400, "Bad path")
    try:
        p = (root / rel).resolve()
    except (OSError, RuntimeError, ValueError):  # symlink loops, odd names
        raise HTTPException(400, "Bad path")
    if p != root and root not in p.parents:
        raise HTTPException(403, "Outside the browsable folders")
    for part in p.relative_to(root).parts + Path(rel).parts:
        if part == SNAPDIR:
            raise HTTPException(403, "ZFS snapshot folders (.zfs) aren't browsable here: they hold old copies of "
                                     "everything, including the dashboard's own password and keys")
        if _hidden_part(part):
            raise HTTPException(403, "This path is hidden by the dashboard's deny list")
    unresolved = root / rel
    if _is_private(p) or _is_private(unresolved):
        raise HTTPException(403, "This is the dashboard's own folder (it holds its password and keys), so it's hidden here")
    if not p.exists():
        raise HTTPException(404, "Not found")
    return p


@router.get("/api/files")
def api_files(path: str = ""):
    """One folder's contents for the file browser: folders first, then files, by name. Hidden names,
    the dashboard's own files and links leading outside the browsable folders are left out."""
    root = M().BROWSE_ROOT.resolve()
    if not root.exists():
        return {"path": "", "entries": [], "error": f"Nothing mounted at {M().BROWSE_ROOT}"}
    p = safe_path(path)
    if not p.is_dir():
        raise HTTPException(400, "Not a directory")
    entries, truncated = [], False
    try:
        fd = fileops._open_nofollow(p)  # opened without following links, then checked: nothing outside can be listed
    except PermissionError:
        raise HTTPException(403, "Permission denied")
    except OSError:
        raise HTTPException(409, "The folder changed while opening it. Try again.")
    try:
        if (fileops._real(fd) or p) != p:
            raise HTTPException(409, "The folder changed while opening it. Try again.")
        try:
            names = os.listdir(fd)
        except PermissionError:
            raise HTTPException(403, "Permission denied")
        priv = private_paths()  # the folder itself passed safe_path, so each entry only needs checking on its own
        base = "" if p == root else str(p.relative_to(root)) + "/"
        for i, n in enumerate(names):
            if i >= 5000:
                truncated = True
                break
            if _hidden_part(n) or (priv and (p / n) in priv):
                continue
            try:
                st = os.lstat(n, dir_fd=fd)
            except OSError:
                continue
            if not stat.S_ISLNK(st.st_mode):
                d = stat.S_ISDIR(st.st_mode)
                entries.append({"name": n, "path": base + n, "dir": d, "link": False,
                                "size": None if d else st.st_size, "mtime": st.st_mtime})
                continue
            # links: shown only if they lead somewhere inside the browsable folders
            try:
                tgt = (p / n).resolve()
                if tgt == root or root in tgt.parents:
                    if any(_hidden_part(x) for x in tgt.relative_to(root).parts) or _is_private(tgt):
                        continue
                    ts = tgt.stat()
                    d = stat.S_ISDIR(ts.st_mode)
                    entries.append({"name": n, "path": base + n, "dir": d, "link": True,
                                    "size": None if d else ts.st_size, "mtime": ts.st_mtime})
            except (OSError, RuntimeError):
                pass
    finally:
        os.close(fd)
    entries.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    rel = "" if p == root else str(p.relative_to(root))
    try:
        vfs = os.statvfs(p)
        free = vfs.f_bavail * vfs.f_frsize
    except OSError:
        free = None
    return {"path": rel, "entries": entries, "truncated": truncated, "writable": _writable(p, root), "free": free}


def _writable(p: Path, root: Path):
    """Whether things can be changed in this folder from the dashboard: changing files is on, it's
    inside one of the folders (not the list of them), and it isn't mounted read-only."""
    if not fileops.WRITE or p == root:
        return False
    try:
        return not (os.statvfs(p).f_flag & os.ST_RDONLY) and os.access(p, os.W_OK)
    except OSError:
        return False


def regular_file(p: Path) -> Path:
    """Only plain files: opening a named pipe or a device would hang or misbehave."""
    try:
        mode = p.stat().st_mode
    except OSError:
        raise HTTPException(404, "Not found")
    if stat.S_ISDIR(mode):
        raise HTTPException(400, "Is a directory")
    if not stat.S_ISREG(mode):
        raise HTTPException(400, "Not a regular file")
    return p


def open_checked(rel: str):
    """Open a file for reading, then check the file actually opened is the one that was checked:
    if a folder on the way was swapped for a link between checking and opening, the opened file
    could be somewhere else (the dashboard's own folder, say). Returns (fd, path, stat result)."""
    p = regular_file(safe_path(rel))
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except PermissionError:
        raise HTTPException(403, "Permission denied")
    except OSError:
        raise HTTPException(409, "The file changed while opening it. Try again.")
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise HTTPException(409, "The file changed while opening it. Try again.")
        root = M().BROWSE_ROOT.resolve()
        try:
            real = Path(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:
            real = None
        if real is None:  # no /proc: at least make sure it's the same file that was checked
            now = os.stat(p, follow_symlinks=False)
            if (now.st_dev, now.st_ino) != (st.st_dev, st.st_ino):
                raise HTTPException(409, "The file changed while opening it. Try again.")
        elif (real != root and root not in real.parents) or any(_hidden_part(x) for x in real.relative_to(root).parts) \
                or _is_private(real):
            raise HTTPException(403, "Outside the browsable folders")
        return fd, p, st
    except BaseException:
        os.close(fd)
        raise


class _FdFile(FileResponse):
    """Sends an already-open (and checked) file, and closes it afterwards however the sending ends."""

    def __init__(self, fd, st, **kw):
        self._fd = fd
        super().__init__(f"/proc/self/fd/{fd}", stat_result=st, **kw)

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.close()

    def close(self):
        """Close the file once (sending finished, failed or never started)."""
        fd, self._fd = self._fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass

    def __del__(self):
        self.close()


@router.get("/api/files/preview")
def api_file_preview(path: str):
    """The start of a file for the preview pane: up to 512 KB of text (or just 'binary'), and whether it can be
    edited here."""
    fd, p, st = open_checked(path)
    limit = 512 * 1024
    with os.fdopen(fd, "rb") as f:
        head = f.read(limit)
    size = st.st_size
    if b"\x00" in head[:8192]:
        return {"kind": "binary", "size": size}
    utf8 = True
    try:
        text = head.decode("utf-8")
    except UnicodeDecodeError:
        text, utf8 = head.decode("latin-1"), False
    root = M().BROWSE_ROOT.resolve()
    link = (root / path.strip().lstrip("/")).is_symlink()
    return {"kind": "text", "size": size, "truncated": size > limit, "text": text, "mtime_ns": str(st.st_mtime_ns),
            "editable": utf8 and size <= limit and not link and _writable(p.parent, root)}


# kinds of file a browser would run as a page or script if opened. They're also sandboxed (no scripts,
# no access to the dashboard), but shown as plain text is safer still. SVG pictures stay pictures (an
# <img> never runs their scripts, and opened on their own they're sandboxed).
ACTIVE_TYPES = {"text/html", "application/xhtml+xml", "text/xml", "application/xml", "text/javascript",
                "application/javascript", "application/x-javascript", "text/xsl", "application/xslt+xml", "text/vtt+html"}


@router.get("/api/files/raw")
def api_file_raw(path: str, download: bool = False):
    """A file itself: shown in the browser (pictures, video, text), or downloaded with download=1."""
    fd, p, st = open_checked(path)
    kind = mimetypes.guess_type(p.name)[0] or "text/plain"
    if download:
        # a script someone uploaded is never served under a script's type, so no page here could run it
        risky = kind in ACTIVE_TYPES or kind.endswith(("javascript", "ecmascript"))
        return _FdFile(fd, st, filename=p.name, media_type="application/octet-stream" if risky else kind)
    if kind in ACTIVE_TYPES or (kind != "image/svg+xml" and kind.endswith(("+xml", "/xml", "javascript", "ecmascript"))):
        kind = "text/plain; charset=utf-8"  # a page or script someone uploaded is shown as text, never run
    return _FdFile(fd, st, media_type=kind, headers={"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff",
                                                     "Content-Security-Policy": "sandbox"})


_du_slots = threading.BoundedSemaphore(2)  # sizing a big folder reads every file: two at a time at most
_hash_slots = threading.BoundedSemaphore(2)  # the same for checksums


@router.get("/api/files/hash")
def api_file_hash(path: str):
    """A file's SHA-256: how a copy to or from another machine is checked once it has landed (crosscopy.py)."""
    fd, p, st = open_checked(path)
    if not _hash_slots.acquire(timeout=30):
        os.close(fd)
        raise HTTPException(429, "Already checking two files. Try again in a moment.")
    try:
        h = hashlib.sha256()
        with os.fdopen(fd, "rb", buffering=0) as f:
            while True:
                chunk = f.read(4 * 1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
        return {"sha256": h.hexdigest(), "size": st.st_size}
    finally:
        _hash_slots.release()


@router.get("/api/files/dirsize")
def api_dirsize(path: str):
    """A folder's total size (du), for Folder size. Two at a time at most, and 2 minutes each."""
    p = safe_path(path)
    if not _du_slots.acquire(timeout=1):
        raise HTTPException(429, "Already measuring two folders. Try again when they're done.")
    try:
        r = M().run_bounded(["du", "-sb", "--", str(p)], 120)
        return {"bytes": int(r.stdout.split()[0]), "partial": r.returncode != 0}
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Took longer than 2 minutes")
    except (ValueError, IndexError):
        raise HTTPException(500, "Could not size folder")
    finally:
        _du_slots.release()


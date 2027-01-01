"""
Adding a folder to the Files page from the page itself, and renaming, protecting or removing one (docs/guide.md, docs/servers.md).

A folder shows on the Files page when it's mounted into LabKeel's container under /browse. This writes that line in
LabKeel's own compose file for you, then starts LabKeel again so Docker mounts it. On another machine its agent does
the same with agent.local.yml, the file for your own additions there (git leaves it alone).

Who may: admins, with their password again. On another machine it's off unless LABKEEL_ALLOW_FOLDER_CHANGES=1 is set
there, which can't be done from here.

What it will never show: the system's own folders, hidden folders (keys live in those), LabKeel's own folder, Docker's
data, the folder of apps LabKeel installed, or a whole drive. Where a link really leads is what's checked and mounted.
A new folder is read only unless you say otherwise.

How a change is made, so that a mistake can't leave you without LabKeel:

  1. Only the lines for these folders change. Docker Compose reads the old and the new file, and unless the only
     difference is exactly what was asked for, nothing is saved.
  2. The old file is kept (data/config-history, as in Settings), and a copy beside it until the change has worked.
  3. A short script on the machine, outside LabKeel's container (systemd-run, as for an update), starts LabKeel again.
     The new LabKeel looks at what's mounted, opens each folder, and says so in data/folders.ok.
  4. If it hasn't within WAIT seconds, the script puts the old file back and starts LabKeel with that.

data/folders.json has the change being made and how the last one went; data/folders.sh and folders.log what ran.
"""
import hashlib
import json
import os
import re
import secrets
import shlex
import sys
import threading
import time
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Body, HTTPException, Request

import apps
import browse
import composefile
import configfiles
import containers
import crosscopy
import ctrupdate
import env
import fileops
import selfupdate
import tls

router = APIRouter()
ALLOWED = env.flag("LABKEEL_ALLOW_FOLDER_CHANGES")  # read on another machine, by its agent (machine.py). Off unless turned on.
NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9 ._-]{0,38}[A-Za-z0-9_-])?")
LOCAL = "agent.local.yml"
EXIT_MARK = "LABKEEL-FOLDERS-EXIT"
UNDO = "Putting the old settings back."
WAIT = 90            # seconds the new LabKeel has to say the folders are there
GIVE_UP_AFTER = 600  # a change that hasn't finished by then is reported as lost
MOST = 20            # folders added at once
_lock = threading.Lock()
_watching = threading.Event()


class No(HTTPException):
    def __init__(self, text, status=400):
        super().__init__(status, text)


def M():
    return sys.modules["main"]


def U():
    return sys.modules["upkeep"]


def is_agent():
    """This is an agent on another machine, not LabKeel itself (agent.py is what was started)."""
    return hasattr(sys.modules.get("__main__"), "_start_readings")


def itself():
    return "LabKeel's agent" if is_agent() else "LabKeel"


# --------------------------------------------------------------------------- what's here now
def _self():
    if not containers.SELF_ID:
        raise No("LabKeel isn't running in a Docker container here, so it can't mount folders into itself.", 409)
    try:
        return containers.dclient().containers.get(containers.SELF_ID).attrs
    except Exception as e:
        raise No(f"Couldn't ask Docker about LabKeel's own container ({type(e).__name__}).", 409) from e


def mounted(attrs):
    """The folders on the Files page now: {name: {"path": where it is on the machine, "change": mounted read-write}}."""
    root, out = str(M().BROWSE_ROOT).rstrip("/") + "/", {}
    for m in attrs.get("Mounts") or []:
        dest = (m.get("Destination") or "").rstrip("/")
        name = dest[len(root):]
        if dest.startswith(root) and name and "/" not in name:
            out[name] = {"path": m["Source"] if m.get("Type") == "bind" else None, "change": bool(m.get("RW"))}
    return out


def install(attrs):
    """How LabKeel was started here: {"project", "workdir", "service", "files", "data_host"}. Raises No, saying why
    folders can't be changed from the page."""
    if not M().HOST_NS:
        raise No("LabKeel can't run commands on this machine (LABKEEL_HOST_COMMANDS is off), so it can't add folders.", 409)
    labels = (attrs.get("Config") or {}).get("Labels") or {}
    get = lambda k: labels.get(f"com.docker.compose.{k}") or ""  # noqa: E731
    info = {"project": get("project"), "workdir": get("project.working_dir"), "service": get("service"),
            "files": [f for f in get("project.config_files").split(",") if f],
            "data_host": next((m.get("Source") for m in attrs.get("Mounts") or [] if m.get("Destination") == str(M().DATA_DIR)), None)}
    if not (info["project"] and info["workdir"] and info["service"] and info["files"]):
        raise No("LabKeel wasn't started with Docker Compose, so there's no compose file to add folders to.", 409)
    if not (selfupdate._SAFE_NAME.match(info["project"]) and selfupdate._SAFE_NAME.match(info["service"])
            and all(selfupdate._SAFE_PATH.match(p) for p in [info["workdir"], *info["files"]])):
        raise No("LabKeel's compose project has a name or folder it won't pass to a command.", 409)
    if not info["data_host"] or not selfupdate._SAFE_PATH.match(info["data_host"]):
        raise No("LabKeel's data folder isn't mounted from the machine, so it couldn't tell how a change went.", 409)
    if selfupdate.host(["systemd-run", "--version"], 10).returncode != 0:
        raise No("This machine doesn't run systemd, which LabKeel uses to start itself again. Add the folder to its "
                 "compose file by hand instead.", 409)
    return info


def own_paths(attrs):
    """LabKeel's own files and folders on the machine: the same ones the file browser hides."""
    labels = (attrs.get("Config") or {}).get("Labels") or {}
    proj = labels.get("com.docker.compose.project")
    alone = False
    if proj:
        try:
            alone = len(containers.dclient().containers.list(all=True, filters={"label": f"com.docker.compose.project={proj}"})) <= 1
        except Exception:
            alone = True  # can't tell: hide more, not less
    m = M()
    root = str(m.BROWSE_ROOT)
    whole = {"Type": "bind", "Source": "/", "Destination": f"{root}/x"}
    rest = [x for x in attrs.get("Mounts") or [] if not (x.get("Destination") or "").startswith(root + "/")]
    found = browse.private_from_mounts([*rest, whole], labels, alone, root, str(m.DATA_DIR), str(m.CONFIG_PATH), str(tls.USER_CERTS))
    return [p[len(root) + 2:] for p in found] + _other_labkeels()


def _other_labkeels():
    """The folders of any other LabKeel or agent running on this machine: they hold its keys too."""
    out = []
    try:
        for c in containers.dclient().api.containers(all=True, filters={"label": "com.docker.compose.service"}):
            lb = c.get("Labels") or {}
            if lb.get("com.docker.compose.service") not in ("labkeel", "labkeel-agent"):
                continue
            out += [m["Source"] for m in c.get("Mounts") or []
                    if m.get("Type") == "bind" and m.get("Destination") in ("/data", "/config", "/certs") and m.get("Source")]
            if "agent.compose.yml" in (lb.get("com.docker.compose.project.config_files") or ""):
                out.append(lb.get("com.docker.compose.project.working_dir"))
    except Exception as e:
        print(f"[folders] couldn't look for other LabKeels here: {type(e).__name__}", flush=True)
    return [p for p in out if p and p.startswith("/") and p != "/"]


def _inside(p, top):
    return p == top or p.startswith(top.rstrip("/") + "/")


def _docker_root():
    try:
        return containers.dclient().info().get("DockerRootDir") or "/var/lib/docker"
    except Exception:
        return "/var/lib/docker"


def wrong(path, own, docker_root="/var/lib/docker"):
    """Why this folder can't be shown in Files, or None. Looks only at the path: see real() for where it leads."""
    if not apps.SAFE_PATH_RE.match(path) or "//" in path or ".." in path.split("/"):
        return "LabKeel can't use that folder's name. It can have letters, numbers, spaces and . _ + @ - in it."
    if path == "/":
        return "That's the whole machine. Choose a folder inside it."
    parts = path.strip("/").split("/")
    if any(x.startswith(".") for x in parts):
        return "LabKeel won't show hidden folders: they often hold keys and passwords."
    if any(browse._denied(x) for x in parts):
        return "That's on LabKeel's list of names it never shows (files.deny in config.json)."
    if any(_inside(path, o) for o in own):
        return "That's LabKeel's own folder. It holds its passwords and keys, so it stays hidden."
    if _inside(path, docker_root):
        return "That's where Docker keeps its own files, so LabKeel won't show it."
    base = apps.APPS_DIR.rstrip("/")
    if _inside(base, path) or (path.startswith(base + "/") and path.count("/") == base.count("/") + 1):
        return "That holds the compose files of apps LabKeel installed. Choose a folder inside one of them, such as its data."
    if any(_inside(path, d) for d in apps.NEVER_LOOK) or (path not in apps.STARTS and apps._bad_dir(path, allow_parent=True)):
        return "LabKeel won't show that one: it holds the system's own files, which can include passwords."
    if len(parts) < 2:
        return "That's a whole drive, or a top-level folder. Choose a folder inside it."
    return None


def real(path):
    """Where a folder on the machine really is, with any links followed, or None if there's no folder there."""
    r = selfupdate.host(["readlink", "-e", "--", path], 10)
    p = (r.stdout or "").rstrip("\n")
    if r.returncode != 0 or not p.startswith("/"):
        return None
    return p if selfupdate.host(["test", "-d", p], 10).returncode == 0 else None


def usable(path, own, docker_root):
    """The folder to mount for what was chosen, checked. Raises No with the reason."""
    if not isinstance(path, str) or not path.strip().startswith("/"):
        raise No("Choose a folder, or type where it is, starting with /.")
    p = "/" + path.strip().strip("/")
    no = wrong(p, own, docker_root)
    if no:
        raise No(no)
    r = real(p)
    if not r:
        raise No(f"There's no folder at {p}. Check the spelling.", 404)
    no = wrong(r, own, docker_root)
    if no:
        raise No(f"{p} leads to {r}. {no}" if r != p else no)
    return r


def name_ok(name):
    n = name.strip() if isinstance(name, str) else ""
    if not NAME_RE.fullmatch(n):
        raise No("A name needs to start with a letter or number, and can have spaces, dots and dashes. 40 characters at most.")
    if browse._hidden_part(n):
        raise No(f"LabKeel hides anything called {n}. Choose another name.")
    return n


# --------------------------------------------------------------------------- folders to offer
HOME_NAMES = ("documents", "pictures", "photos", "videos", "movies", "films", "music", "downloads", "projects", "media", "books",
              "audiobooks", "games", "backups", "shared", "public", "work", "notes")
SKIP = ("lost+found", "docker", "containers", "snap", "swap", "tmp", "proc", "sys", "containerd")


def found(attrs):
    """Folders on this machine you're likely to want: what's at the top of each pool and drive, and the usual ones in
    people's home folders. Only names are looked at. [{"path", "size" (a dataset's, or null)}]"""
    own, droot = own_paths(attrs), _docker_root()
    have = {f["path"] for f in mounted(attrs).values()}
    pl = apps.places()["places"]
    tops = [p["path"].rstrip("/") for p in pl if p["kind"] == "drive" or (p["kind"] == "zfs" and p["dataset"] == p["pool"])]
    out = []

    def shared_out(paths):  # a few from each place in turn, so one drive with a lot on it doesn't hide the rest
        by = {}
        for p in paths:
            by.setdefault(p.rsplit("/", 1)[0], []).append(p)
        return [g[i] for i in range(max(map(len, by.values()), default=0)) for g in by.values() if i < len(g)]

    def look(where, depth):
        r = selfupdate.host(["find", *where, "-mindepth", str(depth), "-maxdepth", str(depth), "-type", "d", "-print"], 10)
        return sorted((r.stdout or "").splitlines()[:2000], key=str.lower)
    if tops:
        out += [p for p in look(tops, 1) if p.rsplit("/", 1)[-1].lower() not in SKIP]
    out += [p for p in look(["/home"], 2) if p.rsplit("/", 1)[-1].lower() in HOME_NAMES]
    out += [p for p in look(["/mnt", "/srv"], 1) + look(["/media"], 2) if p.rsplit("/", 1)[-1].lower() not in SKIP]
    sizes = {}
    r = selfupdate.host(["zfs", "list", "-Hp", "-o", "mountpoint,used"], 10)
    for ln in (r.stdout or "").splitlines() if r.returncode == 0 else []:
        mp, _, used = ln.rpartition("\t")
        if used.isdigit():
            sizes[mp] = int(used)
    out = shared_out([p for p in dict.fromkeys(out) if p not in have and not wrong(p, own, droot)])
    return [{"path": p, "size": sizes.get(p)} for p in out[:12]]


# --------------------------------------------------------------------------- the compose file's lines
def _entry(name):
    root = re.escape(str(M().BROWSE_ROOT).rstrip("/"))
    return re.compile(rf"""^(\s*-\s+)(["']?)([^"'#\r\n]+?):({root}/{re.escape(name)})/?(?::([A-Za-z,]+))?\2(\s*(?:\s\#[^\r\n]*)?)([\r\n]*)$""")


def _line(path, name, change, others=()):
    """The mount, as compose writes it: "/tank/media:/browse/media:ro"."""
    opts = [*others, *([] if change else ["ro"])]
    v = f"{path}:{str(M().BROWSE_ROOT).rstrip('/')}/{name}" + (f":{','.join(opts)}" if opts else "")
    return v if re.fullmatch(r"[A-Za-z0-9/._:,+-]+", v) else f'"{v}"'


def with_folders(text, service, add=(), change=None, remove=None):
    """The compose file's text with folders added ([{"path", "name", "change"}]), one changed ((name, {"name",
    "change"})) or one removed (its name). Every other line stays exactly as it was. Raises CantTidy if the file is
    written in a way LabKeel won't touch."""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += nl
    start, end, indent = composefile.find_service(lines, service)
    key = composefile._key_line(lines, start + 1, end, indent, "volumes")
    if key is not None and composefile._content(lines[key]).split(":", 1)[1].split("#", 1)[0].strip():
        raise composefile.CantTidy("Its volumes: section is written on one line, which LabKeel won't rewrite.")
    # the section's lines: a list's dashes may sit as far left as the word volumes itself
    first, last, dash = key, key, None
    for i in range(key + 1 if key is not None else end, end):
        s = composefile._content(lines[i])
        if s is None:
            continue
        ind = composefile._indent(s)
        if ind < indent or (ind == indent and not s.lstrip().startswith("-")):
            break
        if not s.lstrip().startswith("-") and dash is None:
            raise composefile.CantTidy("Its volumes: section isn't a list LabKeel can read.")
        dash = ind if dash is None else dash
        last = i
    old = change[0] if change else remove
    if old is not None:
        rx = _entry(old)
        at = [i for i in range((first or 0) + 1, last + 1) if rx.match(lines[i])] if key is not None else []
        if len(at) != 1:
            raise composefile.CantTidy(f"The line for {old} is written in a way LabKeel won't change.")
        m = rx.match(lines[at[0]])
        if remove is not None:
            del lines[at[0]]
            if not any(composefile._content(x) is not None for x in lines[key + 1:last]):
                del lines[key]  # it was the only one, and an empty section isn't allowed
        else:
            keep = [o for o in (m[5] or "").split(",") if o and o not in ("ro", "rw")]
            lines[at[0]] = m[1] + _line(m[3], change[1]["name"], change[1]["change"], keep) + m[6] + m[7]
    if add:
        if key is None:
            at = end
            while composefile._content(lines[at - 1]) is None:
                at -= 1
            new, dash = [f"{' ' * indent}volumes:{nl}"], indent + 2
        else:
            at, new = last + 1, []
        dash = indent + 2 if dash is None else dash
        lines[at:at] = new + [f"{' ' * dash}- {_line(f['path'], f['name'], f['change'])}{nl}" for f in add]
    return "".join(lines)


NEW_LOCAL = """\
# The folders this machine shares with LabKeel's Files page, and whether LabKeel may change files in them.
# LabKeel made this file when you added a folder. It's yours to change (see agent.local.example.yml).

services:
  {service}:
    environment:
      - LABKEEL_ALLOW_FILE_CHANGES={write}   # 1 = upload, rename, move and delete files in these folders from Files
"""


def _compose(info, files):
    args = ["docker", "compose", "-p", info["project"], "--project-directory", info["workdir"]]
    for f in files:
        args += ["-f", f]
    return args


def _resolved(info, files):
    """The whole project as Docker Compose reads it, with this service's volumes taken out: (the rest, {target: (type,
    source, read only)})."""
    r = selfupdate.host(_compose(info, files) + ["config", "--format", "json"], 30)
    if r.returncode != 0:
        raise composefile.CantTidy(f"Docker Compose couldn't read it: {selfupdate._err(r)[0]}")
    try:
        d = json.loads(r.stdout)
        vols = d["services"][info["service"]].pop("volumes", None) or []
        return d, {v["target"]: (v.get("type"), v.get("source"), bool(v.get("read_only"))) for v in vols}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise composefile.CantTidy("Docker Compose's answer about it couldn't be read.") from e


def _cat(path):
    r = selfupdate.host(["cat", "--", path], 15)
    if r.returncode != 0:
        raise composefile.CantTidy(f"Couldn't read {path}: {selfupdate._err(r)[0]}")
    return r.stdout


def _which_file(info, name=None):
    """(the file to change, its text or None if it's to be made, the files to start with afterwards). A folder that's
    there already is changed where it's written; a new one goes in LabKeel's own compose file, or agent.local.yml."""
    files = info["files"]
    if name is not None:
        rx = _entry(name)
        for f in files:
            text = _cat(f)
            if any(rx.match(ln) for ln in text.splitlines(keepends=True)):
                return f, text, files
        raise composefile.CantTidy(f"The line for {name} is written in a way LabKeel won't change.")
    if not is_agent():
        return files[0], _cat(files[0]), files
    mine = next((f for f in files if PurePosixPath(f).name == LOCAL), None)
    if mine:
        return mine, _cat(mine), files
    path = f"{info['workdir'].rstrip('/')}/{LOCAL}"
    if selfupdate.host(["test", "-e", path], 10).returncode == 0:
        raise composefile.CantTidy(f"{path} is there, but the agent wasn't started with it. Start it once with "
                                   f"docker compose -f agent.compose.yml -f {LOCAL} up -d, then try again.")
    return path, None, [*files, path]


def prepare(info, now, wanted, add=(), change=None, remove=None):
    """Work out and check the new file, without saving it: {"file", "text", "old", "files"}. `now` and `wanted` are the
    folders before and after, as mounted() gives them."""
    path, old, files = _which_file(info, change[0] if change else remove)
    if old is not None and selfupdate.host(["test", "-L", path], 10).returncode == 0:
        raise composefile.CantTidy(f"{path} is a link to another file, which LabKeel won't replace.")
    base = old if old is not None else NEW_LOCAL.format(service=info["service"], write=int(fileops.WRITE))
    text = with_folders(base, info["service"], add, change, remove)
    rest, vols = _resolved(info, info["files"])
    copy = configfiles._beside(path, "check")
    try:
        r = selfupdate.host(["sh", "-c", 'rm -f -- "$1" && umask 077 && cat > "$1"', "sh", copy], 15, input=text)
        if r.returncode != 0:
            raise composefile.CantTidy(f"Couldn't write next to it: {selfupdate._err(r)[0]}")
        rest2, vols2 = _resolved(info, [copy if f == path else f for f in files])
    finally:
        selfupdate.host(["rm", "-f", "--", copy], 10)
    if old is None:  # the new file repeats this one setting as it is now
        for d in (rest, rest2):
            (d["services"][info["service"]].get("environment") or {}).pop("LABKEEL_ALLOW_FILE_CHANGES", None)
    root = str(M().BROWSE_ROOT).rstrip("/")
    expect = dict(vols)
    for n in now.keys() - wanted.keys():
        expect.pop(f"{root}/{n}", None)
    for n, f in wanted.items():
        if now.get(n) != f:
            expect[f"{root}/{n}"] = ("bind", f["path"], not f["change"])
    if rest2 != rest or vols2 != expect:
        raise composefile.CantTidy("Docker Compose didn't read the new file as expected, so it was left as it was. "
                                   "It may have been changed since LabKeel last started.")
    return {"file": path, "text": text, "old": old, "files": files}


# --------------------------------------------------------------------------- making the change
def _data(name):
    return Path(M().DATA_DIR) / name


def _load():
    d = U()._read("folders.json", {})
    return d if isinstance(d, dict) else {}


def _private(name, text):
    p = _data(name)
    p.unlink(missing_ok=True)
    with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(text)


def script(info, plan, job):
    """What runs on the machine: start LabKeel again, wait for it to say the folders are there, or undo it all."""
    q, data = shlex.quote, info["data_host"]
    up = lambda files: " ".join(q(a) for a in [*_compose(info, files), "up", "-d", "--no-build", "--no-deps", info["service"]])  # noqa: E731
    path, kept = plan["file"], configfiles._beside(plan["file"], "old")
    ours = hashlib.sha256(plan["text"].encode()).hexdigest()
    back = f"mv -f -- {q(kept)} {q(path)}" if plan["old"] is not None else f"rm -f -- {q(path)}"
    return "\n".join([
        "#!/bin/sh",
        "# Written by LabKeel (folders.py) to change the folders on its Files page. Safe to delete.",
        "set -u",
        f"exec >>{q(data + '/folders.log')} 2>&1",
        f"export PATH={q(selfupdate.HOST_PATH)}",
        f"cd {q(info['workdir'])} || exit 1",
        "sleep 1",  # let the page have its answer first
        f"if {up(plan['files'])}; then",
        "  n=0",
        f"  while [ $n -lt {WAIT} ]; do",
        f"    if [ \"$(cat {q(data + '/folders.ok')} 2>/dev/null)\" = {q(job)} ]; then",
        f"      rm -f -- {q(kept)}",
        f"      echo '{EXIT_MARK} 0'",
        "      exit 0",
        "    fi",
        "    n=$((n+2)); sleep 2",
        "  done",
        "  echo \"It didn't start properly with the change.\"",
        "fi",
        f"echo '{UNDO}'",
        # only if it's still the file LabKeel wrote: never over an edit of yours
        f"if [ \"$(sha256sum < {q(path)} | cut -d' ' -f1)\" = {ours} ]; then {back}; else echo 'The file has been edited since, so it was left.'; fi",
        up(info["files"]),
        f"echo '{EXIT_MARK} 1'",
        ""])


def busy():
    """Something that a restart would cut short, or None."""
    if any(j.get("state") in fileops.ACTIVE for j in list(fileops._jobs.values())) or \
            any(j.get("state") in crosscopy.ACTIVE for j in list(crosscopy._jobs.values())):
        return "Files are being moved or copied. Wait for that to finish, then try again."
    if any(j.get("state") == "running" for j in [*list(apps._jobs.values()), *list(ctrupdate._jobs.values())]):
        return "An app is being installed or updated. Wait for that to finish, then try again."
    if any(j.get("state") == "running" for j in list(getattr(sys.modules.get("majorup"), "_jobs", {}).values())):
        return "An app is being moved to a new version. Wait for that to finish, then try again."
    if selfupdate.running():
        return "LabKeel is updating itself. Wait for that to finish, then try again."
    return None


def begin(info, plan, wanted, what, says, renamed=None):
    """Save the file and hand the script to systemd. Returns the change's id, for the page to ask after."""
    finish_if_done()
    with _lock:
        d = _load()
        if d.get("pending"):
            raise No("LabKeel is already changing its folders. Give it a moment.", 409)
        path, job = plan["file"], secrets.token_hex(8)
        new, kept = configfiles._beside(path, "new"), configfiles._beside(path, "old")
        like = path if plan["old"] is not None else info["files"][0]
        if plan["old"] is not None:
            configfiles._keep({"id": "labkeel" if not is_agent() else "agent", "path": path}, plan["old"])
        write = 'rm -f -- "$1" && umask 077 && cat > "$1" && chown --reference="$2" "$1" && chmod --reference="$2" "$1"'
        r = selfupdate.host(["sh", "-c", write, "sh", new, like], 20, input=plan["text"])
        if r.returncode != 0:
            selfupdate.host(["rm", "-f", "--", new], 10)
            raise No(f"Couldn't write next to {path}: {selfupdate._err(r)[0]}", 502)
        if plan["old"] is not None and _cat(path) != plan["old"]:
            selfupdate.host(["rm", "-f", "--", new], 10)
            raise No(f"{path} changed while LabKeel was working on it. Try again.", 409)
        who = (sys.modules["security"].ACTOR.get() or {}).get("user")
        _data("folders.ok").unlink(missing_ok=True)
        _private("folders.sh", script(info, plan, job))
        _private("folders.log", f"{says}, asked for by {who or 'someone'}.\n")
        d["pending"] = {"id": job, "t": time.time(), "by": who, "what": what, "says": says, "wanted": wanted, "renamed": renamed}
        U()._write("folders.json", d)
        swap = ('cp -p --remove-destination -- "$2" "$3" && ' if plan["old"] is not None else "") + 'mv -f -- "$1" "$2"'
        r = selfupdate.host(["sh", "-c", swap, "sh", new, path, kept], 20)
        if r.returncode == 0:
            r = selfupdate.host(["systemd-run", "--unit", f"labkeel-folders-{job}", "--collect", "--description",
                                 "LabKeel changing its folders", "/bin/sh", f"{info['data_host']}/folders.sh"], 30)
            if r.returncode != 0:  # nothing has restarted: put the file back now
                selfupdate.host(["mv", "-f", "--", kept, path] if plan["old"] is not None else ["rm", "-f", "--", path], 10)
        if r.returncode != 0:
            selfupdate.host(["rm", "-f", "--", new, kept], 10)
            d.pop("pending")
            U()._write("folders.json", d)
            raise No(f"Couldn't restart {itself()}, so nothing was changed: {selfupdate._err(r)[0]}", 502)
    _watch()
    return job


def _exit_code(text):
    m = re.search(rf"^{EXIT_MARK} (\d+)\s*$", text, re.M)
    return int(m.group(1)) if m else None


def _why(text):
    """The line that says what went wrong: the last one before it was undone."""
    lines = [x.strip() for x in text.split(UNDO)[0].splitlines()[1:] if x.strip() and not x.startswith(EXIT_MARK)]
    return lines[-1][:300].rstrip(".") + "." if lines else "It stopped with an error."


def finish_if_done():
    """If the script has written its result, record how it went, once."""
    with _lock:
        d = _load()
        p = d.get("pending")
        if not p:
            return
        try:
            text = _data("folders.log").read_text(errors="replace")
        except OSError:
            text = ""
        code = _exit_code(text)
        if code is None and time.time() - p.get("t", 0) < GIVE_UP_AFTER:
            return
        if code is None:  # the script itself was cut short (the machine lost power, say): go by what's here now
            try:
                code = 0 if as_wanted(p) else None
            except Exception:
                code = None
        why = None if code == 0 else f"{_why(text)} The old settings are back." if code is not None else \
            "It didn't finish. The compose file may still have the change in it: the old one is kept in LabKeel's data folder, config-history."
        d.pop("pending")
        d["last"] = {"id": p["id"], "t": time.time(), "ok": code == 0, "detail": why}
        U()._write("folders.json", d)
        if code == 0 and p.get("renamed"):
            _bin_renamed(*p["renamed"])
    actor = sys.modules["security"].ACTOR
    token = actor.set({"user": p.get("by")} if p.get("by") else None)
    try:
        if code == 0:
            U().log("settings", p["says"])
        else:
            U().log("error", f"Changing the folders in Files didn't work. {why}")
    finally:
        actor.reset(token)


def _bin_renamed(old, new):
    """Things in the Bin remember where they came from: follow a folder to its new name, so they can still be put back."""
    top = lambda p: new + p[len(old):] if p == old or p.startswith(old + "/") else p  # noqa: E731
    with fileops._lock:
        items = fileops._index()
        for x in items:
            x["from"], x["trash"] = top(x["from"]), top(x["trash"])
        fileops._save_index(items)


def _watch():
    if _watching.is_set():
        return
    _watching.set()

    def loop():
        try:
            while _load().get("pending"):
                time.sleep(1)
                finish_if_done()
        except Exception as e:
            print(f"[folders] watching the change failed: {type(e).__name__}: {e}", flush=True)
        finally:
            _watching.clear()
    threading.Thread(target=loop, daemon=True, name="folders.watch").start()


def as_wanted(p):
    """Whether this container has just the folders that were asked for, and can open each one."""
    if mounted(_self()) != p["wanted"]:
        return False
    for n in p["wanted"]:
        os.listdir(Path(M().BROWSE_ROOT) / n)
    return True


def resume():
    """At start-up (LabKeel and the agent): if this is the container a change was waiting for, say it worked."""
    p = _load().get("pending")
    if not p:
        return
    try:
        if as_wanted(p):
            _private("folders.ok", p["id"])
    except Exception as e:
        print(f"[folders] couldn't open the new folders: {type(e).__name__}: {e}", flush=True)
    _watch()


# --------------------------------------------------------------------------- the API (admins only)
def _sign_in_on(request):
    """Without sign-in anyone who can reach the page could show themselves the machine's files."""
    if not request.scope.get("labkeel.forwarded") and not sys.modules["security"].enabled():
        raise No("Adding folders needs sign-in. Set up an account first.", 403)


@router.get("/api/folders")
def api_folders(request: Request):
    """The folders on the Files page and where they are, whether they can be changed here, and how the last change went."""
    finish_if_done()
    d = _load()
    out = {"possible": False, "why_not": None, "write": fileops.WRITE, "folders": [],
           "job": {"running": (d.get("pending") or {}).get("id"), "last": d.get("last")}}
    try:
        attrs = _self()
        out["folders"] = [{"name": n, **f} for n, f in sorted(mounted(attrs).items())]
        _sign_in_on(request)
        install(attrs)
        out["possible"] = True
    except HTTPException as e:
        out["why_not"] = e.detail
    return out


@router.get("/api/folders/found")
def api_found(request: Request):
    _sign_in_on(request)
    attrs = _self()
    install(attrs)
    return {"folders": found(attrs)}


@router.get("/api/folders/look")
def api_look(request: Request, path: str = ""):
    """The folders inside one, to choose from: names only, never files."""
    _sign_in_on(request)
    attrs = _self()
    install(attrs)
    try:
        d = apps.browse_folders(path)
    except HTTPException as e:
        if e.status_code == 404:
            raise No(f"There's no folder at {path}. Check the spelling.", 404) from e
        raise
    own, droot = own_paths(attrs), _docker_root()
    d["folders"] = [f for f in d["folders"] if not any(_inside(f["path"], x) for x in [*own, droot])]
    return d


@router.get("/api/folders/check")
def api_check(request: Request, path: str = ""):
    """Whether a folder could be added: its real place, or an error saying why not."""
    _sign_in_on(request)
    attrs = _self()
    install(attrs)
    p = usable(path, own_paths(attrs), _docker_root())
    if any(f["path"] == p for f in mounted(attrs).values()):
        raise No("That one is in Files already.", 409)
    return {"path": p}


@router.post("/api/folders/save")
def api_save(request: Request, body: dict = Body(...)):
    """Add folders ({"what": "add", "folders": [{"path", "name", "change"}]}), change one ({"what": "edit", "root",
    "folders": [{"name", "change"}]}) or take one off the page ({"what": "hide", "root"}). LabKeel restarts to do it."""
    what, given, root = body.get("what"), body.get("folders"), body.get("root")
    if what not in ("add", "edit", "hide"):
        raise No("Nothing to do.")
    if what != "hide" and not (isinstance(given, list) and 1 <= len(given) <= (MOST if what == "add" else 1)
                               and all(isinstance(f, dict) for f in given)):
        raise No(f"Choose between 1 and {MOST} folders.")
    _sign_in_on(request)
    attrs = _self()
    info, now = install(attrs), mounted(attrs)
    if what != "add" and not (isinstance(root, str) and root in now):
        raise No("That folder isn't in Files any more.", 404)
    sys.modules["security"].confirm_password(request, body.get("password"))
    stop = busy()
    if stop:
        raise No(stop, 409)
    wanted, add, change, renamed = dict(now), [], None, None
    if what == "add":
        own, droot = own_paths(attrs), _docker_root()
        for f in given:
            p, n = usable(f.get("path"), own, droot), name_ok(f.get("name"))
            if any(x["path"] == p for x in wanted.values()):
                raise No(f"{p} is in Files already.", 409)
            if n.lower() in (x.lower() for x in wanted):
                raise No(f"There's already a folder called {n} here. Give this one another name.", 409)
            add.append({"path": p, "name": n, "change": f.get("change") is True and fileops.WRITE})
            wanted[n] = {k: add[-1][k] for k in ("path", "change")}
        says = "Added " + ", ".join(f"{f['path']} to Files as {f['name']} ({'can be changed' if f['change'] else 'read only'})" for f in add)
    else:
        was = wanted.pop(root)
        if was["path"] is None:
            raise No("That one is a Docker volume rather than a folder, so it can only be changed in the compose file.", 409)
        says = f"Removed {root} from Files (nothing in it was deleted)"
        if what == "edit":
            n = name_ok(given[0].get("name"))
            if n.lower() in (x.lower() for x in wanted):
                raise No(f"There's already a folder called {n} here. Give this one another name.", 409)
            # with changing files off altogether, what this folder allowed is left as it was
            new = {"path": was["path"], "change": given[0].get("change") is True if fileops.WRITE else was["change"]}
            if (n, new) == (root, was):
                return {"ok": True, "id": None}
            wanted[n], change = new, (root, {"name": n, "change": new["change"]})
            renamed = [root, n] if n != root else None
            says = f"Changed {root} in Files" + (f": it's now called {n}" if renamed else "") + \
                (f"{',' if renamed else ':'} {'files in it can be changed' if new['change'] else 'read only'}" if new["change"] != was["change"] else "")
    try:
        plan = prepare(info, now, wanted, add, change, root if what == "hide" else None)
    except composefile.CantTidy as e:
        raise No(f"LabKeel can't change its compose file: {e}", 409) from e
    return {"ok": True, "id": begin(info, plan, wanted, what, says, renamed)}

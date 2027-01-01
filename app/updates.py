"""
Image update checks: is a newer image out for what each container runs?

For each image a container uses, LabKeel asks the image's registry which digest its tag points to now, and
compares that with the digest the container's image was pulled as. It's one HEAD request per image (these
don't count towards Docker Hub's pull limit), made anonymously, a few at a time. Nothing is downloaded or
changed: updating stays your call (`docker compose pull` and `docker compose up -d`).

Works with Docker Hub, GHCR, lscr.io, Quay and any registry that follows the OCI distribution spec and lets
anyone read public images with a token from its own sign-in service.

Each image ends up with one status:
  current  the container runs what the tag points to now
  update   the tag points to a newer image than the container runs
  pinned   the container names an exact digest (image@sha256:…), so it never changes by itself
  local    built or loaded on this machine, not pulled from a registry: nothing to compare with
  unknown  the registry won't show it without a login: a private image, or (with Docker's containerd image
           store, which records a digest even for local builds) one that only exists on this machine
  error    the check failed (registry down, tag deleted, rate limited…); `detail` says which

A tag such as "v3" never moves on to version 4, so a container on it can be "current" with a whole new version out.
find_major looks for that separately (see "new major versions" below). It's told apart from an ordinary update
because a major version often needs something done by hand first.

Results are kept in the database (table image_checks, see db.py), so they survive restarts and the page
reads them without waiting on any registry. The check runs on a schedule (Settings → Containers) as
an asyncio task, and on demand from the Containers page.
"""
import asyncio
import hashlib
import json
import re
import sys
import time
from dataclasses import dataclass

import httpx
from fastapi import APIRouter, HTTPException, Request

import containers
import db
from version import USER_AGENT

router = APIRouter()

CONCURRENCY = 4              # registries asked at once
TIMEOUT = httpx.Timeout(15.0, connect=10.0)
MAX_IMAGES = 300             # per check; far more than a homelab runs
MAX_BODY = 1 << 20           # the most we read of any registry answer (tokens and manifests are a few KB)
START_DELAY = 120            # seconds after start-up before the first scheduled check
RETRY_AFTER_FAILURE = 1800   # a scheduled check that failed outright is tried again after this long
MANUAL_WAIT = 90             # how long "Check now" waits for an answer before saying it's still going
ACCEPT = ", ".join((
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
))
STATUSES = ("current", "update", "pinned", "local", "unknown", "error")   # as the database's CHECK allows
NEEDS_LOGIN = ("The registry won't show this image without a login: it's private, or it was only ever built "
               "on this machine")


def U():
    """The upkeep module (settings, activity log, alerts), looked up when needed."""
    return sys.modules["upkeep"]


# --------------------------------------------------------------------------- image names
@dataclass(frozen=True)
class Ref:
    """An image name, split up the way Docker reads it."""
    registry: str          # "docker.io", "ghcr.io", "lscr.io", "registry.example.com:5000"
    repo: str              # "library/nginx", "linuxserver/plex"
    tag: str | None        # "latest", "1.27-alpine"; None when only a digest is given
    digest: str | None     # "sha256:…" when the name pins one

    @property
    def api_host(self):
        """Where the registry's API answers (Docker Hub's isn't at docker.io)."""
        return "registry-1.docker.io" if self.registry == "docker.io" else self.registry


_HOST = re.compile(r"^(?:localhost|[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*)(?::\d{1,5})?$")
_COMPONENT = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
_REPO = re.compile(rf"^{_COMPONENT}(?:/{_COMPONENT})*$")
_TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")
_DIGEST = re.compile(r"^sha256:[a-f0-9]{64}$")
_DOCKER_HUB = ("docker.io", "index.docker.io", "registry-1.docker.io", "registry.hub.docker.com")


def parse_ref(text):
    """'nginx' → Ref('docker.io', 'library/nginx', 'latest', None). None if it isn't a valid image name.

    The first part is a registry only if it has a dot or a port, or is 'localhost' (Docker's own rule), so
    'linuxserver/plex' is on Docker Hub and 'ghcr.io/home-assistant/home-assistant:stable' is on GHCR."""
    if not isinstance(text, str) or not 0 < len(text) <= 512:
        return None
    rest, _, digest = text.partition("@")
    if digest and not _DIGEST.match(digest):
        return None
    first, slash, remainder = rest.partition("/")
    if slash and ("." in first or ":" in first or first == "localhost"):
        registry, path = first.lower(), remainder
    else:
        registry, path = "docker.io", rest
    tag = None
    if ":" in path.rsplit("/", 1)[-1]:
        path, tag = path.rsplit(":", 1)
    if registry in _DOCKER_HUB:
        registry = "docker.io"
        if "/" not in path:
            path = "library/" + path   # official images: 'nginx' is 'library/nginx'
    if not _HOST.match(registry) or not _REPO.match(path) or (tag is not None and not _TAG.match(tag)):
        return None
    if tag is None and not digest:
        tag = "latest"
    return Ref(registry, path, tag, digest or None)


def local_digests(repo_digests, ref):
    """The digests an image was pulled as, from the same registry and repository as `ref`.
    (Docker keeps them in the image's RepoDigests: ['nginx@sha256:…', ...].)"""
    out = set()
    for rd in repo_digests or ():
        name, _, digest = str(rd).partition("@")
        r = parse_ref(name)
        if r and (r.registry, r.repo) == (ref.registry, ref.repo) and _DIGEST.match(digest):
            out.add(digest)
    return out


# --------------------------------------------------------------------------- asking the registry
class DockerUnavailable(Exception):
    """Docker couldn't be asked which images are in use, so nothing was checked."""


class CheckFailed(Exception):
    """The registry couldn't tell us. `status` is 'unknown' (needs a login) or 'error'; `detail` is for people."""

    def __init__(self, status, detail):
        super().__init__(detail)
        self.status, self.detail = status, detail


class TagMissing(CheckFailed):
    """The registry answered, and it has no such tag."""


async def _read_capped(resp):
    """A response body, refusing anything bigger than MAX_BODY (a registry has no reason to send more)."""
    chunks, size = [], 0
    async for chunk in resp.aiter_bytes():
        size += len(chunk)
        if size > MAX_BODY:
            raise CheckFailed("error", "The registry sent far more than expected, so its answer was ignored")
        chunks.append(chunk)
    return b"".join(chunks)


_PARAM = re.compile(r'(\w+)="([^"]*)"')


async def _token(http, challenge, ref):
    """An anonymous pull token, from the sign-in service the registry's 401 answer names. None if the registry
    wants a password (Basic) or the service won't give one."""
    scheme, _, params = challenge.partition(" ")
    if scheme.lower() != "bearer":
        return None
    p = dict(_PARAM.findall(params))
    realm = p.get("realm", "")
    if not realm.startswith("https://"):
        return None  # never follow a registry's hint to plain HTTP (or anywhere that isn't a web address)
    params = {"scope": p.get("scope") or f"repository:{ref.repo}:pull"}
    if p.get("service"):
        params["service"] = p["service"]
    async with http.stream("GET", realm, params=params) as r:
        if r.status_code != 200:
            return None
        body = await _read_capped(r)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return None
    tok = (data.get("token") or data.get("access_token")) if isinstance(data, dict) else None
    return tok if isinstance(tok, str) and 0 < len(tok) < 16384 else None


async def _ask(http, ref, what):
    """HEAD one manifest (`what` is a tag or a digest), signing in anonymously if asked. Returns the answer, and the
    address and headers that got it.

    A registry may send us to another (lscr.io sends you to GHCR) and that one may want its own token, so this
    follows up to three sign-ins, once per host."""
    url = f"https://{ref.api_host}/v2/{ref.repo}/manifests/{what}"
    headers = {"Accept": ACCEPT}
    tried = set()
    for _ in range(3):
        r = await http.head(url, headers=headers)
        if r.status_code != 401:
            break
        host = r.url.host
        if host in tried:
            raise CheckFailed("unknown", NEEDS_LOGIN)
        tried.add(host)
        token = await _token(http, r.headers.get("www-authenticate", ""), ref)
        if not token:
            raise CheckFailed("unknown", NEEDS_LOGIN)
        headers = {"Accept": ACCEPT, "Authorization": f"Bearer {token}"}
        url = str(r.url)  # the registry that actually answered, after any redirect
    return r, url, headers


async def remote_digest(http, ref):
    """The digest `ref`'s tag points to now. Raises CheckFailed if the registry can't say."""
    r, url, headers = await _ask(http, ref, ref.tag)
    code = r.status_code
    if code in (401, 403):
        raise CheckFailed("unknown", NEEDS_LOGIN)
    if code == 404:
        raise TagMissing("error", f"The registry has no '{ref.tag}' tag for this image any more")
    if code == 429:
        raise CheckFailed("error", "The registry asked LabKeel to slow down (rate limited). The next check will try again")
    if code >= 500:
        raise CheckFailed("error", f"The registry is having trouble (it answered {code})")
    digest = r.headers.get("docker-content-digest", "") if code == 200 else ""
    if not _DIGEST.match(digest):
        # Some registries leave the digest out of HEAD answers (or don't answer HEAD at all): fetch the
        # manifest itself. Its digest is the SHA-256 of exactly the bytes sent.
        async with http.stream("GET", str(r.url) if code == 200 else url, headers=headers) as g:
            if g.status_code != 200:
                raise CheckFailed("error", f"The registry answered {g.status_code}")
            body = await _read_capped(g)
        digest = g.headers.get("docker-content-digest", "")
        if not _DIGEST.match(digest):
            digest = "sha256:" + hashlib.sha256(body).hexdigest()
    return digest


# --------------------------------------------------------------------------- one image, all images
def repo_digests(cl, ids=None):
    """{image ID: [RepoDigests]} for these images (default: all of them). Read with an inspect per image:
    with Docker's containerd image store, the image list shows only one of an image's names and digests."""
    if ids is None:
        ids = {i["Id"] for i in cl.api.images()}
    out = {}
    for i in ids:
        if not i:
            continue
        try:
            out[i] = cl.api.inspect_image(i).get("RepoDigests") or []
        except Exception:
            out[i] = []   # removed since: no digests to compare
    return out


def _inventory():
    """(Blocking: run in a thread.) What each container runs, and every local image's digests.
    Returns ({image name: {image IDs}}, {image ID: [RepoDigests]})."""
    cl = containers.dclient()
    by_name = {}
    for c in cl.containers.list(all=True):
        name = ((c.attrs.get("Config") or {}).get("Image") or "").strip()
        if name:
            by_name.setdefault(name, set()).add(c.attrs.get("Image"))
    # every image, not just the ones in use: the newest pull of a name tells a stale container from a local build
    return by_name, repo_digests(cl)


async def check_image(http, name, image_ids, digests):
    """Check one image name. `image_ids` are the images its containers were made from; `digests` maps image IDs
    to their RepoDigests. Returns a row for image_checks. Never raises for registry trouble."""
    row = {"image": name, "status": "error", "local_digest": None, "remote_digest": None, "detail": None,
           "checked": time.time()}
    ref = parse_ref(name)
    if ref is None:
        return {**row, "detail": "LabKeel can't read this image name"}
    if ref.digest:
        return {**row, "status": "pinned", "local_digest": ref.digest,
                "detail": "Fixed to one exact build (name@sha256:…), so it never changes by itself"}
    mine = {i: local_digests(digests.get(i), ref) for i in image_ids}
    have = set().union(*mine.values()) if mine else set()
    # With Docker's containerd image store, an image loses its digests when a pull moves its name to a newer one,
    # so a container still on the old one shows none: it's behind, not a local build, if the name was pulled.
    pulled = set().union(*(local_digests(d, ref) for d in digests.values())) if not have else set()
    if not have and not pulled:
        return {**row, "status": "local",
                "detail": "Built or loaded on this machine rather than pulled from a registry, so there's nothing to compare with"}
    row["local_digest"] = sorted(have or pulled)[0]
    try:
        remote = await remote_digest(http, ref)
    except CheckFailed as e:
        return {**row, "status": e.status, "detail": e.detail}
    except httpx.TimeoutException:
        return {**row, "detail": f"{ref.api_host} didn't answer in time"}
    except httpx.HTTPError as e:
        return {**row, "detail": f"Couldn't reach {ref.api_host} ({type(e).__name__})"}
    behind = not have or any(remote not in d for d in mine.values() if d)  # a container still on an older pull
    return {**row, "status": "update" if behind else "current", "remote_digest": remote}


# --------------------------------------------------------------------------- new major versions
# "v3" → ("v", 3, "", ""), "16.4-alpine" → ("", 16, ".4", "-alpine"). Up to three digits: a year or a build number
# (2026.12, 20261201) isn't a major version.
_VERSION = re.compile(r"^(v?)(\d{1,3})((?:\.\d{1,9}){0,3})([-_][A-Za-z0-9_.-]+)?$")
_REBUILD = re.compile(r"^-(?:ls|r)\d+$")   # "-ls250": which rebuild of one version it is, so no use in the next one's name
MAX_AHEAD = 20                             # how many major versions ahead to look
# An app chooses the database version it works with, and a newer one can't read the old one's files as they are. So
# saying "version 19 is out" about Immich's PostgreSQL 14 would be bad advice.
_DATABASES = re.compile(r"(?:^|[-_])(?:postgres|postgresql|pgvector|pgvecto|postgis|timescaledb|mysql|mariadb|percona|redis|"
                        r"valkey|keydb|mongo|mongodb|influxdb|elasticsearch|opensearch|clickhouse)(?:$|[-_])")
_SOURCE = re.compile(r"^https://(github\.com|gitlab\.com|codeberg\.org)/([A-Za-z0-9_.-]{1,100})/([A-Za-z0-9_.-]{1,100})$")
NO_MAJOR = {"major": None, "major_tag": None, "crosses": 0, "notes": None, "major_from": None}


def parse_version(text):
    """(prefix, major, the rest of the number, suffix) for a tag or version that starts with a version number, else None."""
    m = _VERSION.match(text) if isinstance(text, str) else None
    if not m:
        return None
    suffix = m[4] or ""
    return m[1], int(m[2]), m[3], "" if _REBUILD.match(suffix) else suffix


def release_notes(source):
    """The releases page for the project an image says it was built from, or None. The image's maker wrote `source`, so
    only a plain repository address on a site we know becomes a link."""
    m = _SOURCE.match(source.strip().rstrip("/").removesuffix(".git")) if isinstance(source, str) else None
    if not m or m[2].strip(".") == "" or m[3].strip(".") == "":
        return None
    return f"https://{m[1]}/{m[2]}/{m[3]}/{'-/' if m[1] == 'gitlab.com' else ''}releases"


async def _annotations(http, ref, digest):
    """What an image's maker wrote on it (its version, where its code is): {} if nothing, or it can't be read. Not asked
    of Docker Hub, where reading a manifest counts towards the pull limit."""
    if not digest or ref.registry == "docker.io":
        return {}
    try:
        r, url, headers = await _ask(http, ref, digest)
        if r.status_code != 200:
            return {}
        async with http.stream("GET", str(r.url), headers=headers) as g:
            if g.status_code != 200:
                return {}
            data = json.loads(await _read_capped(g))
    except (CheckFailed, httpx.HTTPError, ValueError, RecursionError):
        return {}
    a = data.get("annotations") if isinstance(data, dict) else None
    return a if isinstance(a, dict) else {}


async def _newest_major(http, ref, version, prefixes):
    """The newest major version with a tag like this one: (number, tag, digest), or None. Looks for the next number
    until two in a row aren't there. Asking for a few tags by name beats listing them: some images have thousands."""
    _, major, rest, suffix = version
    best, missing, n = None, 0, major
    while missing < 2 and n < major + MAX_AHEAD:
        n += 1
        found = None
        for name in [f"{p}{n}{'.0' * zeros}{suffix}" for zeros in range(min(rest.count("."), 2) + 1) for p in prefixes]:
            try:
                found = (n, name, await remote_digest(http, Ref(ref.registry, ref.repo, name, None)))
                break
            except TagMissing:
                continue
        best, missing = (found, 0) if found else (best, missing + 1)
    return best


async def find_major(http, row, labels):
    """Whether a newer major version is out than the one a checked image is on. `labels` are the local image's.
    Returns the fields of NO_MAJOR filled in. Raises CheckFailed or httpx.HTTPError if the registry can't say.

      major      the newest major version's number
      major_tag  the tag to change to, for a tag that names a version ("v3" → "v4"); None for one that doesn't
      crosses    1 if an ordinary update goes to it: a tag such as "latest" or "release" that has moved on to it
      notes      the project's releases page"""
    ref = parse_ref(row["image"])
    if row["status"] not in ("current", "update") or ref is None or _DATABASES.search(ref.repo.rsplit("/", 1)[-1]):
        return dict(NO_MAJOR)
    label = labels.get("org.opencontainers.image.source")
    version = parse_version(ref.tag)
    if version:
        best = await _newest_major(http, ref, version, (version[0],))
        if not best:
            return dict(NO_MAJOR)
        source = label or (await _annotations(http, ref, best[2])).get("org.opencontainers.image.source")
        return {"major": best[0], "major_tag": best[1], "crosses": 0, "notes": release_notes(source), "major_from": version[1]}
    if row["status"] != "update":
        return dict(NO_MAJOR)   # "latest", and on it: there's nothing newer
    # A tag without a number, with an update: does the update go to a new major version? Compare what the two images say
    # they are. Failing that, see whether a newer major version's own tag is the very image the update would bring.
    name = "org.opencontainers.image.version"
    new = await _annotations(http, ref, row["remote_digest"])
    old = await _annotations(http, ref, row["local_digest"])
    a, b = parse_version(old.get(name)), parse_version(new.get(name))
    if a and b:
        major, frm = b[1] if b[1] > a[1] else None, a[1]
    else:
        have = parse_version(labels.get(name))   # may be the version of what it's built on: so only an exact match counts
        best = await _newest_major(http, ref, (*have[:3], ""), ("", "v")) if have else None
        major, frm = (best[0], have[1]) if best and best[2] == row["remote_digest"] else (None, None)
    if major is None:
        return dict(NO_MAJOR)
    return {"major": major, "major_tag": None, "crosses": 1,
            "notes": release_notes(label or new.get("org.opencontainers.image.source")), "major_from": frm}


def _labels(ids):
    """(Blocking.) The labels on the local images with these IDs, together. {} if Docker can't say."""
    out = {}
    for i in sorted(x for x in ids if x):
        try:
            out.update((containers.dclient().api.inspect_image(i).get("Config") or {}).get("Labels") or {})
        except Exception:
            continue
    return out


async def _full_check(http, name, image_ids, digests, old):
    """One image's row, with any new major version. `old` is its last row: if the registry can't be asked about major
    versions this time, what was known stays, so the notice doesn't come and go (and isn't announced twice)."""
    row = await check_image(http, name, image_ids, digests)
    if row["status"] not in ("current", "update"):
        known = old if old and row["status"] in ("error", "unknown") else NO_MAJOR
        return {**row, **{k: known[k] for k in NO_MAJOR}}
    try:
        return {**row, **await find_major(http, row, await asyncio.to_thread(_labels, image_ids))}
    except (CheckFailed, httpx.HTTPError):
        return {**row, **{k: (old or NO_MAJOR)[k] for k in NO_MAJOR}}


_INSERT = ("INSERT OR REPLACE INTO image_checks "
           "(image, status, local_digest, remote_digest, detail, checked, major, major_tag, crosses, notes, major_from) VALUES "
           "(:image, :status, :local_digest, :remote_digest, :detail, :checked, :major, :major_tag, :crosses, :notes, :major_from)")


def _stored():
    return {r["image"]: dict(r) for r in db.query("SELECT * FROM image_checks")}


def _save(rows):
    """Replace the stored results with these (images no longer used are dropped). Returns the old ones."""
    with db.transaction() as con:
        old = {r["image"]: dict(r) for r in con.execute("SELECT * FROM image_checks")}
        con.execute("DELETE FROM image_checks")
        con.executemany(_INSERT, rows)
    return old


def newly_found(old, rows):
    """Images with an update that wasn't already reported (a new one, or a newer one than last time)."""
    return [r["image"] for r in rows if r["status"] == "update" and not (
        old.get(r["image"], {}).get("status") == "update" and old[r["image"]].get("remote_digest") == r["remote_digest"])]


def new_majors(old, rows):
    """Images with a new major version that wasn't already reported."""
    return [r for r in rows if r["major"] and r["major"] > ((old.get(r["image"]) or {}).get("major") or 0)]


async def check_all():
    """Check every image a container uses, a few registries at a time. Saves the results, logs and alerts
    about new updates. Returns a summary for the page."""
    _state["tried"] = time.time()
    try:
        by_name, digests = await asyncio.to_thread(_inventory)
    except Exception as e:
        raise DockerUnavailable(f"can't reach Docker ({type(e).__name__}: {e})") from e
    before = await asyncio.to_thread(_stored)
    sem = asyncio.Semaphore(CONCURRENCY)
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": USER_AGENT},
                                 transport=_transport()) as http:
        async def one(name, ids):
            async with sem:
                return await _full_check(http, name, ids, digests, before.get(name))
        rows = list(await asyncio.gather(*(one(n, ids) for n, ids in sorted(by_name.items())[:MAX_IMAGES])))
    old = await asyncio.to_thread(_save, rows)
    _state["finished"] = time.time()
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
    new = newly_found(old, rows)
    manual = bool((sys.modules["security"].ACTOR.get() or {}).get("user"))
    await asyncio.to_thread(_report, rows, counts, new, manual, new_majors(old, rows))
    return {"checked": len(rows), "counts": counts, "new": new,
            "majors": sum(1 for r in rows if r["major"] and not r["crosses"])}


def recheck(name):
    """(Blocking: run in a thread.) Check one image name again and store the answer: after LabKeel updates a
    container, so its badge reflects what's running now instead of waiting for the next scheduled check."""
    by_name, digests = _inventory()
    if name not in by_name:
        with db.transaction() as con:
            con.execute("DELETE FROM image_checks WHERE image = ?", (name,))
        return None

    async def go():
        async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": USER_AGENT},
                                     transport=_transport()) as http:
            return await _full_check(http, name, by_name[name], digests, _stored().get(name))
    row = asyncio.run(go())
    with db.transaction() as con:
        con.execute(_INSERT, row)
    _img_cache["t"] = 0.0   # read the images' digests afresh on the next look
    return row


def _name_list(names):
    return ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")


def _report(rows, counts, new, manual, majors=()):
    """Activity log and alerts for one check (blocking: run in a thread)."""
    if manual:
        n = counts["update"]
        U().log("update", f"Checked {len(rows)} image{'s' if len(rows) != 1 else ''} for updates: "
                          + (f"{n} {'has' if n == 1 else 'have'} a newer version" if n else "all up to date")
                          + (f"; {counts['error']} couldn't be checked" if counts["error"] else ""))
    plain = [n for n in new if n not in {r["image"] for r in majors if r["crosses"]}]   # each image in one message only
    alerts = U().load_settings()["alerts"].get("updates")
    if plain:
        names = _name_list(plain)
        if not manual:
            U().log("update", f"Newer images are out for {names}")
        if alerts:
            U().notify("Container updates", f"Newer images are out for {names}. Pull them and re-create the containers "
                                            "to use them (docker compose pull, then docker compose up -d).", "arrow_up")
    if U().load_settings()["updates"].get("major"):
        # LabKeel moves those by itself, and says how it went or asks (majorup.py): only the ones it can't are news
        by_compose = {c.get("image") for c in containers.state.get("items") or [] if c.get("project")}
        majors = [r for r in majors if r["image"] not in by_compose]
    if majors:
        names = _name_list([f"{r['image']} (version {r['major']})" for r in majors])
        U().log("update", f"New major versions are out for {names}")
        if alerts:
            U().notify("New major version", f"A new major version is out for {names}. It may need changes by hand, so read "
                                            "its release notes before updating.", "arrow_up")


def _transport():
    """The HTTP transport for registries: the default, except in tests (which swap in a fake registry)."""
    return None


# --------------------------------------------------------------------------- running it: on demand, on a schedule
_state = {"task": None, "tried": 0.0, "finished": 0.0}


def checking():
    t = _state["task"]
    return t is not None and not t.done()


async def check_now():
    """Run a check, or join the one already running (two never run at once)."""
    loop = asyncio.get_running_loop()
    t = _state["task"]
    if t is None or t.done() or t.get_loop() is not loop:
        t = _state["task"] = loop.create_task(check_all(), name="updates.check_all")
    return await asyncio.shield(t)


def last_checked():
    row = db.query("SELECT MAX(checked) AS t FROM image_checks")
    return max(row[0]["t"] or 0.0, _state["finished"])


def due(now=None):
    """Whether a scheduled check should run now (blocking: reads the settings and the database)."""
    s = U().load_settings()["updates"]
    now = now or time.time()
    return (s["enabled"] and now - last_checked() >= s["hours"] * 3600
            and now - _state["tried"] >= RETRY_AFTER_FAILURE)


async def scheduler():
    """Runs for as long as LabKeel does (see main.BACKGROUND_TASKS). Looks every 10 minutes whether a check
    is due (Settings → Containers), so a changed setting applies without a restart."""
    await asyncio.sleep(START_DELAY)
    while True:
        try:
            if await asyncio.to_thread(due):
                await check_now()
        except asyncio.CancelledError:
            raise
        except Exception as e:  # keep going: Docker or the network may be back next time
            await asyncio.to_thread(U().log, "error", f"Checking for image updates failed: {type(e).__name__}: {e}")
        await asyncio.sleep(600)


# --------------------------------------------------------------------------- what each container gets
_img_cache = {"t": 0.0, "digests": {}}


def _image_digests(need=()):
    """Local images' RepoDigests by ID, read at most once a minute, or sooner for an image not seen yet
    (a container re-created on a freshly pulled image). Empty if Docker can't be reached."""
    c = _img_cache
    now = time.time()
    if now - c["t"] > 60 or (now - c["t"] > 5 and any(i not in c["digests"] for i in need)):
        try:
            c["digests"] = repo_digests(containers.dclient())
        except Exception:
            pass
        c["t"] = now
    return c["digests"]


def container_status(row, image_id, digests):
    """One container's update status, from its image's latest check. Worked out per container because two
    containers using the same name may run different builds (one re-created since a pull, one not)."""
    if row["status"] not in ("current", "update") or not row["remote_digest"]:
        return {"status": row["status"], "detail": row["detail"]}
    ref = parse_ref(row["image"])
    if image_id in digests:
        mine = local_digests(digests[image_id], ref)
        if row["remote_digest"] in mine:
            return {"status": "current", "detail": None}
        pulled = any(row["remote_digest"] in local_digests(d, ref) for d in digests.values())
        return {"status": "update", "pulled": pulled,
                "detail": "The newer image is already downloaded: re-create the container to use it" if pulled else
                          "A newer image is out: pull it, then re-create the container"}
    return {"status": row["status"], "detail": None}


def major_status(row, status):
    """What a container's update status says about a new major version: {} if there isn't one, or it's already on it."""
    if not row["major"] or (row["crosses"] and status != "update"):
        return {}
    return {"major": row["major"], "major_tag": row["major_tag"], "crosses": bool(row["crosses"]), "notes": row["notes"],
            "major_from": row["major_from"]}


@router.get("/api/updates")
def api_updates():
    """The latest results: per image, and per container (keyed by the short ID the Containers page uses)."""
    rows = {r["image"]: r for r in db.query("SELECT * FROM image_checks")}
    items = containers.state["items"]
    digests = _image_digests({c.get("image_id") for c in items})
    per = {}
    for c in items:
        row = rows.get(c.get("image"))
        if row:
            st = container_status(row, c.get("image_id"), digests)
            per[c["id"]] = {**st, **major_status(row, st["status"])}
    s = U().load_settings()["updates"]
    return {"enabled": s["enabled"], "hours": s["hours"], "checking": checking(),
            "last": max((r["checked"] for r in rows.values()), default=None),
            "count": sum(1 for v in per.values() if v["status"] == "update"),
            "majors": sum(1 for v in per.values() if v.get("major") and not v["crosses"]),
            "images": sorted(rows.values(), key=lambda r: r["image"]), "containers": per}


@router.post("/api/updates/check")
async def api_updates_check(request: Request):
    """Check now (admins). Waits for the answer, up to MANUAL_WAIT seconds; after that it carries on in the
    background and the page picks the results up from GET /api/updates."""
    try:
        if request.scope.get("labkeel.forwarded"):  # an agent runs each request in a loop of its own, which ends with it
            return {"done": True, **await asyncio.wait_for(asyncio.to_thread(asyncio.run, check_all()), MANUAL_WAIT)}
        return {"done": True, **await asyncio.wait_for(asyncio.shield(check_now()), MANUAL_WAIT)}
    except TimeoutError:
        return {"done": False}
    except DockerUnavailable as e:
        raise HTTPException(503, f"Couldn't check for updates: {e}") from e

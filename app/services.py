"""
The Services page: each service from config.json (and each app added on the Apps page) with whether it's up,
checked over HTTP, TCP or Minecraft Bedrock's own ping, its logo, and a way to open its phone app.
"""
import re
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

import containers
import security
from version import USER_AGENT

router = APIRouter()


def M():
    """The main module, looked up when needed (importing it here would be circular)."""
    return sys.modules["main"]


RAKNET_MAGIC = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")
_svc_cache = {"data": None, "t": 0}
_svc_lock = threading.Lock()


def bedrock_ping(host, port, timeout=2.5):
    """Asks a Minecraft Bedrock server how it's doing (a RakNet 'unconnected ping'): version, players, world."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        pkt = b"\x01" + struct.pack(">q", int(time.time() * 1000)) + RAKNET_MAGIC + struct.pack(">q", 0x5AD)
        s.sendto(pkt, (host, int(port)))
        data, _ = s.recvfrom(4096)
    if not data or data[0] != 0x1C:
        raise RuntimeError("unexpected reply")
    ln = struct.unpack(">H", data[33:35])[0]
    f = data[35:35 + ln].decode("utf-8", "replace").split(";")
    info = {"motd": f[1] if len(f) > 1 else None, "version": f[3] if len(f) > 3 else None}
    try:
        info["players"], info["max_players"] = int(f[4]), int(f[5])
    except (IndexError, ValueError):
        pass
    if len(f) > 7:
        info["world"] = f[7]
    return info


def default_gateway():
    """The host's default router (network_mode: host makes /proc/net/route the host's table)."""
    try:
        with open("/proc/net/route") as f:
            for line in f.readlines()[1:]:
                p = line.split()
                if len(p) > 3 and p[1] == "00000000" and int(p[3], 16) & 2:
                    return socket.inet_ntoa(struct.pack("<L", int(p[2], 16)))
    except (OSError, ValueError):
        pass
    return None


def find_container(ref):
    """A container from the latest poll by its name or compose service name, or None."""
    for c in containers.state["items"]:
        if ref in (c["name"], c.get("service")):
            return c
    return None


# A service check asks "is it up?", not "is it who it says it is": many home apps answer with a self-signed
# certificate. One TLS setting for every check, made once: making one per check read the machine's whole
# certificate store each time, which was most of LabKeel's CPU use while a page was open.
_PROBE_TLS = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
_PROBE_TLS.check_hostname = False
_PROBE_TLS.verify_mode = ssl.CERT_NONE  # an up/down check: it sends nothing but a GET  # nosec B501
_probe = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_PROBE_TLS))


def _knock(host, port, timeout=3, tls=False):
    """Is something listening there? Raises OSError if nothing accepts the connection. On a port that speaks
    HTTPS (tls), the greeting is finished before hanging up, so the server's log isn't filled with "TLS handshake
    error … EOF" every time it's checked. The certificate isn't judged (this asks "is it up?", often by
    127.0.0.1), and a server that turns out not to speak HTTPS still counts as up: it answered."""
    with socket.create_connection((host, int(port)), timeout=timeout) as sock:
        if tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE  # nothing is sent or trusted: see above
            try:
                with ctx.wrap_socket(sock, server_hostname=None):
                    pass
            except (ssl.SSLError, OSError):
                pass


def _http_probe(url, timeout):
    """Up if anything below HTTP 500 answers. If the page itself misbehaves but the port is open
    (some router admin pages do), count it as up rather than down."""
    if urllib.parse.urlsplit(url or "").scheme not in ("http", "https"):
        raise ValueError("only http:// and https:// addresses can be checked")
    req = urllib.request.Request(url, headers={"User-Agent": f"Mozilla/5.0 ({USER_AGENT})"})
    try:
        try:
            with _probe.open(req, timeout=timeout) as r:  # http(s) only, checked above  # nosec B310
                code = r.status
        except urllib.error.HTTPError as e:
            code = e.code
        return code < 500, f"HTTP {code}"
    except Exception as first:
        u = urllib.parse.urlsplit(url)
        port = u.port or (443 if u.scheme == "https" else 80)
        try:
            _knock(u.hostname, port, 3, tls=u.scheme == "https")
            return True, "Reachable (page was slow or unusual)"
        except OSError:
            raise first


def _udp_port(ctr, default=19132):
    """The UDP port a Bedrock container listens on (19132, unless it exposes another)."""
    exposed = ctr.get("exposed") or []
    if f"{default}/udp" in exposed:
        return default
    for p in exposed:
        if p.endswith("/udp"):
            return int(p.split("/")[0])
    return default


def _reason(e):
    """A short reason a check failed: 'no reply', 'connection refused' or the error itself."""
    r = getattr(e, "reason", None) or e
    if isinstance(r, socket.timeout) or "timed out" in str(r):
        return "no reply"
    if isinstance(r, ConnectionRefusedError) or "refused" in str(r):
        return "connection refused"
    return (str(r)[:100] or type(e).__name__)


def check_service(svc):
    """Returns {state: up|degraded|down|unknown, detail, latency, info}. In what's checked, {gateway} is the
    router and {host} is this machine itself (127.0.0.1), since the checks run here."""
    gw = default_gateway()
    sub = lambda v: v.replace("{gateway}", gw or "router-not-found").replace("{host}", "127.0.0.1") if isinstance(v, str) else v
    url = sub(svc.get("url"))
    chk = svc.get("check")
    if chk is None:
        chk = {"type": "http", "url": url} if url and not svc.get("container") else {"type": "none"}
    if isinstance(chk, str):
        chk = {"type": "http", "url": chk}
    chk = {k: sub(v) for k, v in chk.items()}
    kind = chk.get("type", "http")
    res = {"state": "unknown", "latency": None, "detail": None}

    ctr = None
    if svc.get("container"):
        ctr = find_container(svc["container"])
        if ctr is None:
            res["detail"] = "Docker not reachable" if containers.state.get("error") else f"No container named {svc['container']}"
            res["state"] = "unknown" if containers.state.get("error") else "down"
            return res
        if ctr["state"] != "running":
            res.update(state="down", detail=f"Container {ctr['state']}" + (f" ({ctr['exit_code']})" if ctr["state"] == "exited" else ""))
            return res

    if kind == "none":
        if ctr:
            res.update(state="degraded" if ctr.get("health") == "unhealthy" else "up",
                       detail="Container unhealthy" if ctr.get("health") == "unhealthy" else "Container running")
        return res

    t0 = time.perf_counter()
    try:
        if kind == "http":
            ok, detail = _http_probe(chk.get("url") or url, chk.get("timeout", 6))
        elif kind == "tcp":
            _knock(chk["host"], chk["port"], chk.get("timeout", 3), tls=bool(chk.get("tls")))
            ok, detail = True, None
        elif kind == "bedrock":
            host, port = chk.get("host"), chk.get("port")
            if ctr and not host:
                # talk to the container directly so Docker's port forwarding can't get in the way
                if ctr.get("network_mode") == "host" or not ctr.get("ip"):
                    host = "127.0.0.1"
                else:
                    host, port = ctr["ip"], port or _udp_port(ctr)
            info = bedrock_ping(host or "127.0.0.1", port or 19132)
            res["info"] = info
            ok = True
            detail = f"{info['players']}/{info['max_players']} players" if "players" in info else None
        else:
            res["detail"] = f"Unknown check type '{kind}' in config.json"
            return res
        res["latency"] = round((time.perf_counter() - t0) * 1000)
    except Exception as e:
        ok, detail = False, _reason(e)

    if ok:
        unhealthy = ctr is not None and ctr.get("health") == "unhealthy"
        res.update(state="degraded" if unhealthy else "up", detail=("Container unhealthy" if unhealthy else detail))
    elif ctr:
        res.update(state="degraded", detail=f"Container running, but {detail}")
    else:
        res.update(state="down", detail=detail)
    return res


_LINK_HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")


def link_host(request=None):
    """What {host} becomes in a service's link: the name or address the browser used to reach the dashboard
    (a service on this machine is reachable the same way), or this machine's name when there's no browser."""
    name = security.host_name(request) if request is not None else ""
    if name and _LINK_HOST_RE.match(name):
        return name
    if name:
        try:
            socket.inet_pton(socket.AF_INET6, name)
            return f"[{name}]"
        except OSError:
            pass
    return M().HOST_INFO.get("hostname") or "localhost"


def enabled_service(s):
    """A service from config.json that's turned on: it has a name, and "enabled" isn't false. The ready-made
    examples in config.example.json all start with "enabled": false."""
    return isinstance(s, dict) and s.get("name") and s.get("enabled", True) is not False


LOGO_TYPES = {".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def logos_dir():
    """config/logos: put an image named after a service there (jellyfin.svg, home-assistant.png) and the
    Services page shows it. A service can also name its file: "logo": "my-logo.png"."""
    return Path(M().CONFIG_PATH).parent / "logos"


def logo_slug(s):
    want = s.get("logo") if isinstance(s.get("logo"), str) else None
    if want:
        return Path(want).stem.lower()
    return re.sub(r"[^a-z0-9]+", "-", str(s.get("name", "")).lower()).strip("-")


def find_logo(s_or_slug):
    slug = s_or_slug if isinstance(s_or_slug, str) else logo_slug(s_or_slug)
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,80}", slug or ""):
        return None
    for ext in LOGO_TYPES:
        p = logos_dir() / f"{slug}{ext}"
        if p.is_file() and p.stat().st_size <= 2_000_000:
            return p
    return None


# Opening a service in its phone app instead of the browser. Apps that say how they can be opened are known
# here by their logo name; any service can set its own with "app" in config.json (docs/services.md).
#   ios / android: the link that opens the app. android_package: the app, so a phone without it gets the web page.
APP_LINKS = {
    "plex": {"ios": "plex://", "android": "plex://", "android_package": "com.plexapp.android"},
    "immich": {"ios": "immich://", "android": "immich://", "android_package": "app.alextran.immich"},
    "owncloud": {"ios": "owncloud://", "android": "owncloud://", "android_package": "com.owncloud.android"},
    "home-assistant": {"ios": "homeassistant://navigate/lovelace", "android": "homeassistant://navigate/lovelace",
                       "android_package": "io.homeassistant.companion.android"},
}
_APP_URL = re.compile(r"[a-z][a-z0-9+.-]{1,30}://[^\s\"'<>]{0,300}", re.I)
_UNSAFE_SCHEMES = ("javascript", "data", "vbscript", "file", "blob", "about")
_APP_PACKAGE = re.compile(r"[A-Za-z][\w]*(\.[A-Za-z][\w]*)+")


def _known_app(s):
    """A known app whose name is a whole word of the service's name or logo: "Plex", "Plex Media Server" and
    "plex-logo.png" are all Plex."""
    for slug in {logo_slug(s), logo_slug({"name": s.get("name", "")})}:
        for key, links in APP_LINKS.items():
            if f"-{key}-" in f"-{slug}-":
                return links
    return None


def app_links(s):
    """How to open this service's phone app: {"ios", "android", "android_package"} (any may be missing), or
    None. Only links to an app are allowed: never javascript:, data: or the like."""
    given = s.get("app")
    if given is False:
        return None
    if isinstance(given, str):
        given = {"ios": given, "android": given}
    if not isinstance(given, dict):
        given = _known_app(s)
    if not given:
        return None
    out = {}
    for k in ("ios", "android"):
        v = given.get(k)
        if isinstance(v, str) and _APP_URL.fullmatch(v) and v.split(":", 1)[0].lower() not in _UNSAFE_SCHEMES:
            out[k] = v
    pkg = given.get("android_package")
    if isinstance(pkg, str) and _APP_PACKAGE.fullmatch(pkg) and "android" in out:
        out["android_package"] = pkg
    return out or None


@router.get("/api/services/logo/{slug}")
def api_service_logo(slug: str):
    """A service's logo from config/logos. SVGs are shown as pictures only: a strict policy stops any script
    in one from running, even if it's opened on its own."""
    p = find_logo(slug)
    if not p:
        raise HTTPException(404, "No logo")
    return FileResponse(p, media_type=LOGO_TYPES[p.suffix.lower()],
                        headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
                                 "Cache-Control": "private, max-age=300"})


@router.get("/api/services")
def api_services(request: Request = None, fresh: bool = False):
    """Each service from config.json that's turned on, with its status. All checked at once, at most every 20 s
    unless ?fresh=true. "{host}" in a link becomes the name this browser used to reach the dashboard."""
    with _svc_lock:
        if fresh or not _svc_cache["data"] or time.time() - _svc_cache["t"] >= 20:
            cfg = M().load_config()
            listed = [s for s in (cfg.get("services") or []) if isinstance(s, dict) and s.get("name")]
            names_listed = {s["name"] for s in listed}
            listed += [s for s in sys.modules["apps"].service_entries() if s["name"] not in names_listed]  # added on Apps
            names_listed = {s["name"] for s in listed}
            listed += [s for s in sys.modules["apps"].elsewhere_entries() if s["name"] not in names_listed]  # ...on other servers
            names_listed = {s["name"] for s in listed}
            listed += [s for s in sys.modules["discover"].service_entries() if s["name"] not in names_listed]  # set-up page
            svcs = [s for s in listed if enabled_service(s)]
            with ThreadPoolExecutor(max_workers=16) as ex:
                results = list(ex.map(check_service, svcs))
            names = M().load_overrides().get("services", {})
            gw = default_gateway() or "router-not-found"
            items = []
            for s, r in zip(svcs, results):
                item = {k: s.get(k) for k in ("name", "description", "icon", "group", "container", "from_apps")}
                item.update(url=(s.get("url") or "").replace("{gateway}", gw) or None, display=names.get(s["name"]), status=r,
                            logo=f"/api/services/logo/{logo_slug(s)}" if find_logo(s) else None, app=app_links(s))
                items.append(item)
            _svc_cache.update(data={"items": items, "error": cfg.get("_error"), "title": cfg.get("title"),
                                    "turned_off": len(listed) - len(svcs)}, t=time.time())
        data = _svc_cache["data"]
    host = link_host(request)
    return {**data, "items": [{**i, "url": i["url"].replace("{host}", host)} if i.get("url") else i for i in data["items"]]}


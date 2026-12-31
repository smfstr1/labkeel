"""
The Apps page: add a popular self-hosted app in a couple of clicks.

LabKeel does what you'd do by hand. For an app it:

  1. writes a compose file into the app's own folder on the machine (LABKEEL_APPS_DIR/<app>, so
     /srv/labkeel/apps/jellyfin by default), from a template below filled in with your choices
  2. runs `docker compose pull` and `docker compose up -d` there
  3. waits until it answers on its port (or, for an app with no web page, until its container is running)
  4. adds it to the Services page (kept in data/apps.json: your config.json is never rewritten)

An app's data can be kept somewhere other than its folder: on another drive, or in a ZFS dataset of its own
that LabKeel makes for it, with a size limit (see places() and _storage()). The compose file stays in the app's
folder either way. Making a dataset also needs LABKEEL_ALLOW_ZFS_CHANGES=1.

Everything it made is ordinary Docker Compose: the folder can be managed by hand afterwards, and removing an
app from here runs `docker compose down` and leaves the folder and its data alone.

An app can go on another of your machines too: the page sends the same requests to that machine's agent (machine.py),
which runs this same file there, with its own LABKEEL_ALLOW_APP_INSTALLS. from_elsewhere() checks what comes back.

Adding apps can give a container full control of the machine (Home Assistant asks for that), so it's off
unless LABKEEL_ALLOW_APP_INSTALLS=1, admins only, the password again, and every step is in the activity log.
"""
import contextvars
import ipaddress
import json
import re
import secrets
import string
import sys
import threading
import time
from pathlib import PurePosixPath

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse

import containers
import env
import selfupdate
import tls
import updates

router = APIRouter()

ALLOWED = env.flag("LABKEEL_ALLOW_APP_INSTALLS")
APPS_DIR = env.text("LABKEEL_APPS_DIR", "/srv/labkeel/apps").rstrip("/") or "/srv/labkeel/apps"
PULL_TIMEOUT = 1800    # big images on a slow line
UP_TIMEOUT = 300
ANSWER_WAIT = 180      # seconds an app has to start answering on its port

_jobs = {}               # app folder name -> its latest add or remove (what the page shows)
_lock = threading.Lock()


def M():
    return sys.modules["main"]


def U():
    return sys.modules["upkeep"]


# --------------------------------------------------------------------------- the catalogue
# Each app: what it is, its image, the ports and folders it needs, and anything else for its compose file.
#   ports:   [{"name", "container", "default", "proto"?, "web"?, "fixed"?, "follow"?, "same_as"?}]
#            web = its web page. fixed = can't be changed (the app needs that number, or uses the machine's
#            network). follow = the app is told the number, so it's the same inside the container and out.
#            same_as = the same number as an earlier port (TCP and UDP on one number).
#   folders: [{"key", "label", "to", "default", "ro"?, "optional"?, "service"?}]  default: "{dir}" is the app's
#            folder. service = not for the main container: a helper uses it, as "{folder:<key>}"
#   env_file: {NAME: value} written to .env in the app's folder (root only) and given to the services that ask for
#            "{appdir}/.env"; "{secret}" is a new password. Kept when the app is added again, so a database
#            still opens. In env, "{https_host}", "{https_port}" and "{https_url}" are how it's reached.
#   owned_by: {"uid", "gid", "folders": [keys]}: folders made for the user the image runs as
#   short:   one plain line for its card. keeps: what the install window asks about ("Where should it keep your
#            photos?"). library: it can grow big, so it's better on roomy drives than on fast ones
#   fields:  [{"key", "label", "default"?, "secret"?, "optional"?, "help"?}] → environment variables. A secret one
#            goes in .env, not in the compose file
#   web_path: added to the link (Plex's page is at /web)
#   host_network: uses the machine's network directly (finds devices, needs many ports)
#   extra:   more compose settings for the main service, as they are
#   detect:  image names meaning it's already running here (added some other way)
#   https:   the app can only be used over HTTPS (a password manager, a cloud). The dialog asks how: Tailscale (its
#            trusted certificate, switched on with `tailscale serve`) or a certificate made here (a small Caddy
#            container in front of it). Either way the app's own plain port isn't open to the network.
#   url_env: the environment variable that must hold the address you'll open it at (ownCloud's OCIS_URL)
#   self_https: the app speaks HTTPS itself (its own certificate) and calls its own address. The HTTPS in front
#            hands traffic to it over HTTPS, and inside the container its address means the container itself
#   run_as_owner: folder keys it runs as your user for: they're made first, owned by that user
LS = {"PUID": "{uid}", "PGID": "{gid}", "TZ": "{tz}"}  # what every linuxserver.io image takes
CATALOGUE = [
    {"id": "jellyfin", "name": "Jellyfin", "category": "Media",
     "short": "Your films, shows and music, on any screen",
     "image": "jellyfin/jellyfin:latest",
     "description": "Stream your films, shows and music to any device. Free and open source.",
     "ports": [{"name": "Web page", "container": 8096, "default": 8096, "web": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"},
                 {"key": "cache", "label": "Cache folder", "to": "/cache", "default": "{dir}/cache"},
                 {"key": "media", "label": "Media folder", "to": "/media", "default": "", "ro": True}],
     "env": {"TZ": "{tz}"}, "detect": ["jellyfin/jellyfin", "lscr.io/linuxserver/jellyfin", "linuxserver/jellyfin"],
     "next": "Open it to create your account and add your libraries (they're under /media)."},
    {"id": "plex", "name": "Plex", "category": "Media",
     "short": "Your films and shows, with an app for every TV",
     "image": "lscr.io/linuxserver/plex:latest",
     "description": "Stream your media library at home and away, with apps for every TV and phone.",
     "host_network": True, "web_path": "/web",
     "ports": [{"name": "Web page", "container": 32400, "default": 32400, "web": True, "fixed": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"},
                 {"key": "media", "label": "Media folder", "to": "/media", "default": "", "ro": True}],
     "fields": [{"key": "PLEX_CLAIM", "label": "Claim code", "optional": True, "secret": True,
                 "help": "From plex.tv/claim, so the server joins your Plex account. It only lasts 4 minutes."}],
     "env": {**LS, "VERSION": "docker"},
     "detect": ["plexinc/pms-docker", "lscr.io/linuxserver/plex", "linuxserver/plex"],
     "next": "Open it to sign in and add your libraries (they're under /media)."},
    {"id": "immich", "name": "Immich", "category": "Photos",
     "short": "Backs up your phone's photos", "keeps": "your photos", "library": True,
     "upstream": "immich",
     "description": "Back up the photos and videos on your phone, with faces, places and search.",
     "ports": [{"name": "Web page", "container": 2283, "default": 2283, "web": True}],
     "folders": [{"key": "UPLOAD_LOCATION", "label": "Photos folder", "to": "", "default": "{dir}/library"},
                 {"key": "DB_DATA_LOCATION", "label": "Database folder (on a local drive, not a network share)",
                  "to": "", "default": "{dir}/postgres"}],
     "detect": ["ghcr.io/immich-app/immich-server", "altran1502/immich-server"],
     "next": "Open it to create the admin account, then install the Immich app on your phone."},
    {"id": "home-assistant", "name": "Home Assistant", "category": "Home",
     "short": "Lights, heating and sensors in one place",
     "image": "ghcr.io/home-assistant/home-assistant:stable",
     "description": "Lights, heating and sensors in one place, with automations.",
     "host_network": True,
     "ports": [{"name": "Web page", "container": 8123, "default": 8123, "web": True, "fixed": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"}],
     "env": {"TZ": "{tz}"},
     "extra": {"privileged": True, "volumes": ["/etc/localtime:/etc/localtime:ro", "/run/dbus:/run/dbus:ro"]},
     "full_control": True, "detect": ["ghcr.io/home-assistant/home-assistant", "homeassistant/home-assistant"],
     "next": "Open it to name your home and create an account. It finds devices on your network by itself."},
    {"id": "sonarr", "name": "Sonarr", "category": "Downloads",
     "short": "Finds and sorts new TV episodes",
     "image": "lscr.io/linuxserver/sonarr:latest",
     "description": "Finds, downloads and sorts new episodes of the shows you follow.",
     "ports": [{"name": "Web page", "container": 8989, "default": 8989, "web": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"},
                 {"key": "tv", "label": "TV shows folder", "to": "/tv", "default": ""},
                 {"key": "downloads", "label": "Downloads folder", "to": "/downloads", "default": ""}],
     "env": LS, "detect": ["lscr.io/linuxserver/sonarr", "linuxserver/sonarr"],
     "next": "Open it to add your download client and an indexer (or Prowlarr)."},
    {"id": "radarr", "name": "Radarr", "category": "Downloads",
     "short": "Finds and sorts films",
     "image": "lscr.io/linuxserver/radarr:latest",
     "description": "Sonarr for films: finds, downloads and sorts them for you.",
     "ports": [{"name": "Web page", "container": 7878, "default": 7878, "web": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"},
                 {"key": "movies", "label": "Films folder", "to": "/movies", "default": ""},
                 {"key": "downloads", "label": "Downloads folder", "to": "/downloads", "default": ""}],
     "env": LS, "detect": ["lscr.io/linuxserver/radarr", "linuxserver/radarr"],
     "next": "Open it to add your download client and an indexer (or Prowlarr)."},
    {"id": "prowlarr", "name": "Prowlarr", "category": "Downloads",
     "short": "One list of sources for Sonarr and Radarr",
     "image": "lscr.io/linuxserver/prowlarr:latest",
     "description": "Keeps the indexers for Sonarr and Radarr in one place.",
     "ports": [{"name": "Web page", "container": 9696, "default": 9696, "web": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"}],
     "env": LS, "detect": ["lscr.io/linuxserver/prowlarr", "linuxserver/prowlarr"],
     "next": "Open it and choose how you'll sign in, then add your indexers."},
    {"id": "qbittorrent", "name": "qBittorrent", "category": "Downloads",
     "short": "Downloads files, for Sonarr and Radarr too",
     "image": "lscr.io/linuxserver/qbittorrent:latest",
     "description": "A download client with a web page, for Sonarr and Radarr to send downloads to.",
     "ports": [{"name": "Web page", "container": 8080, "default": 8080, "web": True, "follow": True},
               {"name": "Downloads", "container": 6881, "default": 6881, "follow": True},
               {"name": "Downloads (UDP)", "container": 6881, "default": 6881, "proto": "udp", "follow": True, "same_as": 1}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"},
                 {"key": "downloads", "label": "Downloads folder", "to": "/downloads", "default": ""}],
     "env": {**LS, "WEBUI_PORT": "{port0}", "TORRENTING_PORT": "{port1}"},
     "detect": ["lscr.io/linuxserver/qbittorrent", "linuxserver/qbittorrent"],
     "next": "Its first password is in its log (Containers → qbittorrent → Logs). Change it straight away."},
    {"id": "jellyseerr", "name": "Jellyseerr", "category": "Media",
     "short": "Lets the family ask for films and shows",
     "image": "fallenbagel/jellyseerr:latest",
     "description": "Lets family and friends ask for films and shows, then sends them to Sonarr and Radarr.",
     "ports": [{"name": "Web page", "container": 5055, "default": 5055, "web": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/app/config", "default": "{dir}/config"}],
     "env": {"TZ": "{tz}"}, "detect": ["fallenbagel/jellyseerr"],
     "next": "Open it and sign in with your Jellyfin or Plex account."},
    {"id": "audiobookshelf", "name": "Audiobookshelf", "category": "Media",
     "short": "Audiobooks and podcasts that keep your place", "keeps": "its library", "library": True,
     "image": "ghcr.io/advplyr/audiobookshelf:latest",
     "description": "Audiobooks and podcasts, with apps that remember where you got to.",
     "ports": [{"name": "Web page", "container": 80, "default": 13378, "web": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"},
                 {"key": "metadata", "label": "Covers and caches folder", "to": "/metadata", "default": "{dir}/metadata"},
                 {"key": "audiobooks", "label": "Audiobooks folder", "to": "/audiobooks", "default": ""},
                 {"key": "podcasts", "label": "Podcasts folder", "to": "/podcasts", "default": "{dir}/podcasts"}],
     "env": {"TZ": "{tz}"}, "detect": ["ghcr.io/advplyr/audiobookshelf", "advplyr/audiobookshelf"],
     "next": "Open it to create your account, then add a library. Your audiobooks are under /audiobooks."},
    {"id": "navidrome", "name": "Navidrome", "category": "Media",
     "short": "Your music collection, streamed",
     "image": "deluan/navidrome:latest",
     "description": "Your music collection, streamed to the browser and to Subsonic apps on your phone.",
     "ports": [{"name": "Web page", "container": 4533, "default": 4533, "web": True}],
     "folders": [{"key": "data", "label": "Settings folder", "to": "/data", "default": "{dir}/data"},
                 {"key": "music", "label": "Music folder", "to": "/music", "default": "", "ro": True}],
     "detect": ["deluan/navidrome"],
     "next": "Open it to create your account. It finds your music by itself."},
    {"id": "paperless", "name": "Paperless-ngx", "category": "Tools",
     "short": "Scan your post, then find any of it", "keeps": "your documents", "library": True,
     "image": "ghcr.io/paperless-ngx/paperless-ngx:latest",
     "description": "Scan your post and paperwork, then find any of it by searching its text.",
     "ports": [{"name": "Web page", "container": 8000, "default": 8000, "web": True}],
     "folders": [{"key": "data", "label": "Database folder", "to": "/usr/src/paperless/data", "default": "{dir}/data"},
                 {"key": "media", "label": "Documents folder", "to": "/usr/src/paperless/media", "default": "{dir}/media"},
                 {"key": "consume", "label": "Drop-in folder (new scans go here)", "to": "/usr/src/paperless/consume",
                  "default": "{dir}/consume"},
                 {"key": "export", "label": "Export folder", "to": "/usr/src/paperless/export", "default": "{dir}/export"}],
     "env": {"PAPERLESS_REDIS": "redis://broker:6379", "PAPERLESS_TIME_ZONE": "{tz}", "USERMAP_UID": "{uid}",
             "USERMAP_GID": "{gid}"},
     "extra": {"depends_on": ["broker"]},
     "services": {"broker": {"image": "docker.io/library/redis:7", "restart": "unless-stopped",
                             "volumes": ["{dir}/redis:/data"]}},
     "detect": ["ghcr.io/paperless-ngx/paperless-ngx", "paperlessngx/paperless-ngx"],
     "next": "Open it to create the first account."},
    {"id": "nextcloud", "name": "Nextcloud", "category": "Files",
     "short": "Files, calendars and contacts, synced", "keeps": "your files", "library": True,
     "image": "nextcloud:apache",
     "description": "Your own cloud: files, calendars and contacts, synced to every device. Comes with its "
                    "database (PostgreSQL) and cache (Redis) already connected.",
     "https": True,
     "ports": [{"name": "Web page", "container": 80, "default": 8443, "web": True}],
     "folders": [{"key": "html", "label": "App and settings folder", "to": "/var/www/html", "default": "{dir}/html"},
                 {"key": "data", "label": "Files folder", "to": "/var/www/html/data", "default": "{dir}/data"},
                 {"key": "db", "label": "Database folder (on a local drive, not a network share)", "service": True,
                  "default": "{dir}/postgres"}],
     # Nextcloud's image sets itself up from these: with the database given, its first page asks only for the
     # admin's name and password. It sits behind the HTTPS in front of it, so it's told its real address.
     "env": {"POSTGRES_HOST": "db", "REDIS_HOST": "redis", "NEXTCLOUD_TRUSTED_DOMAINS": "{https_host}",
             "OVERWRITEPROTOCOL": "https", "OVERWRITEHOST": "{https_host}:{https_port}",
             "OVERWRITECLIURL": "{https_url}", "TRUSTED_PROXIES": "172.16.0.0/12 192.168.0.0/16", "TZ": "{tz}"},
     # the database's name and password, shared by Nextcloud and PostgreSQL, in a file only root can read
     "env_file": {"POSTGRES_DB": "nextcloud", "POSTGRES_USER": "nextcloud", "POSTGRES_PASSWORD": "{secret}"},
     "owned_by": {"uid": 33, "gid": 33, "folders": ["html", "data"]},     # www-data inside the image
     "extra": {"depends_on": ["db", "redis"], "env_file": ["{appdir}/.env"]},
     "services": {
         "db": {"image": "postgres:17-alpine", "restart": "unless-stopped", "env_file": ["{appdir}/.env"],
                "volumes": ["{folder:db}:/var/lib/postgresql/data"]},
         "redis": {"image": "redis:7-alpine", "restart": "unless-stopped"},
         "cron": {"image": "nextcloud:apache", "restart": "unless-stopped", "entrypoint": "/cron.sh",
                  "depends_on": ["db", "redis"],
                  "volumes": ["{folder:html}:/var/www/html", "{folder:data}:/var/www/html/data"]}},
     "detect": ["nextcloud", "lscr.io/linuxserver/nextcloud", "linuxserver/nextcloud"],
     "next": "Open it and choose the admin's name and password. That's all: its database and cache are already "
             "connected. Open it by the same address every time; the apps on your phone and computer need "
             "exactly that address."},
    {"id": "owncloud", "name": "ownCloud", "category": "Files",
     "short": "Files synced and shared by link", "keeps": "your files", "library": True,
     "image": "owncloud/ocis:latest",
     "description": "Your own cloud: files synced to every device, shared by link, with a fast modern web page "
                    "(ownCloud Infinite Scale).",
     "https": True, "url_env": "OCIS_URL", "run_as_owner": ["config", "data"], "self_https": True,
     "ports": [{"name": "Web page", "container": 9200, "default": 9200, "web": True, "follow": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/etc/ocis", "default": "{dir}/config"},
                 {"key": "data", "label": "Files folder", "to": "/var/lib/ocis", "default": "{dir}/data"}],
     # Signing in, ownCloud asks itself questions at the address you open it by. From inside a container that
     # address can be out of reach (Tailscale's, or behind a firewall), so it's pointed back at the container
     # (self_https), where ownCloud answers with its own certificate. OCIS_INSECURE lets it accept that
     # certificate from itself; your browser still gets the trusted one in front.
     "env": {"PROXY_TLS": "true", "PROXY_HTTP_ADDR": "0.0.0.0:{https_port}", "OCIS_INSECURE": "true",
             "IDM_CREATE_DEMO_USERS": "false", "OCIS_LOG_LEVEL": "warn"},
     "extra": {"entrypoint": "/bin/sh", "command": ["-c", "ocis init || true; ocis server"]},
     "detect": ["owncloud/ocis"],
     "next": "Sign in as admin. Its first password is in its log (Containers → owncloud → Logs, near the top): "
             "change it straight away. Open it by the same address every time: the apps on your phone and "
             "computer need exactly that address."},
    {"id": "syncthing", "name": "Syncthing", "category": "Files",
     "short": "Keeps folders the same on every device",
     "image": "lscr.io/linuxserver/syncthing:latest",
     "description": "Keeps folders in step between your computers and phones, without a cloud in the middle.",
     "ports": [{"name": "Web page", "container": 8384, "default": 8384, "web": True},
               {"name": "Syncing (TCP)", "container": 22000, "default": 22000, "fixed": True},
               {"name": "Syncing (UDP)", "container": 22000, "default": 22000, "proto": "udp", "fixed": True, "same_as": 1},
               {"name": "Finding devices", "container": 21027, "default": 21027, "proto": "udp", "fixed": True}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/config", "default": "{dir}/config"},
                 {"key": "data", "label": "Folder to sync", "to": "/data1", "default": ""}],
     "env": LS, "detect": ["lscr.io/linuxserver/syncthing", "linuxserver/syncthing", "syncthing/syncthing"],
     "next": "Open it and set a password, then share /data1 with your other devices."},
    {"id": "vaultwarden", "name": "Vaultwarden", "category": "Tools",
     "short": "Keeps your passwords, works with Bitwarden's apps", "keeps": "your passwords",
     "image": "vaultwarden/server:latest",
     "description": "Your own Bitwarden-compatible password manager. Works with the Bitwarden apps and browser extensions.",
     "ports": [{"name": "Web page", "container": 80, "default": 8222, "web": True}],
     "folders": [{"key": "data", "label": "Data folder", "to": "/data", "default": "{dir}/data"}],
     "https": True, "detect": ["vaultwarden/server"],
     "next": "Open it over HTTPS to create your account. In the Bitwarden app or browser extension, choose "
             "self-hosted and enter the same address."},
    {"id": "uptime-kuma", "name": "Uptime Kuma", "category": "Tools",
     "short": "Tells you when something goes down",
     "image": "louislam/uptime-kuma:2",
     "description": "Watches websites and services, and tells you when one goes down.",
     "ports": [{"name": "Web page", "container": 3001, "default": 3001, "web": True}],
     "folders": [{"key": "data", "label": "Data folder", "to": "/app/data", "default": "{dir}/data"}],
     "detect": ["louislam/uptime-kuma"],
     "next": "Open it to create your account, then add what you'd like watched."},
    {"id": "pihole", "name": "Pi-hole", "category": "Network",
     "short": "Blocks adverts on your whole network",
     "image": "pihole/pihole:latest",
     "description": "Blocks adverts and trackers for every device on your network.",
     "web_path": "/admin",
     "ports": [{"name": "Web page", "container": 80, "default": 8053, "web": True},
               {"name": "DNS (TCP)", "container": 53, "default": 53, "fixed": True},
               {"name": "DNS (UDP)", "container": 53, "default": 53, "proto": "udp", "fixed": True, "same_as": 1}],
     "folders": [{"key": "config", "label": "Settings folder", "to": "/etc/pihole", "default": "{dir}/etc-pihole"}],
     "fields": [{"key": "FTLCONF_webserver_api_password", "label": "Web page password", "secret": True}],
     "env": {"TZ": "{tz}"}, "detect": ["pihole/pihole"],
     "next": "Point your router's DNS setting at this machine. On Ubuntu, port 53 may need freeing first "
             "(DNSStubListener=no in /etc/systemd/resolved.conf)."},
    {"id": "minecraft-bedrock", "name": "Minecraft Bedrock", "category": "Games",
     "short": "A world for friends and family", "keeps": "its world",
     "image": "itzg/minecraft-bedrock-server:latest",
     "description": "A Minecraft world for friends and family on phones, consoles and PCs.",
     "ports": [{"name": "Game", "container": 19132, "default": 19132, "proto": "udp"}],
     "folders": [{"key": "data", "label": "World folder", "to": "/data", "default": "{dir}/data"}],
     "fields": [{"key": "SERVER_NAME", "label": "Server name", "default": "My world"}],
     "env": {"EULA": "TRUE", "TZ": "{tz}"}, "extra": {"stdin_open": True, "tty": True},
     "eula": "https://minecraft.net/terms", "detect": ["itzg/minecraft-bedrock-server"],
     "next": "Add the server in Minecraft with this machine's address and port."},
]
BY_ID = {a["id"]: a for a in CATALOGUE}
CATEGORIES = ["Media", "Photos", "Home", "Downloads", "Files", "Network", "Tools", "Games"]

IMMICH_FILES = {"compose.yaml": "https://github.com/immich-app/immich/releases/latest/download/docker-compose.yml"}


# --------------------------------------------------------------------------- what's allowed
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
OWN_NAMES = ("labkeel", "labkeel-agent")   # LabKeel's own Docker Compose projects
SAFE_PATH_RE = re.compile(r"^/[A-Za-z0-9._/ +@-]{0,300}$")  # no quotes, $, ~, backslashes or line breaks
# folders an app may not be given: the system itself, Docker's own, and LabKeel's apps folder as a whole
SYSTEM_DIRS = ("/", "/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run", "/sbin",
               "/sys", "/usr", "/var", "/var/lib", "/var/lib/docker", "/var/run", "/srv", "/home", "/mnt", "/media", "/opt")


class Invalid(HTTPException):
    def __init__(self, msg):
        super().__init__(400, msg)


def _name_ok(slug):
    if not SLUG_RE.match(slug):
        raise Invalid("Give it a name with some letters or numbers in it.")
    if slug in OWN_NAMES:
        raise Invalid("LabKeel uses that name itself. Choose another.")


def why_not():
    """Why apps can't be added here, or None."""
    if not ALLOWED:
        return ("Adding apps is off. Add LABKEEL_ALLOW_APP_INSTALLS=1 to LabKeel's docker-compose.yml and run "
                "docker compose up -d to turn it on.")
    if not M().HOST_NS:
        return "LabKeel can't run commands on this machine (LABKEEL_HOST_COMMANDS is off), so it can't start apps."
    if not SAFE_PATH_RE.match(APPS_DIR) or _bad_dir(APPS_DIR, allow_parent=True):
        return f"LABKEEL_APPS_DIR ({APPS_DIR}) isn't a folder LabKeel will use. Give it one like /srv/labkeel/apps."
    if not _compose_ok():
        return "Docker Compose isn't installed on this machine (docker compose version didn't answer)."
    return None


_compose = {"ok": None, "t": 0.0}


def _compose_ok():
    """Whether `docker compose` works on the machine, asked at most every 10 minutes."""
    if _compose["ok"] is None or time.time() - _compose["t"] > 600:
        try:
            _compose.update(ok=selfupdate.host(["docker", "compose", "version"], 20).returncode == 0, t=time.time())
        except Exception:
            _compose.update(ok=False, t=time.time())
    return _compose["ok"]


def _bad_dir(p, allow_parent=False):
    """True for a folder an app mustn't be given (the system's own, or a whole top-level folder)."""
    p = "/" + p.strip("/")
    if ".." in p.split("/") or p in SYSTEM_DIRS:
        return True
    if not allow_parent and (p == APPS_DIR or p.count("/") < 2):
        return True  # /data, /tank: a whole drive or pool is too much to hand an app by default
    return any(p == d or p.startswith(d + "/") for d in ("/proc", "/sys", "/dev", "/boot", "/etc", "/usr", "/var/lib/docker"))


def _path(value, label, required=True):
    v = (value or "").strip()
    if not v:
        if required:
            raise Invalid(f"Choose a folder for \"{label}\".")
        return ""
    if not SAFE_PATH_RE.match(v):
        raise Invalid(f"\"{label}\" must be a folder on this machine starting with /, without quotes or $.")
    v = "/" + v.strip("/")
    if _bad_dir(v):
        raise Invalid(f"\"{label}\" can't be {v}: choose a folder of its own, like {APPS_DIR}/<app>/... or /tank/media.")
    return v


def _text(value, label, required=False, limit=200):
    v = str(value if value is not None else "").strip()
    if required and not v:
        raise Invalid(f"Fill in \"{label}\".")
    if len(v) > limit or any(ord(ch) < 32 for ch in v):
        raise Invalid(f"\"{label}\" is too long, or has a line break in it.")
    return v


def _port(value, label):
    try:
        p = int(value)
    except (TypeError, ValueError):
        raise Invalid(f"\"{label}\" must be a port number.") from None
    if not 1 <= p <= 65535:
        raise Invalid(f"\"{label}\" must be between 1 and 65535.")
    return p


def Z():
    return sys.modules.get("zfsmgr")


# --------------------------------------------------------------------------- where an app's data is kept
NEW_DS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$")   # a new dataset's own name (it's also a folder name)
_places = {"t": 0.0, "v": None}


def places(fresh=False):
    """Where an app's data can go: LabKeel's apps folder, each mounted ZFS dataset, and each other drive.
    {"places": [{id, kind: default | zfs | drive, path, free, ...}], "zfs_write": bool}. Read at most every 15 s."""
    if _places["v"] is not None and not fresh and time.time() - _places["t"] < 15:
        return _places["v"]
    try:
        fs = M()._storage_raw().get("filesystems") or []
    except Exception:
        fs = []

    def free_at(path):
        best = max((f for f in fs if path == f["mount"] or path.startswith(f["mount"].rstrip("/") + "/")),
                   key=lambda f: len(f["mount"]), default=None)
        return best["free"] if best else None
    out = [{"id": "default", "kind": "default", "path": APPS_DIR, "free": free_at(APPS_DIR)}]
    z, zmounts = Z(), set()
    try:
        pools = sorted(z.pool_list()) if z and z.tools()["available"] else []
    except Exception:
        pools = []
    for pool in pools:
        try:
            dss = z.datasets(pool, fresh=fresh)
        except Exception:
            continue
        for d in dss[:200]:
            mp = d.get("mountpoint") or ""
            zmounts.add(mp)
            if (d.get("type") != "filesystem" or d.get("mounted") != "yes" or d.get("readonly") == "on"
                    or not SAFE_PATH_RE.match(mp) or _bad_dir(mp, allow_parent=True) or not NEW_DS_RE.match(pool)):
                continue
            out.append({"id": f"zfs:{d['name']}", "kind": "zfs", "dataset": d["name"], "pool": pool, "path": mp,
                        "free": d.get("avail"), "quota": d.get("quota") or None})
    for f in fs:
        mp = f.get("mount") or ""
        if (f.get("type") == "zfs" or mp in zmounts or not SAFE_PATH_RE.match(mp) or _bad_dir(mp, allow_parent=True)
                or mp == APPS_DIR or APPS_DIR.startswith(mp.rstrip("/") + "/")):
            continue   # the system's own drive is the first choice already
        out.append({"id": f"dir:{mp}", "kind": "drive", "path": mp, "fstype": f.get("type"), "free": f.get("free"),
                    "size": f.get("size")})
    _places.update(t=time.time(), v={"places": out, "zfs_write": bool(z and z.WRITE)})
    return _places["v"]


def _pool_traits():
    """{pool: {"fast": all solid-state, "safe": survives a drive failing, "well": healthy}}, for best_places()."""
    d = sys.modules.get("drivecare")
    try:
        pools, disks = d.snapshot() if d else ([], {})
    except Exception:
        return {}
    out = {}
    for p in pools:
        data = [t for t in p.get("tree") or [] if t["section"] == "data"]
        on = [disks.get(m.get("disk")) for m in p.get("members") or [] if m.get("section") == "data"]
        out[p["name"]] = {"fast": bool(on) and all(x and not x["rotational"] for x in on),
                          "safe": bool(data) and all(t["kind"] != "disk" for t in data), "well": p.get("health") == "ONLINE"}
    return out


def best_places(pl):
    """The place to offer first: {"library": for apps that grow big, "small": for the rest}. A healthy pool that
    survives a drive failing, if there is one: the roomiest for a library, a solid-state one for the rest."""
    traits = _pool_traits()
    tops = [p for p in pl if p["kind"] == "zfs" and p["dataset"] == p["pool"]]

    def pick(want_fast):
        def score(p):
            t = traits.get(p["pool"]) or {}
            return (bool(t.get("well", True)), bool(t.get("safe")), want_fast and bool(t.get("fast")), p.get("free") or 0)
        return max(tops, key=score)["id"] if tops else "default"
    return {"library": pick(False), "small": pick(True)}


def _storage(values, slug):
    """Your choice of where the app's data goes, checked. {"kind": default | folder | dataset, "base": the folder},
    and for a new dataset its full name, pool, size limit and whether that space is set aside."""
    s = values.get("storage")
    if not isinstance(s, dict) or s.get("place") in (None, "", "default"):
        return {"kind": "default", "base": f"{APPS_DIR}/{slug}"}
    pl = next((x for x in places()["places"] if x["id"] == s.get("place")), None) if isinstance(s.get("place"), str) else None
    if not pl:
        raise Invalid("That place to keep it isn't there any more. Choose where its data goes again.")
    root = pl["path"].rstrip("/")
    if pl["kind"] != "zfs" or not s.get("new"):
        return {"kind": "folder", "base": _path(f"{root}/{slug}", "Where its data is kept"), "place": pl["id"]}
    name = str(s.get("name") or slug).strip()
    if not NEW_DS_RE.match(name):
        raise Invalid("Name the dataset with letters, numbers, dots, dashes and underscores (up to 40).")
    quota = _limit(s.get("size"))
    if s.get("reserve") and not quota:
        raise Invalid("Give a size limit to set that much space aside.")
    return {"kind": "dataset", "base": _path(f"{root}/{name}", "Where its data is kept"), "dataset": f"{pl['dataset']}/{name}",
            "pool": pl["pool"], "quota": quota and quota[0], "quota_text": quota and quota[1],
            "reserve": bool(s.get("reserve")), "place": pl["id"]}


LIMIT_RE = re.compile(r"^(\d{1,7}(?:\.\d{1,3})?)\s*([MGT])B?$", re.I)


def _limit(v):
    """A size limit from the dialog ("200G", "1.5 TB") as (bytes for ZFS, words for people), or None for no
    limit. In the same units as the rest of LabKeel shows sizes (1 GB = 1000 MB), so 200 GB reads as 200 GB."""
    v = str(v if v is not None else "").strip()
    if not v:
        return None
    m = LIMIT_RE.match(v)
    if not m:
        raise Invalid("Give the size limit as a number of MB, GB or TB, like 200 GB.")
    unit = m.group(2).upper()
    n = int(float(m.group(1)) * 1000 ** (2 + "MGT".index(unit)))
    if not 100 * 1000 ** 2 <= n <= 10 ** 17:
        raise Invalid("A size limit is between 100 MB and 100,000 TB.")
    return str(n), f"{m.group(1)} {unit}B"


def _dataset_problem(p):
    """Why the dataset an app asked for can't be made, or None. Sets storage["exists"] when it's the one this app
    had before it was removed (it's used again, as it is)."""
    st = p.get("storage") or {}
    if st.get("kind") != "dataset":
        return None
    z = Z()
    if not z or not z.WRITE:
        return ("Making a dataset needs pool changes turned on (LABKEEL_ALLOW_ZFS_CHANGES=1 in LabKeel's "
                "docker-compose.yml). Or turn off \"Give it its own dataset\" to keep it in a folder there instead.")
    try:
        exists = any(d["name"] == st["dataset"] for d in z.datasets(st["pool"], fresh=True))
    except HTTPException as e:
        return f"Couldn't read the pool {st['pool']}: {e.detail}"
    if exists:
        was = (_load().get("removed") or {}).get(p["slug"]) or {}
        if was.get("dataset") == st["dataset"]:
            st["exists"] = True
            return None
        return f"{st['dataset']} already exists. Choose it from the list instead, or give the new dataset another name."
    return z.mount_problem(st["base"])


def _make_dataset(st, say):
    z = Z()
    opts = []
    if st.get("quota"):
        opts += ["-o", f"quota={st['quota']}"] + (["-o", f"reservation={st['quota']}"] if st.get("reserve") else [])
    try:
        with z.changing():
            z.zdo(["zfs", "create"] + opts + [st["dataset"]])
    except HTTPException as e:
        raise RuntimeError(f"Couldn't make the dataset {st['dataset']}: {e.detail}") from None
    _places.update(v=None)
    how = (f", limited to {st['quota_text']}" + (" and with that much set aside" if st.get("reserve") else "")) if st.get("quota") else ""
    z.log(f"Created dataset {st['dataset']} for an app{how}")
    say(f"Made the dataset {st['dataset']} at {st['base']}{how}")


def slugify(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:40].strip("-")
    return s


# --------------------------------------------------------------------------- your folders, to choose from
# What the folders an app asks for are often called, in order of likelihood. Used only to suggest one.
FOLDER_NAMES = {
    "media": ("media", "plex", "jellyfin", "library", "videos", "movies", "films", "tv", "tv shows"),
    "tv": ("tv", "tv shows", "tvshows", "shows", "series"), "movies": ("movies", "films", "film"),
    "music": ("music",), "downloads": ("downloads", "download", "torrents"),
    "audiobooks": ("audiobooks", "audio books", "audiobook"), "data": ("sync", "syncthing")}
NEW_FOLDER = {"tv": "TV Shows", "movies": "Films", "music": "Music", "downloads": "Downloads", "audiobooks": "Audiobooks",
              "data": "sync"}
_tree = {"t": 0.0, "v": None}
STARTS = ("/home", "/srv", "/mnt", "/media", "/opt")   # looking for a folder may start in these, though an app can't have one whole
NEVER_LOOK = ("/root", "/run", "/var", "/bin", "/lib", "/lib32", "/lib64", "/sbin")


def _tops(pl):
    """Where to look for your folders: each pool and drive, and the ones you've given LabKeel's file browser."""
    out = [p["path"].rstrip("/") for p in pl if p["kind"] == "drive" or (p["kind"] == "zfs" and p["dataset"] == p["pool"])]
    return list(dict.fromkeys(out + suggest_folders()))


def _visible(path):
    return SAFE_PATH_RE.match(path) and not any(x.startswith(".") or x == "lost+found" for x in path.split("/"))


def _nearby(pl):
    """The folders in the first two levels of each of those places, looked up at most once a minute."""
    if _tree["v"] is not None and time.time() - _tree["t"] < 60:
        return _tree["v"]
    tops, found = _tops(pl), []
    if tops and ALLOWED and M().HOST_NS:   # (while adding is off, nothing on the machine is looked at)
        try:
            r = selfupdate.host(["find", *tops, "-mindepth", "0", "-maxdepth", "2", "-type", "d", "-not", "-path", "*/.*", "-print"], 8)
            found = [ln for ln in (r.stdout or "").splitlines()[:5000] if _visible(ln) and not _bad_dir(ln)]
        except Exception:
            found = []
    _tree.update(t=time.time(), v=found)
    return found


def suggestions(pl, best):
    """A folder to offer for each kind an app asks for: {"tv": {"path", "exists"}}. One you already have if its
    name says what it's for, or else a new one beside your media."""
    have = sorted(_nearby(pl), key=lambda p: (p.count("/"), p))

    def find(names):
        for n in names:
            hit = next((p for p in have if p.rsplit("/", 1)[-1].lower().replace("_", " ").replace("-", " ") == n), None)
            if hit:
                return hit
        return None
    top = next((p["path"].rstrip("/") for p in pl if p["id"] == best and p["kind"] != "default"), None) or "/srv"
    media = find(("media",)) or f"{top}/media"
    out = {}
    for key, names in FOLDER_NAMES.items():
        hit = find(names)
        new = media if key == "media" else f"{top}/{NEW_FOLDER[key]}" if key == "data" else f"{media}/{NEW_FOLDER[key]}"
        out[key] = {"path": hit or new, "exists": bool(hit)}
    return out


def _may_look(path):
    p = "/" + path.strip("/")
    return (bool(SAFE_PATH_RE.match(path)) and _visible(p) and not any(p == d or p.startswith(d + "/") for d in NEVER_LOOK)
            and (p in STARTS or not _bad_dir(p, allow_parent=True)))


def browse_folders(path):
    """The folders inside one on the machine, for choosing where your media is. Only names, only folders, and
    never the system's own. "" lists the places to start from."""
    tops = _tops(places()["places"])
    if not path:
        tops += [p for p in STARTS if p not in tops and _host_exists(p)]
        return {"path": "", "up": None, "usable": False, "folders": [{"name": p, "path": p} for p in tops if _may_look(p)]}
    refused = Invalid("LabKeel doesn't look in that folder. Choose one of your own.")
    if not _may_look(path):
        raise refused
    # where it really leads is checked before anything in it is listed, so a link can't show the system's own folders
    r = selfupdate.host(["readlink", "-e", "--", path], 10)
    real = (r.stdout or "").rstrip("\n")
    if r.returncode != 0 or not real:
        raise HTTPException(404, "There's no folder there yet. Use it anyway and LabKeel will make it.")
    if not _may_look(real):
        raise refused
    r = selfupdate.host(["find", real, "-mindepth", "1", "-maxdepth", "1", "-type", "d"], 15)
    subs = sorted((p for p in (r.stdout or "").splitlines()[:2000] if _may_look(p)), key=str.lower)
    start = real in tops or real in STARTS or real.count("/") < 2
    return {"path": real, "up": "" if start else str(PurePosixPath(real).parent), "usable": not _bad_dir(real),
            "folders": [{"name": p.rsplit("/", 1)[-1], "path": p} for p in subs]}


# --------------------------------------------------------------------------- writing compose files
def _q(s):
    """A string for a compose file: quoted, and with $ doubled so Compose doesn't read it as a variable."""
    return json.dumps(str(s).replace("$", "$$"), ensure_ascii=False)


def to_yaml(obj, indent=0):
    """A small YAML writer for compose files: mappings, lists, strings (always quoted), numbers and booleans."""
    pad = "  " * indent
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = k if re.fullmatch(r"[A-Za-z0-9_.-]+", k) else json.dumps(k)
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{key}:")
                out.append(to_yaml(v, indent + 1))
            else:
                out.append(f"{pad}{key}: {_scalar(v)}")
    else:
        for v in obj:
            if isinstance(v, dict) and v:
                inner = to_yaml(v, indent + 1).split("\n")
                out.append(f"{pad}- {inner[0].strip()}")
                out.extend(inner[1:])
            else:
                out.append(f"{pad}- {_scalar(v)}")
    return "\n".join(out)


def _scalar(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (dict, list)):
        return "{}" if isinstance(v, dict) else "[]"
    return _q(v)


_owner_cache = {}


def _owner():
    """Who owns the apps folder (or the folder it's in) on the machine, so the apps' files are theirs. If root
    does, or it can't be read, 1000:1000 (the first user on most Linux machines)."""
    if "v" not in _owner_cache or time.time() - _owner_cache["t"] > 600:
        v = (1000, 1000)
        for p in (APPS_DIR, str(PurePosixPath(APPS_DIR).parent)):
            try:
                r = M().host_cmd(["stat", "-c", "%u %g", p], 5)
                uid, gid = (int(x) for x in r.stdout.split()) if r.returncode == 0 else (0, 0)
            except Exception:
                continue
            if uid:
                v = (uid, gid)
                break
        _owner_cache.update(v=v, t=time.time())
    return _owner_cache["v"]


def _default_address():
    """The address to offer for a certificate made here: this machine's first real network address."""
    try:
        dns, ips = tls._local_names()
        return next((i for i in ips if not i.startswith("127.")), None) or (dns[-1] if dns else "")
    except Exception:
        return ""


def _tz():
    try:
        return U().tz().key or "Etc/UTC"
    except Exception:
        return "Etc/UTC"


HTTPS_MODES = ("tailscale", "self-signed")
HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


def https_choices():
    """For the dialog: the machine's Tailscale name if its trusted certificate can be used, or why not."""
    try:
        return {"tailscale": tls.tailscale_domain(), "why": None}
    except tls.NotAvailable as e:
        return {"tailscale": None, "why": str(e)}


def _secure(values, port):
    """How an app that needs HTTPS is reached, from your choices: {mode, port, address, and for a certificate made
    here, the names and numbers on it}. Tailscale if it's there (its certificate is trusted by every device),
    otherwise a certificate made here. Raises Invalid."""
    mode = values.get("https")
    if mode in (None, ""):
        mode = "tailscale" if https_choices()["tailscale"] else "self-signed"
    if mode not in HTTPS_MODES:
        raise Invalid("Choose how to secure it: with Tailscale, or with a certificate made here.")
    if mode == "tailscale":
        try:
            return {"mode": mode, "port": port, "address": tls.tailscale_domain()}
        except tls.NotAvailable as e:
            raise Invalid(f"{str(e).rstrip('.')}. Or choose the certificate made here.")
    dns, ips = tls._local_names()
    address = _text(values.get("address"), "Address", limit=253)
    if not address:
        address = next((i for i in ips if not i.startswith("127.")), None) or (dns[-1] if dns else "localhost")
    if not HOST_RE.match(address):
        raise Invalid("\"Address\" must be a name or number you'll open it at, like homelab.local or 192.168.1.20.")
    try:
        ipaddress.ip_address(address)
        ips = sorted(set(ips) | {address})
    except ValueError:
        dns = sorted(set(dns) | {address.lower()})
    return {"mode": mode, "port": port, "address": address, "dns": dns, "ips": ips}


def _caddyfile(slug, port, inner, self_https=False):
    """The small web server in front of an app: it speaks HTTPS on one port and hands the traffic to the app
    (over HTTPS too, without checking the certificate, when the app only has one it made itself)."""
    to = (f"reverse_proxy https://{slug}:{inner} {{\n\t\ttransport http {{\n\t\t\ttls_insecure_skip_verify\n\t\t}}\n\t}}"
          if self_https else f"reverse_proxy {slug}:{inner}")
    return ("# Made by LabKeel. It only adds HTTPS in front of the app; the app itself has no port open to the network.\n"
            "{\n\tadmin off\n\tauto_https off\n}\n"
            f":{port} {{\n\ttls /certs/cert.pem /certs/key.pem\n\t{to}\n}}\n")


def plan(app_id, values, adding=True):
    """Checks your choices for an app and works out everything about adding it. Raises Invalid with a message
    for the page. Returns {slug, dir, files: {name: text}, web: {port, path, scheme} or None, services}."""
    a = BY_ID.get(app_id) if isinstance(app_id, str) else None
    if not a:
        raise Invalid("There's no app with that name in the catalogue.")
    values = values if isinstance(values, dict) else {}
    name = _text(values.get("name") or a["name"], "Name", required=True, limit=60)
    slug = slugify(values.get("slug") or name)
    _name_ok(slug)
    if adding and a.get("eula") and not values.get("eula"):
        raise Invalid("Tick the box to accept the game's licence (EULA) first.")
    d = f"{APPS_DIR}/{slug}"          # the compose file's folder, always
    st = _storage(values, slug)       # its data: the same folder unless you chose somewhere else
    uid, gid = _owner()
    sub = {"{dir}": st["base"], "{tz}": _tz(), "{uid}": str(uid), "{gid}": str(gid)}

    def fill(s):
        for k, v in sub.items():
            s = s.replace(k, v)
        return s
    ports = []
    for i, p in enumerate(a["ports"]):
        if p.get("same_as") is not None:
            ports.append(ports[p["same_as"]])
            continue
        given = (values.get("ports") or {}).get(str(i)) if isinstance(values.get("ports"), dict) else None
        if p.get("fixed") or given in (None, ""):
            given = p["default"]
        ports.append(_port(given, p["name"]))
        sub[f"{{port{i}}}"] = str(ports[-1])
    folders = {}
    for f in a.get("folders", []):
        given = (values.get("folders") or {}).get(f["key"]) if isinstance(values.get("folders"), dict) else None
        default = fill(f["default"])
        folders[f["key"]] = _path(given if given is not None else default, f["label"], required=not f.get("optional"))
    sub["{appdir}"] = d
    for k, v in folders.items():
        sub[f"{{folder:{k}}}"] = v
    envs = {k: fill(v) for k, v in (a.get("env") or {}).items()}
    typed = {}  # passwords and codes you typed: written to .env, which only root can read
    for fld in a.get("fields", []):
        given = (values.get("fields") or {}).get(fld["key"]) if isinstance(values.get("fields"), dict) else None
        v = _text(given if given is not None else fld.get("default", ""), fld["label"], required=not fld.get("optional"))
        if v and fld.get("secret"):
            typed[fld["key"]] = _env_value(v, fld["label"])
        elif v:
            envs[fld["key"]] = v
    web, sec = None, None
    for i, p in enumerate(a["ports"]):
        if p.get("web"):
            web = {"port": ports[i], "path": a.get("web_path", ""), "scheme": a.get("web_scheme", "http")}
            if a.get("https"):
                sec = _secure(values, ports[i])
                web.update(scheme="https", host=sec["address"])
                if a.get("url_env"):
                    envs[a["url_env"]] = f"https://{sec['address']}:{ports[i]}"
                sub.update({"{https_host}": sec["address"], "{https_port}": str(ports[i]),
                            "{https_url}": f"https://{sec['address']}:{ports[i]}"})
                envs = {k: fill(v) for k, v in envs.items()}
            break

    if a.get("upstream") == "immich":
        files = {".env": _immich_env(folders, ports[0], values)}
        return {"slug": slug, "name": name, "dir": d, "app": a["id"], "files": files, "web": web,
                "upstream": IMMICH_FILES, "ports": ports, "storage": st}

    main = {"image": a["image"], "container_name": slug, "restart": "unless-stopped"}
    if a.get("host_network"):
        main["network_mode"] = "host"
    else:
        main["ports"] = []
        for i, p in enumerate(a["ports"]):
            inside = ports[i] if p.get("follow") else p["container"]
            if sec and p.get("web"):
                if sec["mode"] == "tailscale":   # only this machine can reach it: Tailscale serves it over HTTPS
                    main["ports"].append(f"127.0.0.1:{ports[i]}:{inside}")
                continue                         # a certificate made here: only the HTTPS container opens a port
            main["ports"].append(f"{ports[i]}:{inside}" + ("/udp" if p.get("proto") == "udp" else ""))
        if not main["ports"]:
            del main["ports"]
    own = None
    if a.get("run_as_owner"):
        main["user"] = f"{uid}:{gid}"
        own = {"uid": uid, "gid": gid, "dirs": [folders[k] for k in a["run_as_owner"] if folders.get(k)]}
    elif a.get("owned_by"):
        o = a["owned_by"]
        own = {"uid": o["uid"], "gid": o["gid"], "dirs": [folders[k] for k in o["folders"] if folders.get(k)]}
    if envs:
        main["environment"] = envs
    if sec and a.get("self_https"):
        sec["self_https"] = True
        try:
            ipaddress.ip_address(sec["address"])     # a number can't be pointed elsewhere: it goes by the machine
        except ValueError:
            main["extra_hosts"] = [f"{sec['address']}:127.0.0.1"]
    vols = [f"{folders[f['key']]}:{f['to']}" + (":ro" if f.get("ro") else "")
            for f in a.get("folders", []) if folders.get(f["key"]) and not f.get("service")]
    extra = json.loads(fill(json.dumps(a.get("extra") or {})))
    vols += extra.pop("volumes", [])
    if vols:
        main["volumes"] = vols
    main.update(extra)
    if typed:
        main.setdefault("env_file", [f"{d}/.env"])
    services = {}
    for k, v in (a.get("services") or {}).items():
        sv = json.loads(fill(json.dumps(v)))
        sv.setdefault("container_name", f"{slug}-{k}")
        services[k] = sv
    services = {"app": main, **services} if services else {"app": main}
    services = {(slug if k == "app" else k): v for k, v in services.items()}
    files = {}
    if sec and sec["mode"] == "self-signed":
        inner = next(sec["port"] if p.get("follow") else p["container"] for p in a["ports"] if p.get("web"))
        services[f"{slug}-https"] = {
            "image": "caddy:2-alpine", "container_name": f"{slug}-https", "restart": "unless-stopped",
            "ports": [f"{sec['port']}:{sec['port']}"], "depends_on": [slug],
            "volumes": [f"{d}/https/Caddyfile:/etc/caddy/Caddyfile:ro", f"{d}/https/certs:/certs:ro"],
            "read_only": True, "tmpfs": ["/tmp", "/config", "/data"],
            "cap_drop": ["ALL"], "cap_add": ["NET_BIND_SERVICE"], "security_opt": ["no-new-privileges:true"]}
        files["https/Caddyfile"] = _caddyfile(slug, sec["port"], inner, bool(a.get("self_https")))
    compose = {"name": slug, "services": services}
    head = (f"# {a['name']}, added from LabKeel's Apps page. You can change this file by hand and run\n"
            f"# docker compose up -d in this folder; LabKeel will keep showing it.\n")
    files = {"compose.yaml": head + to_yaml(compose) + "\n", **files}
    if a.get("env_file") or typed:
        files[".env"] = (f"# {a['name']}'s own settings, made by LabKeel and shared by its containers. Kept out of compose.yaml\n"
                         "# so the password isn't on show; only root can read this file.\n"
                         + "".join(f"{k}={_secret() if v == '{secret}' else fill(v)}\n" for k, v in (a.get("env_file") or {}).items())
                         + "".join(f"{k}={v}\n" for k, v in typed.items()))
    return {"slug": slug, "name": name, "dir": d, "app": a["id"], "files": files, "web": web, "ports": ports,
            "typed": {f["key"]: typed.get(f["key"]) for f in a.get("fields", []) if f.get("secret")},
            "https": sec, "own": own, "storage": st, "yours": _yours(a, folders), "owner": (uid, gid)}


def _env_value(v, label):
    """A value for .env, so the app gets exactly what was typed: in double quotes, with \\, " and $ escaped (Compose
    would read $NAME as a variable). Checked against Docker Compose 2.5 to 5.8."""
    if v.endswith("\\"):
        raise Invalid(f"\"{label}\" can't end with a backslash (\\): some versions of Docker Compose misread it.")
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


def _retyped(text, typed):
    """An app's .env from before, with what was typed this time in place of what it had. Everything else stays, such as
    the password its database already has."""
    keep = [ln for ln in text.rstrip("\n").split("\n") if ln.split("=", 1)[0].removeprefix("export ").strip() not in typed]
    return "\n".join(keep + [f"{k}={v}" for k, v in typed.items() if v]) + "\n"


def _yours(a, folders):
    """The folders of yours an app was given (not its own, which it makes itself)."""
    return [folders[f["key"]] for f in a.get("folders", []) if not f["default"] and folders.get(f["key"])]


def _secret():
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(24))


def _immich_env(folders, port, values):
    pw = _secret()
    lines = ["# Immich, added from LabKeel's Apps page. See https://immich.app/docs/install/environment-variables",
             f'UPLOAD_LOCATION="{folders["UPLOAD_LOCATION"]}"', f'DB_DATA_LOCATION="{folders["DB_DATA_LOCATION"]}"',
             f'TZ="{_tz()}"', "IMMICH_VERSION=release", f"DB_PASSWORD={pw}", "DB_USERNAME=postgres",
             "DB_DATABASE_NAME=immich"]
    if port != 2283:
        lines.append(f"# LabKeel changed the port in compose.yaml to {port}")
    return "\n".join(lines) + "\n"


def custom_plan(values):
    """Your own compose file: checked by Docker Compose itself before anything starts."""
    values = values if isinstance(values, dict) else {}
    name = _text(values.get("name"), "Name", required=True, limit=60)
    slug = slugify(name)
    _name_ok(slug)
    text = values.get("compose")
    if not isinstance(text, str) or not text.strip():
        raise Invalid("Paste a compose file.")
    if len(text) > 100_000:
        raise Invalid("That compose file is too long.")
    web = None
    if values.get("web_port") not in (None, ""):
        web = {"port": _port(values.get("web_port"), "Web page port"), "path": "", "scheme": "http"}
    return {"slug": slug, "name": name, "dir": f"{APPS_DIR}/{slug}", "app": None,
            "files": {"compose.yaml": text if text.endswith("\n") else text + "\n"}, "web": web, "ports": []}


# --------------------------------------------------------------------------- what's been added
def _load():
    return U()._read("apps.json", {"apps": {}})


def _save(d):
    U()._write("apps.json", d)


def added():
    return _load().get("apps") or {}


_FOREIGN = "{dir} already has a compose file that LabKeel didn't write. Move it, or choose another name."


def _removed_here(p):
    """Whether this app was added here before and then removed (which keeps its folder), so adding it again may
    use that folder, settings and data included. A folder LabKeel didn't make is never taken over."""
    r = (_load().get("removed") or {}).get(p["slug"])
    return bool(r) and r.get("dir") == p["dir"]


def _folder_state(p):
    """For the dialog: None (a new folder), "again" (removed from here, and will be used again) or "foreign"."""
    if not M().HOST_NS or not _host_exists(f"{p['dir']}/compose.yaml"):
        return None
    return "again" if _removed_here(p) else "foreign"


def reported():
    """The apps added here, for an agent's report: what its LabKeel's Services page needs to list them."""
    out = []
    for slug, a in list(added().items())[:100]:
        w = a.get("web") or {}
        out.append({"slug": slug, "name": a.get("name") or slug, "app": a.get("app"), "port": w.get("port"),
                    "scheme": w.get("scheme"), "host": w.get("host"), "path": w.get("path")})
    return out


def _safe_web(w):
    """An app's web address from another machine, made safe to link to: http or https, a real port, a plain host name
    and a plain path. None if it isn't one."""
    if not isinstance(w, dict) or w.get("scheme", "http") not in ("http", "https"):
        return None
    port, host, path = w.get("port"), w.get("host"), w.get("path") or ""
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        return None
    out = {"port": port, "scheme": w.get("scheme", "http"),
           "path": path if isinstance(path, str) and re.fullmatch(r"(/[\w./~#-]{0,200})?", path) else ""}
    if isinstance(host, str) and HOST_RE.match(host):
        out["host"] = host
    return out


def elsewhere_entries():
    """Apps added on other servers, as entries for this LabKeel's Services page. Each is checked at that server's own
    address (or its Tailscale name), whatever else its report says, so a report can't point the checks anywhere else."""
    out = []
    for server, ip, _, listed, _ in sys.modules["servers"].app_reports():
        try:
            at = ipaddress.ip_address(ip or "")
        except ValueError:
            continue
        at = f"[{at}]" if at.version == 6 else str(at)
        for a in listed:
            w = _safe_web({k: a.get(k) for k in ("port", "scheme", "host", "path") if a.get(k) is not None})
            if not a.get("name") or not w:
                continue  # with no web page there's nothing to open or to check from here
            url = f"{w['scheme']}://{w.get('host') or at}:{w['port']}{w['path']}"
            known = BY_ID.get(a.get("app")) or {}
            # served by Tailscale, it's only there under its Tailscale name
            to = w["host"] if (w.get("host") or "").endswith(".ts.net") else at.strip("[]")
            out.append({"name": f"{a['name']} on {server}", "group": "Apps", "description": known.get("category"),
                        "logo": known.get("id"), "url": url, "from_apps": True,
                        "check": {"type": "tcp", "host": to, "port": w["port"], "tls": True} if w["scheme"] == "https"
                        else {"type": "http", "url": f"http://{at}:{w['port']}{w['path']}"}})
    return out


def service_entries():
    """Apps added here, as entries for the Services page (beside the ones in config.json)."""
    out = []
    for slug, a in added().items():
        e = {"name": a.get("name") or slug, "group": "Apps", "container": a.get("container") or slug,
             "description": (BY_ID.get(a.get("app")) or {}).get("category"), "from_apps": True}
        w = a.get("web")
        if w:
            e["url"] = f"{w.get('scheme', 'http')}://{w.get('host') or '{host}'}:{w['port']}{w.get('path', '')}"
            if w.get("scheme") == "https":
                e["check"] = {"type": "tcp", "host": "{host}", "port": w["port"], "tls": True}
        out.append(e)
    return out


def _repo(ref):
    """'lscr.io/linuxserver/plex:latest' → 'lscr.io/linuxserver/plex'; Docker Hub's own names without docker.io."""
    ref = (ref or "").split("@")[0]
    if ":" in ref.rsplit("/", 1)[-1]:
        ref = ref.rsplit(":", 1)[0]
    for pre in ("docker.io/library/", "docker.io/", "index.docker.io/"):
        if ref.startswith(pre):
            return ref[len(pre):]
    return ref


def from_elsewhere(d):
    """Another machine's GET /api/apps, before it goes on a page here. What each app is comes from this LabKeel's own
    catalogue, and everything else is held to the type it should be, so a machine that's been taken over can't slip in
    a link or a value the page isn't ready for."""
    def text(v, n=300):
        return v[:n] if isinstance(v, str) else None

    def num(v):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def many(v, kind):
        return v if isinstance(v, kind) else kind()
    theirs = {a["id"]: a for a in many(d.get("catalogue"), list) if isinstance(a, dict) and isinstance(a.get("id"), str)}
    cat = [{**a, "added": theirs[a["id"]].get("added") is True, "running_as": text(theirs[a["id"]].get("running_as"))}
           for a in catalogue() if a["id"] in theirs]
    mine = {}
    for slug, a in list(many(d.get("added"), dict).items())[:200]:
        if not SLUG_RE.match(slug) or not isinstance(a, dict):
            continue
        mine[slug] = {**{k: text(a.get(k)) for k in ("name", "app", "dir", "data", "dataset", "quota", "by", "container")},
                      "added": num(a.get("added")), "web": _safe_web(a.get("web"))}
        mine[slug]["phone_app"] = M().app_links({"name": mine[slug]["name"] or "", "logo": mine[slug]["app"] or ""})
    jobs = {s: job_from_elsewhere(j) for s, j in list(many(d.get("jobs"), dict).items())[:200] if SLUG_RE.match(s) and isinstance(j, dict)}
    st, https = many(d.get("storage"), dict), many(d.get("https"), dict)
    pl = [{**{k: text(p.get(k)) for k in ("id", "kind", "path", "dataset", "pool", "fstype")},
           **{k: num(p.get(k)) for k in ("free", "size", "quota")}}
          for p in many(st.get("places"), list)[:500] if isinstance(p, dict) and isinstance(p.get("id"), str)
          and isinstance(p.get("path"), str) and (p.get("kind") in ("default", "drive") or (
              p.get("kind") == "zfs" and isinstance(p.get("dataset"), str) and isinstance(p.get("pool"), str)))]
    pl = pl or [{"id": "default", "kind": "default", "path": APPS_DIR, "free": None}]
    best, busy = many(st.get("best"), dict), many(d.get("busy_ports"), dict)
    ts = text(https.get("tailscale"), 253)
    return {"catalogue": cat, "categories": CATEGORIES, "added": mine, "jobs": jobs, "apps_dir": text(d.get("apps_dir")) or APPS_DIR,
            "available": d.get("available") is True, "why_not": text(d.get("why_not")),
            "suggest_folders": [f for f in many(d.get("suggest_folders"), list)[:100] if text(f)],
            "https": {"tailscale": ts if ts and HOST_RE.match(ts) else None, "why": text(https.get("why"))},
            "https_default_address": text(d.get("https_default_address"), 253),
            "storage": {"places": pl, "zfs_write": st.get("zfs_write") is True,
                        "best": {k: text(best.get(k)) or "default" for k in ("library", "small")}},
            "folders": {k: {"path": f["path"], "exists": f.get("exists") is True}
                        for k, f in list(many(d.get("folders"), dict).items())[:50] if isinstance(f, dict) and text(f.get("path"))},
            "busy_ports": {k: [p for p in many(busy.get(k), list)[:5000] if num(p) is not None] for k in ("tcp", "udp")}}


def job_from_elsewhere(j):
    """How far another machine has got with adding or removing an app, held to the types the page expects."""
    if j.get("state") not in ("running", "done", "failed"):
        return {"state": None}
    steps = j.get("steps") if isinstance(j.get("steps"), list) else []
    return {"state": j["state"], "kind": "remove" if j.get("kind") == "remove" else "add",
            **{k: (j[k][:1000] if isinstance(j.get(k), str) else None) for k in ("name", "app", "by", "detail")},
            "steps": [{"text": x["text"][:1000]} for x in steps[:50] if isinstance(x, dict) and isinstance(x.get("text"), str)]}


def files_as_written(out, raw):
    """A compose file from another machine, with the quotes and brackets machine.clean() took out put back, so what's
    shown is what's written. The page only ever shows these as text."""
    if isinstance(raw, dict) and isinstance(out, dict):
        if isinstance(raw.get("compose"), str):
            out["compose"] = raw["compose"][:200_000]
        if isinstance(raw.get("files"), dict):
            out["files"] = {str(k)[:100]: v[:200_000] for k, v in list(raw["files"].items())[:10] if isinstance(v, str)}
    return out


def _running_images():
    """Image name (without its tag) → a container using it."""
    return {_repo(c.get("image")): c for c in containers.state.get("items") or []}


def catalogue():
    imgs = _running_images()
    mine = {a.get("app") for a in added().values()}
    out = []
    for a in CATALOGUE:
        found = next((imgs[i] for i in a.get("detect", []) if i in imgs), None)
        out.append({k: a.get(k) for k in ("id", "name", "category", "description", "short", "keeps", "library", "next", "eula", "full_control")}
                   | {"image": a.get("image") or "Immich's own compose file (from its latest release)",
                      "ports": [{k: p.get(k) for k in ("name", "default", "proto", "web", "fixed")} | {"i": i}
                                for i, p in enumerate(a["ports"]) if p.get("same_as") is None],
                      "folders": [{k: f.get(k) for k in ("key", "label", "default", "ro", "optional")}
                                  for f in a.get("folders", [])],
                      "fields": [{k: f.get(k) for k in ("key", "label", "default", "secret", "optional", "help")}
                                 for f in a.get("fields", [])],
                      "host_network": bool(a.get("host_network")), "https": bool(a.get("https")),
                      "added": a["id"] in mine, "running_as": found["name"] if found else None})
    return out


# --------------------------------------------------------------------------- doing it
# Files on the machine itself are read and written with commands run there (LabKeel's container can't see them).
def _host_exists(path):
    return M().host_cmd(["test", "-e", path], 10).returncode == 0


def _host_read(path):
    r = M().host_cmd(["cat", "--", path], 10)
    if r.returncode != 0:
        raise OSError((r.stderr or "").strip() or f"couldn't read {path}")
    return r.stdout


def _host_write(path, text, mode="644"):
    """Write a file on the machine: whole, then swapped in, so a half-written compose file never exists. Nobody else
    can read it while it's being written (umask 077, set after mkdir so new folders stay open as usual)."""
    script = 'mkdir -p -- "$1" && rm -f -- "$2.labkeel-new" && umask 077 && cat > "$2.labkeel-new" && chmod "$3" "$2.labkeel-new" && mv -f -- "$2.labkeel-new" "$2"'
    r = selfupdate.host(["sh", "-c", script, "sh", str(PurePosixPath(path).parent), path, mode], 20, input=text)
    if r.returncode != 0:
        raise OSError(f"couldn't write {path}: {selfupdate._err(r)[0]}")


def _compose_cmd(p, *args):
    return ["docker", "compose", "-p", p["slug"], "--project-directory", p["dir"], "-f", f"{p['dir']}/compose.yaml", *args]


def _fetch_upstream(p):
    """Immich: its own compose file and settings, from its latest release, as its instructions say."""
    import httpx
    from version import USER_AGENT
    got = {}
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as http:
        for name, url in p["upstream"].items():
            r = http.get(url)
            r.raise_for_status()
            got[name] = r.text
    compose = got["compose.yaml"]
    port = p["ports"][0]
    if port != 2283:
        if "2283:2283" not in compose:
            raise RuntimeError("Immich's compose file has changed, so LabKeel can't move it to another port. Use 2283.")
        compose = compose.replace("2283:2283", f"{port}:2283")
    return {"compose.yaml": compose, ".env": p["files"][".env"]}


def _port_in_use(port, proto="tcp"):
    """Whether something on the machine already listens on that port (None if it can't tell)."""
    try:
        r = M().host_cmd(["ss", "-Hln" + ("u" if proto == "udp" else "t")], 10)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    return any(re.search(rf"[:\]]{port}$", (ln.split() + ["", "", "", ""])[3]) for ln in r.stdout.splitlines())


def _busy_ports():
    """{"tcp": [...], "udp": [...]}: every port something on the machine listens on, or a stopped container will
    want back, so the page can offer the next free one. (Adding checks the port again.)"""
    out = {"tcp": set(), "udp": set()}
    for proto, flag in (("tcp", "-Hlnt"), ("udp", "-Hlnu")):
        try:
            r = M().host_cmd(["ss", flag], 10)
        except Exception:
            continue
        for ln in r.stdout.splitlines() if r.returncode == 0 else []:
            port = (ln.split() + ["", "", "", ""])[3].rsplit(":", 1)[-1]
            if port.isdigit():
                out[proto].add(int(port))
    for c in containers.state.get("items") or []:
        for b in c.get("ports") or []:
            if str(b.get("host") or "").isdigit():
                out["udp" if str(b.get("container")).endswith("/udp") else "tcp"].add(int(b["host"]))
    for a in added().values():
        if (a.get("web") or {}).get("port"):
            out["tcp"].add(int(a["web"]["port"]))
    return {k: sorted(v) for k, v in out.items()}


def _own_port(slug, port, proto):
    """Whether that port is held by this same app, left running by an add that failed."""
    if not ((_load().get("removed") or {}).get(slug) or {}).get("failed"):
        return False
    return any(c.get("project") == slug and str(b.get("host")) == str(port) and str(b.get("container")).endswith("/" + proto)
               for c in containers.state.get("items") or [] for b in c.get("ports") or [])


def _port_taken(p, i, port):
    spec = BY_ID[p["app"]]["ports"][i]
    proto = spec.get("proto", "tcp")
    return spec.get("same_as") is None and _port_in_use(port, proto) and not _own_port(p["slug"], port, proto)


def _containers_of(slug):
    try:
        cl = containers.dclient()
        return cl.containers.list(all=True, filters={"label": f"com.docker.compose.project={slug}"})
    except Exception:
        return []


def _answers(p, say):
    """Wait until the app is up: its containers running, and its web page answering."""
    end = time.time() + ANSWER_WAIT
    seen_running = False
    while time.time() < end:
        cs = _containers_of(p["slug"])
        if cs:
            states = [c.status for c in cs]
            if any(s in ("exited", "dead") for s in states):
                bad = next(c for c in cs if c.status in ("exited", "dead"))
                return f"{bad.name} stopped straight away. Its log (Containers → {bad.name}) says why."
            if all(s == "running" for s in states):
                if not seen_running:
                    seen_running = True
                    say("Its containers are running")
                if not p.get("web"):
                    return None
                w = p["web"]
                url = f"{w['scheme']}://127.0.0.1:{w['port']}{w['path']}"
                res = M().check_service({"name": p["name"], "url": url,
                                         "check": {"type": "tcp", "host": "127.0.0.1", "port": w["port"], "tls": True}
                                         if w["scheme"] == "https" else {"type": "http", "url": url}})
                if res.get("state") in ("up", "degraded"):
                    say(f"It answers on port {w['port']}")
                    return None
        time.sleep(3)
    return (f"It hasn't answered on port {p['web']['port']} after {ANSWER_WAIT // 60} minutes. It may still be starting: "
            "check its log in Containers.") if p.get("web") else "Its containers didn't start."


def _serve_ports():
    """The HTTPS ports Tailscale already serves on this machine (None if it can't tell)."""
    try:
        r = M().host_cmd(["tailscale", "serve", "status", "--json"], 20)
        st = json.loads(r.stdout or "{}") if r.returncode == 0 else None
    except (OSError, ValueError):
        return None
    if not isinstance(st, dict):
        return None
    return {int(k) for k in (st.get("TCP") or {}) if str(k).isdigit()}


def _write_certificate(p):
    """A certificate made here for the names it'll be opened at, beside the app's other files."""
    sec = p["https"]
    crt, key = tls.make_certificate(sec["dns"], sec["ips"])
    _host_write(f"{p['dir']}/https/certs/cert.pem", crt, "644")
    _host_write(f"{p['dir']}/https/certs/key.pem", key, "600")


def _run_add(p):
    job = _jobs[p["slug"]]
    t0 = time.time()
    st = p.get("storage") or {}
    ours = None   # set once LabKeel has made something, so trying again may use it

    def say(text):
        job["steps"].append({"t": time.time(), "after": round(time.time() - t0), "text": text})
    host = selfupdate.host
    try:
        compose = f"{p['dir']}/compose.yaml"
        again = _host_exists(compose)
        if again and not _removed_here(p):
            raise RuntimeError(_FOREIGN.format(dir=p["dir"]))
        sec = p.get("https")
        if sec and sec["mode"] == "tailscale" and sec["port"] in (_serve_ports() or ()):
            raise RuntimeError(f"Tailscale is already serving something on HTTPS port {sec['port']}. Switch that off "
                               f"(tailscale serve --https={sec['port']} off) or add this app on another port.")
        if st.get("kind") == "dataset":
            if st.get("exists"):
                say(f"Its dataset {st['dataset']} is still here from before: used again as it is")
            else:
                _make_dataset(st, say)
            ours = {"dataset": st["dataset"]}
        files = _fetch_upstream(p) if p.get("upstream") else p["files"]
        if again:
            _host_write(compose + ".old", _host_read(compose), "600")  # it may have a password in it, from before 0.5.14
        for name, text in files.items():
            if again and name == ".env" and _host_exists(f"{p['dir']}/{name}"):
                if not p.get("typed"):
                    continue  # the app's database already has the password in it
                text = _retyped(_host_read(f"{p['dir']}/{name}"), p["typed"])
            # your own compose file can hold passwords, so it's private like .env
            _host_write(f"{p['dir']}/{name}", text, "600" if name == ".env" or p["app"] is None else "644")
            ours = ours or {}
        if sec and sec["mode"] == "self-signed":
            _write_certificate(p)
            say("Made its certificate")
        for folder in (p.get("own") or {}).get("dirs", []):
            r = host(["install", "-d", "-o", str(p["own"]["uid"]), "-g", str(p["own"]["gid"]), "--", folder], 20)
            if r.returncode != 0:
                raise RuntimeError(f"Couldn't make {folder}: {selfupdate._err(r)[0]}")
        # a folder of yours that isn't there yet is made for you, not left for Docker to make as root's. One that is
        # there is never touched.
        for folder in p.get("yours") or []:
            if _host_exists(folder):
                continue
            real = (host(["readlink", "-m", "--", folder], 10).stdout or "").strip()
            if real and _bad_dir(real):   # (a link along the way could lead somewhere that would be refused if typed)
                raise RuntimeError(f"{folder} leads to {real}, which belongs to the system. Choose another folder.")
            uid, gid = p["owner"]
            r = host(["install", "-d", "-o", str(uid), "-g", str(gid), "--", folder], 20)
            if r.returncode != 0:
                raise RuntimeError(f"Couldn't make {folder}: {selfupdate._err(r)[0]}")
            say(f"Made the folder {folder}")
        say(f"Wrote the compose file to {p['dir']}" + (
            " (it was here before: its settings and data are used again, and its last compose file is kept as "
            "compose.yaml.old)" if again else ""))
        if p["app"] is None:
            r = host(_compose_cmd(p, "config", "--format", "json"), 60)
            if r.returncode != 0:
                raise RuntimeError(f"Docker Compose doesn't accept that file: {selfupdate._err(r)[0]}")
            try:
                cfg = json.loads(r.stdout)
                p["container"] = next(iter((cfg.get("services") or {}).values()), {}).get("container_name") \
                    or f"{p['slug']}-{next(iter(cfg.get('services') or {'app': 0}))}-1"
            except ValueError:
                pass
        r = host(_compose_cmd(p, "pull"), PULL_TIMEOUT)
        if r.returncode != 0:
            why = selfupdate._err(r)[0]
            if "no matching manifest" in why:
                raise RuntimeError("This app isn't made for this machine's kind of processor. Install it on another server.")
            raise RuntimeError(f"The download failed: {why}")
        say("Downloaded its images")
        r = host(_compose_cmd(p, "up", "-d"), UP_TIMEOUT)
        if r.returncode != 0:
            raise RuntimeError(f"Docker Compose couldn't start it: {selfupdate._err(r)[0]}")
        say("Started it")
        containers.refresh_soon()
        problem = _answers(p, say)
        if problem:
            raise RuntimeError(problem)
        if sec and sec["mode"] == "tailscale":
            to = "https+insecure" if sec.get("self_https") else "http"   # (the app's own certificate, on this machine only)
            r = M().host_cmd(["tailscale", "serve", "--bg", f"--https={sec['port']}", f"{to}://127.0.0.1:{sec['port']}"], 60)
            if r.returncode != 0:
                raise RuntimeError(f"Tailscale couldn't switch on HTTPS: {selfupdate._err(r)[0]} "
                                   "(this needs Tailscale 1.52 or newer)")
            if sec["port"] not in (_serve_ports() or {sec["port"]}):
                raise RuntimeError("Tailscale didn't start serving it. Check `tailscale serve status` on the machine.")
            say(f"Tailscale serves it over HTTPS at https://{sec['address']}:{sec['port']}")
        elif sec:
            say(f"It answers over HTTPS at https://{sec['address']}:{sec['port']}")
        with _lock:
            d = _load()
            d.setdefault("apps", {})[p["slug"]] = {
                "name": p["name"], "app": p["app"], "dir": p["dir"], "web": p.get("web"), "added": time.time(),
                "data": st.get("base") if st.get("kind") in ("folder", "dataset") else None,
                "dataset": st.get("dataset"), "quota": st.get("quota_text"),
                "https": ({k: sec[k] for k in ("mode", "port", "address")} if sec else None),
                "by": (job.get("by") or None), "container": p.get("container") or (
                    "immich_server" if p["app"] == "immich" else p["slug"])}
            (d.get("removed") or {}).pop(p["slug"], None)
            _save(d)
        main_services_changed()
        say("Added to Services, with update checks like your other containers")
        job.update(state="done")
        U().log("container", f"Added the app {p['name']} ({p['dir']})" + (f", its data in {st['base']}" if st.get("kind") in ("folder", "dataset") else ""))
    except Exception as e:
        job.update(state="failed", detail=str(e))
        say(f"Stopped: {e}")
        if ours is not None:
            with _lock:
                d = _load()
                if p["slug"] not in (d.get("apps") or {}):
                    was = d.setdefault("removed", {}).get(p["slug"]) or {}
                    d["removed"][p["slug"]] = {"dir": p["dir"], "name": p["name"], "removed": time.time(),
                                               "dataset": ours.get("dataset") or was.get("dataset"), "failed": True}
                    _save(d)
        U().log("error", f"Adding the app {p['name']} failed: {e}")
    finally:
        job["finished"] = time.time()
        containers.refresh_soon()


def main_services_changed():
    """The Services page reads apps afresh."""
    try:
        M()._svc_cache["t"] = 0
    except Exception:
        pass


def _run_remove(slug, a):
    job = _jobs[slug]
    p = {"slug": slug, "dir": a["dir"]}
    try:
        r = selfupdate.host(_compose_cmd(p, "down"), UP_TIMEOUT)
        if r.returncode != 0:
            raise RuntimeError(f"docker compose down failed: {selfupdate._err(r)[0]}")
        h = a.get("https") or {}
        if h.get("mode") == "tailscale" and h.get("port"):
            r = M().host_cmd(["tailscale", "serve", f"--https={int(h['port'])}", "off"], 30)
            if r.returncode != 0:
                job["steps"].append({"t": time.time(), "text": f"Tailscale is still serving port {h['port']}. Switch it "
                                     f"off with: tailscale serve --https={int(h['port'])} off"})
        with _lock:
            d = _load()
            (d.get("apps") or {}).pop(slug, None)
            # its folder stays, so it can be added again over it (see _removed_here)
            d.setdefault("removed", {})[slug] = {"dir": a["dir"], "name": a.get("name"), "removed": time.time(),
                                                 "dataset": a.get("dataset")}
            _save(d)
        main_services_changed()
        job.update(state="done")
        kept = f" So is its data in {a['data']}" + (f" (the dataset {a['dataset']})" if a.get("dataset") else "") + "." if a.get("data") else ""
        job["steps"].append({"t": time.time(), "text": f"Stopped and removed its containers. Its folder {a['dir']} "
                                                        f"and everything in it are still there.{kept}"})
        U().log("container", f"Removed the app {a.get('name') or slug} (its folder {a['dir']} was kept)")
    except Exception as e:
        job.update(state="failed", detail=str(e))
        job["steps"].append({"t": time.time(), "text": f"Stopped: {e}"})
        U().log("error", f"Removing the app {a.get('name') or slug} failed: {e}")
    finally:
        job["finished"] = time.time()
        containers.refresh_soon()


def _start(slug, target, *args, kind="add", name=None, app=None):
    sec = sys.modules["security"]
    with _lock:
        cur = _jobs.get(slug)
        if cur and cur["state"] == "running":
            raise HTTPException(409, "That app is already being changed. Wait for it to finish.")
        _jobs[slug] = {"state": "running", "kind": kind, "name": name or slug, "app": app, "started": time.time(),
                       "by": (sec.ACTOR.get() or {}).get("user"), "steps": [], "detail": None, "finished": None}
    ctx = contextvars.copy_context()  # so the activity log says who did it
    threading.Thread(target=ctx.run, args=(target, *args), daemon=True, name=f"apps-{slug}").start()


# --------------------------------------------------------------------------- endpoints (admins: not in VIEWER_GET)
def suggest_folders():
    """Folders to offer for media and the like: the ones you've given LabKeel's file browser (their places on
    the machine), which are usually where your media lives."""
    out = set()
    try:
        me = containers._get(containers.SELF_ID) if containers.SELF_ID else None
        for m in (me.attrs.get("Mounts") or []) if me else []:
            if (m.get("Destination") or "").startswith("/browse/") and SAFE_PATH_RE.match(m.get("Source") or ""):
                out.add(m["Source"])
    except Exception:
        pass
    return sorted(out)


@router.get("/api/apps")
def api_apps():
    w = why_not()
    jobs = {k: v for k, v in _jobs.items() if v["state"] == "running" or time.time() - (v.get("finished") or 0) < 600}
    mine = {k: {**a, "phone_app": M().app_links({"name": a.get("name", ""), "logo": a.get("app", "")})} for k, a in added().items()}
    return {"catalogue": catalogue(), "categories": CATEGORIES, "added": mine, "jobs": jobs,
            "apps_dir": APPS_DIR, "available": w is None, "why_not": w, "suggest_folders": suggest_folders(),
            "https": https_choices(), "https_default_address": _default_address(), **_where()}


def counts():
    """How many of your apps are running, and how many have an update ready, for the menu: the ones under "Your apps"
    on the page, whether they were added here or LabKeel found them."""
    items = {c["name"]: c for c in containers.state.get("items") or []}
    names = {a.get("container") for a in added().values()} | {a["running_as"] for a in catalogue() if a["running_as"]}
    here = [items[n] for n in names if n in items]
    status = updates.api_updates()["containers"]
    return {"running": sum(c.get("state") == "running" for c in here),
            "updates": sum((status.get(c["id"]) or {}).get("status") == "update" for c in here)}


@router.get("/api/apps/count")
def api_count():
    """On every machine together, as the page shows them: the others say how many in their reports."""
    n = counts()
    for _, _, state, _, c in sys.modules["servers"].app_reports():
        if state == "online":
            for k in n:
                n[k] += max(0, c.get(k) or 0)
    return n


def _where():
    """Where data can go, what suits an app best, your folders to suggest, and the ports already taken."""
    pl = places()
    best = best_places(pl["places"])
    return {"storage": {**pl, "best": best}, "folders": suggestions(pl["places"], best["library"]), "busy_ports": _busy_ports()}


@router.get("/api/apps/folders")
def api_folders(path: str = ""):
    """The folders inside one on the machine (admins, and only once adding apps is on)."""
    w = why_not()
    if w:
        raise HTTPException(409, w)
    return browse_folders(path)


LOGO_RE = re.compile(r"^[a-z0-9-]{1,40}$")


@router.get("/api/apps/logo/{app_id}")
def api_logo(app_id: str):
    """A catalogue app's own logo (static/logos). Shown as a picture only: nothing in one can run."""
    p = M().STATIC / "logos" / f"{app_id}.svg"
    if not LOGO_RE.fullmatch(app_id) or app_id not in BY_ID or not p.is_file():
        raise HTTPException(404, "No logo")
    return FileResponse(p, media_type="image/svg+xml", headers={
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox", "Cache-Control": "private, max-age=86400"})


@router.post("/api/apps/preview")
def api_preview(body: dict = Body(...)):
    """What adding an app would write, for the dialog: the compose file and its folder."""
    p = plan(body.get("app"), body.get("values"), adding=False)
    files = dict(p["files"])
    if ".env" in files:
        t = re.sub(r"(?mi)^(\w*(?:password|secret|token)\w*=).*$", r"\1(a new password, made when you add it)", files[".env"])
        files[".env"] = re.sub(r"(?m)^(\w+)=.*$", lambda m: f"{m[1]}=(what you typed)" if m[1] in (p.get("typed") or {}) else m[0], t)
    if p.get("upstream"):
        files["compose.yaml"] = ("# Immich's own compose file, downloaded from its latest release when you add it\n"
                                 "# (as Immich's instructions say), with its port set to " + str(p["ports"][0]) + ".\n")
    warn = []
    for i, port in enumerate(p.get("ports") or []):
        if _port_taken(p, i, port):
            warn.append(f"Port {port} is already in use on this machine.")
    folder = _folder_state(p)
    if folder == "foreign":
        warn.insert(0, _FOREIGN.format(dir=p["dir"]))
    st = p["storage"]
    problem = _dataset_problem(p)
    if problem:
        warn.insert(0, problem)
    new = [f for f in p.get("yours") or [] if M().HOST_NS and not _host_exists(f)]
    return {"slug": p["slug"], "dir": p["dir"], "files": files, "warnings": warn, "new_folders": new,
            "again": folder == "again", "storage": {k: st.get(k) for k in ("kind", "base", "dataset", "quota_text", "reserve", "exists")}}


@router.post("/api/apps/add")
def api_add(request: Request, body: dict = Body(...)):
    """Add an app from the catalogue (admins, the password again). Runs in the background: the page follows
    GET /api/apps/job/<slug>."""
    w = why_not()
    if w:
        raise HTTPException(409, w)
    p = custom_plan(body.get("values")) if body.get("app") == "custom" else plan(body.get("app"), body.get("values"))
    if p["slug"] in added():
        raise HTTPException(409, f"There's already an app called {p['slug']}. Choose another name.")
    for i, port in enumerate(p.get("ports") or []):
        if _port_taken(p, i, port):
            raise HTTPException(409, f"Port {port} is already in use on this machine. Choose another.")
    if _folder_state(p) == "foreign":
        raise HTTPException(409, _FOREIGN.format(dir=p["dir"]))
    problem = _dataset_problem(p)
    if problem:
        raise HTTPException(409, problem)
    sys.modules["security"].confirm_password(request, body.get("password"))
    st = p.get("storage") or {}
    U().log("container", f"Adding the app {p['name']} into {p['dir']}" + (
        f", with its data in {st['base']}" + (f" (a new dataset, {st['dataset']})" if st.get("kind") == "dataset" and not st.get("exists") else "")
        if st.get("kind") in ("folder", "dataset") else ""))
    _start(p["slug"], _run_add, p, name=p["name"], app=p["app"])
    return {"ok": True, "slug": p["slug"]}


@router.get("/api/apps/job/{slug}")
def api_job(slug: str):
    return _jobs.get(slug) or {"state": None}


@router.get("/api/apps/{slug}/files")
def api_files(slug: str):
    """An added app's compose file, to read on the page (.env files can hold passwords: not shown)."""
    a = added().get(slug)
    if not a:
        raise HTTPException(404, "No app with that name")
    try:
        text = _host_read(f"{a['dir']}/compose.yaml")[:200_000]
    except OSError as e:
        text = f"# Couldn't read {a['dir']}/compose.yaml: {e}"
    return {"dir": a["dir"], "compose": text}


@router.post("/api/apps/{slug}/remove")
def api_remove(slug: str, request: Request, body: dict = Body(default={})):
    """Stop and remove an app's containers (docker compose down). Its folder and data are kept."""
    w = why_not()
    if w:
        raise HTTPException(409, w)
    a = added().get(slug)
    if not a:
        raise HTTPException(404, "No app with that name")
    sys.modules["security"].confirm_password(request, body.get("password"))
    U().log("container", f"Removing the app {a.get('name') or slug}")
    _start(slug, _run_remove, slug, a, kind="remove", name=a.get("name"), app=a.get("app"))
    return {"ok": True}

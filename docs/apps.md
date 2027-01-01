# Apps

The **Apps** page is LabKeel's app store. Your apps are at the top, and the ones you can install are underneath. Press
**Install**, check a couple of choices LabKeel has already made for you, and it writes the compose file, starts the
app and puts it on your Services page. Everything it makes is ordinary Docker Compose you can manage yourself.

## Turning it on

Adding apps is off until you turn it on, because an app's containers get whatever their compose file asks for.
In LabKeel's `docker-compose.yml`:

```yaml
    environment:
      - LABKEEL_ALLOW_APP_INSTALLS=1
```

then `docker compose up -d`. Until then you can still look round the apps and see the compose file each one
would get.

Only admins see the Apps page. Adding or removing an app asks for your password again, and each step goes in
**Settings → Advanced**. LabKeel also needs `LABKEEL_HOST_COMMANDS` left on (the default) and Docker Compose on
the machine (`docker compose version`).

### On your other servers

Apps can go on any server that has [joined your LabKeel](servers.md), once that server allows it. Its agent needs to be
0.5.19 or later. On that machine, in the folder that holds `labkeel-agent`:

```sh
cd labkeel-agent
echo LABKEEL_ALLOW_REMOTE_CHANGES=1 >> .env
echo LABKEEL_ALLOW_APP_INSTALLS=1 >> .env
docker compose -f agent.compose.yml $([ -f agent.local.yml ] && echo -f agent.local.yml) up -d
```

You turn it on there, and not from your main LabKeel, because an app can have full control of the machine it runs on. While
it's on, anyone who takes over your main LabKeel could do the same to that machine, so leave it off where you don't need it.

- **Install** then asks which server first. **Allow apps** beside a server that doesn't allow it yet shows these commands.
- **Your apps** has every server's apps, with the server's name under each.
- The places, folders, ports and Docker used are that server's own. The app's compose file is kept there, in
  `/srv/labkeel/apps/<name>` (`LABKEEL_APPS_DIR` in its `.env` changes where), and keeps running if your main LabKeel is off.
- On the Services page the app has the server's name after it, such as "Films on nas".
- Making a dataset for the app needs `LABKEEL_ALLOW_ZFS_CHANGES=1` there as well.
- Some apps aren't made for every kind of processor. If one won't run on a Raspberry Pi, say, LabKeel tells you when it
  tries to download it.

## Installing an app

With more than one server, **Which server should it go on?** comes first. Then:

1. **Where should it live?** Your pools, other drives and the server's own drive, each with its free space. **Best
   choice** marks a healthy pool that survives a drive failing: the one with most room for apps that grow big, such as
   photos and films, or a solid-state one for the rest. To use a dataset you already have, open **Choose one of your
   datasets instead**. See [Where an app's data is kept](#where-an-apps-data-is-kept).
2. **Your folders**, if the app uses any. LabKeel suggests ones you already have by their names (a folder called
   `Films` for your films, say), or a new one. Press **Change** to tap through to another, or type it.
3. **A password, a licence or a secure connection**, for the few apps that need one.
4. **A check.** The name, address and the app's own folders are filled in; **Change** opens any of them. If the usual
   port is taken, it already has the next free one. You can read the whole compose file here too.

Then press **Install** and give your password.

## What happens when you install one

1. LabKeel writes `compose.yaml` into the app's own folder on the machine: `/srv/labkeel/apps/<name>`
   (`LABKEEL_APPS_DIR` changes where). The app's settings live in that folder too, in `config` and the like.
2. It runs `docker compose pull`, then `docker compose up -d`, in that folder.
3. It waits until the app answers on its port (up to three minutes), or for an app with no web page, until its
   containers are running.
4. It adds the app to the Services page, in an **Apps** group. This is kept in LabKeel's own data
   (`data/apps.json`): your `config.json` is never rewritten.

You can watch each step, or close the window and carry on: the app shows as **Installing** at the top of the page. If
something fails, it says why, and **Check and try again** keeps your choices. Whatever was already made stays where it
is, and is used when you try again.

More about the choices:

- **Name**: also the folder name and the container name. For a second one (another Jellyfin for the children, say),
  open the app at the top of the page and press **Install a second copy**.
- **Port**: the port on the machine. LabKeel won't use one something else is already listening on. A few ports
  can't be changed (Pi-hole's DNS on 53, Plex and Home Assistant, which use the machine's own network).
- **Folders**: your media, photos, downloads and so on. Where an app can only look and not change anything, it says so.
  A folder that isn't there yet is made for you, owned by the account the app runs as. One that is
  there is never changed.

Folders it refuses: system folders (`/etc`, `/usr`, `/var/lib/docker` and the like), `/` and a whole top-level
folder such as `/tank` (choose `/tank/media` instead), and anything with `..` in it.

## Passwords you type

A password or code you type while adding an app (Pi-hole's web page password, Plex's claim code) goes in a file called
`.env` beside the compose file, readable only by root. It isn't in the compose file, and the check before you install
doesn't show it. Adding the app again later uses the password you type then.

A compose file you paste in yourself can hold passwords, so it's saved readable only by root as well.

**Pi-hole added before 0.5.14** has its password in `compose.yaml`, which anyone with an account on the machine can read.
LabKeel doesn't rewrite files behind your back, so either make the file private:

```sh
sudo chmod 600 /srv/labkeel/apps/pi-hole/compose.yaml
sudo sh -c 'chmod 600 /srv/labkeel/apps/pi-hole/compose.yaml.old 2>/dev/null || true'
```

or remove Pi-hole on the Apps page (its settings are kept) and add it again, which moves the password to `.env`. If other
people have accounts on the machine, choose a new password while you're there.

## Nextcloud

Adding Nextcloud brings everything it needs, already connected, so its first page asks only for the admin's name
and password:

| Container | What it is |
| --- | --- |
| `nextcloud` | Nextcloud itself (the official `nextcloud:apache` image) |
| `nextcloud-db` | PostgreSQL, its database. Not open to the network |
| `nextcloud-redis` | Redis, for file locking and caching. Not open to the network |
| `nextcloud-cron` | Runs Nextcloud's background jobs every five minutes |

- The database's password is made for you and kept in `.env` beside the compose file, readable only by root. It
  isn't in the compose file and the window never shows it. You don't need it: Nextcloud is given it directly.
- Nextcloud only works properly over HTTPS, so the window asks how, as for Vaultwarden (see below). It's told
  the address you'll use, which is what stops its "untrusted domain" page. Open it by that same address every
  time; the phone and desktop apps need exactly that address.
- It has three folders: the app and its settings, your files, and the database. The first step puts them together in
  one place; to point the files folder at a bigger pool, press **Change** beside **Its folders** at the last step. Keep the
  database on a local drive, not a network share.
- If you added Nextcloud with an earlier LabKeel (the linuxserver.io image, which asked you for a database), it
  carries on working as it is. To move to this one, remove it and add it again with new, empty folders.

## ownCloud stuck on "Logging you in"

An ownCloud added with LabKeel before this fix can stop at "Logging you in", with
`identity provider temporarily unavailable` in its log. Signing in, it calls the address you open it by, and
from inside Docker that address can be out of reach. New installs are set up so that address means the container
itself. To fix an existing one, in `/srv/labkeel/apps/owncloud/compose.yaml`:

1. Set `PROXY_TLS: "true"` and `OCIS_INSECURE: "true"`. (It only lets ownCloud accept its own certificate from
   itself; your browser still gets the trusted one.)
2. Add to the `owncloud` service, with your own address:
   ```yaml
       extra_hosts:
         - "your-machine.your-tailnet.ts.net:127.0.0.1"
   ```
3. Run `sudo docker compose up -d` in that folder, then:
   ```
   sudo tailscale serve --https=9200 off
   sudo tailscale serve --bg --https=9200 https+insecure://127.0.0.1:9200
   ```

If you open it by a number (like 192.168.1.20) with a certificate made here and it still hangs, the machine's
firewall is stopping the container reaching that number: add it again using a name instead.

## Where an app's data is kept

The first step of installing lists the places on the machine, each with its free space:

| Choice | What happens |
| --- | --- |
| A ZFS pool or dataset | With **Give it its own dataset** on, LabKeel creates `<pool>/<app>`, mounted in the usual place, so the app has its own snapshots. Switch on **Limit how big it can grow** and it can't go past the size you give (a ZFS quota). **Set that much aside for it now** keeps that space for it (a reservation). With the dataset switch off, it uses a plain folder there instead. |
| Another drive | Data goes in a folder named after the app on that drive. A plain drive (ext4, XFS and so on) can't hold one folder to a size: for a limit, use a ZFS dataset. |
| This server's own drive | Settings and data go in the app's own folder, `/srv/labkeel/apps/<app>`. |

The app's own folders follow your choice, and you can still point any one of them somewhere else at the last step. The
compose file always stays in `/srv/labkeel/apps/<app>`, with the others.

- Making a dataset is a change to a pool, so it also needs `LABKEEL_ALLOW_ZFS_CHANGES=1`. Without it you can
  still keep the data in a folder on the pool.
- The limit is in the same units as the rest of LabKeel (1 GB = 1000 MB). Change it later on the pool's page,
  under Datasets.
- If the dataset can't be made (not enough room to set the space aside, say), nothing is downloaded or started.
- Removing an app keeps its dataset and everything in it. Adding the app again with the same choice uses it as
  it is. To delete the data, delete the dataset on the pool's page.
- System folders, read-only datasets and ones that aren't mounted aren't offered.

## Secure connections (HTTPS)

Some apps are no use over plain HTTP: browsers refuse a password manager's encryption on an unencrypted page,
and phone apps won't sign in. For Vaultwarden, Nextcloud and ownCloud the window asks how you'll open it, and the app's own
plain web port is never opened to your network:

- **With Tailscale** (the one to pick if you can). LabKeel runs `tailscale serve` on the machine, so the app is
  reached at `https://<machine>.<tailnet>.ts.net:<port>` with Tailscale's own certificate, which every device
  trusts, renewed by Tailscale. Only devices on your tailnet can reach it. Needs Tailscale 1.52 or newer, signed
  in, with HTTPS turned on on the DNS page of the Tailscale admin console (the window says if it isn't). The app
  listens on `127.0.0.1` only. **Remove** switches the `tailscale serve` entry off again.
- **In a browser at home**, with a certificate made here. LabKeel adds a small Caddy container (`<app>-https`) that speaks HTTPS on the
  port you chose and passes the traffic to the app, using a certificate it makes for the address you give. The
  certificate is valid for about 27 months and lives in the app's `https/certs` folder (the key is readable by
  its owner only). Browsers warn once, and phone and desktop apps usually refuse it, so use it for the web page.
  To renew it, remove the app and add it again: its folder and data are kept.

Open the app by the same address every time. ownCloud in particular is told its address when it's added, and
its apps need exactly that one.

## The catalogue

| App | What it is | Worth knowing |
| --- | --- | --- |
| Jellyfin | Films, shows and music, streamed to any device | |
| Plex | The same, with Plex's apps and sign-in | Uses the machine's own network, port 32400 |
| Immich | Your photo library, with a phone app that backs up | Uses Immich's own compose file; LabKeel writes its `.env` with a fresh database password |
| Home Assistant | Home automation | **Full control of the machine** (it asks for privileged mode, to reach USB sticks and Bluetooth), and the machine's own network |
| Sonarr, Radarr, Prowlarr | Find and fetch shows and films | |
| qBittorrent | Downloads | Its first password is in its log (Containers → qbittorrent → Logs) |
| Jellyseerr | Lets people ask for films and shows | |
| Audiobookshelf | Audiobooks and podcasts | |
| Navidrome | Your music collection, streamed | |
| Paperless-ngx | Scans your documents and makes them searchable | Brings its own Redis |
| Nextcloud | Files, calendars and contacts | Comes with its database (PostgreSQL), cache (Redis) and background jobs already connected: see below. HTTPS only |
| Syncthing | Keeps folders in step between devices | |
| Vaultwarden | Your own Bitwarden-compatible password manager | HTTPS only: see [Secure connections](#secure-connections-https) |
| ownCloud | Files synced to every device, shared by link (ownCloud Infinite Scale) | HTTPS only. Its first admin password is in its log (Containers → owncloud → Logs) |
| Uptime Kuma | Watches your sites and services | |
| Pi-hole | Blocks adverts for your whole network | Needs port 53. On Ubuntu, free it first: `DNSStubListener=no` in `/etc/systemd/resolved.conf` |
| Minecraft Bedrock | A Minecraft server for phones, consoles and Windows | You accept Minecraft's licence when you add it |

If an app is already running on the machine, however you set it up, it's shown with your apps at the top instead of in
the list, so you don't add a second copy by mistake. Searching still finds it.

The logos come from [Dashboard Icons](https://github.com/homarr-labs/dashboard-icons) (Apache License 2.0) and are part
of LabKeel, so your browser fetches nothing from outside. Each is the trademark of its own project.

### Your own compose file

**Add any app with a compose file**, at the bottom of the page, takes any compose file you paste (up to 100 KB). LabKeel puts it in its own
folder, asks Docker Compose to check it first, then runs it the same way. Give it the web page port if you'd
like it on the Services page.

## Afterwards

Press an app at the top of the Apps page to see its address, where its data and compose file are, and:

- **Open** goes to its web page.
- **Update**, when the Containers page has found a newer image for it, opens the container's update panel.
- **About version 4** (or whichever it is), when a new major version is out: its release notes, and how to move to it. **Update to 4** does it for you ([updates.md](updates.md#moving-to-one)).
- **Logs** opens its container's log.
- **Install a second copy**, for apps that can be there twice.
- **Remove**, for apps added on this page.

**Remove** runs `docker compose down` and takes the app off the Services page. Its folder, settings and data
stay where they are: delete the folder yourself if you're sure. Adding it again with the same name picks up
where it left off.

To change something LabKeel didn't ask about, edit `compose.yaml` in the app's folder and run
`docker compose up -d` there, as you would for any compose project.

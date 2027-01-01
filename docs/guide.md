# The LabKeel guide

Everything LabKeel does, page by page, and how it keeps the machine safe while doing it. To install it, see
[INSTALL.md](../INSTALL.md); for every `docker-compose.yml` setting, see [settings.md](settings.md).

LabKeel is one container that shows your server at a glance and lets you look after it:

- **Overview**: a "needs attention" list at the top (failed drives, rebuilds, crashed containers, services down, updates waiting for a restart). Press one to go to it, or its cross to dismiss it: it shows again if it gets worse, or if it's fixed and comes back, and alerts to your phone are still sent. Then live CPU (per thread, temperature, load), memory, GPU and network, then a History section (last hour, day, week or month) charting the server's power use and GPU load, plus service, container, storage and drive summaries. **Customise** chooses which cards show, and in what order. Select the CPU or memory card to see the busiest programs and which container each belongs to, or the GPU card for each GPU's power state, memory and the programs using it.
- **Containers**: every container, with its logo, state, uptime, CPU, memory, network and published ports (clickable), in two sections: **Grouped** for groups, and **Apps** for those by themselves. A Compose project with two or more containers starts as a group; [make your own](#groups-of-containers) by dragging. Anything that has crashed is at the top, with a Start button. The filters narrow the list to running, stopped, needing attention or with updates. Each row has Start, Restart and Stop, and so does each group for everything in it (on a phone, tick it and use the bar that appears); tick several to act on them all at once. Select a container for its figures, a link to its web page, its details, and its log: a terminal with errors picked out, which can be searched, held still, copied or downloaded. Restart and stop ask first and warn if players are connected. A container with a newer image out gets an **Update** badge, and one started by Docker Compose can be updated from the dashboard, with the old image put back if the new one doesn't start ([updates.md](updates.md)). Containers you stop here aren't shown as crashed, and don't trigger crash or service-down alerts.
- **Storage**: your pools and drives in a list, and everything about the one you choose beside it (on a phone, on its own screen). Select a pool to open or close its drives. A **red triangle** means a drive has failed and needs replacing; an **amber** one means a warning, such as bad sectors, heat or a pool that's nearly full. A drive's page shows its temperature, wear, age, serial number and what's on it, with its full SMART readings underneath, and lets you rename or test it. A drive ZFS can't see any more stays in the list, with its name, serial and slot, so you know which one to pull. **+** makes, imports or adds to a pool, replaces a drive, or looks for new ones (see [Pools](#pools)). **Filesystems and cache** is at the foot of the list.
- **Files**: your folders as a list or as pictures, with thumbnails, a preview beside the list, a full-screen photo viewer, pinned folders, downloads and folder sizes; in folders mounted read-write, uploads, new folders, renaming, moving, editing text and a 30-day Bin
  With other machines joined, each is a group in the tree with its own folders, and **Two panes** puts any two folders side by side, on any machines, to copy and move between them ([servers.md](servers.md#files-on-your-other-machines)).
- **Services**: links to everything you run, each with a live up/down check (HTTP, TCP, or a Minecraft Bedrock ping that shows players online), as logos, a list or detailed cards
- **Apps** (admins): your apps, and an app store of popular self-hosted ones to install a step at a time, or your own compose file. LabKeel suggests where each should live and which folders it needs, writes the compose file into the app's own folder, starts it, waits until it answers and adds it to Services. Off until `LABKEEL_ALLOW_APP_INSTALLS=1` ([apps.md](apps.md)). Apps can go on your other servers too, each once it allows it ([apps.md](apps.md#on-your-other-servers)).
- **Overview graphs** (Settings → Graphs, or **Graphs** on the Overview): draw each tile as a line, columns, a level bar, a modern gauge, a rev counter, a VU meter or just the number, with its own colour, dial face and red zone. The history charts can be filled, plain lines or columns. Your choice is kept with your account, so it follows you to every device, and viewers can make their own. **Start everyone with mine** (admins) sets what people see until they choose. The red zone is only how a dial looks: alerts are set in Settings → Alerts.
- **Looks** (Settings → Looks): choose one of fifteen themes, an accent colour, how wide pages are (they fill the screen unless you hold them to a width), the lettering, menu icons and whether things move, and arrange the menu. Beside Apps, the menu says when apps have updates ready; **Show how many apps are running** puts that number there instead. Both are yours alone and are kept in the browser you're using, so viewers can set them too, and your phone can differ from your computer.
- **Clusters** (on the Servers page): machines looked after together. A **group of servers** is just a name for machines LabKeel already knows. **Docker Swarm** shows a Swarm's nodes, services and whether its managers can still agree, and with `LABKEEL_ALLOW_CLUSTER_CHANGES=1` lets admins drain a machine, scale and restart services and join machines ([clusters.md](clusters.md)). Kubernetes is planned for later.
- **Servers**: a map of this machine and your others (a NAS, a Raspberry Pi, a second server), how they're connected, and the clusters they belong to. Select a machine for its details, or a cluster's name to open it. **+** adds a server or a cluster. Choose symbols, figures, colours and the arrangement in **Settings → Servers map** (admins, [servers.md](servers.md#making-the-map-your-own)). Each other machine runs LabKeel's small agent and reports here over HTTPS, with its figures, containers, storage and drive health. The arrow beside the machine's name switches to that machine: Overview, Containers and Storage become its own, to manage as well as see where that machine allows it. **Containers → All servers** lists every container on every machine. Their shared folders are always on the **Files** page ([servers.md](servers.md#managing-another-machine)).
- **Set-up** (admins): opens once you've made the first account, and any time from **Settings → General → Look again**. Four steps: what's on this machine (Docker, ZFS, software RAID, drives, graphics card, HTTPS), your drives and pools, the services it can see running (tick the ones to add to Services), and what LabKeel may change. Looking changes nothing. The switches on the last step rewrite `docker-compose.yml` and restart LabKeel, after showing you exactly what will change and asking for your password. For an hour after you make the first account, that's all; after that, you also need a one-time code that LabKeel prints in its log (`docker logs labkeel`) when you ask for one, unless `LABKEEL_ALLOW_CONFIG_CHANGES=1`.
- **Settings**: alerts, restart schedules, update checks, drive care, accounts, configuration files and LabKeel's own updates, each on its own page


## Services and names

1. **`config/config.json` → `services`** (the full reference is in [services.md](services.md)): `url` is the link your browser opens, so use the address you'd type into your browser (a Tailscale or reverse-proxy name, say). `check` is what the server probes, which is usually `127.0.0.1` plus the port. Check types:
   - `"http://…"`: up if it answers with anything below HTTP 500
   - `{ "type": "tcp", "host": "…", "port": 443 }`: up if the port accepts a connection
   - `{ "type": "bedrock", "host": "127.0.0.1", "port": 19132 }`: pings a Bedrock server and shows players online and version
   - Leave `check` out to probe `url` itself. Use `{ "type": "none" }` for link-only entries.

   Add `"container": "<container name>"` to tie a service to its container (the Compose service name works too). A stopped container then shows the service as down. A running container that doesn't answer shows amber, with the reason. For `bedrock` checks with a container, the ping goes straight to the container's own address and port, so no host or port is needed. Add a second Bedrock server by copying that entry with the other container's name.

   `{gateway}` in a `url` or `check` is replaced with your router's address, read from the server's routing table.

   **Display names:** rename any container (open it, then Rename) or service (pencil on its card) from the dashboard. Names are saved in `./data/overrides.json` and survive rebuilds. They only change what the dashboard shows.
2. **`config/config.json` → `drive_labels`** (optional): map a drive's serial (shown on its page in Storage) to a friendly name. Config changes apply without a restart.
3. **`docker-compose.yml` → volumes under `/browse`**: these are the folders that appear on the Files page. **Add a folder** on that page writes them for you. To browse a ZFS pool, add its mountpoint (`zfs get mountpoint <pool>`).

## GPUs, power and history

- **GPUs**: read from the host's `nvidia-smi`, which keeps running and reports every 5 seconds (at your live refresh rate while a dashboard page is open). The Overview shows average use, the hottest temperature, memory, and how many video encodes are running (Plex hardware transcoding shows up here). No NVIDIA driver? The card shows your containers instead.
- **Power**: LabKeel finds the hardware by itself and adds up what every part draws. There's nothing to fill in except, if you'd like to see costs and a monthly estimate, your electricity price (Settings → Power, which also lists each part). On the Overview, press **What's using it** under the power chart for each part's watts.
  - *Measured*: the CPU and memory (RAPL), and graphics cards (`nvidia-smi`, or the card's own sensor for AMD and Intel). A server with its own power meter that Linux can read (`power_meter`) has the whole machine measured, and nothing is estimated.
  - *Estimated*, marked ≈: each drive, by its type, how busy it is and whether it's asleep; memory, by the number of modules, if it has no counter; the motherboard, fans and SAS cards, by the kind of case and what's found; and the power supply's losses, at a typical 87% efficiency. The typical figures are at the top of `app/power.py`.
  - *Limits*: only a plug-in meter knows the exact figure at the wall. Drives behind a hardware RAID card count as the one drive Linux sees, and screens and USB devices other than drives aren't counted. A machine with no power sensor at all shows no figure, and a virtual machine shows only what it can measure.
- **History**: kept in `./data/history.db`. One-minute averages for 2 days, ten-minute averages for 35 days, about 10 MB at most. The price applies to past history too.
- **Gaps**: if readings stop for 10 seconds or more while the dashboard is running, the server was too bogged down to keep up. That stretch is shaded **red** on the History charts and the live graphs, with what the CPU, disks and memory were doing and which programs were busiest (hover the band to read it). You also get a "Server slowed down" alert (at most one every 15 minutes) and an entry in the activity log. Stretches when the dashboard or the server wasn't running (an update, a restart) are shaded **grey** and don't raise that alert. The 10 seconds can be changed in Settings → Alerts.

## Drive care

For the drives in each ZFS pool, LabKeel watches what ZFS itself says about each one, as well as its SMART health.

- **When a drive fails** (ZFS faults it, it disappears, or SMART says it's failing), you get an urgent alert naming it, a red triangle beside it and its pool, a card on Overview, and a reminder every 12 hours (Settings → Drives) until it's replaced.
- **Replacing it**: choose **Replace it, step by step** on the drive or its pool, or **+ → Replace a drive…**. **Find it** shows the drive's name, serial number and slot, so you pull the right one. **Swap it** asks how the new one will fit: in a free slot, which is safer because the pool stays protected while it rebuilds, or in the same slot, in which case LabKeel takes the old one offline first. **Shut down to fit it** is there if you need it. **Choose** waits for the new drive to appear. **Rebuild** shows the progress and time left, and you get a message when it's done.
- **Safety**: only drives that aren't mounted, aren't in another pool, aren't USB and are big enough are offered. A drive with anything on it needs its serial number typed before it's erased. The replacement is added by its permanent `/dev/disk/by-id` name, so the pool doesn't care if `nvme` numbers change.
- **Automatic rebuild** (off by default): if a blank drive at least as big as the failed one is plugged in while one is waiting, the rebuild starts by itself.
- **While a pool has no redundancy**, scheduled restarts are held, and any containers you choose (Immich, for example) are stopped and started again once the pool is healthy.
- **Scrubs**: start, pause or stop one from the pool. If none has finished in 35 days you get a reminder.
- **Self-tests**: run a short or long SMART self-test from any drive's details, or schedule them weekly (the first of the month can be a long one). A failed test raises an alert.
- **Clear errors**: after you've fixed a cause such as a loose cable, clear ZFS's error counts from the pool or the drive.
- Warning limits for temperature and SSD wear are in Settings → Drives.

## Pools

Select a pool on the Storage page to see its details. It works the same for every pool, including ones you add later. **New pool…**, **Add drives to a pool…** and **Import a pool…** are under **+**, and what you can do to the pool itself is under **⋯**.

- **What's using it**: free space, and what each dataset and the snapshots take up, along with the biggest folders kept straight in the pool rather than in a dataset (admins only; measured in the background, and again after six hours or when you choose **Measure again**), how much compression saves, and any problems with what to do about them.
- **Drives**: the layout, each group (RAIDZ, mirror, single drive) with its drives, their state, temperature, TRIM state and live speed. Select a drive for its health, or to replace it.
- **Datasets**: every dataset with its space, free space, snapshots, compression and where it's mounted, and which running containers use it. Select one to change its compression, record size, size limit (quota), access times, read-only, sync and snapshot-folder settings; to take a snapshot; to make a dataset inside it; or to delete it. "New dataset…" offers sensible record sizes for general files, big media files, databases and VM disks.
- **Snapshots**: every snapshot, newest first, with how much space each holds (what deleting it would free). Take one, delete several at once, or roll a dataset back. **Automatic snapshots** per dataset: choose how many hourly, daily, weekly and monthly ones to keep (the usual is 24, 14, 8 and 12). They're taken on the hour, at midnight, on Mondays and on the 1st, including any missed while the server was off, and the oldest beyond your numbers are deleted. Only snapshots the dashboard took itself (named `auto-…`) are ever deleted automatically.
- **Upkeep**: scrub and TRIM now, pause or stop them, and schedule either weekly or monthly. Automatic TRIM on or off. Pool options (autoexpand, autoreplace, what to do if drives stop answering, a note). Add a hot spare, a cache or log drive, or another group of drives matching the pool's layout; widen a RAIDZ group by one drive (OpenZFS 2.3 or later); mirror a single drive; remove spares, cache and log drives; detach a drive from a mirror. Turn on newer pool features. Export or disband the pool.
- **History**: every change ZFS recorded for the pool, newest first (automatic snapshots hidden unless you ask).
- **New pool**: three steps. Pick free drives (never mounted ones, ones in a pool, USB drives, or LVM/RAID/swap/encrypted ones), and the layout options show usable space and how many drives can fail for exactly those drives, with a suggestion. Choose a name, compression and sector size. Drives go in by their permanent `/dev/disk/by-id` names, with `ashift=12`, LZ4, `xattr=sa` and `relatime` by default, and automatic TRIM for SSDs.
- **Import**: finds pools on the drives that aren't imported: ones moved from another machine, exported, or destroyed by mistake (those can often be recovered). Datasets are mounted where they were, except anywhere that would cover a system folder (`/etc`, `/usr`, `/home`…) or a folder that already has files in it; those are left unmounted and listed.

**Safety.** Anything that erases data or can't be undone (disbanding a pool with anything in it, exporting one, deleting datasets or snapshots, rolling back, keeping fewer automatic snapshots than there are, adding a group of drives, widening RAIDZ, turning on new features, or using a drive that isn't blank) needs the name typed **and your dashboard password again**. So do the changes that take away redundancy: detaching a drive from a mirror, removing a spare, cache or log drive, taking a drive offline, and replacing a drive that's still healthy. After you've given it, the same browser at the same address isn't asked again for 10 minutes (except to disband a pool, which asks every time). Wrong passwords count towards the same 5-tries pause as the sign-in page. So a stolen session cookie on its own can't delete your data or weaken the pool.

**Disbanding a pool** (⋯ → **Disband…**) deletes the pool and frees its drives. LabKeel looks inside it first:

- **Nothing in it at all**: one question, and it's done. The server checks again as it does it.
- **Anything in it**: it lists what will be lost, and needs the pool's name typed and then your password or a passkey. That's asked every time. A single file, empty folder, snapshot or volume counts, and so does anything it can't look inside, such as a dataset that isn't mounted. With LabKeel's own sign-in off, or when a proxy signs you in, there's no password for it to ask for, so typing the name is the only check.
- **In use**: it names the running containers using the pool. Stop those first.

To keep the files and move the drives to another machine, use **Export…** instead.

**Renaming a pool**: select its name. This only changes the name LabKeel shows, here and in alerts, which give both (`Media (tank)`). The ZFS name and the folders (`/tank/…`) stay as they are, so containers such as Plex and Immich, shares and backups aren't affected. The pen beside a dataset or folder in **What's using it** does the same for those: the real folder isn't touched. To rename the real folder, use the Files page, then point your apps at the new name. Two pools can't have the same name. Changing the real ZFS name would move the folders and break those mappings, so LabKeel doesn't offer it.

If a pool is imported with datasets left unmounted (because they'd have covered a system folder or a folder with files in it), those datasets are set to `canmount=noauto`, so they stay unmounted after the next restart too. Mount them yourself once you've chosen a safe place.

If one dataset's automatic snapshots fail (its pool is full, a drive is hanging), the others carry on, and the problem is logged and alerted once. ZFS commands that hang on a failing drive are given up on after their time limit instead of holding the dashboard up.

The dashboard refuses to export or disband a pool, delete a dataset or roll one back while a running container uses it (it names them), or while Docker keeps its own files there. Pools and datasets can't be mounted over system folders. Names are checked against what ZFS reports at that moment, and drives are chosen by serial number from the free ones, never by a path from the browser.

Ubuntu's `zfsutils-linux` package already scrubs every pool on the second Sunday of the month (and TRIMs SSD pools on the first Sunday). The Upkeep tab says so when it finds that job; you can keep it, or schedule your own instead.

**Memory cache**, under Storage → Filesystems and cache: how much memory ZFS is holding for recently read files, against its limit. ZFS gives this memory back when something else needs it, so LabKeel doesn't count it as used; the Overview's memory card shows it separately. **Change limit** sets how big it may grow (or lets ZFS decide), straight away and for every restart after. It asks for your password. A smaller cache frees memory, but files opened often are read from the drives more.

`LABKEEL_ALLOW_ZFS_CHANGES: "0"` makes all of this read-only, drive care's replace, offline and clear buttons included: the pages still show everything, but nothing in ZFS can be changed.

## Settings

Settings has ten tabs: General, Alerts, Containers, Drives, Power, Graphs, Servers map, Looks, Security and Advanced. Viewers see two of them, Graphs and Looks.

- **Changes save by themselves.** There's no Save button. Change something and it's kept straight away, with a short "Saved" message and an **Undo**. A number or a time is saved once you stop typing. If a number is out of range, LabKeel says so and puts the old one back. The one exception is configuration files, which show you what will change first.
- **Switches say what they do.** Each has On or Off beside it, and a sentence underneath for how it's set now.
- **Find a setting** searches every tab, and you can change what it finds right there.

What's in them:

- **Restart schedule** (Power): daily, weekly, or on the first chosen weekday of each month, in the server's own time zone. It can hold the restart while someone is on Minecraft (any service with a `bedrock` check) or watching Plex (needs your Plex token). It keeps checking for the time you choose, then skips or restarts anyway. It can also restart only when Ubuntu says updates need it. It won't restart within 20 minutes of booting, and if the dashboard was off at the scheduled time, that restart is skipped rather than run late.
- **Live figures** (General): how often the live figures update: every 0.3, 0.4, 0.5, 1, 2 (default) or 5 seconds. The server only reads them that fast while a dashboard page is open, so a fast setting costs nothing when nobody's looking.
- **Restart or shut down** (Power): both ask for confirmation and your password first; restarting shows who's using the server. After a shut-down the server stays off until someone presses its power button.
- **Alerts:** to the ntfy app (`https://ntfy.sh/<a-long-random-topic>`, or your own ntfy server) or a Discord webhook. You're told when a drive is failing or hot, a pool degrades or finds damaged files, an automatic snapshot fails, a pool passes its fullness limit (80% by default: ZFS slows down when nearly full), a disk or a dataset with a size limit passes yours, a container crashes or keeps restarting, a service is down, the server slows down, or the server restarts. Each problem is sent once, plus a message when it clears. To avoid noise, a problem has to last before it's sent (a service 3 minutes, a container 2, a full disk 2) and has to stay fixed for 3 minutes before "back to normal". A full disk clears only once it's 2 points under your limit. If the same problem comes back within 30 minutes of clearing, it has to last 10 minutes before you're told again. **Quiet hours** hold anything that can wait and send it as one summary afterwards; a failing drive, a degraded pool or repeated wrong passwords still get through.
- **Drive care** (Drives): see above.
- **Weekly Docker clean-up** (Containers): removes images no container uses, plus build cache.
- **Configuration files** (Advanced): LabKeel's own `docker-compose.yml`, `config.json` and each app's compose file. **Form** shows a compose file as its ports, folders, settings and restart rule, with the `LABKEEL_ALLOW_…` switches as switches; **Text** shows the file itself (`config.json` is text only). Your choice is remembered in this browser. The form changes only the lines you change, so comments and everything it doesn't show stay as they are. **Review and save** shows the lines that will change, checks the file first (JSON for `config.json`, `docker compose config` for compose files) and asks for your password. Then **Save**, or, for a compose file, **Save and apply** (`docker compose up -d` for that app) or **Save and restart LabKeel** for its own. The old version is kept (the last 10 of each, in `data/config-history`), and the change goes in the activity log. Admins can always read these files here; changing them needs `LABKEEL_ALLOW_CONFIG_CHANGES=1`.
- **Activity log** (Advanced): everything LabKeel does, and who did it, searchable.

Changes that would quietly lower the server's guard ask for your password again: changing where alerts go, turning any alert off, raising an alert limit, turning on or moving quiet hours, turning on automatic drive replacement, changing which containers are paused during a drive swap, or letting restarts go ahead during a rebuild. If you cancel, the setting goes back to how it was. Everything else saves without asking.

Settings, names, history, certificates and the activity log live in `./data`. Back up that folder along with `config.json`. Files there are written safely (a power cut can't leave one half-written), and if one is ever damaged anyway, it's moved aside as `<name>.damaged-<time>` and defaults are used, rather than being overwritten.

Restarts need `pid: host` and `privileged: true`, which are already in the compose file. Set `LABKEEL_ALLOW_RESTART: "0"` to turn restarting off completely.

## Access and security

The dashboard can read the Docker socket and the folders you mount, and it can restart the server. Keep it off the open internet, use HTTPS, and set a password.

### HTTPS (on by default)

The dashboard serves HTTPS on its own port. Opening the old `http://` address redirects to the secure one. `LABKEEL_HTTPS` picks the certificate:

| `LABKEEL_HTTPS` | Certificate |
| --- | --- |
| `auto` (default) | Your own certificate if there's one in `./certs`. Otherwise a **trusted Tailscale certificate** for `<machine>.<tailnet>.ts.net`. Otherwise its own self-signed one: still encrypted, but browsers warn. |
| `tailscale` | Tailscale only. Errors out rather than falling back. |
| `off` | Plain HTTP. Only use this behind a proxy that does HTTPS, such as Caddy. |

If renewing the Tailscale certificate fails (Tailscale restarting, say), the dashboard keeps using the current one while it's still valid, retries every 10 minutes, and says so in Settings → Security. It never swaps a trusted certificate for its self-signed one.

**Turning on the trusted Tailscale certificate:** in the Tailscale admin console, open **DNS**, make sure MagicDNS is on, and under **HTTPS Certificates** choose **Enable HTTPS**. The dashboard picks it up within 10 minutes, or straight away after `docker compose restart`. Then use `https://<machine>.<tailnet>.ts.net:8787`; Settings → Security shows the exact address. It renews by itself, and the dashboard swaps in the renewed certificate without a restart. Other devices need Tailscale running to open that address.

**Your own certificate:** put `tls.crt` and `tls.key` (or `fullchain.pem` and `privkey.pem`) in `./certs`. After replacing them, run `docker kill -s HUP labkeel` to reload them.

**Behind Caddy instead:** set `LABKEEL_HTTPS: "off"` and `LABKEEL_LISTEN_ADDRESS: "127.0.0.1"`, and proxy to it:

```
labkeel.example.com {
    reverse_proxy 127.0.0.1:8787
}
```

### Sign-in

The first time you open LabKeel it asks you to create an admin account, using a one-time code from its log
(`docker logs labkeel`). More accounts, admin or view-only, are added on the Account page. Passwords are
stored only as Argon2id hashes, never as readable text. A cookie keeps you signed in for 12 hours, or 30
days if you tick the box.

An admin can also be set in `docker-compose.yml` with `LABKEEL_ADMIN_USER` and `LABKEEL_ADMIN_PASSWORD_HASH`, a hash made with
`docker exec -it labkeel python accounts.py hash`. There is no way to give LabKeel a password as plain text.

Sign-in only happens over HTTPS. Over plain `http://`, LabKeel shows only a page explaining how to turn
HTTPS on (the Docker health check still works).

It opens without any sign-in only if you set `LABKEEL_ALLOW_NO_SIGN_IN: "1"` and have no accounts; listening on 127.0.0.1 alone is no longer enough, because other containers on the host network, a reverse proxy or a malicious web page (by DNS rebinding) can all reach 127.0.0.1. With sign-in off, every page shows a red "Sign-in is off" banner, and the dashboard only answers to this machine's own names and IP addresses; add any other name you use with `LABKEEL_HOSTNAMES: "dash.example.ts.net"` (comma-separated).

- After 5 wrong passwords from one address within 15 minutes, sign-in from that address pauses for 15 minutes, and you get an alert if alerts are set up. Each try is counted the moment it arrives, so sending many at once doesn't get extra guesses. If 100 wrong passwords arrive from all addresses together within 15 minutes, every sign-in pauses for a while (a `docker compose restart` clears it).
- Settings → Security has **Sign out** and **Sign out everywhere**. Signing out ends that session on the server too, so a copy of its cookie stops working at once. Sign out everywhere replaces the key that signs sessions, so every existing session stops working. Changing an account's password signs that account out everywhere else.
- **Behind Caddy or another proxy**, set `LABKEEL_TRUSTED_PROXY: "127.0.0.1"` (the proxy's address). LabKeel then believes the proxy about each visitor's real address (for the wrong-password pause) and about their connection being HTTPS (without which it won't sign anyone in). Forwarded headers from any other address are ignored. The address is all it checks for these two, so any program that can connect from it (with `127.0.0.1`, anything on this machine, or in a container on its network) can claim to be another visitor, or to have used HTTPS. That gets round the 5-tries pause (not the limit of 100 from everywhere) but signs nobody in. If the proxy is on another machine or has an address of its own, give exactly that address.

If `docker-compose.yml` holds `LABKEEL_ADMIN_PASSWORD_HASH` or `LABKEEL_PROXY_SECRET`, keep it readable only by you: `chmod 600 docker-compose.yml`.

### Letting your proxy sign people in

If Authelia, Authentik, oauth2-proxy or similar already signs people in at your proxy, LabKeel can take the user name from
it. As that name alone decides who someone is, LabKeel only believes it from a request that comes from your proxy's address
**and** carries a secret only the proxy and LabKeel know.

1. Make a secret: `openssl rand -hex 32`.
2. In LabKeel's `docker-compose.yml`, then `docker compose up -d`:

   ```yaml
      - LABKEEL_HTTPS=off
      - LABKEEL_LISTEN_ADDRESS=127.0.0.1
      - LABKEEL_TRUSTED_PROXY=127.0.0.1
      - LABKEEL_PROXY_USER_HEADER=Remote-User
      - LABKEEL_PROXY_SECRET=<the secret>
      - LABKEEL_PROXY_ADMINS=alice
   ```

3. Have the proxy send it in `X-LabKeel-Proxy-Secret`. With Caddy and Authelia, for example (`route` keeps the steps in
   this order, so a `Remote-User` sent by a visitor is always thrown away first):

   ```
   labkeel.example.com {
       route {
           request_header -Remote-User
           forward_auth 127.0.0.1:9091 {
               uri /api/authz/forward-auth
               copy_headers Remote-User
           }
           reverse_proxy 127.0.0.1:8787 {
               header_up X-LabKeel-Proxy-Secret "<the secret>"
           }
       }
   }
   ```

   With nginx, beside your `auth_request` lines: `proxy_set_header X-LabKeel-Proxy-Secret "<the secret>";` and
   `proxy_set_header Remote-User $user;` (whatever variable your sign-in sets).

Keep the proxy's configuration readable only by root too: whoever reads the secret can sign in as anyone, from the
proxy's address. To change it, change it in both places. If it isn't working, Settings → Security and LabKeel's log say why.

Names that are only in `LABKEEL_PROXY_ADMINS`, with no LabKeel account, have no LabKeel password, so they aren't asked for
it again before big changes: the proxy's sign-in is the only check. Give someone a LabKeel account of the same name if you
want them asked.

### Passkeys

Settings → Security adds a passkey (Face ID, Touch ID, Windows Hello, an Android phone or a security key). Then the sign-in page has **Sign in with a passkey**, and the "enter your password" prompt for big changes has **Use a passkey**. The password keeps working as well. Passkeys only work over HTTPS at a name, not an IP address, and belong to the address they were made on: add them while using `https://<machine>.<tailnet>.ts.net:8787`. Only their public keys are stored (`./data/passkeys.json`). Adding or removing one asks for the password, and failed passkey attempts count towards the same 5-tries pause.

When an admin sets a new password for someone, or you use `accounts.py passwd`, that account's passkeys are removed as well, so one added by an intruder stops working. Changing your own password keeps your passkeys: look through the list afterwards, and remove any you don't know. The same goes after changing `LABKEEL_ADMIN_PASSWORD_HASH` in `docker-compose.yml`.

### Phone app

On an iPhone, open the dashboard in Safari, tap Share, then **Add to Home Screen**; on Android, Chrome's menu → **Add to Home screen** (or **Install app**). It opens full-screen with its own icon. Settings → Security → On your phone sets the icon from any picture (cropped square, 512 pixels) or goes back to the built-in one. Re-add it to the home screen after changing the icon.

### Browser protections

- The session cookie is `__Host-` prefixed, Secure, HttpOnly and SameSite=Strict, so scripts can't read it and other sites can't send it or overwrite it.
- Changes (anything that isn't a plain read) are refused when they come from another website, including other sites on your tailnet, which browsers treat as "same-site".
- A strict Content Security Policy lets only the dashboard's own scripts run (matched by hash), so an injected script can't. Pages can't be framed. Requests over 1 MB are refused as the bytes arrive, whichever way they're sent, and a sign-in request over 16 KB is refused outright.
- Connections have time limits. A new one has 10 seconds to start talking, and one where nothing has moved either way for 2 minutes is closed. One address can hold at most 64 at a time (a browser uses about 6), and the whole dashboard at most 512 (`LABKEEL_MAX_CONNECTIONS`). So a slow or flooding client can't tie it up.
- Fonts are bundled, so pages load nothing from outside your server.
- Outgoing checks (services, Plex, alerts) only use `http://` or `https://` addresses. The Plex check doesn't follow redirects, so your Plex token is only ever sent to the address you entered.
- Pages, scripts and API answers are compressed, and scripts and styles are cached until they change.

### File browser

**Choosing the folders.** **Add a folder**, under the folder list, puts another of your server's folders on the page. Tick
the ones LabKeel found, or look for one, give it a name, and choose whether LabKeel may change files in it (it's read only
unless you do). **Folder settings**, in a folder's menu, changes any of that later, or removes the folder from the page
without touching what's in it. LabKeel writes the change in its `docker-compose.yml`, keeps the old copy in
`data/config-history`, and restarts, which usually takes under ten seconds. If it doesn't start properly with the change, the
old file is put back. It needs an admin's password, but not `LABKEEL_ALLOW_CONFIG_CHANGES`, because it can only change
those lines. System folders, hidden folders, whole drives, Docker's data and LabKeel's own folder are refused.

The file browser can change files in folders mounted read-write (`:rw`): new folders and files, uploads of any size (**Add**, or drag files onto the list; set `LABKEEL_UPLOAD_LIMIT_GB` only if you want a cap), uploading whole folders (Add → Upload a folder, or drop a folder onto the list; their structure is kept), searching a folder and everything inside it by name (type in the search box, which shows matches in this folder as you type, and press Enter), copying (Copy to…, Ctrl+C then Ctrl+V, or Ctrl-drag; copies run in the background and show in the strip at the top of the page, and a copy into the same folder is called "name (copy)"), renaming, moving anywhere (with Move to…, or by dragging onto a folder in the list, the tree or the path at the top, which always asks first), and editing text files up to 512 KB. A move on the same drive or dataset is instant. A move to another drive is a background job shown in the strip at the top of the page: everything is copied (links as links, owners, permissions and times kept), the copy's size is checked, and only then is the original deleted. Stopping a move, running out of space or a restart part-way leaves the original untouched and removes the partial copy; one move runs at a time. Deleting moves things to a Bin (a hidden `.dashboard-trash` folder at the top of that drive) where they can be put back for 30 days (`LABKEEL_BIN_DAYS`), then they're deleted for good. The first change asks for your password, then not again for 10 minutes. New things belong to whoever owns the folder they're made in. Folders mounted `:ro` stay read-only, and `LABKEEL_ALLOW_FILE_CHANGES: "0"` turns changing files off everywhere. Every change is in the activity log (a burst of uploads, such as a whole folder, is one line). Replacing a file with an upload puts the old one in the Bin. Uploads and copies always leave 5% of the drive free (at most 10 GB), so the boot drive can't be filled by accident; uploads go one file at a time.

**Big uploads.** Files go up in 32 MB pieces. A piece that fails (Wi-Fi drop, the laptop sleeping, the dashboard restarting) is tried again, and what has already arrived is kept. Progress shows in a slim strip at the top of every page, so you can use the rest of the dashboard meanwhile; the browser asks before you close or refresh the tab while an upload is running. If the tab is closed anyway, the Files page shows **Unfinished upload** in that folder: upload the same file again and it carries on from where it stopped, or **Discard** it. Unfinished uploads untouched for 3 days are removed. The partly-uploaded file waits in the destination folder under a hidden name, so it never goes through the boot drive. With sign-in off, changing files is refused unless `LABKEEL_ALLOW_FILE_CHANGES: "1"` is set explicitly. Uploaded web pages and scripts are shown as plain text, never run, and every file opened from the browser is sandboxed.

**Finding your way round.** Everything you can do with a file or folder is in its **⋯** menu, or a right-click away. On a wide screen, a click shows a file beside the list and a double-click opens it; pictures open full screen, where you can swipe or use the arrow keys to go through the folder's others. **Select** shows tick boxes, for doing something with several at once (or hold Ctrl or Shift while clicking). **Pin** puts a folder at the top, on every device you sign in on. Deleting doesn't ask first: **Undo**, or Ctrl+Z, puts back what you've just deleted, and the Bin keeps it for 30 days.

**Thumbnails** are made for JPEG, PNG, WebP, GIF and BMP pictures up to 100 MB and 120 megapixels. Reading a picture file is risky work, so each one is read by a separate process that has given up root, the network, and writing files or starting programs, and that ends when it's done. The small copies carry none of the photo's details (such as where it was taken) and are kept in `./data/thumbs`: up to 200 MB, for 30 days after they were last looked at. It's safe to delete that folder.

Keyboard shortcuts work on the Files page (press `?` for the list): arrows, Enter, Backspace for up a folder, Space to select, Ctrl+A, Delete, Ctrl+Z to undo a delete, F2 to rename, Ctrl+C / Ctrl+X / Ctrl+V, `/` to search, Shift+N for a new folder and U to upload.

The dashboard's own folder, hidden names (below), `.zfs` snapshot folders and the top-level folders themselves can't be changed, and each change is checked against the folder actually opened, so a link swapped in at the wrong moment can't redirect it. Folders and files matching `files.deny` in `config.json` (SSH keys, `.env` files, cloud credentials) are hidden and can't be opened, even by typing the path. Matching ignores upper and lower case, so `ID_RSA` counts as `id_rsa`.

The dashboard also hides its own folder: its `docker-compose.yml` can hold the admin's password hash, and `./data` holds the key that signs sessions. It finds that folder from its own container's mounts, so this works wherever you put it. To hide other folders as well, list them under `files.hide` in `config.json` as browser paths, for example `["/browse/Servers/homelab/secrets"]`.

ZFS snapshot folders (`.zfs`) can't be browsed: they hold old copies of everything, including the dashboard's own folder. Each file is checked again after it's opened, so swapping a folder for a link at just the wrong moment can't lead the browser somewhere hidden. If Docker can't be asked which folders are the dashboard's own, the file browser closes for a moment rather than guessing.

Under Storage → Filesystems and cache, ZFS datasets share the pool's space, so the pool's root and datasets using under 1 GB are left out of Filesystems. Use the eye button on any row to choose for yourself; your choices are saved.

## Groups of containers

On the Containers page (admins):

- **Into a group:** drag the app onto it. **Out of one:** drag it to the Apps section.
- **A new group:** drag one app onto another, or onto **New group**, which appears while you drag, and give it a name.
- **Several at once:** tick them, then drag any one of them.
- **On a phone or tablet:** hold a row for a moment, then drag. On a computer, Esc cancels a drag.
- **Without dragging:** select the container, then **Details → Group**.

**Undo** puts back what you just moved, and the pen beside a group's name renames it. A group is there until it's empty.

This only changes where LabKeel lists an app. Its container keeps running and its compose file isn't touched. A group's own buttons act on whatever is in it at the time. Everyone who signs in sees the same groups; they're kept in `data/groups.json`. Another machine keeps its own, and needs LabKeel 0.5.15 for it.

## How it reads the host

| What | How |
| --- | --- |
| CPU, RAM, network | `psutil`, with `network_mode: host` and `pid: host` so the numbers are the server's |
| Containers | Docker socket, every 3 s while a page is open (every 10 s otherwise) |
| Filesystems, ZFS, drive-to-pool mapping | the host's own `df`, `zpool` and `lsblk`, run via `nsenter` |
| Drive health | `smartctl` inside the container, every 10 minutes (button to re-check). Uses `-n standby`, so a sleeping hard drive isn't spun up just to be checked. |

## Troubleshooting

- **"Can't reach Docker"**: the socket mount is missing or Docker isn't at `/var/run/docker.sock`.
- **No drives on Storage**: the container must be `privileged`.
- **No ZFS pools**: `nsenter` needs `pid: host` and `privileged`. Check `zpool list` works on the host.
- **Port 8787 taken**: change `LABKEEL_PORT`.
- **Browser says the connection isn't private**: you're on the self-signed certificate, or you used an address the certificate doesn't cover (such as the LAN IP). Turn on Tailscale HTTPS (above) and use the `ts.net` address.
- **Locked out after wrong passwords**: wait 15 minutes, or `docker compose restart`.
- Logs: `docker logs labkeel`.

## How the code fits together

Every Python file starts with a description of what it does, and each function says what it's for.
`app/main.py` opens with a map of how the files fit together.

| Where | What's in it |
| --- | --- |
| `app/serve.py` | Starts LabKeel. With HTTPS on, one port takes both: encrypted connections go to the app, `http://` gets a redirect. |
| `app/main.py` | The web app itself: `config.json`, the names you've given things, running commands on the host, the Overview's "needs attention" list, the phone app's icon and manifest. |
| `app/system.py` | Live CPU, memory, network and temperature, for the Overview. |
| `app/storage.py` | Filesystems and pools for the Storage page, and drive health (SMART). |
| `app/browse.py` | The file browser's reading side: folder listings, previews and downloads, and which paths it's allowed to show. |
| `app/services.py` | The Services page: whether each service is up, its logo and its phone app. |
| `app/env.py` | The settings from `docker-compose.yml` ([settings.md](settings.md)). |
| `app/security.py` | Sign-in, sessions, the wrong-password pause, the password-again check for big changes, blocking requests from other websites, security headers. |
| `app/accounts.py` | Accounts and their password hashes; `python accounts.py` manages them from the command line. |
| `app/passkeys.py` | Signing in, and confirming big changes, with a passkey. |
| `app/tls.py` | The HTTPS certificate: yours from `/certs`, Tailscale's, or a self-signed one; renewed in the background. |
| `app/db.py` | The SQLite database (activity log, update checks) and its migrations. |
| `app/upkeep.py` | Settings, scheduled restarts, alerts (and quiet hours), the Docker clean-up and the activity log. |
| `app/power.py` | The hardware found, and what each part draws: measured where there's a sensor, estimated where there isn't. |
| `app/metrics.py` | GPU and power readings, the history behind the Overview charts, and spotting slowdowns. |
| `app/containers.py` | Docker containers: the list and their figures, logs, and the start, stop, pause and remove buttons. |
| `app/updates.py`, `app/ctrupdate.py` | Checking registries for newer images, and updating a container with a way back. |
| `app/majorup.py` | Moving an app to a new major version: what it takes, a copy of its data first, and putting it back if that fails. |
| `app/selfupdate.py` | LabKeel updating itself from Settings. |
| `app/composefile.py` | Bringing your `docker-compose.yml` up to date with a new version: new settings, new names. |
| `app/apps.py` | The Apps page: the catalogue, writing an app's compose file, and adding and removing it. |
| `app/discover.py` | The set-up page: what's on this machine (pools, software RAID, drives) and services found from the running containers. |
| `app/configfiles.py` | Settings → Advanced: compose files and `config.json`, checked before saving, the old ones kept, and applied. |
| `install.sh` | Makes your own `docker-compose.yml` and `config.json` from the examples, starts LabKeel, and shows where to finish setting up. |
| `app/servers.py` | The Servers page: join codes, the agents' reports, and alerts about other machines. |
| `app/groups.py` | The Containers page's groups: which apps are listed together. |
| `app/servermap.py` | How the map on the Servers page looks: symbols, figures, colours and places. |
| `app/graphs.py` | How the Overview's graphs look, for each person. |
| `app/notices.py` | Dismissing what's at the top of the Overview, for each person. |
| `app/clusters.py` | Groups of servers and Docker Swarm. |
| `app/remote.py` | Files on other machines, and managing them: requests handed to their agents, which answer them with `filesapp.py`. |
| `app/machine.py` | Managing another machine: which requests its agent answers, and what it allows. |
| `app/filesapp.py` | LabKeel's own routes for files and for managing a machine, run from inside (by an agent, or for this machine's side of a copy). |
| `app/folders.py` | Choosing the folders on the Files page: writing them in the compose file, restarting, and undoing it if that fails. |
| `app/crosscopy.py` | Copying and moving between machines, checked file by file. |
| `app/agent.py`, `agent.compose.yml` | The agent that runs on another machine and reports to this one. |
| `app/drivecare.py` | Following failing drives through to their replacement, scrubs, SMART self-tests. |
| `app/zfsmgr.py` | Pools and datasets: creating, importing, changing the layout, snapshots, scheduled scrubs and TRIMs. |
| `app/fileops.py` | Changing files: new folders and files, editing, resumable uploads, renaming, moving and copying, the Bin. |
| `app/thumbs.py`, `app/thumbworker.py` | Small copies of pictures for the Files page, made in a locked-down process of their own, and each account's pinned folders. |
| `app/version.py`, `VERSION` | LabKeel's version: change `VERSION` to release. |
| `app/healthcheck.py` | Docker's health check. |
| `app/static/` | The pages (`index.html` is the dashboard, plus sign-in, set-up and account pages), the default home-screen icon and the fonts. |
| `app/static/ui/` | The dashboard's scripts: `format.js` (how sizes, speeds and times are written) and `core.js` (what every page shares), then one per page, loaded in order by `index.html`; and its styles (`app.css`). |

Everything LabKeel remembers is in `./data`: `settings.json`, `state.json` (schedules and open alerts),
`labkeel.db` (the activity log and update checks), `overrides.json` (names you've given things),
`drivecare.json`, `zfs.json`, `trash.json`, `moves.json`, `uploads.json`, `passkeys.json`, `revoked.json`,
`apps.json` (apps added from the Apps page), `servers.json` (your other machines, with their tokens hashed),
`map.json` (how the Servers map looks), `groups.json` (the Containers page's groups), `xfers.json` (recent copies between machines),
`pins.json` (each account's pinned folders), `thumbs/` (small copies of pictures),
`session.key`, `history.db` (the charts), your home-screen icon and `tls/`. The `.json` files, `labkeel.db` and the
keys are readable only by the account LabKeel runs as (root, in its container).

Only Python packages that the code imports are in `requirements.txt`, each with a note saying what it's
for; the `Dockerfile` adds `smartctl` and `nsenter` from Debian's packages.

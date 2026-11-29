<p align="center">
  <img src="images/labkeel-logo.png" alt="LabKeel logo" width="180">
</p>

<h1 align="center">LabKeel</h1>

<p align="center">
  A self-hosted dashboard for your home lab: system stats, Docker containers, ZFS pools,<br>
  drive health, files and service checks in one page.
</p>

> [!IMPORTANT]
> LabKeel is in early stages of development, and isn't ready for
> general use yet. Expect breaking changes until version 1.0.

## What it does, out the box

- **Overview**: CPU, memory, network, temperatures, GPU and power, with history
- **Containers**: see, start, stop and restart Docker containers, and read their logs
- **Storage**: ZFS pools, datasets and snapshots, plus disk space for every filesystem
- **Drive health**: SMART readings, self-tests and warnings before a drive fails
- **Files**: browse, upload, edit, move and delete files, with a Bin you can restore from
- **Services**: links to everything you run, each with a live up/down check
- **Apps**: add Jellyfin, Immich, Home Assistant and more in a couple of clicks, as ordinary Docker Compose
- **Clusters**: name machines you look after together, and see (and, if you turn it on, run) a Docker Swarm across them
- **Several servers**: your NAS, Raspberry Pi or second server on the same dashboard, through a small agent,
  with their files on the Files page too: copy and move between machines, side by side, every file checked
- **Alerts**: to ntfy or Discord when something needs attention
- **Set-up in the browser**: one install script, then LabKeel finds your drives, ZFS pools, RAID arrays
  and running services, and asks what it may change
- **Configuration files**: change `docker-compose.yml` and `config.json` from Settings, as a form or as text,
  each change checked before it's saved (if you turn it on)
- **Accounts**: admins and view-only accounts, passwords or passkeys, over HTTPS by default

## Information

Simple, lightweight, and open-source, LabKeel is a hardware and docker dashboard, created so users can enjoy home-labbing, maintain hardware, and keep information local and secure, all through a GUI.

LabKeel can restart your server, change ZFS pools and edit files. It needs privileged access
to the machine to do that, so those features start switched off; turn on only the ones you need, on the set-up page or in
`docker-compose.yml`.
Keep it off the open internet, and only make admin accounts for people you'd trust with full
control of the server. See [SECURITY.md](SECURITY.md) for how it's protected.

## Screenshots
[![A two-minute tour of LabKeel, from install to settings](images/tour.png)](images/labkeel-tour.mp4)
**Watch the tour**: two minutes, from install to settings
>

![The Overview page with live CPU, memory, network and power, and a day of history](images/main.png)
**Dashboard**: monitor live activity
>

![Containers grouped by compose project, with an Update badge on the ones with a newer image](images/containers.png)
**Containers**: grouped by project, with update checks

>

![A container's logs, with a newer image ready to install](images/container-logs.png)
**Logs**: live and searchable, with one-click updates

>

![The Storage page: a ZFS pool's four drives, then the boot drive and two hard drives](images/storage.png)
**Storage**: pools and drive health, with a warning before a drive fails

>

![The file browser in a Movies folder](images/files.png)
**Files**: browse, upload, move, delete

>

![The Files page with this server's folders and a NAS's folders in one tree](images/files-machines.png)
**Files on every machine**: your NAS's folders beside this server's

>

![Two panes side by side, this server's films on the left and the NAS's on the right](images/files-two-panes.png)
**Two panes**: copy and move between machines, every file checked

>

![The Servers page with this server, a NAS and a Raspberry Pi, and totals across all three](images/servers.png)
**Servers**: every machine at a glance

>

![The Apps catalogue: Jellyfin, Plex, Immich, Home Assistant and more](images/apps.png)
**Apps**: add one in a couple of clicks

>

![Service tiles with live up/down checks](images/services.png)
**Services**: every app, with a live check

>

![The set-up page listing a ZFS pool, a software RAID mirror and the boot drive](images/setup.png)
**Set-up**: finds your drives, pools, RAID arrays and services

>

![Settings, Configuration files, showing LabKeel's compose file as a form](images/config-files.png)
**Configuration files**: change settings as a form or as text

>

![Settings showing a LabKeel update ready to install](images/labkeel-update.png)
**Updates itself** from Settings

>

![The activity log, naming who did what](images/activity.png)
**Activity log**: who did what, and when

<p align="center"><img src="images/phone.png" alt="LabKeel on a phone" width="300"></p>

The screenshots show a demo machine with sample containers, files and history.

## Install

You'll need a Linux machine with Docker. The short version:

```sh
git clone https://github.com/smfstr1/labkeel.git && cd labkeel
./install.sh
```

It makes your own `docker-compose.yml` and `config.json`, starts LabKeel, and prints the address to open
with a one-time set-up code. Open it on any device on your network, create your account, and the set-up
page shows what it found and lets you choose what LabKeel may do. The server needs no screen of its own.

The friendly, step-by-step version, including doing it by hand, updating and uninstalling, is in
**[INSTALL.md](INSTALL.md)**.

## Documentation

- [INSTALL.md](INSTALL.md): installing, updating and uninstalling, step by step
- [The guide](docs/guide.md): every page and feature, and how LabKeel keeps the machine safe
- [Settings](docs/settings.md): every `docker-compose.yml` setting
- [Services](docs/services.md): adding your apps to the Services page
- [Apps](docs/apps.md): adding an app from the catalogue, or your own compose file
- [Clusters](docs/clusters.md): groups of servers, and Docker Swarm across them
- [Several servers](docs/servers.md): showing your other machines, with LabKeel's agent
- [Updates](docs/updates.md): how container and LabKeel updates work
- [SECURITY.md](SECURITY.md): what LabKeel can do to your machine, and how it's protected

## Development

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest              # tests
python -m pyflakes app tests  # mistakes such as unused or undefined names
```

The tests never touch the real machine: they run against a throwaway folder with host
commands switched off.

## Licence

See [LICENSE](LICENSE). The bundled fonts, Hanken Grotesk and JetBrains Mono, are under the
SIL Open Font License; their licences are in `app/static/fonts`.

'**Lab**' is what it's supporting, '**Keel**' like the Keel of a ship! (Google it.)

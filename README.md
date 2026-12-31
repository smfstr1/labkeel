<p align="center">
  <img src="images/labkeel-logo.png" alt="LabKeel logo" width="180">
</p>

<h1 align="center">LabKeel</h1>

<p align="center">
  A self-hosted dashboard for your home lab: system stats, Docker containers, ZFS pools,<br>
  drive health, files and service checks in one page.
</p>

<h3 align="center"><a href="https://smfstr1.github.io/labkeel/labkeel-demo.html">▶ Try the live demo</a></h3>

<p align="center">
  LabKeel's real pages with made-up data, on a computer, tablet or phone. There's nothing to install or sign in to,<br>
  and it can't touch a real server. Reload it to start again.
</p>

<p align="center">
  <b>Latest version: 0.5.20-alpha</b><br>
  <a href="#whats-new">What's new</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#install">Install</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="SECURITY.md">Security</a>
</p>

<p align="center">
<a href="https://smfstr1.github.io/labkeel/labkeel-demo.html">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/overview-dark.png">
  <img src="images/main.png" alt="The Overview page with live CPU, memory, network and containers, and a day of power use. Select it to open the live demo">
</picture>
</a>
</p>

> [!IMPORTANT]
> LabKeel is in early stages of development, and isn't ready for
> general use yet. Expect breaking changes until version 1.0.

## What's new

The last few versions rebuilt the Containers page, let you manage your other machines from one page, tidied up Settings, added gauges to the Overview, rebuilt the Servers, Storage and Files pages, and made power use work
itself out.

- **Containers** (0.5.15): groups and single apps in their own sections, with each app's logo. Drag an app into a group or
  out of one, and anything that has crashed is at the top with a Start button.
- **Your other machines** (0.5.12): choose one at the top left, and Overview, Containers and Storage become its own. Each
  machine decides whether it can be changed from here, and starts off as look only.
- **Settings** (0.5.10): ten plain-English tabs, a box to find any setting, and no Save button. A change is saved as you
  make it, with an Undo.
- **Overview** (0.5.9): draw each reading as a line, columns, a level bar, a modern gauge, a rev counter, a VU meter or just
  the number. Everyone chooses their own in **Settings → Graphs**.
- **Servers** (0.5.8): a map of your machines and clusters, in place of two separate pages. Choose the symbols, figures,
  colours and arrangement in **Settings → Servers map**.
- **Storage** (0.5.6 and 0.5.7): pools open to show their drives, with a red triangle on one that has failed and an
  amber one on a drive that needs attention. See which folders fill a pool, give pools and folders your own names, and
  replace a drive step by step.
- **Files** (0.5.5): a menu on every file, Undo after deleting, photo thumbnails, a preview beside the list and pinned
  folders, on phones and tablets too.
- **Power** (0.5.4): LabKeel finds the hardware itself, drives included, so there's nothing to add up. Figures from
  sensors and estimates are shown apart.

**Updating from 0.5.4 or earlier?** Rebuild LabKeel's image (**Install update** in Settings does it for you), and update the
agent on your other machines to see their photo thumbnails. Everything that changed is in the [changelog](CHANGELOG.md).

## What it does, out the box

- **Overview**: CPU, memory, network, temperatures, GPU and power, with history. Power use is worked out from your hardware
- **Containers**: see, start, stop and restart Docker containers, read their logs, and arrange them in your own groups
- **Storage**: ZFS pools, datasets and snapshots, what's filling them, and disk space for every filesystem
- **Drive health**: SMART readings, self-tests, warnings before a drive fails, and a step-by-step guide to replacing one
- **Files**: browse, preview, upload, edit, move and delete files, with Undo and a Bin you can restore from. Add folders
  from any of your servers on the page itself
- **Services**: links to everything you run, each with a live up/down check
- **Apps**: an app store for your server. Install Jellyfin, Immich, Home Assistant and more in a couple of clicks, as ordinary Docker Compose
- **Clusters**: name machines you look after together, and see (and, if you turn it on, run) a Docker Swarm across them
- **Several servers**: your NAS, Raspberry Pi or second server on the same dashboard, through a small agent. Choose one
  at the top left to see and manage its containers, pools and drives (changes only where that machine allows them),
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

![The Storage page: two pools and their drives in a list, with the folders and datasets filling the chosen pool beside it](images/storage.png)
**Storage**: every pool and drive, what's filling them, and a warning before a drive fails

![The first step of replacing a failed drive, with its serial number in large type](images/storage-replace.png)
**Replace a drive**: step by step, starting with finding the right one

![A folder of photos on the Files page, with one shown in the preview beside them](images/files.png)
**Files**: thumbnails, previews, and a Bin with Undo

![The Containers page: groups that fold open, each app with its logo and figures, and an Update badge on ones with a newer image](images/containers.png)
**Containers**: in groups you can rearrange by dragging, with update checks

![The Servers page: a map of four machines joined by lines, with outlines round a group and a Docker Swarm](images/servers.png)
**Servers**: a map of your machines and clusters, which you can rearrange and restyle

![The Apps page: your apps at the top, and more to install underneath](images/apps.png)
**Apps**: yours at the top, more to install underneath

<p align="center">
  <img src="images/phone.png" alt="The Overview on a phone" width="31%">
  <img src="images/phone-storage.png" alt="The Storage page on a phone, with one pool open" width="31%">
  <img src="images/phone-files.png" alt="A folder of photos on a phone, with thumbnails" width="31%">
</p>

**On a phone**: the same pages, laid out for a small screen

<details>
<summary><b>More screenshots</b>: files on every machine, two panes, logs, services, set-up, settings and the activity log</summary>

![The Files page with this server's folders and a NAS's folders in one tree](images/files-machines.png)
**Files on every machine**: your NAS's folders beside this server's

![Two panes side by side, this server's films on the left and the NAS's on the right](images/files-two-panes.png)
**Two panes**: copy and move between machines, every file checked

![A container's logs, with a newer image ready to install](images/container-logs.png)
**Logs**: live and searchable, with one-click updates

![Service tiles with live up/down checks](images/services.png)
**Services**: every app, with a live check

![The set-up page listing a ZFS pool, a software RAID mirror and the boot drive](images/setup.png)
**Set-up**: finds your drives, pools, RAID arrays and services

![The Alerts tab in Settings, with a switch and a plain sentence for each alert](images/settings.png)
**Settings**: plain-English switches that save as you change them

![Settings, Advanced, showing LabKeel's compose file as a form](images/config-files.png)
**Configuration files**: change settings as a form or as text

![Settings showing a LabKeel update ready to install](images/labkeel-update.png)
**Updates itself** from Settings

![The activity log, naming who did what](images/activity.png)
**Activity log**: who did what, and when

</details>

The screenshots show a demo machine with made-up containers, files and history.

## Install

You'll need a Linux machine with Docker. The short version:

```sh
git clone https://github.com/smfstr1/labkeel.git && cd labkeel
sh install.sh
```

If Docker says you aren't allowed, use `sudo sh install.sh`. It makes your own `docker-compose.yml` and `config.json`, starts LabKeel, and prints the address to open
with a one-time set-up code. Open it on any device on your network, create your account, and the set-up
page shows what it found and lets you choose what LabKeel may do. The server needs no screen of its own.

The friendly, step-by-step version, including doing it by hand, updating and uninstalling, is in
**[INSTALL.md](INSTALL.md)**.

## Documentation

- [Live demo](https://smfstr1.github.io/labkeel/labkeel-demo.html): every feature to try in your browser. It's one file, [docs/labkeel-demo.html](docs/labkeel-demo.html), so you
  can also download it and open it without the internet
- [INSTALL.md](INSTALL.md): installing, updating and uninstalling, step by step
- [The guide](docs/guide.md): every page and feature, and how LabKeel keeps the machine safe
- [Settings](docs/settings.md): every `docker-compose.yml` setting
- [Services](docs/services.md): adding your apps to the Services page
- [Apps](docs/apps.md): adding an app from the catalogue, or your own compose file
- [Clusters](docs/clusters.md): groups of servers, and Docker Swarm across them
- [Several servers](docs/servers.md): showing your other machines, with LabKeel's agent
- [Updates](docs/updates.md): how container and LabKeel updates work
- [SECURITY.md](SECURITY.md): what LabKeel can do to your machine, and how it's protected

## Licence

See [LICENSE](LICENSE). The bundled fonts, Hanken Grotesk and JetBrains Mono, are under the
SIL Open Font License; their licences are in `app/static/fonts`.

'**Lab**' is what it's supporting, '**Keel**' like the Keel of a ship! (Google it.)

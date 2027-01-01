# Several servers

One LabKeel can show your other machines too: a NAS, a Raspberry Pi, a second server. Each runs LabKeel's small
**agent**, which reports to your main LabKeel (the **hub**) over HTTPS. You see them all on the **Servers**
page. Choose one in the menu at the top left and **Overview**, **Containers** and **Storage** become that
machine's own (see [Managing another machine](#managing-another-machine)). The files of all of them are on the
**Files** page, whichever is chosen.

Looking works as soon as a machine has joined. Changing anything on it is off until you allow it on that machine.

## Adding a machine

1. On your main LabKeel, open **Servers**, choose **+**, then **A server**. The arrow beside the machine's
   name (top left) has **Add a server** too. Give it a name, and check the
   address the other machine will reach LabKeel on: its Tailscale name works well. LabKeel asks for your
   password again. **Let me make changes on it too** adds the setting that allows that to the command.
2. It shows a command with a one-time **join code**. The code works once, for 15 minutes.
3. On the other machine, with Docker and Git installed, run that command. It looks like this:

   ```sh
   [ -d labkeel-agent ] || git clone https://github.com/smfstr1/labkeel.git labkeel-agent
   cd labkeel-agent && LABKEEL_HUB=https://homelab.tail1234.ts.net:8787 LABKEEL_JOIN_CODE=K7Q-4MX-92P \
     LABKEEL_HUB_KEY=sha256:… docker compose -f agent.compose.yml up -d --build
   ```

4. Within a few seconds the dialog says it has joined, and the machine appears on the Servers page.

The command is safe to run again on a machine that already has the agent: it skips the download.

Once it has joined, the code isn't needed again: the agent keeps its own token in `agent-data` beside
`agent.compose.yml`, and starts again by itself after a restart.

The agent needs no open port on the other machine: it only connects out, to the hub.

## Managing another machine

Press the machine's name at the top left and choose another. The name changes to that machine's, and:

- **Overview** shows its processor, memory, network, power, history and busiest containers.
- **Containers** lists its containers, with their logs, and buttons to start, stop, restart, update and remove them. Its
  groups are its own, and can be rearranged once it has 0.5.15 and allows changes.
- **Storage** shows its pools, drives and filesystems, with everything you can do to a pool here.
- **Files**, **Servers**, **Services**, **Apps** and **Settings** stay your main LabKeel's own. Files has every machine's
  folders whichever one is chosen, and Apps has every machine's apps: **Install** asks which one an app should go on, with
  the chosen machine already picked ([apps.md](apps.md#on-your-other-servers)).

The choice is part of the page's address, so you can bookmark a machine, or have two open in two tabs. Any question
about a change says which machine it's for. To come back, choose your main LabKeel's name in the same menu.

### Allowing changes

Each machine decides what can be done to it from your main LabKeel. These go in the `.env` file in its `labkeel-agent`
folder, and are all off to begin with:

| Setting | Allows |
| --- | --- |
| `LABKEEL_ALLOW_REMOTE_CHANGES=1` | Starting, stopping, restarting, updating and removing its containers, drive self-tests, and names |
| `LABKEEL_ALLOW_ZFS_CHANGES=1` | Changing its pools, datasets and snapshots. Needs the one above too |
| `LABKEEL_ALLOW_APP_INSTALLS=1` | Installing and removing apps, whose containers can have full control of it. Needs the first one too, and 0.5.19 |
| `LABKEEL_ALLOW_FOLDER_CHANGES=1` | Choosing which of its folders are on the Files page. Works without the others, and needs 0.5.20 |
| `LABKEEL_ALLOW_RESTART=1` | Shutting it down, for swapping a drive. Needs the first one too |

For example, on that machine:

```sh
cd labkeel-agent
echo LABKEEL_ALLOW_REMOTE_CHANGES=1 >> .env
docker compose -f agent.compose.yml $([ -f agent.local.yml ] && echo -f agent.local.yml) up -d
```

Its page on **Servers** lists what's on and what's off. Where changes are off, the buttons for them aren't shown.

Its agent needs to be 0.5.12 or later: see [updating the agent](#if-something-goes-wrong). An older one keeps
reporting as before, and choosing it in the menu opens its details with the steps to update.

## How it stays safe

- **Only your LabKeel.** The command includes your LabKeel's certificate key (`LABKEEL_HUB_KEY`). Before
  sending anything, the agent checks that it's talking to a LabKeel with that key, or one with a certificate
  your machine already trusts (a Tailscale or Let's Encrypt one). That works even with LabKeel's own
  self-signed certificate, which LabKeel keeps the same key for when it renews it.
- **Only machines you added.** Joining takes a code that works once, for 15 minutes, made by an admin who gave
  their password again. After that, each agent has its own token. The hub keeps only a hash of it, the same
  way it keeps passwords.
- **Only what's on a fixed list.** The hub can ask an agent for the requests the Overview, Containers, Storage,
  Files and Apps pages make, and nothing else: not its settings, its accounts, its configuration files or a command of any
  kind. The agent checks the list itself.
- **Looking, unless you say otherwise.** Changing files, containers or pools and shutting down are separate settings, on
  the machine itself, all off to begin with. They can't be turned on from the hub.
- **What looking includes.** Admins on the hub can read a machine's container logs and its list of running programs,
  which can hold private details, as they can on the hub itself. View-only accounts can't.
- **Your password stays here.** Where a change asks for it, the hub checks it and tells the agent only that it was
  given. It's never sent to the other machine.
- **Everything's logged**, in both machines' activity logs, as "On nas: …" on the hub, with who did it.
- **The agent can't be stopped, restarted or updated from here**, as that would cut the machine off. Do that on it.
- Wrong codes are counted like wrong passwords, but separately, so a machine trying an old code can't stop
  anyone signing in.

## What you see

- **Servers**: a map of your machines, how they're connected and the [clusters](clusters.md) round them. Each machine
  shows its CPU and memory, or the figures you choose, and anything wrong. Select one for its details: on a phone they open from the bottom of the screen. If one stops
  reporting, the page says so at the top, and **Get it back** has steps to follow.
- **A machine's page**: what you can do on it from here, **Open this server**, its figures, every container, filesystems, ZFS pools and drive health.
- **Containers → All servers**: every container on every machine on one page. Select another machine's to go to it.
- **Alerts**: **Settings → Alerts → Another server has a problem** sends an
  alert (ntfy or Discord) when a machine hasn't reported for five minutes, or has a container that has
  crashed or keeps restarting, a full disk, or a pool or drive in trouble, using the same limits as for this
  machine.

A machine shows as offline after a minute without a report. Viewers can see the Servers page; only admins can
add, rename or remove machines.

## Making the map your own

**Settings → Servers map** (admins only). Each change shows in the preview and saves by itself, with an **Undo**.
Everyone who signs in sees the same map.

- **Look**: Simple, Names only, Dials, Detailed or Whole network. Each is a starting point you can change.
- **Arrangement**: drag a machine in the preview, or select it and use the arrow keys. On a touch screen, hold it for a
  moment first. The Servers page shows the same drawing, sized to fit the screen, and closes up the gaps between machines
  on a smaller one. **Tidy up the arrangement** goes back to LabKeel's own.
- **On a phone**: the same map with smaller cards. It follows the computer's arrangement until you choose **Phone** and move
  something there. **Match the computer's map** goes back to following it.
- **Figures**: which each machine shows, as text, bars or dials, and how big the cards are.
- **Lines and clusters**: how machines are joined up, and how each cluster is outlined and coloured. Green, amber and
  red are left out, as they show health.
- **Also on the map**: the internet, a router, a network switch and a battery backup. These are only pictures, and
  LabKeel doesn't check them.
- **Symbols**: a picture for each machine, and whether to show it. A hidden machine still appears while it has a
  problem, and this server can't be hidden.

Moving a machine changes nothing on it. If you drag one into a Swarm's outline, LabKeel asks whether you want it to
join.

## Files on your other machines

Each machine's shared folders appear on the **Files** page as a group of their own, under the machine's name,
next to this machine's. Browse, preview, download, search, and (where it's allowed) upload, rename, delete and
use the Bin there, just as here.

### Sharing a machine's folders

**From the Files page.** Choose **Add a folder**, then the machine. The first time, **Allow this** shows what to run on
that machine, which sets `LABKEEL_ALLOW_FOLDER_CHANGES=1` in its `.env` file. After that, adding, renaming and removing
its folders is all done on the Files page. The agent writes them in its own `agent.local.yml` and restarts itself.

**By hand.** On that machine, in the `labkeel-agent` folder:

1. Copy `agent.local.example.yml` to `agent.local.yml` (git leaves that file alone, so updating the agent never
   touches it).
2. List the folders to share under `volumes:`, each mounted under `/browse`. Add `:ro` to keep one read only.
3. To change files from LabKeel too, set `LABKEEL_ALLOW_FILE_CHANGES=1` there.
4. Run the command from your LabKeel again, or `docker compose -f agent.compose.yml -f agent.local.yml up -d`.

```yaml
services:
  labkeel-agent:
    environment:
      - LABKEEL_ALLOW_FILE_CHANGES=1
    volumes:
      - /mnt/tank/media:/browse/media
      - /mnt/tank/archive:/browse/archive:ro
```

The machine's page on **Servers** lists what it shares, and whether LabKeel can change it.

### Copying and moving between machines

- **Copy to…** in a file's ⋯ menu (or **Copy**, with several selected): choose the machine and folder to copy to.
- **Two panes**, in the ⋯ menu at the top of Files, puts a second folder beside the first, each on whichever
  machine you choose. Copy or move between them with the buttons, or by dragging across (hold Shift to move).
- Dragging onto another machine's folder in the tree, or copying (Ctrl+C) here and pasting (Ctrl+V) there, works
  too.

A copy between machines runs in the background, with its progress at the top of every page, one at a time:

- Before it starts, LabKeel checks the target allows changes and has room.
- If something there has the same name, you choose: **keep both** (the copy is called "name (2)"), **replace
  it** (the old one goes to that machine's Bin) or **skip it**.
- Each file keeps its date, and is **checked once it lands**: its SHA-256 there must match what was read here.
- A **move** deletes the originals, to their machine's Bin, only once everything has been copied and checked,
  and never things that were skipped. Stopping a copy part-way deletes nothing.

Copies go through this LabKeel, encrypted both ways, so the two machines don't need to reach each other.

### Searching every machine

Type in the search box, then choose **Search every machine**: each looks through all its shared folders, and the
results come back in a group for each.

### How it's kept safe

- Only admins can use Files on other machines, as on this one.
- Where Files here asks for your password again, it's asked here, and your password is never sent to the other
  machine.
- The agent only answers the file requests on a fixed list, with LabKeel's own file code and its checks on every
  path (nothing outside the shared folders, no links leading out, LabKeel's own folder hidden).
- Every change is in that machine's activity log, and in this one's as "On nas: …", with who made it.
- Whatever the other machine sends back is kept in its place: a file it sends can't run as a page here.

## Removing a machine

On its page, choose **Remove** (LabKeel asks for your password again). Its token stops working straight away.
Then, on that machine:

```sh
cd labkeel-agent && docker compose -f agent.compose.yml down
```

(Its shared folders aren't touched.)

and delete the `labkeel-agent` folder if you're done with it.

## If something goes wrong

The agent's log says what's happening: `docker logs labkeel-agent`.

- **"The hub's certificate isn't trusted and its key isn't the one this agent was given"**: the hub's
  certificate changed to one with a new key that isn't otherwise trusted (you swapped in your own, say). Make a
  new code on the hub, then run the command again on the machine (it joins afresh).
- **"refused"**: the machine was removed on the hub, or the code was used or ran out. Make a new code and run
  the command again.
- **It joined, then went offline**: the machine can't reach the hub's address. Try `curl -k <address>` from it.

Updating the agent, in the `labkeel-agent` folder on that machine:

```sh
git pull
docker compose -f agent.compose.yml $([ -f agent.local.yml ] && echo -f agent.local.yml) up -d --build
```

(The middle part keeps your `agent.local.yml`: without it, the agent would start again without its shared
folders.) Agents older than 0.5.12 keep reporting, but can't be chosen in the menu at the top left. Those older than
0.2.2 don't appear on the Files page either.

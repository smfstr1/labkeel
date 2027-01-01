# Changelog

## 0.5.25-alpha

### Changed

- **The Servers map on a phone is the computer's map, made smaller.** Machines keep the places you gave them, two or three
  side by side, with their lines and outlines. Each shows its name, its health and the figures you chose. This replaces the
  single column from 0.5.23.
- **A machine's details open from the bottom of the phone's screen**, with dials for CPU, memory and storage.
- **The notice about an offline machine is one line on a phone**, with **Get it back** beside it. What it means for a Swarm is
  in the machine's details, on every screen.
- **Phones follow the computer's arrangement** until you move something in Settings → Servers map → Phone. **Match the
  computer's map** goes back to following it.
- On a touch screen, hold a machine in the preview for a moment to pick it up. Until then your finger scrolls the page, so
  nothing is moved by accident.

### Good to know

- An arrangement made for phones in an earlier version isn't used any more, because it was for a different layout. The
  computer's arrangement is kept.

## 0.5.24-alpha

### Added

- **LabKeel can move an app to a new major version for you**, such as Immich 3 to 4. **Update to 4** downloads it, stops the
  app, copies its data, changes the version and starts it. If the new version doesn't work, the data, the files and the old
  version are put back.
- **Move apps to new major versions**, in Settings → Containers, does that by itself at a time you choose. It's off to
  begin with, and turning it on asks for your password.
- **It asks when it needs you**: a dialog opens in LabKeel, and an alert goes to your phone if you've set those up. You can
  go ahead, leave it for later, or skip that version. Overview says when a question is waiting.
- For Immich 4, LabKeel also moves the database to a newer image when yours is too old for it.

### Good to know

- Only Immich 3 to 4 goes ahead without asking, because LabKeel knows what it needs. For other apps it can't tell what a new
  version changes, so it asks you to read the release notes first.
- The copy of an app's data is kept next to the original until you press **Delete the copy** in the container's panel.
- Photos, films and other big folders aren't copied. LabKeel says which when it asks.
- It works for apps started by Docker Compose on LabKeel's own machine. On your other servers, LabKeel still tells you about
  new versions and how to move to them.
- LabKeel's own database gains a column. An older LabKeel won't open it afterwards, so keep a copy of the data folder if you
  might go back.

### Security

- For admins only, with your password. Only the version in the compose file or `.env` changes: Docker Compose reads the files
  before and after, and if anything else would differ, nothing is saved.

## 0.5.23-alpha

### Fixed

- **The Servers page now matches Settings → Servers map.** Each used to space the machines out to fill its own width, so the
  same map looked different in the two places and on different screens. Both now show the same drawing, made bigger or
  smaller to fit. Your arrangement is kept.
- Long notes such as "Offline since 31 Dec 2026, 01:31" are shown in full on a machine's card.
- CPU, memory and storage together no longer run into each other on medium cards when a figure reaches 100%.

### Changed

- **The map on phones is one column.** Each machine gets the full width, with its figures on one line, and groups and Swarms
  are outlines round their machines. Before, two narrow columns cut names and notes short.
- **Arranging it on a phone is easier.** In Settings → Servers map → Phone, drag a machine up or down by its handle and the
  others make room. Your finger scrolls the page anywhere else. An arrangement you'd made for phones keeps its order from
  top to bottom.
- The map is shown larger on big screens, without the empty space round it, and the preview in Settings has the full width of
  the page.
- On a screen too narrow for your arrangement, the gaps close up first, and then it's shown as on a phone, so the writing
  never gets too small to read.

## 0.5.22-alpha

### Added

- **Dismiss a notice at the top of the Overview** with the cross beside it. **Undo** shows for a few seconds, and "1
  dismissed · Show" stays there so you can look at it again or put it back.
- A dismissed notice shows again by itself if it gets worse, or if the problem is fixed and then comes back. Another
  server's notices, dismissed on that server's own Overview, show again after a week.
- Everyone dismisses for themselves, on all their devices, and viewers can too. Nobody else's page changes.

### Changed

- Dismissing only tidies the page. Alerts to your phone are still sent, and the Servers, Storage and Containers pages still
  show what's wrong.

### Fixed

- **Open did nothing on a notice about another server**, such as "Laptop isn't reporting". It now opens that server's page.
- **See graphs**, on a notice that the server slowed down, did nothing either. It now goes down to the History charts.
- A notice with nowhere to lead no longer says Open.

### Security

- Viewers can dismiss and put back their own notices, and nothing else new. Only a notice that's really there can be
  dismissed on this server, and removing an account removes what it had dismissed.

## 0.5.21-alpha

### Fixed

- **Text running off the cards under Your apps.** With more than one server, a notice such as "Version 4 is out" shared its
  line with the server's name, and the two didn't fit. The server's name now has a line of its own, and a long one is
  shortened to fit.
- On a phone, an app with a notice now says which server it's on. That was left out before.

## 0.5.20-alpha

### Added

- **Add folders to the Files page without a terminal.** Choose **Add a folder** under the folder list, or in the **Add**
  and **⋯** menus. Pick the server, tick folders LabKeel found on its drives and pools (or look for another), check the
  names, and LabKeel does the rest.
- **Folder settings**, in a folder's menu, renames it, changes whether LabKeel may change files in it, or removes it from
  Files. Nothing in the folder is touched. Pinned folders follow a new name.
- It works for your other servers too, once each one allows it. A server that shares nothing yet has an **Add a folder**
  button in place of instructions.
- **Add folders to Files** in a server's details on the Servers page says whether it's on there.

### Security

- For admins only, with your password. It's logged, and it isn't offered while sign-in is off.
- New folders are **read only** unless you switch on changing files for that one, and only where changing files is on.
- LabKeel refuses the system's own folders, hidden folders, Docker's data, whole drives, the folder it keeps apps in, and
  the folders of LabKeel and its agents. A link is followed first, so it can't lead to one of those.
- On another server it's **off until you turn it on there**, with `LABKEEL_ALLOW_FOLDER_CHANGES=1`. It can't be turned on
  from the main LabKeel. **Allow this** in the window shows the commands.
- Only the lines for those folders change in the compose file. Docker Compose reads the file before and after, and if
  anything else would differ, nothing is saved.

### Changed

- LabKeel restarts much faster when other servers are joined. It used to wait for their agents to hang up, which could take
  25 seconds.
- An agent that has just restarted answers straight away. Requests could be lost for up to 25 seconds before.

### Good to know

- LabKeel, or that server's agent, restarts to add a folder: usually under ten seconds. Your apps keep running. If it
  doesn't start properly, the old settings are put back and it says why.
- Changing folders waits while files are being moved or copied, or an app is being installed.
- Things in the Bin from a folder you've removed can be put back once the folder is added again with the same name.
- It needs the usual Docker Compose set-up on a machine with systemd. Elsewhere, add folders in the compose file as before.
- The other server's agent needs 0.5.20 or later. Update your main LabKeel first, then the agent.

## 0.5.19-alpha

### Added

- **Install apps on your other servers.** Once another server allows it, **Install** on the Apps page first asks which
  server the app should go on, with each one's free space. The server chosen at the top left is already picked. The rest is
  the same few steps, using that server's own drives, folders and ports, and the last button says where it's going:
  **Install on nas**.
- **Your apps** shows the apps from every server together, each with its server's name under it. Open one to see its
  address, folder and compose file, or to remove it.
- **Add any app with a compose file** can go on another server too.
- Apps installed on another server appear on the Services page with that server's name, such as "Films on nas", and are
  checked at that server's address.
- **Install apps** in a server's details on the Servers page says whether it's on there.

### Security

- Installing on another server is **off until you turn it on at that server**, with `LABKEEL_ALLOW_REMOTE_CHANGES=1` and
  `LABKEEL_ALLOW_APP_INSTALLS=1`, because an app's containers can have full control of the machine they run on. It can't be
  turned on from the main LabKeel. **Allow apps** in the install window shows the commands.
- It's for admins only, asks for your password, and is logged on both machines. Each server checks everything it's asked
  itself, and only takes requests on a fixed list.
- An app can no longer be called `labkeel` or `labkeel-agent`, so it can't be mixed up with LabKeel's own containers.

### Changed

- The number beside **Apps** in the menu counts apps on every server that allows installing them.
- When an app isn't made for a server's kind of processor, as can happen on a Raspberry Pi, LabKeel says so plainly.

### Good to know

- The other server's agent needs 0.5.19 or later. Update your main LabKeel first, then the agent.
- With only one server, the Apps page works as it did.

## 0.5.18-alpha

### Changed

- **Settings is quieter.** A limit you've changed no longer has a "Changed" label and a "Put back" link beside it. Your
  values stay as they are, and **Undo** still appears each time you change one.

## 0.5.17-alpha

### Added

- **New major versions.** An app set to follow version 3 gets every version 3 update, but nothing said when version 4 came
  out: LabKeel called it up to date. Now it says **Version 4 is out** on the Apps page, the Containers page and in the
  container's panel, with a link to the release notes and the steps to move to it. Immich is one app this affects.
- LabKeel only tells you about these, as a major version often needs changes by hand first. They have their own colour, and
  aren't counted in the menu's number of updates.
- If you have **A container has an update** turned on in Settings → Alerts, you get a message once for each new major version.

### Changed

- When an ordinary update would take an app to a new major version, as happens with tags such as `latest` and `release`,
  **Update now** says so and asks you first. This depends on the image saying what version it is.
- The **Updates** filter on the Containers page includes new major versions.

### Good to know

- Databases such as PostgreSQL and Redis are left out: the app using one chooses the version it works with.
- LabKeel's own database gains four columns the first time this version starts. An older LabKeel won't open it afterwards,
  so keep a copy of the data folder if you might go back.

## 0.5.16-alpha

### Added

- **Show how many apps are running**, in Settings → Looks → Menu. Turn it on and the menu says how many beside Apps, such as
  "3 running". That counts every app under **Your apps**, including ones you set up yourself. It's off to begin with, and
  kept in the browser you're using, like the rest of the menu.

### Changed

- The number beside **Apps** in the menu used to count only apps added from the Apps page, so it could say 1 with three
  running. Now something shows there only when apps have updates ready, such as "2 updates".
- It's right as soon as LabKeel opens. Before, it stayed empty until you opened the Apps page.

### Fixed

- On a phone, the dot on **Containers** was always lit, even with nothing wrong. It now shows only when a container is down.

## 0.5.15-alpha

The Containers page, rebuilt. It includes the security fixes in 0.5.14-alpha, below: if your reverse proxy signs people in to
LabKeel, read that version's Updating section first.

### Added

- **Two sections: Grouped and Apps.** Groups of containers are together, and an app that's a single container takes one row
  instead of a heading and a row. A box at the top of each section ticks everything in it.
- **Drag apps into groups and out of them**, or drop one app on another to make a new group. Ticked ones move together, and
  every move has an Undo. On a phone or tablet, hold a row for a moment first. **Details → Group** does the same without
  dragging. It only changes where LabKeel lists an app: containers and compose files aren't touched. Everyone sees the same
  groups, and only admins can change them.
- **Groups can be renamed**, with the pen beside the name.
- **Anything that has crashed, is unhealthy or is paused is at the top of the page**, with its log and a Start or Resume
  button.
- Each app's logo, and Start, Restart and Stop on every row.
- A container's panel shows its CPU, memory, network and uptime, an **Open** button for its web page, and a **Details** tab
  with its image, ports, folders and restarts.

### Changed

- The Filter menu is now a row of filters that say how many each would show.
- The image name is under Details instead of in the list. Searching still finds it.
- **All servers** has the same list as one server, with a heading for each machine. Selecting another machine's container
  goes to that machine.
- The log's tools are icons, and stay in reach on a phone while you scroll. The note about an update takes one line.
- View-only accounts can load the app logos, which come with LabKeel.
- Groups you had folded away are open again the first time.

### Fixed

- A container you stopped yourself isn't shown as crashed, on the Containers page or the Overview. Alerts already knew.
- The keyboard keeps its place in the list when the figures refresh.
- A container that keeps restarting can be stopped from its row or its group.

### Updating

- Update the agent on your other machines to 0.5.15 to rearrange their groups. Until then they're listed by Compose project.

## 0.5.14-alpha

A security release, from a review of 0.5.13-alpha. **If your reverse proxy signs people in to LabKeel, read
[Updating](#updating) first: it has to send a secret from now on.** Nobody else needs to change anything to update.

### Security

- **Sign-in through a proxy needs a secret** (`LABKEEL_PROXY_SECRET`). LabKeel used to believe the user name in
  `LABKEEL_PROXY_USER_HEADER` from anything that connected from the proxy's address. With `127.0.0.1`, that was every
  program on the machine and every container on its network, and any of them could be an admin. The proxy now has to send
  the secret with each request. Without it the name is ignored; signing in with a password works as before.
- **LabKeel's data files are private.** `settings.json` (which holds your Plex token and alert address) and others could be
  read by any account on the machine. They're now readable by LabKeel only, and ones already there are put right when
  LabKeel, or its agent on another machine, starts.
- **Files with passwords in are private while they're being written**, not just afterwards: apps' `.env` files and private
  keys, compose files saved from Settings, and `docker-compose.yml` when an update brings it up to date.
- **Passwords you type when adding an app go in its `.env` file**, readable only by root, instead of `compose.yaml`. That's
  Pi-hole's password and Plex's claim code. The check before installing no longer shows them.
- **Resetting someone's password removes their passkeys**, on the Account page and with `accounts.py passwd`. Before, a
  passkey added by an intruder still worked after the reset.
- **Scheduling a restart asks for your password**, as Restart now does: turning the schedule on, or changing it while it's
  on. Turning it off doesn't.
- **A passkey from before there were several accounts stays with its owner.** It went to "the first admin", so removing that
  admin, or making them a viewer, handed their passkey to the next one.
- What the sign-in check goes by no longer depends on the `Host` header. It couldn't be misused with the web framework
  LabKeel ships with; this keeps it that way.

### Changed

- After you change your own password, the Account page reminds you to look through your passkeys.
- Settings → Security, the sign-in page and LabKeel's log say when sign-in through your proxy isn't working, and the first
  and last say how to fix it.
- Adding Pi-hole again after removing it uses the password you type then.
- A compose file you paste in is saved readable only by root, and so is the last one kept as `compose.yaml.old`.

### Updating

- **Your proxy signs people in** (you've set `LABKEEL_PROXY_USER_HEADER`): until this is done, it can't sign anyone in.
  1. Make a secret with `openssl rand -hex 32`.
  2. Add `LABKEEL_PROXY_SECRET=<the secret>` to LabKeel's `docker-compose.yml`, and run `docker compose up -d`.
  3. Have the proxy send it in `X-LabKeel-Proxy-Secret`. In Caddy, inside `reverse_proxy`:
     `header_up X-LabKeel-Proxy-Secret "<the secret>"`.

  There's a whole example in [docs/guide.md](docs/guide.md#letting-your-proxy-sign-people-in). A proxy that only passes
  traffic on, without signing people in, needs no change.
- **You added Pi-hole from the Apps page**: its password is still in its `compose.yaml`, which LabKeel leaves alone.
  Make it private with `sudo chmod 600 /srv/labkeel/apps/pi-hole/compose.yaml`, or see
  [docs/apps.md](docs/apps.md#passwords-you-type) to move the password out. The same `chmod` suits any compose file of
  yours with a password in it.
- **Anything else on the machine that reads LabKeel's data files** (a backup, say) needs to run as root now.
- **Other machines**: update their agents too, to make the files there private.

## 0.5.13-alpha

### Added

- **A new app store.** The Apps page now has your own apps at the top, with their logos and whether they're running, and
  the ones you can install underneath, with a search box and a few kinds to choose from.
- **Installing goes a step at a time**: where the app should live, which of your folders it uses, then a check of
  everything LabKeel has filled in. Apps that need a password, a licence or a secure connection have one more step.
- **LabKeel suggests the answers.** It marks the best pool for each app (one that survives a drive failing, with room for
  a big library or solid-state for a small app), finds your films, music and downloads folders by name, and uses the next
  free port when the usual one is taken.
- **Choose folders by tapping through them**, or type one. If it isn't there yet, LabKeel makes it, owned by the account
  the app runs as.
- **Each app has its own window** with its address, where its data is, its compose file, Logs, Update and Remove, and a
  way to install a second copy. Apps you set up yourself are shown too, and LabKeel leaves their files alone.
- **What to do first** is shown when an app is ready.

### Changed

- An app gets its own dataset unless you switch that off. A size limit is one switch, and pools and datasets show just
  their names and free space. Your datasets fold away until you ask for them.
- If an install doesn't work, **Check and try again** goes back with your choices kept, and uses what was already made.

### Fixed

- The loading icon went back to its start every second or so while an app was installing. It now goes all the way round.
- The questions asked before removing an app or a server broke their sentences up over several lines.
- Trying again after a failed install was refused because its folder or dataset was already there.

### Security

- Looking through folders is for admins only, and only once adding apps is turned on. It shows folder names, never files,
  and refuses the system's own folders, including through links that lead to them.
- A new folder isn't made if its path leads into the system's folders through a link.
- App logos are part of LabKeel, so showing them sends nothing outside your network, and nothing in one can run.

### Updating

- Nothing to change. Apps you've already added stay as they are.

## 0.5.12-alpha

### Added

- **Manage your other machines.** Choose one in the menu at the top left and Overview, Containers and Storage become
  that machine's own: its figures and history, its containers and their logs, its pools, drives and snapshots. The
  choice is part of the address, so you can bookmark a machine or open two side by side.
- **Changes from here, where a machine allows them**: start, stop, update and remove its containers, and (with a setting
  of its own) change its pools. Off to begin with. **Add a server** has a switch for it, and each machine's page lists
  what's on and how to turn on the rest.
- **Which machine a question is about** is shown on every question and password box while another one is chosen.

### Changed

- **Files** still shows every machine's folders, whichever one is chosen. Services, Apps and Settings stay this
  LabKeel's own, and say so.
- The activity log includes what's done to other machines' containers and pools, as "On nas: …".
- Other machines' agents now keep history and check for container updates and failing drives, following the times and
  limits in your main LabKeel's Settings.

### Fixed

- **Check for errors** and **Clear error counts** no longer show on a pool where pool changes are turned off.

### Security

- An agent now answers requests to look at its machine as soon as it's updated, from a fixed list. For admins that
  includes container logs and running programs. It never answers for settings, accounts or configuration files.
- Changing anything needs `LABKEEL_ALLOW_REMOTE_CHANGES=1` on that machine, and pools or shutting down need a second
  setting there. The machine itself checks, and none of them can be turned on from your main LabKeel.
- Your password is checked here and never sent to the other machine.

### Updating

- Update LabKeel first, then the agent on each other machine ([INSTALL.md](INSTALL.md#keeping-it-up-to-date)). Older
  agents carry on reporting as before.

## 0.5.11-alpha

### Added

- **What's using it**, under the Overview's power chart: press it to see each part's watts, with a bar for its share of the
  total. It's closed until you ask for it, so the chart isn't buried in text.

### Changed

- **The top of the Overview on a phone**: the title, **Graphs** and **Customise** share one line, with the processor's name
  underneath. The buttons are taller, so they're easier to press.
- **Less text on the power chart on a phone**: average, peak, cost and the monthly estimate sit side by side. The kWh used
  shows there only when no electricity price is set; computers and tablets always show it.

### Fixed

- On phones and tablets the boxes for each CPU thread are in even rows, with none left over on a row of its own when the
  number of threads divides evenly.
- The word "Sensors" was cut off at the edge of the power chart. A phone now names the lines only above the chart.

### Removed

- **Files only needed for working on LabKeel** are no longer in the public repository: the tests, their settings, and the
  development copy with its guide. Installing, updating and running LabKeel don't use them, so nothing changes for you.

## 0.5.10-alpha

### Added

- **Settings save by themselves.** There's no Save button any more: change something and it's kept, with a short "Saved"
  message and an **Undo**.
- **Find a setting**: a search box that looks through every tab, and lets you change what it finds right there.
- **Put back**: a limit you've changed shows LabKeel's own value beside it, one click away.
- **Every switch says what it does**, with On or Off beside it and a sentence underneath for how it's set now. When the
  weekly clean-up is off, for example, it says nothing is removed by itself.

### Changed

- **Settings is ten tabs along the top**, the same as a pool's page, in place of the second menu at the side: General,
  Alerts, Containers, Drives, Power, Graphs, Servers map, Looks, Security and Advanced.
  - LabKeel's updates and set-up are in General. Passkeys, signing out and the phone app are in Security. Configuration
    files and the activity log are in Advanced. Links to the old pages still open the right place.
- **Tick boxes and yes-or-no lists are now switches**, such as "Start the rebuild by itself" and "Restart anyway if it's
  been too long".
- Overview graphs and the Servers map save as you change them too, with an Undo.
- Security starts with a plain list of how you're protected.
- Configuration files still show you what will change before saving, because a mistake there can stop LabKeel starting.
- Several quick changes to the Servers map are one line in the activity log, not one each.

### Fixed

- A number outside its range is explained and put back, and the rest of the page is saved as normal.

### Security

- Changes that lower the server's guard, such as turning an alert off, still ask for your password. If you cancel, the
  setting goes back to how it was.
- The activity log now names the alert that was turned on or off, and says when the alert address changed. It never
  records the address itself, since anyone who has it could send messages to you.

## 0.5.9-alpha

### Added

- **Choose how the Overview draws your readings**, in **Settings → Overview graphs**, or with **Graphs** at the top of the
  Overview. A live preview shows each change, and nothing is kept until you select Save.
  - **Seven styles**: the line there's always been, columns, a level bar, a modern gauge, a classic rev counter, a VU meter
    like the front of an old hi-fi, or just the number. Give each tile its own, or change them all at once.
  - **Colours** for each tile, and a **black or cream face** for the rev counter and VU meter.
  - **Red zone**: where a dial turns red, from 70% to 95%, or none.
  - **Highest mark**: a small marker at the highest reading of the last five minutes.
  - **Line underneath**: the last five minutes as a small line, along with the gauge.
  - **History charts** as a filled line, a plain line or columns.
- **Your graphs are yours.** They're kept with your account, so they're the same on every device you sign in to, and viewers
  can choose their own. Admins can set the graphs that everyone else starts with.
- **The demo is at the top of the README,** as a link that opens it straight in a browser through GitHub Pages. The file is
  `docs/labkeel-demo.html`.

### Changed

- Nobody's Overview looks different until they choose something.
- Network and power dials pick their own full scale, going up when a reading needs it and back down when it's quiet.
- Viewers see two pages in Settings: Overview graphs and Appearance.
- `labkeel-demo.html` has the new graphs to try.

### Fixed

- Small line graphs could be drawn twice, one over the other, after their height changed.

### Security

- Viewers can save their own graphs and nothing else new. The server accepts only styles, colours and numbers from its own
  lists, and removing an account removes its graphs too.
- Green, amber and red aren't offered as graph colours, because they show health. A dial's red zone is only how it looks:
  alerts keep their own limits.

## 0.5.8-alpha

### Added

- **A map of your servers.** The Servers page now draws every machine, how they're connected, and an outline round each
  cluster, so you can see which machines belong to which. Select a machine for its details, or a cluster's name to open it.
- **Settings → Servers map**, where you make the map your own. Every change shows in a preview, and nothing is kept until
  you select Save.
  - **Looks** to start from: Simple, Names only, Dials, Detailed and Whole network.
  - **Symbols**: 14 pictures to choose from for each machine, such as a rack, a mini PC, a small board or a camera.
  - **Figures**: CPU, memory, storage, power and containers, as text, bars or dials.
  - **Card size, lines and cluster outlines**, and a colour for each cluster.
  - **Internet, router, network switch and battery backup** can be drawn on the map. They're only pictures, and the map says
    LabKeel doesn't check them.
  - **Your own arrangement**: drag machines where you want them, or use the arrow keys. Phones keep a separate arrangement.
  - **Hide a machine** you don't need to see.
- **Get it back**: when a machine stops reporting, the Servers page says so at the top, with steps to follow.
- **A + menu on the Servers page** to add a server, make a group of servers, start a Swarm, or add a machine or service to one.
- **More** at the end of a phone's bottom bar, for the pages that don't fit along it.
- **A demo you can open in any browser.** `labkeel-demo.html` is one file with nothing to install. It runs LabKeel's real
  pages on made-up data, with a list that goes straight to each of 47 features, including replacing a failed drive and a
  machine going quiet. Reload it to start again.

### Changed

- **Servers and Clusters are one page.** They showed the same machines twice. Links to the old Clusters page open Servers, and
  each cluster still has its own page for nodes, services and events.
- Servers is always in the menu, even with one machine, and is in the bottom bar on phones. Services, Apps and Settings are
  now under More there.

### Security

- Everyone who signs in sees the same map, but only admins can change it, and each change is in the activity log. LabKeel only
  accepts symbols, colours and figures from its own lists.
- A hidden machine comes back while it has a problem, and clusters can't use the green, amber or red that show health, so the
  map can't hide or disguise a fault.
- The demo can't send anything anywhere: the file itself tells the browser to block every connection.
- Dragging a machine into a Swarm's outline asks first, then for your password. Moving machines on the map changes nothing
  on them.

## 0.5.7-alpha

### Added

- **See which folders fill a pool.** Folders kept straight in a pool, such as Movies and TV Shows, were lumped together as
  "Loose files". Storage → a pool → What's using it now lists the biggest by name, each with its size and colour. LabKeel
  adds them up in the background at the lowest priority, keeps the result for six hours, and has **Measure again**. If one
  folder holds nearly everything, you see what's inside it instead.
- **Rename datasets and folders.** Select the pen beside one in What's using it, or **Rename** in a dataset's details. As with
  pools, only the name LabKeel shows changes. The real folder stays where it is, so Plex and everything else carry on.

### Changed

- **"Loose files" has clearer names:** "Other files" beside the folders, or "Files not in a dataset" before they've been measured.
- **Dataset names have more room** in the Datasets tab.
- **A new front page on GitHub:** what's new in recent versions, up-to-date screenshots of the Overview, Storage and Servers
  pages and of LabKeel on a phone, a dark picture if you use GitHub's dark theme, and the less-used pages folded away.

### Fixed

- **A pool's buttons vanished** (Take a snapshot, Check for errors and ⋯) after switching from one pool to another.
- **The install command failed with "Permission denied"** on a copy from GitHub. The instructions now say `sh install.sh`.

### Security

- **Folder names are only shown to admins,** like the Files page. View-only accounts see one total.

## 0.5.6-alpha

The Storage page, rebuilt: pools and drives in a list on the left, and everything about the one you choose on the right.

### Added

- **Pools that open to show their drives.** Select a pool and its drives slide out underneath; select it again to
  close it. Every pool does this, including new ones. LabKeel remembers which are open, and a pool with a problem starts
  open. If your device is set to reduce motion, they open at once.
- **Warning triangles.** Red at the end of a drive that has failed and needs replacing, amber for one that needs attention.
  The pool has one too, so a closed pool can't hide a problem.
- **Step-by-step drive replacement:** find the right drive (its serial number is in large type), swap it, choose the new
  one, and follow the rebuild. It recommends the safer way when there's a free slot.
- **One + button** for a new pool, adding drives to a pool, importing a pool, replacing a drive and looking for new drives.
  **New pool** is now a guide in three steps.
- **Disband a pool,** from its ⋯ menu. LabKeel looks inside first, and says what will be lost and which apps are using it.
- **Give a pool your own name.** Select its name to change it. Only what LabKeel shows changes: the pool's ZFS name and its
  folders stay as they are, so apps such as Plex and Immich, shares and backups carry on as before. Alerts give both names.
- **What's using the space,** as one coloured bar for each pool, with a line for each dataset and one for snapshots.

### Changed

- **A pool's page is part of the Storage page.** Its actions are under ⋯, and its Maintenance tab is now called Upkeep.
- **"Destroy" is now "Disband".**
- **Filesystems and the memory cache** have moved to their own page, at the foot of the list.
- **Clearer words for a drive that's wearing out:** "Plan to replace this drive soon", with what to do about it.

### Fixed

- **A nearly full pool** wasn't mentioned at the top of the Storage page.
- **The menu's Storage label** said nothing when ZFS had stopped using a drive whose own health check still passed. It now
  says "1 failed", in red.
- **On tablets, "1 warning"** ran over the edge of the slim menu. It's a dot now, as on a phone.
- **View-only accounts** were shown some buttons for changing pools, which didn't work for them.

### Security

- **Disbanding a pool with anything in it** needs its name typed, then your password or a passkey every time, even if you
  gave it a moment ago. One passkey check is good for one pool, for a minute.
- **An empty pool asks just once,** but the server decides whether it's empty, and checks again as it disbands it. A single
  file, folder, snapshot or volume counts as data, and so does anything it can't look inside.
- **A pool that's in use can't be disbanded** until the containers using it are stopped.

## 0.5.5-alpha

The Files page, made easier to use on a phone, a tablet and a computer.

### Added

- **A menu on every file and folder.** Select ⋯ beside a name, or right-click it: open, download, rename, move, copy,
  pin, measure or delete it, without ticking it first. On a phone the menu comes up from the bottom of the screen.
- **Undo after deleting.** Deleting no longer stops to ask "are you sure?": what you deleted goes to the Bin, as
  before, and a message with **Undo** puts it straight back. Ctrl+Z does the same. Things still stay in the Bin for
  30 days, and your password is still asked for when it's due.
- **A preview beside the list,** on computers and on tablets held sideways. Click a file to see the picture, the start
  of the text, or play the video or sound, with its actions underneath. Double-click opens it.
- **A full-screen photo viewer,** with the rest of the folder's pictures a swipe, an arrow key or a button away.
- **Thumbnails and a picture view.** Pictures (JPEG, PNG, WebP, GIF and BMP) show a small copy of themselves in the
  list, and the **Pictures** button lays the folder out as a grid. Other machines' pictures have them too, once their
  agent is updated to this version.
- **Pinned folders.** Pin a folder from its menu and it stays at the top of the folders, or above the list on a phone.
  Pins are kept with your account, so they're the same on every device, and can be on any of your machines.
- **Select several with Ctrl or Shift and a click,** and download up to 10 files at once.

### Changed

- **A calmer toolbar.** One **Add** button (a + by your thumb on a phone) holds uploading and making new things, one
  search box sits beside the page's title, and the rest is under ⋯, including sorting, Two panes, Folder size and the Bin.
- **Tick boxes only show while you're choosing.** Tap **Select** first; the count stays at the top and what you can do
  is along the bottom of a phone's screen.
- **Tablets get a slim menu** of icons down the side, on every page, and the folders slide over the list when you want
  them. Things to tap on the Files page are at least 44 pixels high on a touch screen.
- **Each kind of file has its own icon and colour,** from the theme you're using.

### Fixed

- **File names vanished on tablets.** Between about 820 and 900 pixels wide, such as an 11-inch iPad held upright,
  there was no room left for the names. The list now fits itself to the space it has.
- **The network speeds on the Overview** were cut off at the edge of their card on a tablet.

### Security

- **Pictures are never opened inside LabKeel.** Each thumbnail is made by a separate process that lasts for one picture
  and first gives up everything it doesn't need: it isn't root, can't use the network, start programs or write files,
  and has limits on memory, time and the size of picture. A damaged or malicious one just has no thumbnail. The small
  copies leave out where and when a photo was taken, are kept in the data folder (up to 200 MB, for 30 days), and are
  only shown after the same checks as the picture itself.

## 0.5.4-alpha

### Added

- **Power use worked out from the hardware.** LabKeel now finds what's in the machine by itself, including every
  drive, and counts all of it, so there's no allowance to work out and type in. The CPU, memory and graphics cards
  are measured where they have sensors, as before. Drives (by type, how busy they are, and whether they're asleep),
  the motherboard, fans and SAS cards, memory without a sensor, and the power supply's losses are estimated from
  what's fitted. On a server with its own power meter, that reading is used for the whole machine instead.
- **What was found, part by part.** The set-up page's first step and Settings → Restarts and power list each part,
  what it's drawing, and whether that's measured or estimated.
- **AMD and Intel graphics cards** count towards the power figure, from their own sensors.
- **Other machines too.** Once a machine's agent is updated, its power on the Servers page is worked out the same way.

### Changed

- **The Power chart shows two lines:** the total, and the part of it that came from sensors. Estimated figures under
  it are marked ≈.
- **The Power card at the top of the Overview** names the two parts drawing the most, rather than always the CPU and GPUs.
- **"Rest of the machine" is gone from Settings;** the electricity price stays. History from before this version
  keeps the figures it showed, so the line usually steps up at the update.
- **The CPU's platform counter (psys) is no longer used.** Many motherboards don't set it up properly. The CPU's
  own counter is read instead, which can change the CPU figure on machines that had both.
- **Virtual machines and machines with no power sensor** aren't given estimates, because they'd only be guesses.

### Security

- **The agent's sign-in token is kept off GitHub.** The `.gitignore` there had lost `agent-data/` and `agent.local.yml`,
  so running the agent from a checkout could have put them in a commit. They're back, with backup files and `dev/`.

## 0.5.3-alpha

### Added

- **Compose files as a form.** Settings → Configuration files shows a compose file as a form (each service's image,
  restart, ports, folders and environment, with LabKeel's own switches as switches) or as text, and remembers which
  you chose. The form changes only the lines you change, so comments and layout stay. `config.json` is text only.

### Changed

- **The installer's question is narrower.** It now asks only about editing compose files and `config.json` in the
  browser; everything else LabKeel may do is chosen on the set-up page.
- **New pictures.** The README has new screenshots, including Storage, Set-up and Configuration files, and there's a
  short tour video in `images/`.

## 0.5.2-alpha

### Added

- **The set-up page's switches work without `LABKEEL_ALLOW_CONFIG_CHANGES`.** They need someone who can get at the
  server instead: the account made with the set-up code can choose them in its first hour, and after that LabKeel
  prints a one-time code in its log to type in. A code works once, for 15 minutes, and five wrong tries use it up.
  Only the switches can be changed this way, with your password, and it's written to the activity log.

## 0.5.1-alpha

### Changed

- **Clearer installation steps.** INSTALL.md puts the quick way and doing it by hand side by side, says what the
  installer asks and why, and covers more of what can go wrong and what to remove when uninstalling.

### Fixed

- **Running `install.sh` again shows where LabKeel is.** With LabKeel already running it had nothing new to show; it now
  repeats the address and, until there's an account, the set-up code.
- **Files made with `sudo ./install.sh` belong to you,** so you can edit them without `sudo`.

## 0.5.0-alpha

### Added

- **Install with one command, then set up in the browser.** `sudo ./install.sh` makes your own
  `docker-compose.yml` and `config.json` from the examples, starts LabKeel, and prints where to finish setting up
  (the machine's name and network addresses) with the one-time code. A server with only a terminal is fine: open
  the address on a laptop or phone.
- **A set-up page.** Straight after the first account is made (and from Settings → General → Set-up later), it
  shows what LabKeel found: Docker, ZFS pools, software RAID arrays (mdadm, with rebuild progress), drives,
  graphics card and HTTPS; services worked out from the running containers and their ports, to put on the
  Services page with a switch each; and what LabKeel may change, as switches. It changes nothing by itself. From
  a terminal, `docker exec -it labkeel python discover.py` prints the same findings.
- **Configuration files in Settings.** LabKeel's own `docker-compose.yml`, `config.json` and each app's compose
  file, to read and change in the browser. A change is checked before it's saved (by Docker Compose, on a copy),
  shown line by line, refused if the file changed meanwhile, asks for your password, keeps the last ten versions
  in the data folder, and goes in the activity log. Save and apply runs `docker compose up -d`; for LabKeel's own
  file it restarts LabKeel. Changing them needs the new `LABKEEL_ALLOW_CONFIG_CHANGES=1` (off by default, and
  added to your compose file at `0` by the usual update tidy); reading them doesn't.

## 0.4.91-alpha

### Changed

- **Tidier code, with nothing on screen changed.** The stylesheet is about 215 lines shorter: rules for parts that
  no longer exist, settings a later rule always replaced, and repeated rules are gone or folded together. The
  page's 107 fixed inline styles are now small named classes. How sizes, speeds, times and dates are written,
  which was spread over several page scripts (some of it twice), is now in one file, `ui/format.js`. And
  `main.py` is split by subject into `system.py`, `storage.py`, `browse.py` and `services.py`, with every
  address and answer as before. Every page and panel was compared before and after, at five screen widths and in
  four themes, and looks exactly the same.

## 0.4.9-alpha

### Added

- **Network traffic history.** Click the Network card on the Overview for download and upload over the last
  hour, day, week or month, how much was downloaded and uploaded, the busiest moments, and each network card now.
  LabKeel records network traffic from this version on.
- **Each network card in detail.** In that panel, every network card is a button showing whether it's connected
  and its speed now. Tap one for its addresses (IPv4, IPv6, router, hardware address), its connection (type,
  link speed, MTU, driver), packets, errors and dropped packets since the server started, and for Wi-Fi the
  network's name, band, signal strength and link rates. A Back button returns to the traffic history.
- **ownCloud opens in its phone app.** On a phone, ownCloud in Services, and an added app's Open button on the Apps
  page, open the ownCloud app when it's installed, as Plex and Immich already did.

### Fixed

- **The Power card's graph survives a refresh.** It was drawn only from what the page had seen since it opened, so
  it started empty after every reload. The server now keeps it, like the other cards.
- **Tidier wording.** "Other drives" on Storage is now "Non-RAID drives", and the explanations under the Containers
  table, under the memory cache and the "Measured:" line on the Power chart are gone.
- **A pool's page works on a phone.** Dataset names, the apps using them and their limits were cut to a few
  letters. Each dataset now shows its full name and size, its labels in full beneath, and where it's mounted.
  Snapshots show their whole name, dataset and date; the five tabs fit the screen; and a dataset's settings sit
  one to a line so every choice can be read.

## 0.4.8-alpha

### Added

- **The ZFS memory cache, shown for what it is.** ZFS keeps recently read files in memory and gives it back
  when something else needs it, but Linux counts it as used, so a server that streams films all day looked a
  quarter full. The cache is no longer counted as used memory: the Overview's memory card shows it separately,
  and Storage has a Memory cache section with how full it is. The memory graph steps down from this version on.
- **Set the cache's limit.** Storage → Memory cache → Change limit sets how big the cache may grow, or hands the
  choice back to ZFS. It applies straight away and is kept after a restart, in whichever file under
  `/etc/modprobe.d` already sets it. Admins only, with `LABKEEL_ALLOW_ZFS_CHANGES=1`; it asks for your password
  and is written to the activity log.

## 0.4.7-alpha

### Added

- **Stop or restart LabKeel from the Containers page.** LabKeel's own container now has red Restart and Stop
  buttons, on its app heading and in its drawer. Each opens a warning first that this is the dashboard itself.
  Stopping also has you type "stop" and give your password, because nothing on the page can start it again:
  that takes `sudo docker compose up -d` in LabKeel's folder. Afterwards a full-page message says what happened
  and the page returns by itself once LabKeel is back. LabKeel is still skipped when several containers are
  acted on at once, and still can't pause or remove itself.
- **Remove a drive from the dashboard.** A drive that isn't mounted and isn't in a pool has a small cross on its
  tile on Storage, and a "Remove from the dashboard" button in its details. LabKeel then stops showing it,
  checking its health and alerting about it, and it stays removed after Re-check drives and after a refresh.
  Nothing on the drive is touched. Removed drives are listed under the drive tiles with "Show again", and one
  comes back by itself if it's later mounted or added to a pool. Admins only; it's written to the activity log.

### Fixed

- **A drive that can't be read is no longer called healthy.** A card reader or enclosure that answers with
  nothing, or doesn't answer at all, now shows as "Unknown" with a plain reason, instead of counting towards
  "All drives healthy" or showing the raw command that timed out. What's mounted on such a drive is still found.
- **App totals line up on the Containers page.** Each app's CPU and memory now sit under the CPU and Memory
  headings instead of beside its name, and LabKeel's red Restart and Stop buttons look the same size as the
  buttons on the other apps.

## 0.4.5-alpha

### Added

- **Pages fill the screen.** Every page now uses the full width of the window, so a wide or ultrawide monitor
  isn't left half empty. Settings → Appearance → Page width can hold pages to a width in the middle instead
  (Wide, 2000 px, or Standard, 1480 px, as before).
- **Six more themes.** Ocean, Ember, Rose, Terminal (green on black), Mint and Lavender, making fifteen.
- **Your own touches.** Settings → Appearance also has an accent colour (seven, or the theme's own) for buttons,
  links and charts; the lettering (LabKeel's, the device's, or fixed-width); icons beside the names in the menu;
  and a switch for movement. Kept in the browser, per person, with one button to put them all back.

### Fixed

- **No more "TLS handshake error … EOF" in an app's log.** The Services check on an app served over HTTPS
  (ownCloud, Vaultwarden, Nextcloud) used to open a connection and hang up, which the app logged as a failed
  handshake every 30 seconds. It now finishes the greeting first. Your own port checks can do the same with
  `"tls": true` (see `docs/services.md`). Nothing else about the check changes: a port that answers is up.

## 0.2.2-alpha

### Added
- **Files on every machine.** With other machines joined (Servers), each one's shared folders are on the
  Files page as a group of their own, next to this machine's: browse, preview, download and search them, and
  where that machine allows it (`LABKEEL_ALLOW_FILE_CHANGES=1` in its `agent.local.yml`), upload, rename,
  delete and use its Bin, just as here. The machine is at the start of the path, and in the address
  (`#files:@<id>/media/films`), so links and Back work.
- **Two panes.** A switch at the top of Files puts a second folder beside the first, each on whichever machine
  you choose, with Swap. Copy or move between them with the buttons or by dragging across.
- **Copying and moving between machines**: Copy to another server…, the two panes, dragging onto another
  machine's folder, or copy and paste. It runs in the background with its progress at the top of every page,
  checks the target allows changes and has room, asks what to do about names already there (keep both,
  replace, skip), keeps each file's date, and **checks every file's SHA-256 once it lands**. A move deletes
  the originals (to their Bin) only after that. See `docs/servers.md`.
- **Search every machine** at once, with the results grouped by machine.
- A machine's page lists the folders it shares with Files, and whether LabKeel can change them.
- File changes made on another machine are in its activity log and in this one's, as "On nas: …".
- Uploads keep each file's own date (its "modified" time on your computer), instead of the time it arrived.
- Each Files pane shows its free space, and whether it can be changed.
- **Your docker-compose.yml keeps up with updates.** `git pull` leaves it alone (it's your own copy of the
  example), so new settings never reached it. Now, after LabKeel updates itself, it adds any settings the new
  version lists, switched off, and gives old `DASH_` names their `LABKEEL_` ones. Your values, comments and
  layout stay as they are. Docker Compose checks the new file first, and the old one is kept as
  `docker-compose.yml.bak`. **Settings → LabKeel** shows when the file is behind and can do the same after an
  update by hand. See `docs/updates.md`.
- **Apps.** A catalogue of 19 popular self-hosted apps (Jellyfin, Plex, Immich, Home Assistant, the *arr apps,
  qBittorrent, Nextcloud, Vaultwarden, Pi-hole, Minecraft Bedrock and more), or your own compose file. Fill in a
  folder or two and LabKeel writes the compose file into the app's own folder (`/srv/labkeel/apps/<app>`),
  pulls and starts it, waits until it answers, and adds it to Services. Everything it makes is ordinary Docker
  Compose. Removing an app stops it and keeps its folder and data; adding it again picks them up. Off until
  `LABKEEL_ALLOW_APP_INSTALLS=1`; admins only, password again, every step logged. See `docs/apps.md`.
- **HTTPS for the apps that need it.** Vaultwarden (your own Bitwarden-compatible password manager) and the new
  ownCloud (Infinite Scale) are only added over HTTPS, and their plain web port is never opened to the network.
  Choose Tailscale (its trusted certificate, served with `tailscale serve`, switched off again when you remove
  the app) or a certificate made here (a small Caddy container in front of the app). The dialog says if
  Tailscale can't be used and why. See `docs/apps.md`.
- **Containers page, tidied.** Containers are grouped by the app (compose project) they belong to. Each app's
  heading shows how many are running and its total CPU and memory, folds away with a click (remembered in the
  browser, with Collapse all / Expand all), has a tick box that selects all of its containers, and Start,
  Restart and Stop buttons for the whole app. The row of All / Running / Stopped / Needs attention / Updates
  buttons is now one **Filter** button that shows what's chosen and how many containers each choice has.
- **A clearer log.** A container's log is shown as a terminal: dark in every theme, with errors and warnings
  picked out, your search highlighted, shorter timestamps, a count of lines and errors, and labelled buttons for
  Live (follow or hold still), Wrap, Copy, Download and Refresh, plus a "Latest" button when you've scrolled up.
- **Movement.** Rows arrive in turn when a filter or search changes, apps glide open and shut, menus, the
  selection bar and messages ease in, and buttons respond to a press. All of it is switched off when the device
  asks for reduced motion.
- **ownCloud signs you in.** Added over Tailscale, ownCloud could sit on "Logging you in" for ever: signing in,
  it calls the address you open it by, and from inside Docker that address timed out. Inside its container that
  address now means the container itself, and the HTTPS in front hands it traffic over HTTPS. An ownCloud added
  before needs three lines changed by hand: see "ownCloud stuck on Logging you in" in `docs/apps.md`.
- **Nextcloud installs ready to use.** Adding Nextcloud now brings PostgreSQL, Redis and its background jobs
  with it, already connected, with a database password made for it and kept in a root-only `.env` (never in
  the compose file or the dialog). Its first page asks only for the admin's name and password. It's served over
  HTTPS like Vaultwarden (Tailscale, or a certificate made here) and told its own address, so there is no
  "untrusted domain" page. It uses the official `nextcloud:apache` image; a Nextcloud added before keeps
  working as it was. See `docs/apps.md`.
- **Choose where an app's data is kept.** The Add dialog has a "Where its data is kept" box: LabKeel's apps
  folder (as before), any mounted ZFS pool or dataset, or another drive, each with its free space. On a pool,
  LabKeel can make a dataset just for the app, with an optional size limit (a quota) and, if you tick it, that
  much space set aside (a reservation). The app's folders move there by themselves; its compose file stays with
  the others. Making a dataset also needs `LABKEEL_ALLOW_ZFS_CHANGES=1`; a folder on a pool or drive doesn't.
  Removing the app keeps the dataset and its data. See `docs/apps.md`.
- **Themes.** Settings → Appearance has nine themes: match the device, Dark, Light, Midnight (true black),
  Graphite, Forest, Dusk, Paper and High contrast. Every account chooses its own, viewers included (a viewer's
  Settings is this page only). Kept in the browser, so each device can differ.
- **Your own menu.** On the same page, put the pages in the menu in the order you use them and hide the ones you
  don't. A hidden page still opens from a link or its address; Settings can't be hidden.
- **Tidier file controls.** The Files toolbar is one row: filter and search on the left, Upload files and New
  folder on the right, and the less-used actions (New file, Upload folder, Folder size, Bin, Keyboard shortcuts)
  under More. The selection bar's Clear button sits apart from the actions, on the right.
- **Clusters.** A new page for machines you look after together. A **group of servers** is a name for machines
  LabKeel already knows, shown side by side with their load, containers and problems; nothing is installed or
  changed on them. **Docker Swarm** shows a Swarm's nodes, services and where each copy runs, whether its managers
  can still agree ("Can it survive a failure?"), and recent failed tasks. With `LABKEEL_ALLOW_CLUSTER_CHANGES=1`
  admins can start a Swarm, show the command to join a machine, drain a machine (after seeing what will move and
  what can't), add, scale, restart and remove services, and leave; every change is admin-only, asks for the
  password again and is logged, and a join token is never stored or logged. Kubernetes is shown as "later".
  See `docs/clusters.md`.
- **Several servers.** Add your other machines (a NAS, a Raspberry Pi, a second server): each runs LabKeel's
  small agent (`agent.compose.yml`), which joins with a one-time code and reports over HTTPS. The Servers page
  shows them all with totals, each has its own page (figures, containers, storage, drive health), a switcher
  sits beside the machine's name, **Containers → All servers** lists every container, and alerts cover them
  too. The agent checks it's talking to your LabKeel before sending anything and opens no port; the
  machine's containers and settings are shown, not changed. See `docs/servers.md`.
- **Fold a pool away.** The arrow beside a pool's name on the Storage page folds it down to one line
  (name, health and how full it is). This browser remembers which pools you've folded.

### Faster and lighter
- **LabKeel uses about half the CPU it did** (idle, 0.5% of a core instead of 1.1%; with the Overview open,
  1.2% instead of 2.3%) and about 20 MB less memory. Most of it went on re-reading the machine's whole
  certificate store for every service check; now one TLS setting is made once and shared.
- **The agent uses a seventh of the CPU** (0.2% of a core instead of 1.4%) and about 25 MB less memory: it makes
  its TLS settings once, checks a hub with a self-signed certificate with one handshake instead of two, and keeps
  its connections to the hub open between requests, so a file request's answer goes back on the connection it
  came in on. Opening a folder on another machine takes about 11 ms instead of about 60.
- **The page loads a quarter of the bytes the first time** (and after each update): its scripts and styles are
  sent gzipped, 138 KB instead of 487 KB, compressed once and kept rather than on every visit.
- Docker's health check doesn't read the certificate store every 30 seconds; calls to Docker no longer look for
  proxy settings and `~/.netrc` each time; CI skips the slow arm64 build on pull requests.

### Security
- **Files on other machines** are reached only through a fixed list of file requests, checked on both ends,
  and run by the agent with LabKeel's own file code and path checks. The password is asked on this machine and
  never sent on. What comes back is sandboxed, and anything but a file is served as JSON, so another machine
  can't serve a page that runs here. Admins only, as Files here.
- An agent's shared folders go in `agent.local.yml`, which git leaves alone (`agent.local.example.yml` shows how).
- **An agent is trusted less than this machine.** Only a short list of its reply headers are passed on, a reply
  can't be longer than it says it is, the list of files it sends for a copy is checked before anything is
  written (so it can't steer a copy outside the folder you picked), what it relays to the activity log is
  cleaned and limited to 300 lines an hour, and it can't hold open more than 16 waiting requests.
- **Every field of an agent's report has a set type and length** (the machine's name and OS are text, its
  CPU and disks numbers, and so on). Anything else is dropped, so a broken or hostile agent can't put markup on
  the hub's pages or stop the Servers page and alerts working.
- **TLS 1.2 or 1.3 only, with forward secrecy and AES-GCM or ChaCha20**, set by LabKeel itself rather than left
  to the machine's OpenSSL. The older CBC ciphers that some systems still allowed are refused.
- **No request can crash a route.** The tests now send every route badly shaped input (the wrong types, broken
  JSON, JSON nested thousands deep), and each answers with a clear error. Before, six failed with a 500 on a
  field of the wrong type, two on a machine without ZFS, most on JSON nested a few thousand deep (the error
  repeated it back), and an agent joining on JSON nested deeper still. The error for a request of the wrong shape no longer
  repeats what was sent.
- An agent's connection to the hub never reconnects by itself: every new connection is checked first.
- **Nothing private is committed.** A test checks every file git would publish for private keys, tokens, password
  hashes, email addresses, home folders, real Tailscale names, and hidden details in images (camera, place,
  author), and CI runs gitleaks over every commit in the history. The tests and examples use neutral names.

### Changed
- Pydantic 2.14.3 (faster checking of requests).
- The example `docker-compose.yml`, `agent.compose.yml` and `agent.local.example.yml` are tidied, and every
  command for updating an agent keeps your `agent.local.yml` (without it, the agent would start again without
  its shared folders).

### Fixed
- A side panel (the Bin, a drive's details) stayed open over the next page after going back or switching
  page; it now closes when you leave the page it belongs to.
- The Overview's strip of per-thread CPU boxes is labelled "CPU, each thread", sits in a row beside its label
  instead of a stack, and is hidden on a machine with a single thread.
- The activity log and Files messages say "Bin" throughout (some said "trash"), and small sizes are given in KB
  or MB instead of "0.00 GB".
- Going from a folder on another machine to one on this machine (a link, Back, or this machine's name in the
  tree) stayed on the other machine.
- Machines without ZFS: the list of pools you could import failed instead of saying ZFS isn't installed.
- Testing alerts with no alert address set now says to add one, rather than reporting a failed delivery.
- Run Docker clean-up, when Docker can't be reached, says so (503) instead of reporting a fault in LabKeel.
- **A machine whose files can't be reached now says why**, instead of "(unavailable)": offline, its agent needs
  updating, not connected, or it shares no folders (the full reason shows on hover). Its agent's log says which
  folders it shares and whether changes are allowed, and why file requests can't get through (a hub that's
  older than 0.2.2 is named as the reason). The server page explains an agent too old to share folders, and every
  hint points at `agent.local.yml`.
- The message about passkeys needing a name gave a particular machine's name as the example.

## 0.1.2-alpha

### Security
- **Accounts and roles.** Several accounts, each an **admin** or a **viewer** (status pages only).
  Managed on the new Account page, or with `python accounts.py` inside the container.
- **Passwords are stored only as Argon2id hashes**, in `data/users.json` (readable by its owner only).
  At least 12 characters; common passwords are refused.
- **First-run set-up page.** With no account, the dashboard asks you to create one, using a one-time
  code printed in its log.
- **Destructive features start off.** `LABKEEL_ALLOW_FILE_CHANGES`, `LABKEEL_ALLOW_ZFS_CHANGES` and `LABKEEL_ALLOW_RESTART`
  must now be set to `1` to turn them on.
- **Sign-in through a reverse proxy** (Authelia, Authentik, oauth2-proxy) with `LABKEEL_PROXY_USER_HEADER`, only
  believed from `LABKEEL_TRUSTED_PROXY`. Forwarded addresses are handled the same way.
- **HSTS**, opt-in with `LABKEEL_HSTS=1`.
- Signing in to one account no longer resets the wrong-password count for guesses at another.
- Sign-in takes the same time whether or not the user name exists.
- Passkeys belong to an account; confirming a big change only accepts your own.
- **`DASH_PASS` is removed.** The admin set in `docker-compose.yml` now needs `LABKEEL_ADMIN_PASSWORD_HASH`, an Argon2id hash,
  so a password is never stored there in plain text.
- **Sign-in only over HTTPS.** Over plain HTTP, LabKeel answers only its health check and a page explaining
  how to turn HTTPS on. Behind a reverse proxy, set `LABKEEL_TRUSTED_PROXY` so its HTTPS is recognised.

### Added
- **Update a container from its panel.** "Update now" pulls the newer image and re-creates the container with
  Docker Compose, checks the new one starts (and passes its health check), and puts the old image back if it
  doesn't. Admins only, password again, logged.
- **Choose the Overview's tiles.** Customise picks up to six of CPU, Memory, GPU, Containers, Network, Power and
  Storage, in any order, and what the second history chart shows.
- **Services: Logos, List or Detailed view.** Drop an image named after a service into `config/logos`
  (`jellyfin.svg`) to show its logo; otherwise it gets a coloured letter tile.
- **Settings in pages:** General, Security and sign-in, Alerts, Containers, Drives, Restarts and power,
  Activity log.
- A warning when LabKeel's data folder isn't mounted, which would lose history and settings on every rebuild.
- **LabKeel updates itself.** Settings → LabKeel shows the version, checks for a new one (the new commits on
  the branch you cloned, or a newer image) and installs it: `git pull` and `docker compose up -d --build`,
  run on the host by systemd so they survive LabKeel restarting. Admins only, asks for the password, and the
  activity log says who updated it and how it went. A failed update leaves the old version running.
- **Container update checks.** LabKeel asks each image's registry (Docker Hub, GHCR, lscr.io, Quay or any
  OCI registry) whether its tag now points to a newer image, every 6 hours by default (Settings → Container
  updates) or on demand with **Check for updates**. Containers that are behind get an **Update** badge and
  their own filter, and the container's panel says how to update it. Nothing is downloaded or changed. An
  alert for new versions can be turned on under Alerts. Only one small request per image, which doesn't
  count towards Docker Hub's pull limit.
- **More container controls.** Pause and resume, remove (asks for the password; volumes are kept), and the
  same for several containers at once. A **Needs attention** filter. Logs can be searched and limited to
  the last 15 minutes, hour or day.
- **The activity log names who did what**, and from which address, including for things that finish later
  (a queued file move, a batch of uploads, a restart). It's now kept in a database (`data/labkeel.db`) and
  can be searched; the old `events.json` is imported once.
- **Ready-made services.** `config.example.json` has templates for 22 popular apps (Plex, Jellyfin, Immich,
  the *arr apps, Home Assistant, Pi-hole, Minecraft and more), all off until you set `"enabled": true`,
  plus a blank one for your own. A new install no longer opens on a page of red "down" tiles.
- `"enabled": false` on any service hides it and stops its checks.
- `{host}` in a service's link becomes the address LabKeel was opened at, and in its check, the machine itself.
- `docs/services.md` explains every field, placeholder and check.

### Changed
- **On a phone, services open in their apps**: tapping Plex, Immich or Home Assistant on the Services page
  or the Overview opens the app instead of the web page, falling back to the web page when the app isn't
  installed. Any service can name its own app with `"app"` in config.json ([docs/services.md](docs/services.md)),
  and the **Open in apps** switch on the Services page turns it off on that phone. Names like "Plex Media
  Server" count too.
- **Settings in `docker-compose.yml` have clearer names, all starting `LABKEEL_`**: `LABKEEL_ALLOW_FILE_CHANGES`,
  `LABKEEL_ALLOW_ZFS_CHANGES`, `LABKEEL_ALLOW_RESTART`, `LABKEEL_HTTPS` and so on. The old `DASH_` names still
  work, and LabKeel lists any it finds in its log with their new names. [docs/settings.md](docs/settings.md)
  describes every setting. On/off settings now also take `true`/`false`, `yes`/`no` and `on`/`off`, and a value
  that can't be read is reported in the log instead of stopping LabKeel from starting.
- **Every page and update is faster**: each answer from LabKeel used to wait about 40 ms before being sent
  (Nagle's algorithm on its internal connection). It now takes a few milliseconds.
- The page fetches live figures every 10 seconds, and the container list every 20, while you're on a page that
  doesn't show them (instead of every 2 and 4). Arriving on the Overview or Containers brings them up to date
  straight away.
- Phones: tapping your initial in the top bar opens a menu with your account and **Sign out**. The tab bar has
  a solid background, and steps aside while you type.
- The guide (docs/guide.md) is up to date and no longer describes one particular server.
- Uploads, copies and moves show as one slim strip at the top of every page (and a percentage beside Files),
  instead of a box in the corner and a separate Moves panel. The Moves button is gone.
- Files on a phone: the search box on its own row, Folders, Upload and More (for everything else), and each
  file's size and date under its name.
- Storage: a livelier "all drives healthy" panel with a light per drive.
- The CPU thread bars on the Overview are centred; Settings sections all line up at the same width.
- The dashboard page is split up: `index.html` holds only the markup, the styles are in `static/ui/app.css`,
  and the script is one file per page in `static/ui/` (core, overview, containers, storage, zfs, services,
  apps, servers, files, dialogs, settings, main), formatted with Prettier. Browsers keep each file until it changes.
- Settings now holds off scheduled restarts for Minecraft players or Plex viewers only if you tick those
  boxes (they were on by default).
- The image is built on Python 3.13 and Debian 13 (trixie). Container logs are capped at 3 × 10 MB in the
  example compose file.
- CI tests on Python 3.12 and 3.13 against a real Docker, scans for risky code (bandit) and known
  vulnerabilities (pip-audit), and starts the built image to check it's healthy. Dependabot proposes
  dependency updates weekly.

### Fixed
- The Overview's charts and the Services and Storage lists below them now share the same two columns, so
  their middles line up. They also go to one column at the same width.
- Settings → Alerts is tidier: alerts are grouped (drives and storage, containers and services, servers),
  limits line up on the right, and quiet hours have their own card with a switch and full-size time boxes.
- Phones: on a short page (Files, some Settings pages) the top bar grew to fill half the screen, and Safari
  could leave the tab bar floating mid-screen. The top bar now stays put at its own height, sticky toolbars sit
  below it, and nothing hides under the notch, the home bar or the browser's toolbars.
- Phones: there was no way to sign out from the top bar.
- The status bar and browser toolbar on phones now match the page in the light theme too.
- Settings on a phone: the chosen page's tab scrolls into view; card buttons go under the heading instead of
  squeezing it.
- The activity log no longer repeats the name on "… signed in" lines.
- The plain-HTTP redirect now encodes the path it sends you back to, so an odd request can't add anything to
  the redirect or its page.
- After **Update now**, the container's Update badge and note now go straight away: its image is checked again
  before the update says it's done, and the open log panel follows the re-created container instead of freezing.
- With Docker's containerd image store, a container left on an old image after a pull showed as a local build;
  it now shows as having an update.
- Update checks could see only one name of an image that has several (Docker's containerd image store lists
  just one), so most images showed as "built locally" instead of being checked.
- On a machine with few CPU threads, the per-thread bars on the Overview stretched across the whole page.
- After starting, stopping or restarting a container, the list could take a few seconds to show it.
- Restoring a Bin item whose copy had gone crashed, and deleting it for good did nothing.
- The dashboard's config folder wasn't hidden from the file browser when mounted as a folder.

### Upgrading from the original dashboard
1. Add these to `environment:` to keep everything working as before:
   `LABKEEL_ALLOW_FILE_CHANGES=1`, `LABKEEL_ALLOW_ZFS_CHANGES=1`, `LABKEEL_ALLOW_RESTART=1`.
2. Replace `DASH_PASS` with `LABKEEL_ADMIN_PASSWORD_HASH` (from `docker exec -it <container> python accounts.py hash`),
   writing each `$` as `$$`, or remove both and create an account on the set-up page.
3. Everyone signs in once more (the session cookie's format changed). Existing passkeys keep working.
4. If you run with `LABKEEL_HTTPS=off` behind a proxy, set `LABKEEL_TRUSTED_PROXY` to the proxy's address, or
   nobody can sign in.

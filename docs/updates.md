# Container update checks

LabKeel can tell you when a newer image is out for a container you run. It only looks: it never pulls an
image or re-creates a container, so nothing changes until you decide to update.

## What you see

- An **Update** badge next to each container that's behind, and an **Updates** filter on the Containers page, saying how many.
- A **v4** badge (or whichever number it is) when a whole new major version is out: see [below](#new-major-versions).
- A line under the list saying when images were last checked.
- In a container's panel, how to update it. For a compose project:
  `docker compose pull <service> && docker compose up -d <service>`, run in the project's folder.
  If you've already pulled the new image but not re-created the container, the panel says so.
- Optionally, an alert (ntfy or Discord) when new versions turn up: **Settings → Alerts → A container has an
  update**. You're told once per new version, not on every check.

## New major versions

A container set to `v3` gets every version 3 update, but never version 4: the `v3` tag doesn't move on to it. So it can be
up to date and still have a new version waiting. LabKeel says **Version 4 is out** on the Apps page, the Containers page
and in the container's panel, with a link to its release notes and the steps to move to it.

They aren't counted in the menu's number of updates.

### Moving to one

**Update to 4** in the container's panel does the whole thing, for an app started by Docker Compose on LabKeel's own
machine. It asks for your password, then:

1. works out which line of the compose file or `.env` to change, and checks with Docker Compose that nothing else would
2. downloads the new version while the app keeps running
3. stops the app and copies its data next to the original (`postgres.labkeel-before-v4-…`)
4. starts the new version, and waits until everything in it has stayed up for a minute and passed its health checks
5. if that fails, puts the data, the files and the old version back

The copy stays until you press **Delete the copy** in the panel. If LabKeel or the machine stops part way, the app is put
back when LabKeel starts again.

### By itself

Turn on **Settings → Containers → Move apps to new major versions** and choose a time. LabKeel then moves apps at that
time without being asked, but only where it knows what the new version needs. Today that's **Immich 3 to 4**: the new
version, and a newer database image if yours has a VectorChord older than 0.4.

For any other app LabKeel can't know what the new version changes, so it asks. A dialog opens in LabKeel, and an alert is
sent if **A container has an update** is on in Settings → Alerts. You can go ahead, leave it for later, or skip that
version. It also asks when:

- the tag names one exact version (`v3.4.3`), as that may be on purpose
- some of the app's data can't be copied first: folders over 20 GB, ones another app uses too, and whole drives

It won't start without room for the copy, and never tries a version again by itself after it failed.

### Good to know

A tag without a number, such as `latest` or `release`, does move on to a new major version. When an update would do that,
its button asks you first.

- It works for tags that start with a version number: `v3`, `3.4`, `16-alpine`. Years (`2026.12`) don't count.
- Databases (PostgreSQL, MariaDB, Redis and so on) are left out: the app using one chooses the version it works with, and
  a newer one often can't read the old one's files.
- LabKeel asks the registry for the next numbers by name, so an app that skips two numbers in a row, or names its tags
  another way, won't be noticed.
- With a tag such as `latest`, it depends on the image saying what version it is. Not all do.
- The release notes link shows only when the image says its code is on GitHub, GitLab or Codeberg.

## How it works

For each image a container uses, LabKeel asks the image's registry which digest its tag points to now, and
compares that with the digest your container's image was pulled as.

- One `HEAD` request per image (plus a token request where the registry asks for one), and a few more for an image whose
  tag names a version, to look for the next major one. Docker Hub doesn't
  count `HEAD` requests towards its pull limit.
- Requests are anonymous: LabKeel never sends a password or your Docker credentials anywhere.
- At most 4 registries are asked at once, and each answer has 15 seconds.
- Results are kept in `data/labkeel.db`, so they survive restarts.

It runs every 6 hours by default (**Settings → Containers**: every 1, 3, 6, 12 or 24 hours, or off),
and whenever an admin presses **Check for updates**. Viewers see the results but can't start a check.

## What each status means

| Status | Meaning |
|---|---|
| Current | The container runs what the tag points to now. |
| Update | The tag points to a newer image than the container runs. |
| Pinned | The container names an exact digest (`image@sha256:…`), so it never changes by itself. |
| Local | The image was built or loaded on this machine, not pulled, so there's nothing to compare with. |
| Unknown | The registry won't show the image without a login: it's private, or it only exists on this machine. |
| Error | The check failed: the registry was down, the tag was deleted, or it asked LabKeel to slow down. The next check tries again. |

## Registries

Docker Hub, GitHub (`ghcr.io`), LinuxServer (`lscr.io`, which sends requests on to GitHub), Quay, and any
registry that follows the OCI distribution spec and lets anyone read public images. Registries are only
contacted over HTTPS.

Private images aren't checked yet: they'd need LabKeel to hold your registry password, which it doesn't.

## Updating LabKeel itself

**Settings → General** shows the version you're running and checks for a newer one on the same schedule:

- **Installed from source** (`build: .`, as in INSTALL.md): the new commits on the branch your copy follows,
  found with `git fetch`. Git runs as the folder's owner, with their own sign-in, so a private repository works.
- **Installed from an image**: a newer image for the tag you run, checked as above.

**Install update** asks for your password, then hands the update to systemd on the host, because LabKeel can't
replace its own container from inside it. It runs exactly the commands you'd type:

```sh
git pull --ff-only                       # source installs
docker compose up -d --build labkeel
# or, for image installs:
docker compose pull labkeel && docker compose up -d labkeel
```

Progress goes to `data/update.log`, and the script that ran is kept in `data/update.sh`. If anything fails,
the old version keeps running, you get an alert, and Settings shows the output.

### Your docker-compose.yml

Your `docker-compose.yml` is your own copy of `docker-compose.example.yml`, so git leaves it alone: it holds
your settings, folders and password hash. When a new version brings a new setting, only the example gets it.

So once an update has finished, the new LabKeel brings your copy up to date with it:

- **Settings it should list are added**, at their default, which is off. For example, `LABKEEL_ALLOW_APP_INSTALLS=0`,
  with the example's note beside it. A setting you already give anywhere (by its old name, in an `env_file`, in
  another compose file) isn't added again.
- **Old names get their new ones**: `DASH_FILES_WRITE=1` becomes `LABKEEL_ALLOW_FILE_CHANGES=1`.

Nothing else changes: not your values, comments, order or layout. Before saving, Docker Compose reads the new
file, and LabKeel checks that LabKeel's environment comes out exactly as before plus those changes. If it
doesn't, or the file is a link, or you were editing it at the time, the file is left alone and Settings says
why. The old file is kept as `docker-compose.yml.bak`, with the same owner and permissions as before.

None of this changes what LabKeel does, so it doesn't restart for it: the next `docker compose up -d` picks
the file up. If you update by hand, **Settings → General** says when your file is behind and has a **Bring it
up to date** button (admins only, password again, logged).

### What it won't do

It won't update over local edits to LabKeel's files, or a copy with commits of its own: git would refuse,
so Settings says so first. It needs the set-up from INSTALL.md (Docker Compose, `privileged`, `pid: host`) and a
host that runs systemd; otherwise Settings shows the commands to run yourself.

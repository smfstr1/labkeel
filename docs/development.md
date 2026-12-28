# Running LabKeel for development

`dev.sh` runs LabKeel from this folder, so you can change the code and see the result. It has its own name, port
(8788), accounts and settings, all kept in `dev/`, so it can run beside the LabKeel you really use.

Put the code in **a folder of its own**, not the one your real LabKeel runs from. Then, in that folder:

```sh
sh dev.sh           # start it, or restart it with your latest changes
```

It prints the address and a one-time set-up code. Open the address in a **private window**: browsers share sign-ins
between ports, so signing in here would otherwise sign you out of your real LabKeel.

| Command | What it does |
| --- | --- |
| `sh dev.sh` | Starts it, or restarts it with your latest changes. |
| `sh dev.sh logs` | Follows its log. |
| `sh dev.sh stop` | Stops it, keeping its accounts and settings. |
| `sh dev.sh reset` | Deletes everything in `dev/`, to see the set-up page as a new user would. |
| `sh dev.sh python` | Runs it without Docker (below). |

**After a change:** refresh the page for anything in `app/static/`. For Python, run `sh dev.sh` again.

## Which way to run it

| | What it needs | What works |
| --- | --- | --- |
| **`sh dev.sh`** on a Linux machine, such as your server | Docker with Compose. Use `sudo sh dev.sh` if you aren't in the `docker` group. | Everything, with the machine's real readings. |
| **`sh dev.sh python`** | Python 3.13, the version LabKeel is tested on. On Debian and Ubuntu, also the `python3-venv` package. | The pages, settings and sign-in, on that computer only (`https://127.0.0.1:8788`). Not ZFS. Drive health and power need the Docker way. |

On a Mac or Windows, Docker runs inside a virtual machine, so `sh dev.sh` would show that machine's readings rather
than your computer's, and needs host networking turned on in Docker Desktop. LabKeel is made for Linux: neither way
has been tested on a Mac or Windows.

## Before you turn anything on

The development copy sees the **real** drives, containers and pools. Everything that changes them is off. If you turn
one on (on its set-up page, or in `dev/docker-compose.yml`), it acts on the real machine. In particular, adding an
app you already run replaces that app's containers.

Don't use **Install update** (Settings → General) in the development copy: it fetches the code from GitHub.

## Tests

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m pyflakes app tests
```

## Putting it on GitHub by hand

With git, `git add -A` leaves out everything private, because `.gitignore` lists it. **Uploading through GitHub's web
page doesn't read `.gitignore`**, so leave these out yourself:

- `dev/`, `data/`, `config/` and `certs/`: accounts, sign-in keys, settings and certificates
- `docker-compose.yml`, `agent.local.yml` and `.env`: your own set-up
- `agent-data/`: another machine's sign-in token, if you've run the agent from here
- `.venv/`, `__pycache__/` and `.pytest_cache/`: made by Python, and not needed

`docker-compose.dev.yml`, `docker-compose.example.yml`, `.gitignore` and `.dockerignore` do belong there. Files that
start with a dot are hidden in most file managers, so check they went up. The tests include a check for keys,
passwords and personal details, so run them first.

#!/bin/sh
# Runs LabKeel from this folder for working on the code, beside the one you really use (docs/development.md).
#
#   sh dev.sh          start it, or restart it with your latest changes, and say where it is
#   sh dev.sh logs     follow its log
#   sh dev.sh stop     stop it, keeping its accounts and settings
#   sh dev.sh reset    stop it and delete everything it saved, to see the set-up page as a new user would
#   sh dev.sh python   run it without Docker, to work on the pages (no containers, drive health or ZFS)
#
# Everything it makes is in dev/ (and .venv/ for "python"). Neither belongs on GitHub.
set -eu
cd "$(dirname "$0")"

fail() {
	printf '%s\n' "$*" >&2
	exit 1
}
compose() {
	[ -f dev/docker-compose.yml ] || fail "There's no development copy yet. Start one with: sh dev.sh"
	docker compose -f dev/docker-compose.yml "$@"
}
need_docker() {
	docker compose version >/dev/null 2>&1 || fail "This needs Docker with Compose (INSTALL.md, step 1). Without it, try: sh dev.sh python"
	docker info >/dev/null 2>&1 || fail "Docker isn't answering. Is it running, and are you allowed to use it? Try: sudo sh dev.sh"
}
# the folders and files a development copy keeps to itself (any already there are left alone)
make_folder() {
	mkdir -p dev/data dev/config dev/certs dev/browse/files
	[ -f dev/docker-compose.yml ] || cp docker-compose.dev.yml dev/docker-compose.yml
	[ -f dev/config/config.json ] || cp config.example.json dev/config/config.json
	# run with sudo, the files you might edit still belong to you
	[ -z "${SUDO_USER:-}" ] || chown "$SUDO_USER": dev dev/docker-compose.yml dev/config dev/config/config.json dev/browse dev/browse/files
}

case "${1:-start}" in
start)
	need_docker
	make_folder
	echo "Starting the development copy. The first time takes a few minutes."
	compose up -d --build --force-recreate
	# wait until it says where it is, then show that (and the set-up code, until there's an account)
	i=0
	until compose logs --no-log-prefix 2>/dev/null | grep -q "^LabKeel is on"; do
		i=$((i + 1))
		[ $i -lt 120 ] || fail "It didn't say it had started. Its log may say why: sh dev.sh logs"
		sleep 1
	done
	sleep 1
	echo
	compose logs --no-log-prefix | grep -E '^(LabKeel is on|  |=)'
	echo "Open it in a private window: signing in here would otherwise sign you out of your real LabKeel."
	;;
logs)
	compose logs -f --tail 100
	;;
stop)
	compose down
	;;
reset)
	printf "Delete the development copy's accounts, settings and history (dev/)? [y/N] "
	read -r answer || answer=""
	case "$answer" in [Yy]*) ;; *) fail "Nothing deleted." ;; esac
	if [ -f dev/docker-compose.yml ] && command -v docker >/dev/null 2>&1; then compose down; fi
	rm -rf dev || fail "Some files belong to root. Try: sudo sh dev.sh reset"
	echo "Done. sh dev.sh starts it afresh."
	;;
python)
	[ -d .venv ] || python3 -m venv .venv
	.venv/bin/pip install -q -r requirements-dev.txt
	make_folder
	echo "Starting on this machine only. Stop it with Ctrl+C."
	# commands on the machine are off, and it only answers to this machine
	LABKEEL_DATA_DIR=dev/data LABKEEL_CONFIG_FILE=dev/config/config.json LABKEEL_CERTS_DIR=dev/certs \
		LABKEEL_FILES_DIR=dev/browse LABKEEL_HOST_COMMANDS=0 LABKEEL_LISTEN_ADDRESS=127.0.0.1 LABKEEL_PORT=8788 \
		PYTHONDONTWRITEBYTECODE=1 exec .venv/bin/python app/serve.py
	;;
*)
	fail "Use: sh dev.sh [start | logs | stop | reset | python]"
	;;
esac

#!/bin/sh
# Installs LabKeel from this folder and starts it, then says where to finish setting up in a browser.
#
#   git clone https://github.com/smfstr1/labkeel.git && cd labkeel && sudo sh install.sh
#
# It makes your own docker-compose.yml and config/config.json from the examples (any you already have are kept),
# starts LabKeel with Docker Compose, and shows the set-up page's addresses and its one-time code. Everything
# after that happens in the browser. Running it again is safe: it keeps your files and shows where LabKeel is.
set -eu
cd "$(dirname "$0")"

fail() {
	printf '%s\n' "$*" >&2
	exit 1
}

command -v docker >/dev/null 2>&1 || fail "Docker isn't installed. INSTALL.md, step 1, shows how for your system."
docker compose version >/dev/null 2>&1 || fail "Docker Compose isn't installed. INSTALL.md, step 1, shows how."
docker info >/dev/null 2>&1 || fail "Docker isn't answering. Is it running, and are you allowed to use it? Try: sudo sh install.sh"

if [ ! -f docker-compose.yml ]; then
	cp docker-compose.example.yml docker-compose.yml
	echo "Made docker-compose.yml from the example."
	echo
	echo "LabKeel can let you edit its compose files and config.json in the browser (Settings, Configuration"
	echo "files). What else it may do, you choose on its set-up page in a minute."
	printf "Allow editing those files in the browser? [y/N] "
	read -r answer || answer=""
	case "$answer" in
	[Yy]*) sed -i 's/LABKEEL_ALLOW_CONFIG_CHANGES=0/LABKEEL_ALLOW_CONFIG_CHANGES=1/' docker-compose.yml ;;
	esac
fi
mkdir -p config
[ -f config/config.json ] || cp config.example.json config/config.json
# run with sudo, the files it made still belong to whoever ran it, so they can edit them
[ -n "${SUDO_USER:-}" ] && chown "$SUDO_USER": docker-compose.yml config config/config.json

echo "Starting LabKeel. The first time takes a few minutes."
docker compose up -d --build

# wait until it says where it is, then show what it said the last time it started: the address and, until
# there's an account, the set-up code (a container that was already running says nothing new)
logs() { docker compose logs --no-log-prefix --tail 300 labkeel 2>/dev/null; }
i=0
until logs | grep -q "^LabKeel is on"; do
	i=$((i + 1))
	[ $i -lt 120 ] || fail "LabKeel didn't say it had started. Its log may say why: docker compose logs labkeel"
	sleep 1
done
sleep 1
echo
logs | awk '{ line[NR] = $0 } /^LabKeel is on/ { from = NR } END { for (i = from; i <= NR; i++) if (line[i] ~ /^(LabKeel is on|  |=)/) print line[i] }'

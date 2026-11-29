#!/bin/sh
# Installs LabKeel from this folder and starts it, then says where to finish setting up in a browser.
#
#   git clone https://github.com/smfstr1/labkeel.git && cd labkeel && sudo ./install.sh
#
# It makes your own docker-compose.yml and config/config.json from the examples (any you already have are kept),
# starts LabKeel with Docker Compose, and shows the set-up page's addresses and its one-time code. Everything
# after that happens in the browser. Running it again is safe: it just starts LabKeel again.
set -eu
cd "$(dirname "$0")"

fail() {
	printf '%s\n' "$*" >&2
	exit 1
}

command -v docker >/dev/null 2>&1 || fail "Docker isn't installed. INSTALL.md, step 1, shows how for your system."
docker compose version >/dev/null 2>&1 || fail "Docker Compose isn't installed. INSTALL.md, step 1, shows how."
docker info >/dev/null 2>&1 || fail "Docker isn't answering. Is it running, and are you allowed to use it? Try: sudo ./install.sh"

if [ ! -f docker-compose.yml ]; then
	cp docker-compose.example.yml docker-compose.yml
	echo "Made docker-compose.yml from the example."
	echo
	echo "LabKeel starts out only looking. It can also change its own settings and compose files from the"
	echo "browser (Settings, Configuration files), which includes switching on its other powers there."
	printf "Allow that? [y/N] "
	read -r answer || answer=""
	case "$answer" in
	[Yy]*) sed -i 's/LABKEEL_ALLOW_CONFIG_CHANGES=0/LABKEEL_ALLOW_CONFIG_CHANGES=1/' docker-compose.yml ;;
	esac
fi
mkdir -p config
[ -f config/config.json ] || cp config.example.json config/config.json

since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
echo "Starting LabKeel. The first time takes a few minutes."
docker compose up -d --build

# wait for it to say where it is (and, until there's an account, the set-up code)
i=0
while [ $i -lt 120 ]; do
	log=$(docker compose logs --no-log-prefix --since "$since" labkeel 2>/dev/null || true)
	case "$log" in *"LabKeel is on"*) break ;; esac
	i=$((i + 1))
	sleep 1
done
sleep 1
echo
docker compose logs --no-log-prefix --since "$since" labkeel 2>/dev/null | grep -E '^(LabKeel is on|  |=)' ||
	fail "LabKeel didn't say it had started. Its log may say why: docker compose logs labkeel"

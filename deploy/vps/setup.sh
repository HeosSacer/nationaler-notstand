#!/usr/bin/env bash
# Serve the dashboard from this VPS: Caddy with automatic HTTPS, plus a checkout of the repo
# in /srv/notstand that a systemd timer refreshes every 10 minutes.
# Run as root from this folder:  sudo bash setup.sh <domain> [branch]
#   domain  the public name, e.g. 164.37.118.122.sslip.io until a real domain exists
#   branch  the branch to serve (default master); a branch that no longer exists falls back to master
# Safe to run again, e.g. to change the domain or the branch.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "run as root: sudo bash $0 <domain> [branch]" >&2; exit 1; }
domain=${1:?usage: setup.sh <domain> [branch]}
branch=${2:-master}
[[ $domain =~ ^[a-z0-9.-]+$ ]] || { echo "not a domain name: $domain" >&2; exit 1; }
[[ $branch =~ ^[A-Za-z0-9._/-]+$ ]] || { echo "not a branch name: $branch" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q caddy git

id notstand >/dev/null 2>&1 || useradd --system --home-dir /srv/notstand --shell /usr/sbin/nologin notstand
install -d -o notstand -g notstand -m 755 /srv/notstand

install -m 755 "$here/notstand-pull.sh" /usr/local/bin/notstand-pull
install -m 644 "$here/notstand-pull.service" "$here/notstand-pull.timer" /etc/systemd/system/
printf 'NOTSTAND_BRANCH=%s\n' "$branch" > /etc/default/notstand
systemctl daemon-reload
systemctl start notstand-pull.service   # first checkout; stops here if the branch can't be fetched
systemctl enable --now notstand-pull.timer

sed "s/__DOMAIN__/$domain/" "$here/Caddyfile" > /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
systemctl enable caddy
systemctl reload-or-restart caddy

echo "serving https://$domain/ from branch $branch"

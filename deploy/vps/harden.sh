#!/usr/bin/env bash
# Base hardening for the dashboard VPS (Debian 13). Safe to run again.
#   - SSH: key login only, no root login, no X11 forwarding
#   - Firewall (ufw): in only SSH 22 and web 80/443 (443/udp for HTTP/3); out everything
#   - systemd-resolved: LLMNR and mDNS off (LLMNR listened on port 5355 on every interface)
#   - unattended-upgrades: reboot at 04:00 UTC when an installed update needs it
# Run as root: sudo bash harden.sh. Before running it on a remote server, read README.md (rollback timer).
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "run as root: sudo bash $0" >&2; exit 1; }

write() { cat > "$1"; chmod 644 "$1"; }

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q ufw

# sshd keeps the first value it reads; 00- sorts before cloud-init's 50-cloud-init.conf,
# which sets PasswordAuthentication yes.
write /etc/ssh/sshd_config.d/00-notstand.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
X11Forwarding no
EOF
sshd -t
systemctl reload ssh

ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment ssh
ufw allow 80/tcp comment http
ufw allow 443/tcp comment https
ufw allow 443/udp comment http3
ufw --force enable

mkdir -p /etc/systemd/resolved.conf.d
write /etc/systemd/resolved.conf.d/notstand.conf <<'EOF'
[Resolve]
LLMNR=no
MulticastDNS=no
EOF
systemctl restart systemd-resolved

write /etc/apt/apt.conf.d/52notstand-reboot <<'EOF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
EOF

echo "hardened: $(sshd -T | grep -E '^passwordauthentication ') · ufw $(ufw status | head -1)"

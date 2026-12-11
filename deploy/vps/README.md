# Hosting on the VPS

The VPS serves `web/` from a checkout of this repository. It runs no build or fetch of its own: the daily GitHub Action commits fresh data to `master`, and the VPS picks it up within 10 minutes.

| Part | What it does |
|---|---|
| `harden.sh` | SSH key login only; firewall lets in only SSH 22 and web 80/443; LLMNR off; reboot at 04:00 UTC when a security update needs it. |
| `setup.sh <domain> [branch]` | Installs Caddy and git, creates the system user `notstand`, checks out the branch to `/srv/notstand`, starts the refresh timer and Caddy. |
| `notstand-pull.sh` + `.service` + `.timer` | Every 10 minutes: fetch the tip of the branch and switch to it. On a failure the old files stay and Caddy keeps serving them. If the branch is deleted, it serves `master`. |
| `Caddyfile` | HTTPS certificate from Let's Encrypt, compression, security headers, 5-minute cache for `/data/`. |

The server today is a one.com Cloud Server S on Debian 13. Until a domain exists it answers at `https://<ip>.sslip.io/`. SSH accepts keys only; one.com's web console still works with the provider's login password.

## Set up a fresh server

1. Order Debian 13 without Plesk. Log in once and add your SSH key to `~/.ssh/authorized_keys`.
2. Copy this folder over: `scp -r deploy/vps <user>@<ip>:/tmp/vps`.
3. Harden it, with a rollback timer that undoes the SSH and firewall change after 5 minutes unless you stop it:

   ```sh
   sudo systemd-run --on-active=5min --unit=notstand-rollback /bin/sh -c 'rm -f /etc/ssh/sshd_config.d/00-notstand.conf; systemctl reload ssh; ufw disable'
   sudo bash /tmp/vps/harden.sh
   # in a NEW terminal: ssh <user>@<ip> true   (must work with your key)
   sudo systemctl stop notstand-rollback.timer
   ```

4. Serve the site: `sudo bash /tmp/vps/setup.sh <ip>.sslip.io` (or the real domain once its DNS points here).

## Everyday commands

- **What is being served:** `journalctl -u notstand-pull -n 20` and `git -C /srv/notstand log -1`.
- **Refresh now instead of waiting:** `sudo systemctl start notstand-pull`.
- **Serve another branch or domain:** run `setup.sh` again with the new values. It is safe to repeat.
- **Firewall:** `sudo ufw status verbose`.
- **Caddy and certificates:** `journalctl -u caddy -n 50`.

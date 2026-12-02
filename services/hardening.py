"""Security Hardening catalog: one-tap actions that make a fresh VPS safer.

Built on the shared Service Installer framework (same catalog + wizard +
runsheet as the game/self-hosted/mail/site tools), so each action is a
CatalogEntry whose `install_steps` apply a concrete, reversible fix and
whose `status_cmd` verifies it afterwards.

Every command is distro-portable (apt / dnf / yum / apk / pacman) and
SSH-safe: SSH-hardening steps back up sshd_config, validate with
`sshd -t`, and only reload if the test passes — a broken config never
takes effect, so you can't lock yourself out through this tool.

The actions are intentionally individual (not one big "harden everything"
blob) so the user sees exactly what each step does and can pick the ones
that fit their server.
"""
from __future__ import annotations

from services.runner import Step
from services.service_installer import CatalogEntry

# ---------------------------------------------------------------------------
# Command builders (pure; produce shell strings the runsheet streams).
# ---------------------------------------------------------------------------

def pkg_install(packages: list[str]) -> str:
    """Install packages using whichever manager the server has."""
    pkgs = " ".join(packages)
    return (
        "if command -v apt-get >/dev/null 2>&1; then apt-get update -qq && apt-get install -y " + pkgs + "; "
        "elif command -v dnf >/dev/null 2>&1; then dnf install -y " + pkgs + "; "
        "elif command -v yum >/dev/null 2>&1; then yum install -y " + pkgs + "; "
        "elif command -v apk >/dev/null 2>&1; then apk add --no-cache " + pkgs + "; "
        "elif command -v pacman >/dev/null 2>&1; then pacman -S --noconfirm " + pkgs + "; "
        "else echo 'No supported package manager found' && exit 1; fi"
    )


def sshd_set(key: str, value: str) -> str:
    """Idempotently set a directive in /etc/ssh/sshd_config and reload.

    Backs up the file once (cp -n), removes any existing line for `key`
    (commented or not), appends `key value`, validates with `sshd -t`,
    and only reloads if the test passes — so a malformed edit can never
    break the running sshd. Reload tries `ssh` then `sshd` (Debian vs
    RHEL unit name).
    """
    return (
        "cp -n /etc/ssh/sshd_config /etc/ssh/sshd_config.takvps.bak && "
        f"sed -i '/^[#[:space:]]*{key}[[:space:]]/d' /etc/ssh/sshd_config && "
        f"printf '\\n{key} {value}\\n' >> /etc/ssh/sshd_config && "
        "sshd -t && (systemctl reload ssh 2>/dev/null || systemctl reload sshd)"
    )


def sshd_status(key: str, value: str) -> str:
    """Echo `active` if the directive is set, else `inactive` (for parse_status)."""
    return f"grep -qE '^[#[:space:]]*{key}[[:space:]]+{value}\\b' /etc/ssh/sshd_config && echo active || echo inactive"


def _action(entry_id: str, name: str, category: str, *, icon: str,
            description: str, long_description: str,
            steps: list[Step], start_cmd: str, stop_cmd: str, status_cmd: str,
            logs_cmd: str = "", notes: str = "", license: str = "GPLv2+",
            homepage: str = "", tags: list[str] | None = None) -> CatalogEntry:
    return CatalogEntry(
        id=entry_id, name=name, category=category, icon=icon,
        description=description, long_description=long_description,
        ram_mb=64, disk_mb=50, cpu_cores=0.5,
        ports=[], port_notes={},
        homepage=homepage, license=license,
        install_method="apt",
        install_steps=steps,
        start_cmd=start_cmd, stop_cmd=stop_cmd, status_cmd=status_cmd,
        logs_cmd=logs_cmd or "journalctl -n 200 --no-pager",
        config_files=["/etc/ssh/sshd_config.takvps.bak"],
        notes=notes, tags=tags or ["security"],
    )


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

CATALOG: list[CatalogEntry] = [
    _action(
        "fail2ban", "fail2ban (SSH brute-force guard)", "Intrusion detection",
        icon="POLICE",
        description="Install + enable fail2ban with an SSH jail. Bans IPs that fail login too many times.",
        long_description=(
            "fail2ban watches log files (auth.log / journal) for repeated failed SSH logins and "
            "temporarily bans the source IP via the firewall. It is the single most effective "
            "control against SSH brute-force attacks, which are constant on any internet-facing "
            "server. This action installs it, enables the default sshd jail, and starts the "
            "service. Default: 5 failed attempts in 10 minutes → 10 minute ban (tune later)."),
        steps=[
            Step("Install fail2ban", pkg_install(["fail2ban"]), sudo=True),
            Step("Enable + start fail2ban", "systemctl enable --now fail2ban", sudo=True),
            Step("Verify sshd jail is active",
                 "fail2ban-client status sshd 2>/dev/null || fail2ban-client status sshd-aggressive 2>/dev/null || true",
                 sudo=True, ignore_failure=True),
        ],
        start_cmd="systemctl start fail2ban",
        stop_cmd="systemctl stop fail2ban",
        status_cmd="systemctl is-active fail2ban",
        logs_cmd="journalctl -u fail2ban -n 200 --no-pager",
        homepage="https://github.com/fail2ban/fail2ban",
    ),

    _action(
        "ssh-key-only", "SSH: keys only (disable password login)", "SSH",
        icon="KEY",
        description="Disable SSH password authentication so only authorized keys can log in.",
        long_description=(
            "Once you have SSH keys set up (Users & keys), disable password authentication "
            "entirely. This makes brute-force attacks useless — no password, no login. The "
            "action sets PasswordAuthentication no and KbdInteractiveAuthentication no in "
            "sshd_config, validates with sshd -t, and only reloads if the test passes. A backup "
            "of the original config is kept at /etc/ssh/sshd_config.takvps.bak. IMPORTANT: make "
            "sure you can log in with a key BEFORE applying this, or you could lock yourself out."),
        steps=[
            Step("Back up + set PasswordAuthentication no", sshd_set("PasswordAuthentication", "no"), sudo=True),
            Step("Disable keyboard-interactive auth", sshd_set("KbdInteractiveAuthentication", "no"), sudo=True),
        ],
        start_cmd="systemctl reload ssh 2>/dev/null || systemctl reload sshd",
        stop_cmd="echo 'To revert: cp /etc/ssh/sshd_config.takvps.bak /etc/ssh/sshd_config && systemctl reload ssh'",
        status_cmd=sshd_status("PasswordAuthentication", "no"),
        logs_cmd="journalctl -u ssh -n 200 --no-pager 2>/dev/null || journalctl -u sshd -n 200 --no-pager",
        notes="⚠ Apply only after confirming key-based login works. Keep your current session open and test a new key login before closing it.",
        license="SSH (OpenSSH)",
    ),

    _action(
        "disable-root-login", "SSH: disable root login", "SSH",
        icon="PERSON_OFF",
        description="Forbid direct root login over SSH — log in as a normal user and use sudo.",
        long_description=(
            "Direct root SSH login is a liability: an attacker who cracks or steals the root "
            "key gets full control with no audit trail of who. This sets PermitRootLogin no, "
            "forcing admins to log in as their own user and escalate with sudo (which the "
            "Activity tool logs). Validates with sshd -t before reload; original config backed "
            "up. Make sure your non-root user has sudo before applying."),
        steps=[
            Step("Back up + set PermitRootLogin no", sshd_set("PermitRootLogin", "no"), sudo=True),
        ],
        start_cmd="systemctl reload ssh 2>/dev/null || systemctl reload sshd",
        stop_cmd="echo 'To revert: cp /etc/ssh/sshd_config.takvps.bak /etc/ssh/sshd_config && systemctl reload ssh'",
        status_cmd=sshd_status("PermitRootLogin", "no"),
        logs_cmd="journalctl -u ssh -n 200 --no-pager 2>/dev/null || journalctl -u sshd -n 200 --no-pager",
        notes="Ensure a non-root user with sudo exists before disabling root login.",
        license="SSH (OpenSSH)",
    ),

    _action(
        "unattended-upgrades", "Automatic security updates", "Updates",
        icon="SYSTEM_SECURITY_UPDATE_GOOD",
        description="Install + enable unattended-upgrades so security patches apply automatically.",
        long_description=(
            "unattended-upgrades installs Debian/Ubuntu security fixes automatically (configurable "
            "to also do full upgrades). This closes the gap between a vulnerability being announced "
            "and you manually patching — the most common cause of compromises. The action installs "
            "the package and enables the auto-upgrade config. You'll still be prompted for reboots "
            "via the Health tool's 'reboot required' check."),
        steps=[
            Step("Install unattended-upgrades", pkg_install(["unattended-upgrades", "apt-listchanges"]), sudo=True),
            Step("Enable auto-upgrades",
                 "echo 'unattended-upgrades unattended-upgrades/enable_auto_updates boolean true' | "
                 "debconf-set-selections && dpkg-reconfigure -f noninteractive unattended-upgrades",
                 sudo=True, ignore_failure=True),
            Step("Verify the timer is active",
                 "systemctl is-active apt-daily-upgrade.timer || true", sudo=False, ignore_failure=True),
        ],
        start_cmd="systemctl start unattended-upgrades",
        stop_cmd="systemctl stop unattended-upgrades",
        status_cmd="systemctl is-active apt-daily-upgrade.timer 2>/dev/null || echo inactive",
        logs_cmd="journalctl -u unattended-upgrades -n 200 --no-pager",
        homepage="https://wiki.debian.org/UnattendedUpgrades",
        notes="Debian/Ubuntu only. For RHEL family, dnf-automatic is the equivalent (not covered by this action).",
        license="GPLv2+",
    ),

    _action(
        "rkhunter", "rkhunter (rootkit scanner)", "Intrusion detection",
        icon="BUG_REPORT",
        description="Install rkhunter, run an initial scan, and add a daily cron scan.",
        long_description=(
            "rkhunter scans for known rootkits, backdoors and local exploits by checking file "
            "permissions, hidden files, suspicious strings and known-bad binary hashes. This "
            "action installs it, updates its database, runs a first scan (so the file-property "
            "baseline is set), and drops a daily cron job that emails/alerts on anomalies. Not a "
            "substitute for keeping software patched, but a useful tripwire."),
        steps=[
            Step("Install rkhunter", pkg_install(["rkhunter"]), sudo=True),
            Step("Update database", "rkhunter --update --sk 2>/dev/null; rkhunter --propupd --sk", sudo=True, ignore_failure=True),
            Step("Run initial scan", "rkhunter --check --sk --report-warnings-only", sudo=True, ignore_failure=True),
            Step("Add daily cron scan",
                 "echo '0 6 * * * root /usr/bin/rkhunter --check --sk --report-warnings-only --cronjob' >> /etc/crontab",
                 sudo=True),
        ],
        start_cmd="rkhunter --check --sk --report-warnings-only",
        stop_cmd="echo 'rkhunter is on-demand; no service to stop'",
        status_cmd="command -v rkhunter >/dev/null && echo active || echo inactive",
        logs_cmd="cat /var/log/rkhunter.log 2>/dev/null | tail -200 || echo 'no log yet'",
        homepage="https://rkhunter.sourceforge.net/",
    ),

    _action(
        "chkrootkit", "chkrootkit (rootkit scanner)", "Intrusion detection",
        icon="PEST_CONTROL",
        description="Install chkrootkit and run a scan for signs of a compromise.",
        long_description=(
            "chkrootkit is a complementary rootkit scanner that checks for suspicious processes, "
            "promiscuous interfaces, and known LKM/worm signatures. Running it alongside rkhunter "
            "gives broader coverage. This action installs it and runs an initial scan; pair with "
            "a cron job (the rkhunter action adds one) or run it on demand from the instance tile."),
        steps=[
            Step("Install chkrootkit", pkg_install(["chkrootkit"]), sudo=True),
            Step("Run scan", "chkrootkit -q", sudo=True, ignore_failure=True),
        ],
        start_cmd="chkrootkit -q",
        stop_cmd="echo 'chkrootkit is on-demand'",
        status_cmd="command -v chkrootkit >/dev/null && echo active || echo inactive",
        logs_cmd="echo 'chkrootkit prints to stdout — check the install log'",
        homepage="https://www.chkrootkit.org/",
    ),

    _action(
        "ufw-default", "Firewall: default-deny incoming", "Firewall",
        icon="SHIELD",
        description="Set UFW to default-deny incoming + allow outgoing (the safe baseline).",
        long_description=(
            "The safest firewall baseline is 'deny all incoming, allow all outgoing, then open "
            "specific ports (SSH, your web server)'. This action sets that default policy and "
            "re-allows SSH first so you can't lock yourself out. Individual apps open their own "
            "ports through their install plans; this just sets the catch-all default."),
        steps=[
            Step("Re-allow SSH first (safety)", "ufw allow 22/tcp 2>/dev/null || true", sudo=True, ignore_failure=True),
            Step("Default deny incoming / allow outgoing", "ufw default deny incoming && ufw default allow outgoing", sudo=True),
            Step("Enable UFW if not already", "yes | ufw enable", sudo=True),
        ],
        start_cmd="ufw enable",
        stop_cmd="ufw disable",
        status_cmd="ufw status | grep -q 'Status: active' && echo active || echo inactive",
        logs_cmd="echo 'UFW keeps no persistent log; use the Firewall tool'",
        license="GPLv2+",
    ),

    _action(
        "audit-ports", "Audit: listening ports", "Audit (read-only)",
        icon="TRAVEL_EXPLORE",
        description="List every listening TCP/UDP port and the process behind it — spot the unexpected.",
        long_description=(
            "A read-only audit that lists every listening socket with the owning process, so you "
            "can spot services you didn't mean to expose (a dev database bound to 0.0.0.0, a "
            "leftover admin panel). Re-run it from the instance tile any time. Combine with the "
            "Firewall tool to close anything that shouldn't be public."),
        steps=[
            Step("List listening TCP ports + owners", "ss -tlnp 2>/dev/null || netstat -tlnp 2>/dev/null", sudo=True),
            Step("List listening UDP ports + owners", "ss -ulnp 2>/dev/null || netstat -ulnp 2>/dev/null", sudo=True, ignore_failure=True),
        ],
        start_cmd="ss -tlnp 2>/dev/null || netstat -tlnp",
        stop_cmd="echo 'read-only audit'",
        status_cmd="echo active",
        logs_cmd="echo 'audit prints to stdout'",
        license="read-only",
    ),

    _action(
        "audit-sudoers", "Audit: who has sudo + a login shell", "Audit (read-only)",
        icon="MANAGE_SEARCH",
        description="List every user with sudo access and every account that can log in.",
        long_description=(
            "A read-only audit that prints (1) the contents of /etc/sudoers and any drop-in files "
            "in /etc/sudoers.d, and (2) every user whose login shell is /bin/bash or /bin/sh — the "
            "two ways someone can act as root. Review the output for accounts that shouldn't have "
            "elevated rights. Re-run from the instance tile after adding or removing users."),
        steps=[
            Step("Show sudoers config", "cat /etc/sudoers 2>/dev/null; for f in /etc/sudoers.d/*; do echo \"--- $f\"; cat \"$f\"; done 2>/dev/null", sudo=True, ignore_failure=True),
            Step("List users with a login shell", "getent passwd | grep -E '/(bash|sh|zsh)$' | cut -d: -f1,7", sudo=False),
        ],
        start_cmd="getent passwd | grep -E '/(bash|sh|zsh)$'",
        stop_cmd="echo 'read-only audit'",
        status_cmd="echo active",
        logs_cmd="echo 'audit prints to stdout'",
        license="read-only",
    ),
]


def by_id(entry_id: str) -> CatalogEntry | None:
    for e in CATALOG:
        if e.id == entry_id:
            return e
    return None


def categories() -> list[str]:
    """Category labels in display order."""
    order = ["SSH", "Firewall", "Updates", "Intrusion detection", "Audit (read-only)"]
    seen = []
    for c in order:
        if any(e.category == c for e in CATALOG):
            seen.append(c)
    # include any unexpected categories too
    for e in CATALOG:
        if e.category not in seen:
            seen.append(e.category)
    return seen

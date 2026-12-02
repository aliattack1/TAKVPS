"""First-run onboarding: a guided checklist that sequences the existing
standalone tools into a "secure + baseline a fresh VPS" flow.

Not a new mechanism — each step just navigates to an already-shipped tool
(packages, firewall, hardening, users, backups) and the user marks it done.
The value is ordering + discoverability: a new user lands on a 6-step path
instead of a 34-tile grid.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    detail: str
    tool: str          # the tools-hub key to navigate to
    why: str = ""


STEPS: list[Step] = [
    Step("update", "Update all packages",
         "Bring the system current so you're not installing on top of known vulnerabilities.",
         "packages", "Most compromises exploit already-patched bugs."),
    Step("firewall", "Enable the firewall (default deny)",
         "Set UFW to default-deny incoming so only ports you open are reachable.",
         "hardening", "The 'Firewall: default-deny' hardening action does this in one tap."),
    Step("keys", "Add your SSH key",
         "Upload your public key so you can log in without a password.",
         "users", "Required before disabling password login (next step)."),
    Step("ssh-harden", "Disable SSH password login",
         "Switch SSH to keys-only so brute-force attacks are useless.",
         "hardening", "The 'SSH: keys only' action — apply only after step 3."),
    Step("fail2ban", "Install fail2ban",
         "Auto-ban IPs that hammer SSH with failed logins.",
         "hardening", "The most effective control against SSH brute-force."),
    Step("autoupdates", "Enable automatic security updates",
         "Let the server apply security patches on its own.",
         "hardening", "Closes the gap between a CVE and you patching manually."),
    Step("backup", "Take a baseline backup",
         "Snapshot the freshly-secured system off-server so you can always roll back.",
         "backups", "A clean restore point before you install anything else."),
]


def step_ids() -> list[str]:
    return [s.id for s in STEPS]

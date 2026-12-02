"""Tests for the Security Hardening catalog (services/hardening.py)."""
from __future__ import annotations

import pytest

from services.hardening import CATALOG, by_id, categories, pkg_install, sshd_set, sshd_status
from services.runner import Step
from services.service_installer import CatalogEntry


def test_catalog_nonempty_and_unique():
    assert len(CATALOG) >= 8
    ids = [e.id for e in CATALOG]
    assert len(ids) == len(set(ids)), f"duplicate ids: {ids}"


@pytest.mark.parametrize("e", CATALOG)
def test_entry_integrity(e: CatalogEntry):
    assert e.id and e.name
    assert e.description, f"{e.id}: missing short description"
    assert e.long_description and len(e.long_description) > 80, f"{e.id}: long desc too short"
    assert e.ram_mb >= 64 and e.disk_mb >= 50 and e.cpu_cores > 0
    assert e.license, f"{e.id}: license not set"
    assert e.install_steps, f"{e.id}: no install steps"
    assert all(isinstance(s, Step) for s in e.install_steps)
    assert e.start_cmd and e.stop_cmd and e.status_cmd, f"{e.id}: missing lifecycle commands"
    assert e.category, f"{e.id}: no category"


def test_by_id_and_categories():
    e = by_id("fail2ban")
    assert e is not None and e.name == "fail2ban (SSH brute-force guard)"
    assert by_id("nope") is None
    cats = categories()
    assert cats and "SSH" in cats and "Firewall" in cats


def test_pkg_install_covers_multiple_managers():
    cmd = pkg_install(["fail2ban"])
    for mgr in ("apt-get", "dnf", "yum", "apk", "pacman"):
        assert mgr in cmd, f"pkg_install missing {mgr}"
    assert "fail2ban" in cmd


def test_sshd_set_backs_up_validates_and_reloads():
    cmd = sshd_set("PasswordAuthentication", "no")
    assert "cp -n /etc/ssh/sshd_config" in cmd          # one-time backup
    assert "sed -i" in cmd                               # remove old directive
    assert "PasswordAuthentication no" in cmd            # append new
    assert "sshd -t" in cmd                              # validate BEFORE reload
    assert "systemctl reload" in cmd                     # reload only if test passed
    # must reload ssh OR sshd (Debian vs RHEL unit name)
    assert "reload ssh" in cmd and "reload sshd" in cmd


def test_sshd_status_echoes_active_or_inactive():
    cmd = sshd_status("PermitRootLogin", "no")
    assert "grep" in cmd
    assert "echo active" in cmd and "echo inactive" in cmd


def test_ssh_key_only_action_is_ssh_safe():
    """The key-only action must validate sshd -t before reload (no lockout)."""
    e = by_id("ssh-key-only")
    joined = " ".join(s.cmd for s in e.install_steps)
    assert "sshd -t" in joined
    assert "PasswordAuthentication no" in joined


def test_fail2ban_enables_service():
    e = by_id("fail2ban")
    joined = " ".join(s.cmd for s in e.install_steps)
    assert "systemctl enable --now fail2ban" in joined


def test_ufw_default_protects_ssh_first():
    e = by_id("ufw-default")
    steps = e.install_steps
    # The SSH-allow step must come BEFORE the default-deny step.
    ssh_idx = next(i for i, s in enumerate(steps) if "ufw allow 22" in s.cmd)
    deny_idx = next(i for i, s in enumerate(steps) if "default deny incoming" in s.cmd)
    assert ssh_idx < deny_idx


def test_audits_are_read_only():
    """Audit actions must not change server state (no install/enable/sed)."""
    for aid in ("audit-ports", "audit-sudoers"):
        e = by_id(aid)
        joined = " ".join(s.cmd for s in e.install_steps)
        assert "install -y" not in joined
        assert "systemctl enable" not in joined
        assert "sed -i" not in joined

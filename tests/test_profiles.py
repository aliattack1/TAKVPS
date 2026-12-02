"""Tests for the Profiles provisioning tool (services/profiles.py)."""
from __future__ import annotations

import pytest

from services.profiles import (Profile, ProfileEntry, ProfileStore,
                               apply_steps, build_profile)
from services.runner import Step
from services.service_installer import Instance


def _inst(tool="selfhosted", cid="nextcloud", name="my Nextcloud",
          path="/opt/takvps-apps/nextcloud", ports=None):
    return Instance(id="x", catalog_id=cid, tool=tool, name=name,
                    install_path=path, ports=ports or [80], connection_id="c1")


def test_build_profile_snapshots_instances_and_snippets():
    prof = build_profile("web-tier", "prod-1", [_inst()], [{"name": "deploy", "command": "echo hi"}])
    assert prof.name == "web-tier" and prof.server == "prod-1"
    assert len(prof.entries) == 1
    e = prof.entries[0]
    assert e.tool == "selfhosted" and e.catalog_id == "nextcloud"
    assert e.ports == [80] and e.install_path == "/opt/takvps-apps/nextcloud"
    assert len(prof.snippets) == 1 and prof.snippets[0]["command"] == "echo hi"
    assert prof.created_at  # timestamp set


def test_profile_roundtrip_preserves_entries():
    prof = build_profile("p", "s", [_inst(tool="stacks", cid="nextcloud-stack", ports=[8080])])
    d = prof.to_dict()
    back = Profile.from_dict(d)
    assert back.name == "p" and len(back.entries) == 1
    assert back.entries[0].tool == "stacks" and back.entries[0].ports == [8080]


def test_apply_steps_replays_install_steps_with_port_substituted():
    prof = build_profile("p", "s", [_inst(cid="nextcloud", ports=[80])])
    steps = apply_steps(prof)
    assert steps, "no steps produced"
    assert all(isinstance(s, Step) for s in steps)
    # No literal {port} should remain; the captured port (80) is substituted in.
    assert all("{port}" not in s.cmd for s in steps)
    # The nextcloud install plan pulls the image + runs the container.
    joined = " ".join(s.cmd for s in steps)
    assert "docker pull nextcloud" in joined or "nextcloud" in joined


def test_apply_steps_skips_unknown_catalog_id():
    prof = Profile(name="p", entries=[ProfileEntry(tool="selfhosted", catalog_id="does-not-exist",
                                                   name="ghost", install_path="/x")])
    steps = apply_steps(prof)
    assert len(steps) == 1
    assert "Skip" in steps[0].name
    assert steps[0].ignore_failure is True


def test_apply_steps_empty_profile():
    assert apply_steps(Profile(name="empty")) == []


def test_profile_store_roundtrip(tmp_path):
    st = ProfileStore(path=tmp_path / "prof.json")
    assert st.all() == []
    prof = build_profile("web", "s1", [_inst()])
    st.add(prof)
    st2 = ProfileStore(path=tmp_path / "prof.json")
    assert len(st2.all()) == 1
    assert st2.all()[0].entries[0].catalog_id == "nextcloud"
    # unique-name de-dup
    st2.add(build_profile("web", "s2", [_inst()]))
    assert st2.all()[0].name.startswith("web") and len(st2.all()) == 2
    st2.remove(st2.all()[0].name)
    assert len(st2.all()) == 1

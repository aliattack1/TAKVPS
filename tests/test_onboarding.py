"""Tests for the onboarding checklist (services/onboarding.py)."""
from __future__ import annotations

from services.onboarding import STEPS, step_ids

# Tools-hub keys the onboarding navigates to must all exist in the shell.
_VALID_TOOLS = {"packages", "firewall", "hardening", "users", "backups",
                "selfhosted", "game_servers", "mail", "static_sites"}


def test_steps_form_a_secure_baseline_sequence():
    assert len(STEPS) >= 6
    ids = step_ids()
    assert len(ids) == len(set(ids)), "duplicate step ids"
    # The high-value hardening steps are present in a sensible order.
    assert ids.index("update") < ids.index("ssh-harden")
    assert ids.index("keys") < ids.index("ssh-harden")   # keys before disabling passwords


def test_every_step_navigates_to_a_real_tool():
    for st in STEPS:
        assert st.tool in _VALID_TOOLS, f"{st.id}: unknown tool {st.tool}"
        assert st.title and st.detail

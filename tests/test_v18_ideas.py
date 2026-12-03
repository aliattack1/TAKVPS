"""Tests for the v1.8 quick-win slice of next-version-ideas.md:

  - H3 (risk-tiered confirmation visual language):
      theme.risk_tier_style()  — level → (state, icon, label)
      common.risk_badge()      — renders the colored tier pill headlessly
  - H1 + H8 (per-server accent + server tags / saved filters):
      connections.unique_tags()  — distinct tags across profiles
      connections.filter_by_tag() — case-insensitive tag matching
  - H2 (smart empty states):
      common.empty_state() now takes a customizable action_icon + wires
      on_action as a real on_click handler.
"""
from __future__ import annotations

from types import SimpleNamespace

import flet as ft
import unittest

from services.i18n import translate
from ui import theme
from ui.components.common import empty_state, risk_badge, risk_title, status_pill
from ui.pages.connections import filter_by_tag, sort_profiles, unique_tags
from ui.pages.snippets import _badge


# ---------------------------------------------------------------------------
# H3 — risk-tier visual language
# ---------------------------------------------------------------------------
class TestRiskTierStyle(unittest.TestCase):
    def test_each_level_maps_to_a_valid_semantic_state(self):
        """Every classifier tier maps to one of the semantic states the
        status_pill / state_color machinery already knows how to render, so
        risk_badge never crashes on a missing color."""
        for level, expected_state in [
            ("safe", "ok"),
            ("writes", "warning"),
            ("destructive", "error"),
            ("dangerous", "critical"),
        ]:
            state, icon, label = theme.risk_tier_style(level)
            self.assertEqual(state, expected_state, level)
            # The state must be a real STATE_COLORS key.
            self.assertIn(state, theme.STATE_COLORS, level)
            # Icon + label must be non-empty so the badge actually shows the tier.
            self.assertTrue(icon, level)
            self.assertTrue(label, level)

    def test_unknown_level_falls_back_to_writes(self):
        """The risk classifier defaults anything unrecognized to "writes"
        (conservative). The visual mapping must do the same — never paint an
        unknown risk green."""
        state, _icon, _label = theme.risk_tier_style("nonsense")
        self.assertEqual(state, "warning")

    def test_returns_a_three_tuple(self):
        out = theme.risk_tier_style("destructive")
        self.assertIsInstance(out, tuple)
        self.assertEqual(len(out), 3)


class TestRiskBadge(unittest.TestCase):
    def test_builds_for_every_tier_without_a_page(self):
        """risk_badge must render headlessly (no ft.Page) for every tier —
        it's called from gate_risk inside dialog content."""
        for level in ("safe", "writes", "destructive", "dangerous"):
            badge = risk_badge(level, "en")
            # status_pill returns a Container wrapping a Row.
            self.assertIsInstance(badge, ft.Container, level)

    def test_fa_label_differs_from_en(self):
        """The tier label is translated, so a Persian user sees «تغییر وضعیت»
        not "Changes state"."""
        for level in ("safe", "writes", "destructive", "dangerous"):
            _, _, label = theme.risk_tier_style(level)
            self.assertNotEqual(translate(label, "fa"), label, level)

    def test_unknown_level_renders_as_writes(self):
        """An unknown level still renders (as the amber "Changes state" badge),
        never raising — defensive on the safety-critical path."""
        badge = risk_badge("totally-unknown", "en")
        self.assertIsInstance(badge, ft.Container)


# ---------------------------------------------------------------------------
# H1 + H8 — server tags / saved filters
# ---------------------------------------------------------------------------
def _prof(name, tags=None):
    """A minimal stand-in for ConnectionProfile with just the .tags attribute
    the tag helpers read — keeps the pure-logic tests free of the full
    dataclass / vault / store machinery."""
    return SimpleNamespace(name=name, tags=list(tags) if tags else [])


class TestUniqueTags(unittest.TestCase):
    def test_empty_when_no_profiles(self):
        self.assertEqual(unique_tags([]), [])

    def test_empty_when_no_profile_has_tags(self):
        self.assertEqual(unique_tags([_prof("a"), _prof("b")]), [])

    def test_collects_and_sorts_distinct_tags(self):
        profs = [_prof("a", ["prod", "eu"]), _prof("b", ["prod", "staging"])]
        self.assertEqual(unique_tags(profs), ["eu", "prod", "staging"])

    def test_strips_whitespace_and_dedupes(self):
        profs = [_prof("a", [" prod ", "prod", "db"])]
        self.assertEqual(unique_tags(profs), ["db", "prod"])

    def test_profiles_without_tags_attribute_are_skipped(self):
        """A bare object with no .tags (defensive) contributes nothing."""
        profs = [_prof("a", ["x"]), SimpleNamespace(name="b")]
        self.assertEqual(unique_tags(profs), ["x"])


class TestFilterByTag(unittest.TestCase):
    def test_blank_tag_returns_all(self):
        profs = [_prof("a", ["prod"]), _prof("b", ["staging"])]
        self.assertEqual(filter_by_tag(profs, ""), profs)
        self.assertEqual(filter_by_tag(profs, "   "), profs)

    def test_returns_only_matching_profiles(self):
        a, b, c = _prof("a", ["prod"]), _prof("b", ["staging"]), _prof("c", ["prod", "db"])
        self.assertEqual(filter_by_tag([a, b, c], "prod"), [a, c])

    def test_match_is_case_insensitive(self):
        a = _prof("a", ["Prod"])
        self.assertEqual(filter_by_tag([a], "prod"), [a])
        self.assertEqual(filter_by_tag([a], "PROD"), [a])

    def test_no_match_returns_empty(self):
        self.assertEqual(filter_by_tag([_prof("a", ["prod"])], "staging"), [])

    def test_profiles_without_tags_attribute_never_match(self):
        a = _prof("a", ["prod"])
        bare = SimpleNamespace(name="b")  # no .tags
        self.assertEqual(filter_by_tag([a, bare], "prod"), [a])


# ---------------------------------------------------------------------------
# H2 — smart empty states
# ---------------------------------------------------------------------------
class TestEmptyStateAction(unittest.TestCase):
    def test_default_action_icon_is_add(self):
        """Callers that pass only a label still get the 'add' icon — the
        pre-existing default behaviour is preserved."""
        fired = []

        def on_click(_e):
            fired.append(True)

        es = empty_state(ft.Icons.DNS, "No servers yet",
                         action_label="Add server", on_action=on_click)
        # The action button is the last child, wrapped in a Container.
        wrapper = es.content.controls[-1]
        button = wrapper.content
        self.assertIsInstance(button, ft.FilledTonalButton)
        self.assertEqual(button.icon, ft.Icons.ADD)
        # on_action is wired as the real on_click handler — firing the event
        # runs the caller's callback (this is the bug fix: the old signature
        # took 0 args and would have raised TypeError when Flet passed the event).
        button.on_click(_e=object())
        self.assertEqual(fired, [True])

    def test_custom_action_icon(self):
        """A 'clear filter' empty state swaps in FILTER_ALT_OFF instead of ADD."""
        es = empty_state(ft.Icons.FILTER_ALT_OFF, "No match",
                         action_label="Clear filter",
                         on_action=lambda _: None,
                         action_icon=ft.Icons.FILTER_ALT_OFF)
        button = es.content.controls[-1].content
        self.assertEqual(button.icon, ft.Icons.FILTER_ALT_OFF)

    def test_no_action_when_label_omitted(self):
        """Without an action_label there's no button — the empty state is just
        icon + title (+ optional subtitle)."""
        es = empty_state(ft.Icons.DNS, "Nothing here")
        # children = [Icon, Text] — no third (button wrapper) control.
        self.assertEqual(len(es.content.controls), 2)


# ---------------------------------------------------------------------------
# UI/UX follow-up — risk-tiered dialog title + servers sort + unified badge
# ---------------------------------------------------------------------------
class TestRiskTitle(unittest.TestCase):
    def test_no_level_is_plain_weighted_text(self):
        """Non-risk prompts (level falsy) get a plain weighted title — the
        pre-risk-gated look is preserved."""
        t = risk_title("Save file", None)
        self.assertIsInstance(t, ft.Text)
        self.assertEqual(t.value, "Save file")
        self.assertEqual(t.weight, ft.FontWeight.W_600)

    def test_level_builds_icon_plus_text_row(self):
        """A risk-gated title becomes Icon + colored Text so the whole dialog
        header reads as the tier, not just a body badge."""
        t = risk_title("Delete server?", "destructive")
        self.assertIsInstance(t, ft.Row)
        self.assertEqual(len(t.controls), 2)
        self.assertIsInstance(t.controls[0], ft.Icon)
        self.assertIsInstance(t.controls[1], ft.Text)
        self.assertEqual(t.controls[1].value, "Delete server?")

    def test_title_and_icon_color_match_tier_state(self):
        """The title text AND leading icon adopt the tier's semantic color —
        green for safe, deep-red for dangerous — so the header color matches
        the body badge exactly."""
        for level in ("safe", "writes", "destructive", "dangerous"):
            state, _icon, _label = theme.risk_tier_style(level)
            expected = theme.state_color(state)
            t = risk_title("x", level)
            self.assertEqual(t.controls[1].color, expected, level)
            self.assertEqual(t.controls[0].color, expected, level)

    def test_unknown_level_still_renders_as_row(self):
        """An unknown level falls back to 'writes' (amber) — never raises on
        the safety-critical dialog path."""
        self.assertIsInstance(risk_title("x", "mystery"), ft.Row)


class TestSortProfiles(unittest.TestCase):
    def _prof(self, name, lc=0):
        return SimpleNamespace(name=name, last_connected=lc, tags=[])

    def test_name_sort_is_alpha(self):
        ps = [self._prof("zeta"), self._prof("alpha"), self._prof("mid")]
        self.assertEqual([p.name for p in sort_profiles(ps, "name")],
                         ["alpha", "mid", "zeta"])

    def test_recent_sort_newest_first(self):
        ps = [self._prof("old", 1000), self._prof("new", 9999), self._prof("mid", 5000)]
        self.assertEqual([p.name for p in sort_profiles(ps, "recent")],
                         ["new", "mid", "old"])

    def test_status_sort_groups_health_then_recency(self):
        """status: seen<24h first (newest first), then stale (newest first),
        then never-connected — mirrors the tile's status pill tiers."""
        import time
        now = time.time()
        never = self._prof("never", 0)
        stale = self._prof("stale", now - 100_000)   # > 24h ago
        fresh = self._prof("fresh", now - 60)        # < 24h ago
        self.assertEqual([p.name for p in sort_profiles([stale, never, fresh], "status")],
                         ["fresh", "stale", "never"])

    def test_unknown_mode_falls_back_to_name(self):
        ps = [self._prof("z"), self._prof("a")]
        self.assertEqual([p.name for p in sort_profiles(ps, "garbage")], ["a", "z"])

    def test_does_not_mutate_input(self):
        ps = [self._prof("z"), self._prof("a")]
        orig = list(ps)
        sort_profiles(ps, "name")
        self.assertEqual(ps, orig)

    def test_profiles_without_last_connected_do_not_raise(self):
        """A bare profile with no .last_connected is treated as 0 (never)."""
        bare = SimpleNamespace(name="bare", tags=[])
        out = sort_profiles([bare, self._prof("z")], "recent")
        self.assertEqual(len(out), 2)


class TestSnippetsBadgeUnified(unittest.TestCase):
    def test_destructive_and_dangerous_now_differ(self):
        """The bug being fixed: the old _RISK_TO_STATE mapped BOTH destructive
        and dangerous to 'critical' (same color). Now _badge uses
        risk_tier_style, so destructive (error/red) ≠ dangerous (critical/deep-red)."""
        self.assertNotEqual(_badge("destructive").bgcolor, _badge("dangerous").bgcolor)

    def test_destructive_uses_error_not_critical(self):
        """The fix: destructive maps to 'error' (red) per risk_tier_style, NOT
        'critical' (deep-red) as the old local map did — so a destructive
        command is visually distinct from a dangerous one."""
        err_bg = status_pill("DESTRUCTIVE", "error", dot=False).bgcolor
        crit_bg = status_pill("DESTRUCTIVE", "critical", dot=False).bgcolor
        self.assertEqual(_badge("destructive").bgcolor, err_bg)
        self.assertNotEqual(_badge("destructive").bgcolor, crit_bg)

    def test_every_tier_renders_a_container(self):
        for level in ("safe", "writes", "destructive", "dangerous", "unknown"):
            self.assertIsInstance(_badge(level), ft.Container, level)


if __name__ == "__main__":
    unittest.main()

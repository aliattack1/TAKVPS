"""Tests for the command-palette UX layer:

  - services.palette: Item.risk_level, group_of / group_by (section grouping)
  - ui.components.palette.build_items: snippet + recent items carry a
    risk_level (so the palette shows a risk badge), recent commands are
    included (the "repeat last" flow), empty recent cmds are skipped, and the
    risk-legend help entry is present.
  - services.palette.search still ranks the new ``recent`` / ``help`` kinds.
"""
from __future__ import annotations

from types import SimpleNamespace
import unittest

from services.palette import Item, group_by, group_of, search
from services.risk import classify
from ui.components.palette import build_items


def _ctx():
    """A minimal fake context with the surfaces build_items reads — enough to
    exercise the indexing logic without a Flet page or real stores."""
    return SimpleNamespace(
        palette_pages=lambda: [("overview", "Overview"), ("terminal", "Terminal")],
        conns=SimpleNamespace(list=lambda: [
            SimpleNamespace(id="s1", name="prod", target="1.2.3.4")]),
        active=None,
        snippets=SimpleNamespace(list_snippets=lambda cid: [
            SimpleNamespace(id="sn1", name="restart nginx",
                            command="systemctl restart nginx")]),
        activity=SimpleNamespace(recent=lambda n: [
            {"cmd": "ls -la", "name": "prod", "risk": "safe"},
            {"cmd": "", "name": "prod", "risk": "safe"},      # empty — must be skipped
            {"cmd": "rm -rf /tmp/old", "name": "prod", "risk": "destructive"},
        ]),
        index={},
        files_state=SimpleNamespace(cache={}),
    )


class TestItemRiskLevel(unittest.TestCase):
    def test_item_has_risk_level_default_none(self):
        self.assertIsNone(Item("page", "Overview").risk_level)

    def test_item_carries_risk_level(self):
        it = Item("snippet", "rm all", risk_level="destructive")
        self.assertEqual(it.risk_level, "destructive")


class TestGrouping(unittest.TestCase):
    def test_group_of_known_kinds(self):
        self.assertEqual(group_of("page"), "Pages")
        self.assertEqual(group_of("server"), "Servers")
        self.assertEqual(group_of("snippet"), "Commands")
        self.assertEqual(group_of("recent"), "Recent")
        self.assertEqual(group_of("help"), "Help")
        self.assertEqual(group_of("folder"), "Files")

    def test_group_of_unknown_is_other(self):
        self.assertEqual(group_of("mystery"), "Other")

    def test_group_by_preserves_group_order(self):
        items = [Item("page", "A"), Item("server", "B"), Item("page", "C"),
                 Item("recent", "D"), Item("help", "E")]
        g = group_by(items)
        # Groups appear in _GROUP_ORDER (Pages → Servers → Recent → Help),
        # not in first-seen order.
        self.assertEqual([k for k, _ in g], ["Pages", "Servers", "Recent", "Help"])
        # Within a group, input order is preserved.
        self.assertEqual([i.title for i in dict(g)["Pages"]], ["A", "C"])

    def test_group_by_empty(self):
        self.assertEqual(group_by([]), [])


class TestBuildItems(unittest.TestCase):
    def test_help_legend_entry_present(self):
        items = build_items(_ctx())
        help_items = [i for i in items if i.kind == "help"]
        self.assertEqual(len(help_items), 1)
        self.assertEqual(help_items[0].key, "risk")

    def test_snippet_carries_risk_level(self):
        items = build_items(_ctx())
        sn = next(i for i in items if i.kind == "snippet")
        # The classifier grades "systemctl restart nginx" — the palette must
        # carry that level so it can show a risk badge (the safety gap this fixes).
        self.assertEqual(sn.risk_level, classify("systemctl restart nginx").level)

    def test_recent_commands_included_with_risk(self):
        items = build_items(_ctx())
        recent = [i for i in items if i.kind == "recent"]
        # Two non-empty recent cmds; the empty one is skipped.
        self.assertEqual(len(recent), 2)
        by_title = {i.title: i for i in recent}
        self.assertIn("ls -la", by_title)
        self.assertEqual(by_title["ls -la"].risk_level, "safe")
        self.assertEqual(by_title["rm -rf /tmp/old"].risk_level, "destructive")

    def test_recent_skips_empty_commands(self):
        items = build_items(_ctx())
        recent = [i for i in items if i.kind == "recent"]
        # The empty-cmd record must not produce a "…" placeholder entry.
        self.assertFalse(any(i.title == "…" for i in recent))

    def test_pages_and_servers_present(self):
        items = build_items(_ctx())
        self.assertTrue(any(i.kind == "page" and i.key == "overview" for i in items))
        self.assertTrue(any(i.kind == "server" and i.key == "s1" for i in items))

    def test_no_activity_does_not_raise(self):
        """A context whose activity has no recent() (or returns []) must not
        break the palette — recent is a power-user extra, not a requirement."""
        ctx = _ctx()
        ctx.activity = SimpleNamespace(recent=lambda n: [])
        items = build_items(ctx)
        self.assertEqual([i for i in items if i.kind == "recent"], [])
        # help + snippet still present.
        self.assertTrue(any(i.kind == "help" for i in items))

    def test_no_activity_attribute_does_not_raise(self):
        ctx = _ctx()
        del ctx.activity  # build_items guards with getattr
        items = build_items(ctx)
        self.assertEqual([i for i in items if i.kind == "recent"], [])


class TestSearchWithNewKinds(unittest.TestCase):
    def test_search_finds_help_legend(self):
        items = build_items(_ctx())
        # The help title contains "risk" → searching "risk" surfaces it.
        found = search(items, "risk", 30)
        self.assertTrue(any(i.kind == "help" for i in found))

    def test_search_finds_recent_command(self):
        items = build_items(_ctx())
        found = search(items, "rm", 30)
        self.assertTrue(any(i.kind == "recent" and "rm" in i.title for i in found))

    def test_empty_query_returns_all_grouped_friendly(self):
        """Empty query → everything, ordered by kind (pages first). The new
        recent/help kinds take their place in KIND_ORDER after snippet/file."""
        items = build_items(_ctx())
        found = search(items, "", 100)
        kinds = [i.kind for i in found]
        # pages before servers before snippets before recent before help.
        self.assertLess(kinds.index("page"), kinds.index("server"))
        self.assertLess(kinds.index("snippet"), kinds.index("recent"))
        self.assertIn("help", kinds)


if __name__ == "__main__":
    unittest.main()

"""Public timeline search stays within the selected archive's curated window."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from storage.archive_review import load_archive_review
from test_archive_review import write_archive
from ui.spectator_ui import _matching_positions


def render_review():
    import streamlit as st
    from ui.spectator_ui import owner_panel

    owner_panel(st, st.session_state["root"])


class PublicEventFilterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.first = write_archive(self.root, "first")
        self.second = write_archive(self.root, "second")
        with (self.second / "events.jsonl").open("a", encoding="utf-8") as f:
            for i in range(25):
                row = {"seq": i + 80, "event": "public_log",
                       "entry": {"kind": "player", "seat": 4 if i % 2 == 0 else 9,
                                 "text": f"FOx [{i}] ![x](https://example.invalid/pic)",
                                 "phase": "第2天"}}
                f.write(json.dumps(row) + "\n")

    def test_combined_literal_match_keeps_offsets_and_ignores_nonpublic_fields(self):
        events = load_archive_review(self.root, self.second)["events"]
        self.assertEqual(_matching_positions(events, "player", 4, " fox [2] "), [4])
        self.assertEqual(_matching_positions(events, "", 9, "fox [2]"), [])
        self.assertEqual(_matching_positions(events, "votechart", 0, "放逐"), [1])
        self.assertEqual(_matching_positions(events, "votechart", 1, ""), [])
        self.assertEqual(_matching_positions(events, "", 0, "第1天"), [0, 1])
        self.assertEqual(_matching_positions(events, "", 0, "HIDDEN"), [])
        self.assertEqual(_matching_positions(events, "", 0, "私密复盘"), [])
        self.assertEqual(_matching_positions([{"kind": "god", "text": "x"}], "", 0, "x"), [])

    def load(self):
        app = AppTest.from_function(render_review, default_timeout=10)
        app.session_state["root"] = self.root
        app.run()
        app.button(key="load_structured_review").click().run()
        self.assertFalse(app.exception)
        return app

    def test_navigation_context_votes_and_clear_need_no_reread(self):
        app = self.load()
        key = "review_" + app.session_state["structured_review_scope"]
        with patch("ui.spectator_ui.load_archive_review", side_effect=AssertionError("reread")):
            self.assertEqual(sum(t.value.startswith("位置 ") for t in app.text), 10)
            app.selectbox(key=key + "_seat").select(4).run()
            app.text_input(key=key + "_query").set_value("fox").run()
            self.assertTrue(any("匹配 13 条" in c.value for c in app.caption))
            app.button(key=key + "_next").click().run()
            rows = [t.value for t in app.text if t.value.startswith("位置 ")]
            self.assertEqual(len(rows), 5)
            self.assertIn("位置 5 · #82", rows[0])
            self.assertIn("![x]", rows[0])
            self.assertTrue(any("位置 4 · #81" in r for r in rows))
            app.button(key=key + "_prev").click().run()
            self.assertEqual(app.number_input(key=key + "_match").value, 1)
            app.text_input(key=key + "_query").set_value("HIDDEN").run()
            self.assertTrue(any("没有匹配" in i.value for i in app.info))
            self.assertFalse(any(t.value.startswith("位置 ") for t in app.text))
            app.button(key=key + "_clear").click().run()
            self.assertEqual(app.text_input(key=key + "_query").value, "")
            self.assertEqual(app.selectbox(key=key + "_seat").value, 0)
            app.selectbox(key=key + "_kind").select("votechart").run()
            self.assertTrue(any("位置 2 · #3" in t.value and "D1放逐" in t.value for t in app.text))
            self.assertEqual(json.loads(app.json[0].value)["票重合计"], {"3": 2})
            self.assertFalse(app.exception)

    def test_switch_and_reload_do_not_reuse_keyword_or_position(self):
        app = self.load()
        for directory in (self.first, self.first):
            key = "review_" + app.session_state["structured_review_scope"]
            app.text_input(key=key + "_query").set_value("old keyword").run()
            app.selectbox(key="structured_review_archive").select(directory).run()
            app.button(key="load_structured_review").click().run()
            self.assertFalse(app.exception)
            fresh = "review_" + app.session_state["structured_review_scope"]
            self.assertNotEqual(fresh, key)
            self.assertEqual(app.text_input(key=fresh + "_query").value, "")
            self.assertEqual(app.number_input(key=fresh + "_position").value, 2)

"""Offline replay controls over synthetic, audience-specific display records."""
import unittest
from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

from ui.spectator_ui import PHASE_PAGE_SIZE, _player_index


def row(cursor, day, phase):
    return {"cursor": cursor, "day": day, "phase": phase}


def read_rows(rows):
    def read(cursor, *, timeline_from, include_view):
        assert cursor is None and not include_view
        start = timeline_from if timeline_from <= len(rows) else 0
        return {"timeline": rows[start:], "timeline_revision": len(rows)}
    return Mock(side_effect=read)


def run_player():
    import streamlit as st
    from ui.spectator_ui import render_player

    def read(cursor, *, timeline_from, include_view):
        if st.session_state.get("denied"):
            raise PermissionError
        rows = st.session_state.rows
        start = timeline_from if timeline_from <= len(rows) else 0
        packet = {"timeline": rows[start:], "timeline_revision": len(rows), "issue": ""}
        if include_view:
            item = next(r for r in rows if r["cursor"] == cursor) if cursor else rows[-1]
            packet["view"] = dict(item, view="public", players={}, public_log=[], skill_states={},
                                  war_board=None, reasoning_log={}, winner=item.get("winner"))
        return packet

    try:
        render_player(st, read, "test")
    except PermissionError:
        st.error("权限已失效")


class ReplayNavigationTests(unittest.TestCase):
    def test_incremental_runs_and_no_historical_view_reads(self):
        rows = [row(str(i), 1, "第1天") for i in range(1000)]
        read, ss = read_rows(rows), {}
        index = _player_index(ss, "a", read)
        self.assertEqual(index.starts, [0])
        rows.extend([row("b", 1, "第1天"), row("c", 2, "第2夜"), row("d", 1, "第1天")])
        self.assertIs(_player_index(ss, "a", read), index)
        self.assertEqual(read.call_args.kwargs["timeline_from"], 999)
        self.assertEqual(index.starts, [0, 1001, 1002])
        self.assertEqual(index.cursors[1001], "c")
        self.assertIs(_player_index(ss, "a", read), index)
        self.assertEqual(read.call_args.kwargs["timeline_from"], 1002)
        self.assertEqual(read.call_count, 3)

    def test_replacement_shrink_empty_and_audience_switch(self):
        ss = {}
        for generation, (key, count) in enumerate([("public", 4), ("public", 4), ("public", 3),
                                                   ("public", 0), ("seat", 2)]):
            before = ss.get("_replay_index")
            rows = [row(f"{generation}-{i}", i, f"第{i}天") for i in range(count)]
            index = _player_index(ss, key, read_rows(rows))
            self.assertIsNot(before, index)
            self.assertEqual(index.cursors, [r["cursor"] for r in rows])
            self.assertFalse(ss[key + "_playing"])
            self.assertIsNone(ss[key + "_cursor"])
            ss[key + "_playing"] = True
            ss[key + "_cursor"] = "stale"

    def player(self, rows):
        app = AppTest.from_function(run_player, default_timeout=10)
        app.session_state["rows"] = rows
        app.run()
        self.assertFalse(app.exception)
        return app

    def test_phase_jump_pauses_and_does_not_mix_in_future_result(self):
        rows = [row("a", 0, "准备中"), row("b", 1, "第1夜"), row("c", 1, "第1夜"),
                row("d", 1, "第1天"), dict(row("e", 1, "游戏结束"), winner="未来胜者")]
        app = self.player(rows)
        self.assertEqual(len(app.selectbox[0].options), 4)
        self.assertNotIn("游戏结束", str(app.selectbox[0].options))
        app.button(key="test_play").click().run()
        self.assertTrue(app.session_state["test_playing"])
        app.selectbox[0].select(1).run()
        next(b for b in app.button if b.label == "跳到阶段起点").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["test_cursor"], "b")
        self.assertFalse(app.session_state["test_playing"])
        self.assertFalse(any("未来胜者" in t.value for t in app.text))
        app.number_input(key="test_jump_position").set_value(4)
        app.button(key="test_jump_button").click().run()
        self.assertEqual(app.session_state["test_cursor"], "d")
        app.button(key="test_live").click().run()
        self.assertIsNone(app.session_state["test_cursor"])
        app.session_state["denied"] = True
        app.run()
        self.assertFalse(app.selectbox)
        self.assertNotIn("_replay_index", app.session_state)
        self.assertFalse(app.text)

    def test_options_are_paged_and_labels_never_copy_untrusted_strings(self):
        rows = [row(str(i), i, "SECRET ![x](https://example.invalid)" * 100) for i in range(43)]
        app = self.player(rows)
        self.assertEqual(len(app.selectbox[0].options), PHASE_PAGE_SIZE)
        self.assertNotIn("SECRET", str(app.selectbox[0].options))
        app.number_input[0].set_value(2).run()
        self.assertEqual(len(app.selectbox[0].options), 3)
        next(b for b in app.button if b.label == "跳到阶段起点").click().run()
        self.assertEqual(app.session_state["test_cursor"], str(PHASE_PAGE_SIZE))

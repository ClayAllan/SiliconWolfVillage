"""Offline examples for the shared lobby, player and spectator vote/recap views."""
import json
import unittest

from service.live_feed import project_events
from storage.archive_review import _public_event
from storage.immutable_log import freeze_log_row
from ui.moon_recap import recap_html, vote_chart
from ui.ui_preview import preview_engine


class VoteChartTests(unittest.TestCase):
    def test_weighted_round_is_stable_after_save_and_does_not_invent_winners(self):
        row = {"kind": "votechart", "title": "第1天 · 放逐投票票型",
               "totals": {3: 1, 7: 2.5}, "sheriff": 2, "winner": 7,
               "votes": {1: 7, 2: 7, 4: 3, 6: 0}, "decision_sources": {6: "human"}}
        output = vote_chart(freeze_log_row(row))
        self.assertEqual(output, vote_chart(json.loads(json.dumps(row))))
        self.assertIn("7号被放逐", output)
        self.assertIn("2.5 票", output)
        self.assertIn("width:40.0%", output)
        self.assertIn("1号、2号（警长）", output)
        self.assertIn("主动弃票：6号", output)
        self.assertIn("当选警长", vote_chart({**row, "title": "警长PK票型"}))
        tied = vote_chart({**row, "winner": None, "totals": {3: 2.5, 7: 2.5}})
        self.assertIn("平票", tied)
        self.assertNotIn("被放逐", tied)
        missing = vote_chart({"votes": {1: 3}, "totals": {}})
        self.assertIn("票重未记录", missing)
        self.assertNotIn("3号胜出", missing)

    def test_zero_votes_preserve_live_and_curated_archive_reasons(self):
        row = {"kind": "votechart", "totals": {}, "votes": {seat: 0 for seat in range(1, 7)},
               "decision_sources": {1: "technical_fallback", 2: "human", 3: "model",
                                    4: "manual_skip", 5: "invalid_target", 6: "PRIVATE"}}
        for event in (row, _public_event(json.loads(json.dumps(row)))):
            output = vote_chart(event)
            for expected in ("1号（技术失票）", "不代表主动弃票", "主动弃票：2号、3号",
                             "4号（人工跳过）", "5号（无效目标）", "来源未标注）：6号"):
                self.assertIn(expected, output)
            self.assertNotIn("PRIVATE", output)

    def test_malformed_archives_cannot_supply_css_or_arbitrary_reasons(self):
        chart = vote_chart({"title": '<img src=x onerror="bad">',
                            "totals": {"1": "NaN", "2": float("inf"), "3": 10**500,
                                       "4": [], "99": 2, "5": "10%;position:absolute"},
                            "votes": {1: 0, "12": "0", 5: False, 7: [], None: 7, 99: 1},
                            "decision_sources": {1: ["model"]}, "zero_votes": {"12": "<script>"},
                            "winner": "nan", "sheriff": {"seat": 3}})
        for value in ("<img", "<script", "99号", "position:absolute", "width:", "5号"):
            self.assertNotIn(value, chart)
        self.assertIn("&lt;img", chart)
        self.assertIn("来源未标注）：1号、12号", chart)
        for malformed in (None, [], {"votes": 3, "totals": "bad", "title": {}, "winner": True}):
            self.assertIn("本轮无有效票", vote_chart(malformed))


class RecapTests(unittest.TestCase):
    def test_only_current_public_rows_are_used_in_source_order(self):
        rows, _ = project_events([
            {"kind": "god", "phase": "第1夜", "text": "PRIVATE_NIGHT"},
            {"kind": "judge", "phase": "第1天", "text": "昨夜倒下的是：4号。"},
            {"kind": "player", "phase": "第1天", "seat": 3, "text": "我想听 2 号解释。",
             "role": "PRIVATE_ROLE", "reasoning": "PRIVATE_THOUGHT"},
            {"kind": "judge", "phase": "第1天", "text": "警长 3号 归票：建议大家投 2号。"},
            {"kind": "votechart", "phase": "第1天", "title": "第1天 · 放逐投票",
             "totals": {"2": 1.5}, "votes": {"3": 2}, "winner": 2},
            {"kind": "win", "phase": "游戏结束", "text": "所有狼人被处决。"},
            {"kind": "judge", "game_id": "other", "text": "PRIVATE_FOREIGN"},
        ], "game", "好人")
        output = recap_html(rows, "好人")
        self.assertNotIn("PRIVATE", output)
        self.assertNotIn("第1夜", output)
        self.assertIn("好人阵营获胜", output)
        self.assertIn("1 轮投票 · 1 次发言", output)
        positions = [output.index(item) for item in
                     ("昨夜倒下", "我想听", "归票", "2号被放逐", "所有狼人被处决")]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(output.count("<summary>第1天</summary>"), 1)
        self.assertIn("3号建议投 2号", output)
        self.assertIn("1 人投给 2号", output)
        self.assertEqual(recap_html(rows, None), "")

    def test_recommendation_uses_only_the_judge_in_the_same_phase(self):
        suggestion = "📌 警长 4号 归票：建议大家投 7号。"
        rows = [{"kind": "judge", "phase": "第1天", "text": suggestion},
                {"kind": "player", "phase": "第2天", "seat": 4, "text": suggestion},
                {"kind": "votechart", "phase": "第2天", "title": "放逐投票",
                 "totals": {2: 1.5}, "votes": {4: 2}, "winner": 2}]
        output = recap_html(rows, "好人")
        self.assertNotIn("4号建议投 7号", output)
        self.assertIn("2号被放逐", output)

    def test_role_groups_require_full_authorized_seats_and_published_status(self):
        players = {str(n): {"role": p["role"], "alive": p["alive"]} for n, p in preview_engine().players.items()}
        output = recap_html([], "好人", players=players)
        self.assertIn("狼人 4 → 4", output)
        self.assertIn("平民 4 → 3", output)
        players["2"] = {"role": "未知", "alive": None, "reasoning": "PRIVATE_REASON"}
        public = recap_html([], "好人", players=players)
        self.assertIn("状态未知", public)
        for secret in ("开局 →", "PRIVATE_REASON", "女巫"):
            self.assertNotIn(secret, public)

    def test_escaped_speech_and_metadata(self):
        payload = '<script>bad()</script>\n![x](https://example.org)'
        html = recap_html([None, {"kind": []}, {"kind": "player", "seat": payload,
                           "phase": payload, "text": payload},
                           {"kind": "win", "text": {"secret": "PRIVATE"}}], payload,
                          players={1: {"role": payload, "alive": []}})
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script", html)
        self.assertNotIn("![", html)
        self.assertNotIn("PRIVATE", html)


if __name__ == "__main__":
    unittest.main()

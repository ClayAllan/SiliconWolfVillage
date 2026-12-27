"""Synthetic fixtures for the physical card club. No live accounts or storage."""

import json
import unittest

from engine.club_boards import board_name, roles_for
from service.club_reports import (
    MAX_REPORT_BYTES,
    battle_text,
    parse_report,
    statistics,
    validate_name,
    validate_report,
)


def game(event_id="0123456789abcdef", winner="好人"):
    roles = ["狼人"] * 4 + ["平民"] * 4 + ["预言家", "女巫", "猎人", "守卫"]
    return {
        "schema": 1, "event_id": event_id, "judge": "本轮法官", "board": "预女猎守",
        "players": [{"name": f"玩家{seat}", "role": role} for seat, role in enumerate(roles, 1)],
        "winner": winner, "timeline": ["第 1 夜　守卫守护 03 号。", "第 1 天 · 01 号被放逐。"],
    }


class ClubReportTests(unittest.TestCase):
    def test_exact_registration_name(self):
        for name in ("小狼_2-A", "01号", "a" * 16):
            self.assertEqual(validate_name(name), name)
        for name in ("", " 阿七", "阿七 ", "阿 七", "阿七\n", "\u200b", "群友\u202e",
                     "[图](url)", "<i>", "a" * 17, "👀", None, [], 9):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_name(name)

    def test_parse_round_trip_seat_order_and_copy(self):
        raw = game()
        for encoding in ("utf-8", "utf-8-sig"):
            self.assertEqual(parse_report(json.dumps(raw, ensure_ascii=False).encode(encoding)), raw)
        report = validate_report(raw)
        raw["players"][0]["name"] = "换人"
        raw["timeline"].clear()
        self.assertEqual(report, game())
        text = battle_text(report)
        self.assertIn("好人获胜", text)
        self.assertIn("本轮法官", text)
        self.assertIn("12 号　玩家12 · 守卫", text)
        self.assertLess(text.index("玩家1 · 狼人"), text.index("玩家9 · 预言家"))
        self.assertTrue(text.endswith("\n".join(report["timeline"])))
        self.assertNotIn("对局时间线", battle_text({**report, "timeline": []}))

    def test_json_rejects_ambiguous_documents_and_limits_resources(self):
        raw = json.dumps(game(), ensure_ascii=False)
        for invalid in (
            raw.replace('"schema": 1', '"schema": 1, "schema": 1').encode(),
            raw.replace('"name":', '"name":"假名字", "name":', 1).encode(),
            raw.replace('"schema": 1', '"schema": NaN').encode(),
            raw.encode("utf-16"), raw.encode() + b"{}", b"\xff",
            b"[" * 2000 + b"]" * 2000, b" " * MAX_REPORT_BYTES + raw.encode(), b"", raw, None,
        ):
            with self.assertRaises(ValueError):
                parse_report(invalid)

    def test_exact_schema_and_terminal_result_required(self):
        raw = game()
        for report in (
            [], None, {}, {**raw, "schema": True}, {**raw, "schema": 1.0}, {**raw, "schema": "1"},
            {**raw, "event_id": "A" * 16}, {**raw, "event_id": "1" * 15},
            {**raw, "event_id": "../0123456789abc"}, {**raw, "event_id": []},
            {**raw, "board": "其他板子"}, {**raw, "winner": "情侣"}, {**raw, "winner": None},
            {**raw, "winner": {}}, {**raw, "admin": True}, {**raw, "judge": "玩家1"},
            {**raw, "players": raw["players"][:-1]}, {**raw, "players": {}},
        ):
            with self.assertRaises(ValueError):
                validate_report(report)
        for seat in ({"role": "平民"}, {"role": []}, {"role": "白狼王"}, {"name": "玩家2"},
                     {"secret": "ignored"}, {"name": ["invalid"]}):
            broken = game()
            broken["players"][0].update(seat)
            with self.assertRaises(ValueError):
                battle_text(broken)

    def test_presets_with_and_without_election_have_exact_identity_counts(self):
        reports = []
        for n in range(8, 13):
            for election in (False, True):
                raw = game(f"{n * 2 + election:016x}")
                raw.update(board=board_name(n), election=election, players=[
                    dict(name=f"玩家{i}", role=role) for i, role in enumerate(roles_for(n), 1)
                ])
                self.assertEqual(parse_report(json.dumps(raw).encode()), raw)
                self.assertEqual(validate_report(dict(raw, schema=2, judge=None))["players"], raw["players"])
                self.assertIn(f"{n}人{raw['board']}", battle_text(raw))
                self.assertIn("有警长竞选" if election else "无警长竞选", battle_text(raw))
                reports.append(raw)
                for invalid in (dict(raw, election=1), dict(raw, election=None), dict(raw, election="false"),
                                dict(raw, board="预女猎" if n > 10 else "预女猎守"),
                                dict(raw, players=[dict(p, role="狼人") for p in raw["players"]]),
                                dict(raw, players=[*raw["players"], *raw["players"]])):
                    with self.assertRaises(ValueError):
                        validate_report(invalid)
        self.assertEqual(statistics(reports)["games"], 10)
        self.assertEqual(statistics(reports)["players"]["玩家12"]["games"], 2)

    def test_timeline_size_and_plaintext(self):
        maxed = {**game(), "timeline": ["满" * 120] * 160}
        self.assertEqual(parse_report(json.dumps(maxed).encode()), maxed)
        for invalid in (None, ["x"] * 161, ["x" * 121], "abc", [True], [""], [" "], ["\udfff"],
                        ["换\n行"], ["假\u202e名"], ["<img>"], ["NUL\0"], ["不\u2028换行"]):
            with self.assertRaises(ValueError):
                validate_report({**game(), "timeline": invalid})


class ClubStatsTests(unittest.TestCase):
    def test_no_samples_and_duplicate_games(self):
        self.assertEqual(statistics([]), {"games": 0, "wins": {"好人": 0, "狼人": 0},
                                          "players": {}, "titles": {}})
        with self.assertRaises(ValueError):
            statistics([game(), game(winner="狼人")])
        with self.assertRaises(ValueError):
            statistics([game(), {"schema": 1}])

    def test_sides_roles_judge_rotation_and_sample_sizes(self):
        second = game("2" * 16, "狼人")
        wolf, seer = second["players"][0], second["players"][8]
        wolf["role"], seer["role"] = seer["role"], wolf["role"]
        second["players"][1]["name"], second["judge"] = second["judge"], second["players"][1]["name"]
        third = game("3" * 16, "狼人")
        overview = statistics([game(), second, third])
        self.assertEqual(overview["games"], 3)
        self.assertEqual(overview["wins"], {"狼人": 2, "好人": 1})
        players = overview["players"]
        self.assertEqual(sum(p["games"] for p in players.values()), 36)
        self.assertEqual(sum(p["wins"] for p in players.values()), 16)
        self.assertEqual(sum(p["judged"] for p in players.values()), 3)
        first = players["玩家1"]
        self.assertEqual(first["games"], 3)
        self.assertEqual(first["losses"], 2)
        self.assertEqual(first["win_rate"], 33.3)
        self.assertEqual(first["roles"]["狼人"]["win_rate"], 50.0)
        self.assertEqual(first["roles"]["预言家"]["losses"], 1)
        self.assertEqual(first["sides"]["好人"]["wins"], 0)
        self.assertEqual(players["本轮法官"]["judged"], 2)
        self.assertEqual(players["本轮法官"]["games"], 1)
        self.assertEqual(overview["titles"]["幕后功臣"], ["本轮法官"])
        self.assertEqual(overview["titles"]["狼队劳模"], ["玩家3", "玩家4"])
        self.assertIn("狼队劳模", players["玩家3"]["titles"])

    def test_judge_only_is_unranked_in_game_results(self):
        member = statistics([game()])["players"]["本轮法官"]
        self.assertEqual(member["judged"], 1)
        self.assertEqual(member["games"], 0)
        self.assertEqual(member["roles"], {})
        self.assertIsNone(member["win_rate"])
        self.assertIsNone(member["sides"]["好人"]["win_rate"])
        self.assertEqual(member["titles"], ["幕后功臣"])


if __name__ == "__main__":
    unittest.main()

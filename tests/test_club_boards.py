"""Board identity survives the entire club workflow, including old snapshots."""

import json
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import MECHANICAL, PRESETS, board_name, roles_for, rules_for
from service.club import Club, Identity, empty_club, validate
from service.club_reports import battle_text, parse_report, statistics, validate_report
from service.club_table import judge_seed, table_action, table_view
from storage.club_store import MemoryStore


class ClubBoardTests(TestCase):
    def setUp(self):
        people = [Identity(f"席位{i}", f"fixture-{i}") for i in range(1, 14)]
        self.players, self.judge = people[:12], people[-1]
        self.names = [p.name for p in self.players]
        self.host = self.players[0]
        doc = empty_club()
        doc["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in people}
        self.store = MemoryStore(doc)
        self.club = Club(self.store, "Ab3-Gh7_90M", "XZ1_456-k9E")

    def prepare(self, mode="paper", board=MECHANICAL):
        self.eid = self.club.create(self.host, "2030-01-01 17:00", "合成场", mode=mode, board=board)
        for person in self.players:
            self.club.signup(person, self.eid, "确定参加")
        if mode != "auto":
            self.club.signup(self.judge, self.eid, "担任法官")

    def event(self):
        return self.club.view(self.host)["events"][self.eid]

    def report(self, board=MECHANICAL):
        return dict(schema=1, board=board, event_id=self.eid, judge=self.judge.name, winner="狼人",
                    players=[dict(name=n, role=r) for n, r in zip(self.names, roles_for(12, board))],
                    timeline=["第1天 · 合成记录"])

    def test_presets_are_strict_and_lists_are_independent(self):
        roles = roles_for(12, MECHANICAL)
        self.assertCountEqual(roles, ["狼人"] * 3 + ["机械狼", "通灵师", "猎人", "守卫", "女巫"] + ["平民"] * 4)
        roles.clear()
        self.assertEqual(len(roles_for(12, MECHANICAL)), 12)
        for n in range(8, 13):
            self.assertEqual(roles_for(n), roles_for(n, board_name(n)))
        for n, board in [(8, MECHANICAL), (12.0, MECHANICAL), (8, "预女猎守"), (12, "预女猎"),
                         (12, "未知"), (12, []), (12, False), (12, "")]:
            with self.subTest(size=n, board=board), self.assertRaises(ValueError):
                roles_for(n, board)

    def test_mechanical_presets_and_new_archives_round_trip(self):
        self.assertEqual(len(set(PRESETS)), 15)
        for size, wolves, villagers in [(9, 2, 3), (10, 2, 4), (11, 3, 3), (12, 3, 4)]:
            with self.subTest(size=size):
                self.assertIn((size, MECHANICAL), PRESETS)
                spec = rules_for(size, MECHANICAL)
                self.assertEqual(spec.badge_explosions, 2 if wolves == 3 else 1)
                self.assertEqual(spec.dual_guard, size == 11)
                self.assertFalse(rules_for(size).dual_guard)
                deck = (["狼人"] * wolves + ["机械狼"] + ["平民"] * villagers +
                        ["通灵师", "女巫", "猎人"] + (["守卫"] if size >= 11 else []))
                self.assertCountEqual(spec.roles, deck)
                self.assertEqual("守卫" in spec.night_order, size >= 11)
                eid = self.club.create(self.host, f"2030-01-{size:02d} 17:00", "合成场",
                                       board=MECHANICAL, size=size, election=size >= 10)
                for p in self.players[:size]:
                    self.club.signup(p, eid, "确定参加")
                self.club.signup(self.judge, eid, "担任法官")
                self.club.start(self.judge, eid, self.names[:size])
                report = dict(schema=1, board=MECHANICAL, judge=self.judge.name, event_id=eid,
                              players=[dict(name=n, role=r) for n, r in zip(self.names, deck)],
                              election=size >= 10, winner="好人", timeline=[])
                wrong = dict(report, players=[dict(name=n, role=r) for n, r in
                                              zip(self.names, roles_for(size))])
                with self.assertRaises(ValueError):
                    self.club.finish(self.judge, eid, wrong)
                self.club.finish(self.judge, eid, report)
                self.assertEqual(validate(self.store.read())["reports"][eid], report)
        stats = statistics(list(self.store.read()["reports"].values()))
        self.assertEqual(stats["players"][self.names[10]]["roles"]["守卫"]["games"], 1)

    def test_trial_readers_preserve_legacy_events_and_block_disabled_writes(self):
        from engine.club_boards import READ_PRESETS, TRIAL_BOARDS, WHITE_GRAVE
        from ui.club_personal import personal_games

        self.prepare(board=None)
        before = self.store.read()
        legacy = tuple(p for p in READ_PRESETS if p[1] not in TRIAL_BOARDS)
        for n, board in READ_PRESETS:
            if board not in TRIAL_BOARDS:
                continue
            with self.subTest(n=n, board=board), patch("engine.club_boards.PRESETS", legacy):
                with self.assertRaises(ValueError):
                    self.club.create(self.host, "2030-01-01 17:00", "合成场", size=n, board=board)
                with self.assertRaises(ValueError):
                    self.club.configure(self.host, self.eid, n, True, previous=self.event(), board=board)
                self.assertEqual(self.store.read(), before)
                saved = self.store.read()
                saved["events"][self.eid].update(size=n, board=board, election=True)
                restored = Club(MemoryStore(validate(saved)), self.club.group, "XZ1_456-k9E")
                with self.assertRaises(ValueError):
                    restored.start(self.judge, self.eid, self.names[:n])
                self.assertEqual(restored.store.read(), saved)
        report = self.report(WHITE_GRAVE)
        for player in report["players"]:
            account = player["name"]
            wins = int(player["role"] in ("狼人", "白狼王"))
            self.assertEqual(statistics([report])["players"][account]["wins"], wins)
            display = dict(reports={self.eid: report}, events=before["events"])
            self.assertEqual(personal_games(display, account)[0][-1], "胜" if wins else "负")

    def test_legacy_event_round_trip_and_strict_read(self):
        self.prepare(board=None)
        original = self.store.read()
        self.assertFalse({"board", "size", "election"} & self.event().keys())
        self.club.configure(self.host, self.eid, 12, True, previous=self.event(), board=MECHANICAL)
        event = self.event()
        self.assertEqual(event["board"], MECHANICAL)
        with self.assertRaises(ValueError):
            self.club.configure(self.host, self.eid, 8, True, previous=event)
        for invalid in [None, 1, {}, "未知", "预女猎守", ""]:
            doc = self.store.read()
            doc["events"][self.eid]["board"] = invalid
            with self.assertRaises(ValueError):
                validate(doc)
        self.club.configure(self.host, self.eid, 12, True, previous=event, board=None)
        self.assertEqual(self.store.read(), original)
        with self.assertRaises(ValueError):
            self.club.start(self.judge, self.eid, self.names, previous=event)
        with self.assertRaises(ValueError):
            self.club.start(self.judge, self.eid, self.names, board=MECHANICAL)
        self.club.start(self.judge, self.eid, self.names, previous=self.event(), board=MECHANICAL)
        self.assertEqual(self.event()["board"], MECHANICAL)

    def test_paper_rejects_another_valid_twelve_seat_board_in_both_directions(self):
        self.prepare()
        self.club.start(self.judge, self.eid, self.names)
        wrong = self.report(board_name(12))
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.eid, wrong)
        record = self.report()
        self.club.finish(self.judge, self.eid, parse_report(json.dumps(record).encode()))
        self.assertEqual(self.club.view(self.host)["reports"][self.eid], record)
        old = self.store.read()
        del old["events"][self.eid]["board"]
        with self.assertRaises(ValueError):
            validate(old)
        old["reports"][self.eid] = wrong
        self.assertEqual(validate(old), old)

    def test_role_counts_and_original_camp_in_statistics(self):
        self.prepare()
        record = self.report()
        for role in ("狼人", "预言家", "平民"):
            altered = self.report()
            next(p for p in altered["players"] if p["role"] == "机械狼")["role"] = role
            with self.assertRaises(ValueError):
                validate_report(altered)
        self.assertIn(MECHANICAL, battle_text(record))
        stats = statistics([record])
        for p in record["players"]:
            member = stats["players"][p["name"]]
            won = p["role"] in ("狼人", "机械狼")
            self.assertEqual(member["sides"]["狼人"]["games"], int(won))
            self.assertEqual(member["roles"][p["role"]]["wins"], int(won))
            self.assertEqual(p["name"] in stats["titles"]["狼队劳模"], won)

    def deal(self, mode):
        self.prepare(mode)
        rid = self.club.start(self.host if mode == "auto" else self.judge, self.eid, self.names)

        def act(p, action, value=None):
            view = table_view(self.club, p, self.eid, rid)
            self.assertEqual(view["board"], MECHANICAL)
            table_action(self.club, p, self.eid, rid, view["token"], action, value)

        with patch("service.club_table.secrets.SystemRandom.shuffle", return_value=None):
            for seat, p in enumerate(self.players, 1):
                act(p, "seat", seat)
                act(p, "ready")
        for p in self.players:
            act(p, "read")
        return rid

    def test_digital_seed_and_report_require_the_exact_deal(self):
        rid = self.deal("digital")
        seed = judge_seed(self.club, self.judge, self.eid, rid)
        self.assertEqual(seed["board"], MECHANICAL)
        self.assertEqual(seed["roles"], roles_for(12, MECHANICAL))
        wrong = self.report(board_name(12))
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.eid, wrong, round_id=rid)
        self.club.finish(self.judge, self.eid, self.report(), round_id=rid)
        self.assertEqual(self.event()["status"], "已归档")

    def test_automatic_archive_and_reconnect_keep_public_board_and_original_deck(self):
        rid = self.deal("auto")
        table = self.club.tables.tables[self.eid]
        self.assertFalse(table.matches(dict(self.event(), board=None)))
        self.assertEqual(table.game.view(None, table.time())["phase"], "closing")
        table.game._remove([s for s, p in table.game._game.players.items() if p["role"] == "平民"])
        self.assertTrue(table.game._end_if_won(table.time()))
        self.assertTrue(table_view(self.club, self.host, self.eid, rid)["archived"])
        reconnect = table_view(self.club, self.players[1], self.eid, rid)
        self.assertEqual(reconnect["board"], MECHANICAL)
        self.assertIsNone(reconnect["role"])
        record = self.club.view(self.host)["reports"][self.eid]
        self.assertEqual((record["schema"], record["board"], record["winner"]), (2, MECHANICAL, "狼人"))
        self.assertEqual(record["players"], self.report()["players"])

"""Synthetic gathering views, persisted seat order and strict demo isolation."""

from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import MECHANICAL, board_name, roles_for
from service.club_table import table_view
from ui import club_seating, club_series, club_ui


class _Session(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class ClubSeriesUITest(TestCase):
    def test_seating_keeps_numbers_and_never_adds_unconfirmed_names(self):
        event = dict(queue=list("ABCDEFGH"), maybe=["I"])
        self.assertEqual(club_seating.seats_for(event, 9), list("ABCDEFGH") + [None])
        event["proposed"] = [None, "B", "C", "D", "E", "F", "G", "H", "I"]
        self.assertEqual(club_seating.seats_for(event, 8), list("IBCDEFGH"))
        self.assertEqual(club_seating.seats_for(event, 9), list("ABCDEFGHI"))
        event["queue"].remove("B")
        self.assertEqual(club_seating.seats_for(event, 9), ["A", None] + list("CDEFGHI"))
        self.assertEqual(event["proposed"][1], "B")
        self.assertEqual(club_series.breaks({"reports": {}}), set())

    @staticmethod
    def archive_paper():
        club, people, gid = club_ui._demo("paper", 9)
        judge = people["法官"]
        roster = club.view(judge)["events"][gid]["queue"]
        attempt = club.start(judge, gid, roster)
        report = dict(schema=1, event_id=gid, attempt_id=attempt, judge=judge.name,
                      board=board_name(9), winner="狼人", timeline=["好人出局，狼人获胜。"],
                      players=[dict(name=n, role=r) for n, r in zip(roster, roles_for(9))])
        club.finish(judge, gid, report, attempt_id=attempt)
        return club, people, gid

    def test_open_break_is_replaced_by_new_game_then_closed(self):
        club, people, gid = self.archive_paper()
        host = people["群主"]
        data = club.view(host)
        self.assertEqual(club_series.breaks(data), {gid})
        self.assertEqual(club_series.number(data, gid), 1)
        club.participate(people["青禾"], gid, "本局休息", previous=club_series.gathering(data, gid))
        club.participate(people["玩家"], gid, "申请加入", previous=club.view(host)["gatherings"][gid])
        new = club.next_game(host, gid, previous=club.view(host)["gatherings"][gid])
        data = club.view(host)
        self.assertFalse(club_series.breaks(data))
        self.assertEqual(club_series.number(data, new), 2)
        self.assertEqual(club_seating.seats_for(data["events"][new], 9)[0], people["玩家"].name)
        club.end_gathering(host, new, previous=club_series.gathering(data, new), event_snapshot=data["events"][new])
        data = club.view(host)
        self.assertFalse(club_series.breaks(data))
        self.assertIn(gid, data["reports"])
        self.assertNotIn(new, data["reports"])
        self.assertEqual(club.report(host, gid)["winner"], "狼人")

    def test_demo_continuation_resets_state_and_requires_new_deal(self):
        for mode in ("digital", "auto"):
            with self.subTest(mode=mode):
                club, actors, gid = self.archive_paper()
                host = actors["群主"]
                new = club.next_game(host, gid, previous=club.view(host)["gatherings"][gid])

                def event():
                    return club.view(host)["events"][new]

                club.change_mode(host, new, mode, previous=event())
                club.configure(host, new, 9, False, board=MECHANICAL, previous=event())
                roster = club_seating.seats_for(event(), 9)[::-1]
                club.arrange(host, new, roster, previous=event())
                rid = club.start(host if mode == "auto" else actors["法官"], new, roster, previous=event())
                first = actors["全员"][roster[0]]
                state = _Session(club_active_example="paper", club_examples={"paper": (club, actors, gid)},
                                 club_hosting=gid, club_result=(gid, "old", {}), club_demo_actor=first)
                with patch.object(club_ui.st, "session_state", state):
                    club_ui._seat_example(club, new)
                    view = table_view(club, first, new, rid)
                    self.assertEqual(view["ready"], [])
                    self.assertIsNone(view["role"])
                    club_series._switch_game(new, gid)
                    self.assertNotIn("club_result", state)
                    self.assertNotIn("club_hosting", state)
                    self.assertNotIn("club_demo_actor", state)
                    self.assertEqual(state.club_last_recap, gid)
                    self.assertEqual(state.club_last_meet, new)
                    club_ui._seat_example(club, new)
                view = table_view(club, first, new, rid)
                self.assertEqual(view["seats"], roster)
                self.assertEqual([p.name for p in actors["席位"]], roster)
                self.assertEqual(view["read"], list(range(2, 10)))
                self.assertEqual(view["board"], MECHANICAL)
                self.assertEqual(club.report(host, gid)["board"], board_name(9))

    def test_parse_timeline_groups_days_votes_and_pks_without_fabricating_data(self):
        minimal = club_series.parse_timeline(["好人出局，狼人获胜。"])
        self.assertEqual(minimal["days"], [])
        self.assertEqual(minimal["unscoped"], ["好人出局，狼人获胜。"])
        self.assertEqual(minimal["votes"], [])
        self.assertEqual(minimal["pks"], [])

        empty = club_series.parse_timeline([])
        self.assertEqual(empty, {"days": [], "unscoped": [], "votes": [], "pks": []})

        detailed = club_series.parse_timeline([
            "第1夜 · 狼队落刀 03 号。",
            "第1天 · 警长投票 · 01→02，04→05。",
            "第1天 · 02号、05号平票，进入 PK。",
            "第1天 · 警长 PK 投票 · 01→02。",
            "第1天 · 昨夜出局的是 03 号。",
            "第2天 · 放逐投票 · 01→06。",
            "第2天 · 06号被放逐。",
        ])
        self.assertEqual([d["day"] for d in detailed["days"]], [1, 2])
        self.assertEqual(len(detailed["days"][0]["entries"]), 5)
        self.assertEqual(len(detailed["days"][1]["entries"]), 2)
        self.assertEqual(detailed["unscoped"], [])
        self.assertEqual(len(detailed["votes"]), 5)
        self.assertEqual(len(detailed["pks"]), 2)

    def test_evening_overview_respects_recorded_timeline_and_mine_filter(self):
        club, people, gid = self.archive_paper()
        host = people["群主"]
        data = club.view(host)
        series = club_series.gathering(data, gid)
        rows = club_series.evening_overview(data, series)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["gid"], gid)
        self.assertEqual(rows[0]["number"], 1)
        self.assertEqual(rows[0]["vote_count"], 0)
        self.assertEqual(rows[0]["pk_count"], 0)
        self.assertIn("无票型/PK", rows[0]["note"])
        self.assertEqual(club_series.evening_overview(data, series, mine=set()), [])

        # V2 compact projections set timeline=[] to avoid extra storage reads:
        # never misreport unloaded timelines as result-only until full report is loaded.
        compact_data = {
            **data,
            "reports": {gid: {**data["reports"][gid], "timeline": []}},
        }
        unloaded = club_series.evening_overview(compact_data, series)
        self.assertFalse(unloaded[0]["timeline_loaded"])
        self.assertIsNone(unloaded[0]["day_count"])
        self.assertIsNone(unloaded[0]["vote_count"])
        self.assertIsNone(unloaded[0]["pk_count"])
        self.assertEqual(unloaded[0]["note"], "选中本局后读取详情")

        loaded_full = {
            gid: {
                **data["reports"][gid],
                "timeline": ["第1天 · 放逐投票 · 01→02。", "第1天 · 02号、03号平票，进入 PK。"],
            }
        }
        loaded_rows = club_series.evening_overview(compact_data, series, loaded_reports=loaded_full)
        self.assertTrue(loaded_rows[0]["timeline_loaded"])
        self.assertEqual(loaded_rows[0]["day_count"], 1)
        self.assertEqual(loaded_rows[0]["vote_count"], 2)
        self.assertEqual(loaded_rows[0]["pk_count"], 1)
        self.assertIn("1 天", loaded_rows[0]["note"])

        loaded_empty = {gid: {**data["reports"][gid], "timeline": []}}
        empty_rows = club_series.evening_overview(compact_data, series, loaded_reports=loaded_empty)
        self.assertTrue(empty_rows[0]["timeline_loaded"])
        self.assertEqual(empty_rows[0]["entry_count"], 0)
        self.assertEqual(empty_rows[0]["note"], "仅记录终局结果")

    def test_render_timeline_switches_between_days_votes_and_pk(self):
        from streamlit.testing.v1 import AppTest

        script = """
from ui import club_series
club_series.render_timeline([
    "第1天 · 警长投票 · 01→02。",
    "第1天 · 02号、05号平票，进入 PK。",
    "第1天 · 昨夜是平安夜。",
    "第2天 · 放逐投票 · 01→06。",
], scope="test_recap")
"""
        app = AppTest.from_string(script).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.expander), 2)
        self.assertIn("第 1 天", app.expander[0].label)
        self.assertIn("第 2 天", app.expander[1].label)
        self.assertEqual(len(app.radio), 1)
        options = app.radio[0].options
        self.assertEqual(options[0], "按天折叠")
        vote_opt = next(o for o in options if o.startswith("仅看投票"))
        pk_opt = next(o for o in options if o.startswith("仅看 PK"))

        app.radio[0].set_value(vote_opt).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.expander), 0)

        app.radio[0].set_value(pk_opt).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.expander), 0)

    def test_render_timeline_empty_and_minimal_never_invent_votes(self):
        from streamlit.testing.v1 import AppTest

        app_empty = AppTest.from_string("from ui import club_series\nclub_series.render_timeline([], scope='e')").run()
        self.assertFalse(app_empty.exception)
        self.assertFalse(app_empty.radio)
        self.assertTrue(any("仅记录终局结果" in c.value for c in app_empty.caption))

        app_min = AppTest.from_string(
            "from ui import club_series\nclub_series.render_timeline(['好人出局，狼人获胜。'], scope='m')"
        ).run()
        self.assertFalse(app_min.exception)
        self.assertFalse(app_min.radio)
        self.assertTrue(any("未记录投票或 PK" in c.value for c in app_min.caption))

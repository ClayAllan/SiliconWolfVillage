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

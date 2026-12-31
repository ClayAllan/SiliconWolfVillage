"""Deterministic club games with an injected clock and no network."""

import copy
import unittest
from random import Random
from unittest.mock import patch

from engine.club_boards import roles_for
from engine.club_referee import Referee


BOARD = ["狼人"] * 4 + ["平民"] * 4 + ["预言家", "女巫", "猎人", "守卫"]
SEATS = list(range(1, 13))


class RefereeTests(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.r = Referee(BOARD, self.now)
        self.r._game.rng.seed(42)

    def view(self, seat=None):
        return self.r.view(seat, self.now)

    def actors(self, action):
        return [s for s in self.r._seats if any(b["action"] == action for b in self.view(s)["actions"])]

    def act(self, seat, action, value=None):
        self.r.act(seat, action, value, self.now)

    def answer(self, action, values=None, default=0):
        for s in self.actors(action):
            self.act(s, action, (values or {}).get(s, default))
            if action == "wolf":
                break

    def advance(self):
        turn = self.r.turn
        self.now += 30
        self.assertTrue(self.r.tick(self.now), self.r.phase)
        self.assertEqual(self.r.turn, turn + 1)

    def night(self, kill=0, guard=0, witch=("skip", None), check=5):
        for phase, action, value in [
            ("guard", "guard", guard), ("wolf", "wolf", kill), ("witch", *witch),
            ("seer", "seer", check), ("hunter", "ack_hunter", None),
        ]:
            if phase == "guard" and "守卫" not in self.r._game.role_seats:
                continue
            self.assertEqual(self.r.phase, phase)
            self.answer(action, default=value)
            if phase == "seer":
                self.answer("ack_seer", default=None)
            self.advance()

    def speeches(self, phase):
        order = []
        while self.r.phase == phase:
            seat = self.view()["speaker"]
            self.assertEqual(self.actors("speak"), [seat])
            self.assertNotIn(seat, order)
            order.append(seat)
            self.act(seat, "speak")
        self.assertTrue(order)
        return order

    def elect(self, candidates=(), withdraw=()):
        self.assertEqual(self.r.phase, "join")
        self.answer("join", dict.fromkeys(candidates, 1))
        if 1 < len(candidates) < len(self.r._seats):
            self.assertCountEqual(self.speeches("election_speech"), candidates)
            self.answer("withdraw", dict.fromkeys(withdraw, 1))

    def discuss(self, target=0):
        order = self.speeches("speech")
        if self.view()["sheriff"]:
            self.assertEqual(self.r.phase, "recommend")
            self.act(self.view()["speaker"], "recommend", target)
        self.assertEqual(self.r.phase, "vote")
        return order

    def test_guard_validation_timer_and_deepcopy(self):
        for board in [[], BOARD[:-1], BOARD + ["狼人"], ["狼人"] * 12, [None] * 12]:
            with self.assertRaises(ValueError):
                Referee(board, 0)
        self.assertEqual(self.actors("guard"), [12])
        before = self.view()
        for seat, value in [(0, 1), (1, 1), (True, 1), (12, False), (12, 1.0),
                            (12, 13), (12, "1"), (12, -1), (12, None)]:
            with self.assertRaises(ValueError):
                self.act(seat, "guard", value)
        for seat in [True, False, 1.0, "1", 13]:
            with self.assertRaises(ValueError):
                self.view(seat)
        self.assertEqual(before, self.view())
        other = copy.deepcopy(self.r)
        self.act(12, "guard", 12)
        self.assertTrue(self.view(12)["submitted"])
        self.assertFalse(other.view(12, self.now)["submitted"])
        with self.assertRaises(ValueError):
            self.act(12, "guard", 11)
        self.assertFalse(self.r.tick(self.now + 13.99))
        self.assertTrue(self.r.tick(self.now + 14))
        self.assertFalse(self.r.tick(self.now + 999))
        self.assertEqual(self.r.phase, "wolf")

    def test_first_valid_kill_locks_for_pack_and_preserves_secret_night_choices(self):
        self.act(12, "guard", 7)
        self.advance()
        observers = {s: self.view(s) for s in [None, *SEATS[4:]]}
        self.assertFalse(self.actors("intent"))
        self.assertEqual(self.actors("wolf"), [1, 2, 3, 4])
        for seat, action, value in [(1, "intent", 7), (5, "wolf", 6), (2, "wolf", True),
                                    (3, "wolf", 13), (4, "wolf", None)]:
            with self.assertRaises(ValueError):
                self.act(seat, action, value)
        self.assertEqual(self.view(2)["marks"], {1: "狼队", 3: "狼队", 4: "狼队"})
        self.act(3, "wolf", 5)
        for s in range(1, 5):
            self.assertTrue(self.view(s)["submitted"])
            self.assertEqual(self.view(s)["result"], {"kind": "wolf", "target": 5})
            self.assertIn("狼队最终刀口为5号", str(self.view(s)["notes"]))
            self.assertFalse(self.view(s)["actions"])
            with self.assertRaises(ValueError):
                self.act(s, "wolf", 6)
        for s, before in observers.items():
            self.assertEqual(before, self.view(s))
        self.assertEqual([line for line in self.r.timeline if "狼队落刀" in line],
                         ["第1天 · 狼队落刀 · 3号确认刀口为5号。"])
        self.assertFalse(self.r.tick(self.now + 23.99))
        self.advance()
        self.assertFalse(self.view(1)["marks"] or self.view(1)["result"] or self.view(1)["notes"])
        self.assertIn("刀口为5号", str(self.view(10)["private"]))
        self.assertFalse(self.view()["private"])
        self.assertNotIn("刀口为5号", str(self.view(12)))
        for action, value in [("antidote", 6), ("poison", 10), ("skip", 0)]:
            with self.assertRaises(ValueError):
                self.act(10, action, value)
        self.act(10, "antidote", 5)
        with self.assertRaises(ValueError):
            self.act(10, "poison", 4)
        self.advance()
        with self.assertRaises(ValueError):
            self.act(9, "seer", 9)
        self.act(9, "seer", 2)
        self.assertIn("查验2号，结果为狼人", str(self.view(9)["private"]))
        self.assertEqual(self.view(9)["marks"], {2: "狼人"})
        self.assertFalse(any(self.view(s)["marks"] for s in SEATS if s != 9))
        self.assertNotIn("查验2号", str(self.view(4)))
        self.act(9, "ack_seer")
        self.assertFalse(self.r.tick(self.now + 14.99))
        self.advance()
        self.assertIn("具备开枪能力", str(self.view(11)["private"]))
        self.assertFalse(self.view(9)["notes"])
        self.assertIn("具备开枪能力", str(self.view(11)["notes"]))
        self.act(11, "ack_hunter")
        self.assertFalse(self.r.tick(self.now + 9.99))
        self.advance()
        self.assertEqual(self.view()["public"], [])
        self.elect()
        self.assertEqual(self.view()["alive"], SEATS)
        self.discuss()
        self.answer("vote")
        with self.assertRaises(ValueError):
            self.act(12, "guard", 7)
        self.act(12, "guard", 0)
        self.advance()
        self.answer("wolf", default=6)
        self.advance()
        self.assertNotIn("刀口为6号", str(self.view(10)))
        self.assertFalse(self.actors("antidote"))

    @patch("engine.club_referee.randint", return_value=2)
    def test_late_empty_kill_is_visible_before_witch_and_cannot_be_changed(self, delay):
        self.act(12, "guard", 0)
        self.advance()
        self.now += 40
        self.assertFalse(self.r.tick(self.now))
        before = self.view()
        self.act(4, "wolf", 0)
        self.assertEqual(self.view(), before)
        delay.assert_called_once_with(2, 5)
        self.assertEqual(self.view(2)["result"], {"kind": "wolf", "target": 0})
        self.assertIn("狼队最终空刀", str(self.view(2)["private"]))
        self.assertFalse(self.r.tick(self.now + 2.99))
        with self.assertRaises(ValueError):
            self.act(2, "wolf", 6)
        self.assertTrue(self.r.tick(self.now + 3))
        self.assertEqual(self.r.phase, "witch")
        self.assertFalse(self.actors("antidote"))

    def test_late_inspection_and_poisoned_hunter_wait_for_explicit_personal_ack(self):
        self.act(12, "guard", 0)
        self.advance()
        self.act(1, "wolf", 11)
        self.advance()
        self.act(10, "poison", 11)
        self.advance()
        self.now += 60
        turn = self.r.turn
        public = self.view()
        self.assertFalse(self.r.tick(self.now))
        with self.assertRaises(ValueError):
            self.act(9, "ack_seer")
        self.act(9, "seer", 5)
        self.assertEqual(self.r.turn, turn)
        self.assertEqual(self.view(), public)
        self.assertFalse(self.actors("seer"))
        self.assertEqual(self.actors("ack_seer"), [9])
        for s, action, value in [(9, "seer", 2), (9, "ack_seer", 0), (9, "ack_hunter", None),
                                 (8, "ack_seer", None)]:
            with self.assertRaises(ValueError):
                self.act(s, action, value)
        self.now += 180
        self.assertFalse(self.r.tick(self.now))
        self.assertFalse(self.view(9)["submitted"])
        self.assertEqual(copy.deepcopy(self.r).view(9, self.now)["result"],
                         {"kind": "seer", "target": 5, "camp": "好人"})
        self.assertTrue(all(self.view(s)["result"] is None for s in [None, *SEATS] if s != 9))
        self.act(9, "ack_seer")
        self.assertEqual(self.r.phase, "seer")
        self.advance()
        self.assertEqual(self.r.phase, "hunter")
        self.assertEqual(self.actors("ack_hunter"), [11])
        self.assertEqual(self.view(11)["result"], {"kind": "hunter", "canShoot": False})
        self.assertEqual(self.view(11)["role_info"], {"kind": "hunter", "canShoot": False})
        self.assertTrue(all(self.view(s)["result"] is None for s in [None, *SEATS] if s != 11))
        self.assertIn("查验5号，结果为好人", str(self.view(9)["private"]))
        for s, action, value in [(9, "ack_seer", None), (1, "ack_hunter", None),
                                 (11, "ack_hunter", False), (11, "shoot", 1)]:
            with self.assertRaises(ValueError):
                self.act(s, action, value)
        self.now += 100
        self.assertFalse(self.r.tick(self.now))
        self.assertEqual(self.view(11)["result"], {"kind": "hunter", "canShoot": False})
        self.act(11, "ack_hunter")
        self.assertEqual(self.r.phase, "hunter")
        self.advance()
        self.assertEqual(self.r.phase, "join")
        self.assertIsNone(self.view(11)["result"])
        self.assertIn("不能开枪", str(self.view(11)["private"]))
        self.elect()
        self.assertFalse(self.actors("shoot"))

    def test_hidden_night_transition_draws_once_after_the_final_late_action(self):
        for delay in (2, 5):
            with self.subTest(delay=delay), patch("engine.club_referee.randint", return_value=delay) as choose:
                self.r = Referee(BOARD, self.now)
                self.now += 15
                self.assertFalse(self.r.tick(self.now + 100))
                with self.assertRaises(ValueError):
                    self.act(1, "guard", 0)
                choose.assert_not_called()
                before = self.view()
                observer = self.view(5)
                self.act(12, "guard", 6)
                self.assertEqual(self.view(), before)
                self.assertEqual(self.view(5), observer)
                self.assertEqual(self.view()["remaining"], 0)
                self.assertIsNone(self.view()["progress"])
                self.assertTrue(self.view(12)["submitted"])
                with self.assertRaises(ValueError):
                    self.act(12, "guard", 3)
                self.assertFalse(self.r.tick(self.now + delay - .01))
                self.assertFalse(self.r.tick(self.now + delay - .01))
                self.assertTrue(copy.deepcopy(self.r).tick(self.now + delay))
                self.now += delay
                self.assertTrue(self.r.tick(self.now))
                self.assertEqual(self.r.phase, "wolf")
                self.now += 25
                before = self.view()
                self.act(2, "wolf", 8)
                self.assertEqual(self.view(), before)
                self.assertFalse(self.r.tick(self.now + max(3, delay) - .01))
                self.now += max(3, delay)
                self.assertTrue(self.r.tick(self.now))
                self.assertEqual(self.r.phase, "witch")
                self.now += 17
                self.act(10, "skip")
                self.assertFalse(self.r.tick(self.now + .99))
                self.now += 1
                self.assertTrue(self.r.tick(self.now))
                self.assertEqual(self.r.phase, "seer")
                self.now += 100
                self.act(9, "seer", 1)
                self.assertFalse(self.r.tick(self.now + 999))
                self.assertEqual(choose.call_count, 2)
                self.act(9, "ack_seer")
                self.assertFalse(self.r.tick(self.now + delay - .01))
                self.now += delay
                self.assertTrue(self.r.tick(self.now))
                self.assertEqual(self.r.phase, "hunter")
                self.now += 100
                self.act(11, "ack_hunter")
                self.assertFalse(self.r.tick(self.now + delay - .01))
                self.assertTrue(self.r.tick(self.now + delay))
                self.assertEqual(self.r.phase, "join")
                self.assertEqual(choose.call_count, 4)

    def test_late_fast_demo_keeps_only_its_short_wolf_window(self):
        self.r.fast_demo = True
        with patch("engine.club_referee.randint") as choose:
            self.now += 100
            self.act(12, "guard", 7)
            self.assertEqual(self.r.phase, "wolf")
            self.now += 100
            self.act(2, "wolf", 4)
            self.assertFalse(self.r.tick(self.now + 1.99))
            self.now += 2
            self.assertTrue(self.r.tick(self.now))
            self.assertEqual(self.r.phase, "witch")
            self.now += 100
            self.act(10, "skip")
            self.now += 100
            self.act(9, "seer", 8)
            self.assertEqual(self.r.phase, "seer")
            self.act(9, "ack_seer")
            self.now += 100
            self.act(11, "ack_hunter")
            self.assertEqual(self.r.phase, "join")
            choose.assert_not_called()

    def test_only_eligible_phones_get_the_current_night_role_panel(self):
        def visible_to(*owners):
            self.assertIsNone(self.view()["role_info"])
            self.assertEqual([s for s in SEATS if self.view(s)["role_info"]], list(owners))

        visible_to(12)
        self.assertEqual(self.view(12)["role_info"], {"kind": "guard", "previous": None})
        self.act(12, "guard", 8)
        self.assertIsNone(self.view(12)["role_info"]["previous"])
        self.advance()
        visible_to(1, 2, 3, 4)
        pack = self.view(1)["role_info"]
        self.assertEqual(pack["kind"], "wolf")
        self.assertEqual((pack["total"], pack["alive"]), (4, 4))
        self.assertEqual(pack["wolves"], [dict(seat=s, alive=True, lastNight=False) for s in SEATS[:4]])
        pack["wolves"][0]["seat"] = 100
        self.assertEqual(self.view(1)["role_info"]["wolves"][0]["seat"], 1)
        self.act(1, "wolf", 7)
        self.advance()
        visible_to(10)
        self.assertEqual(self.view(10)["role_info"], dict(kind="witch", antidote=True, poison=True, kill=7))
        self.act(10, "antidote", 7)
        self.assertEqual(self.view(10)["role_info"], dict(kind="witch", antidote=False, poison=True, kill=None))
        self.advance()
        visible_to(9)
        self.assertEqual(self.view(9)["role_info"], dict(kind="seer", checks=[]))
        self.act(9, "seer", 5)
        checks = [dict(round=1, target=5, camp="好人")]
        self.assertEqual(self.view(9)["role_info"]["checks"], checks)
        self.view(9)["role_info"]["checks"][0]["target"] = 10
        self.assertEqual(self.view(9)["role_info"]["checks"], checks)
        self.act(9, "ack_seer")
        self.advance()
        visible_to(11)
        self.assertEqual(self.view(11)["role_info"], dict(kind="hunter", canShoot=True))
        self.act(11, "ack_hunter")
        self.advance()
        visible_to()
        self.elect()
        self.discuss()
        self.answer("vote")
        self.assertEqual(self.view(12)["role_info"], {"kind": "guard", "previous": 8})
        with self.assertRaises(ValueError):
            self.act(12, "guard", 8)
        self.act(12, "guard", 0)
        self.assertEqual(self.view(12)["role_info"]["previous"], 8)
        self.advance()
        self.act(3, "wolf", 7)
        self.advance()
        self.assertEqual(self.view(10)["role_info"], dict(kind="witch", antidote=False, poison=True, kill=None))
        self.act(10, "poison", 3)
        self.assertFalse(self.view(10)["role_info"]["poison"])
        self.advance()
        self.assertEqual(self.view(9)["role_info"]["checks"], checks)
        self.act(9, "seer", 5)
        self.assertEqual(self.view(9)["role_info"]["checks"], checks + [dict(round=2, target=5, camp="好人")])
        self.assertEqual(self.view(9)["marks"], {5: "好人"})
        self.act(9, "ack_seer")
        self.advance()
        self.act(11, "ack_hunter")
        self.advance()
        self.advance()
        self.discuss()
        self.answer("vote")
        self.assertEqual(self.view(12)["role_info"]["previous"], 0)
        self.act(12, "guard", 5)
        self.advance()
        visible_to(1, 2, 4)
        self.act(2, "wolf", 6)
        self.advance()
        self.assertFalse(self.actors("skip"))
        self.assertEqual(self.view(10)["role_info"], dict(kind="witch", antidote=False, poison=False, kill=None))
        visible_to(10)

    def test_confirmed_results_close_before_the_minimum_and_reset_next_night(self):
        self.act(12, "guard", 0)
        self.advance()
        self.act(2, "wolf", 0)
        self.advance()
        self.act(10, "skip")
        self.advance()
        self.act(9, "seer", 1)
        self.assertEqual(self.view(9)["result"], {"kind": "seer", "target": 1, "camp": "狼人"})
        self.act(9, "ack_seer")
        self.assertTrue(self.view(9)["submitted"])
        self.assertFalse(self.view(9)["result"] or self.view(9)["notes"])
        with self.assertRaises(ValueError):
            self.act(9, "ack_seer")
        self.advance()
        self.assertEqual(self.view(11)["result"], {"kind": "hunter", "canShoot": True})
        self.act(11, "ack_hunter")
        self.assertTrue(self.view(11)["submitted"])
        self.assertFalse(self.view(11)["result"] or self.view(11)["notes"])
        with self.assertRaises(ValueError):
            self.act(11, "ack_hunter")
        self.advance()
        self.elect()
        self.discuss()
        self.answer("vote")
        self.act(12, "guard", 0)
        self.advance()
        self.assertFalse(self.view(1)["result"] or self.view(1)["submitted"])
        self.act(3, "wolf", 0)
        self.advance()
        self.act(10, "skip")
        self.advance()
        self.assertFalse(self.view(9)["result"] or self.view(9)["notes"])
        self.assertEqual(self.view(9)["marks"], {1: "狼人"})
        self.assertEqual(self.actors("seer"), [9])
        self.assertFalse(self.actors("ack_seer"))

    def test_out_seer_and_hunter_keep_minimum_without_ack(self):
        self.night(9, witch=("poison", 11))
        self.elect()
        self.advance()
        self.speeches("last_words")
        self.discuss()
        self.answer("vote")
        self.act(12, "guard", 0)
        self.advance()
        self.act(1, "wolf", 0)
        self.advance()
        self.act(10, "skip")
        self.advance()
        for phase, seat, minimum in (("seer", 9, 15), ("hunter", 11, 10)):
            self.assertEqual(self.r.phase, phase)
            self.assertEqual(self.view()["remaining"], minimum)
            self.assertFalse(self.view(seat)["actions"] or self.view(seat)["notes"] or self.view(seat)["result"])
            self.assertFalse(self.r.tick(self.now + minimum - .01))
            self.advance()
        self.assertEqual(self.r.phase, "speech")

    def test_double_protection_kills_and_dead_candidate_can_receive_badge(self):
        self.night(6, 6, ("antidote", 6))
        self.assertEqual(self.view()["alive"], SEATS)
        self.elect([6])
        self.assertEqual(self.r.phase, "death")
        self.assertNotIn(6, self.view()["alive"])
        self.assertEqual(self.view()["sheriff"], 6)
        self.assertFalse(self.actors("shoot"))
        self.advance()
        self.assertEqual(self.speeches("last_words"), [6])
        self.act(6, "transfer", 8)
        self.act(8, "order", 4)
        self.assertEqual(self.r.phase, "speech")
        self.assertEqual(self.view()["sheriff"], 8)
        self.assertEqual(self.view()["speaker"], 7)

    def test_self_save_only_first_night(self):
        self.night(10, witch=("antidote", 10))
        self.elect()
        self.assertIn(10, self.view()["alive"])
        self.setUp()
        self.night()
        self.elect()
        self.discuss()
        self.answer("vote")
        self.act(12, "guard", 0)
        self.advance()
        self.answer("wolf", default=10)
        self.advance()
        self.assertFalse(self.actors("antidote"))
        self.assertIsNone(self.view(10)["role_info"]["kill"])
        self.assertTrue(self.view(10)["role_info"]["antidote"])
        self.assertEqual(self.actors("poison"), [10])

    def test_poison_prevents_shot_even_on_wolf_kill(self):
        self.night(11, witch=("poison", 11))
        self.assertIn("不能开枪", str(self.view(11)["private"]))
        self.elect()
        self.assertEqual(self.r.phase, "death")
        with self.assertRaises(ValueError):
            self.act(11, "shoot", 1)
        self.advance()
        self.assertEqual(self.speeches("last_words"), [11])
        self.assertNotIn("猎人", str(self.view()["public"]))

    def test_hunter_shot_and_dead_sheriff(self):
        self.night(11)
        self.elect([3])
        self.assertFalse(self.r.tick(self.now + 99))
        self.act(11, "shoot", 3)
        self.advance()
        self.assertNotIn(3, self.view()["alive"])
        self.assertEqual(self.speeches("last_words"), [11])
        self.assertEqual(self.actors("transfer"), [3])
        with self.assertRaises(ValueError):
            self.act(3, "transfer", 11)
        self.act(3, "transfer", 0)
        self.assertIsNone(self.view()["sheriff"])
        self.assertEqual(self.r.phase, "speech")

    def test_exile_last_words_then_hidden_hunter_decline(self):
        self.night()
        self.elect()
        self.discuss()
        self.answer("vote", {1: 11})
        self.assertEqual(self.speeches("last_words"), [11])
        self.act(11, "shoot", 0)
        self.advance()
        self.assertEqual(self.r.phase, "guard")
        self.assertNotIn("猎人", str(self.view()["public"]))
        self.assertIn("猎人未开枪", str(self.r.timeline))

    def test_election_eligibility_blind_votes_and_second_tie(self):
        self.night()
        self.act(5, "join", 1)
        self.assertFalse(self.view(6)["public"])
        self.answer("join", {6: 1, 7: 1})
        self.speeches("election_speech")
        self.answer("withdraw", {7: 1})
        self.assertEqual(self.r.phase, "election_vote")
        voters = [s for s in SEATS if s not in [5, 6, 7]]
        self.assertEqual(self.actors("vote"), voters)
        for s, action, target in [(7, "vote", 5), (8, "vote", 7), (1, "explode", None)]:
            with self.assertRaises(ValueError):
                self.act(s, action, target)
        before = self.view(3)
        self.act(1, "vote", 5)
        self.assertEqual(before["progress"], {"done": 0, "total": len(voters)})
        before["progress"]["done"] += 1
        self.assertEqual(before, self.view(3))
        with self.assertRaises(ValueError):
            self.act(1, "vote", 6)
        self.answer("vote", {2: 6})
        self.assertEqual(self.speeches("election_pk"), [5, 6])
        self.assertEqual(self.actors("vote"), voters)
        self.answer("vote", {1: 5, 2: 6})
        self.assertIsNone(self.view()["sheriff"])
        self.assertEqual(self.r.phase, "speech")

    def test_public_progress_next_speaker_and_transient_tally(self):
        for seat in [None, *SEATS]:
            self.assertIsNone(self.view(seat)["progress"])
            self.assertIsNone(self.view(seat)["next_speaker"])
            self.assertIsNone(self.view(seat)["tally"])
        self.night()
        self.assertEqual(self.view()["progress"], {"done": 0, "total": 12})
        self.act(1, "join", 0)
        self.assertEqual(self.view(12)["progress"], {"done": 1, "total": 12})
        self.assertFalse(self.view()["public"])
        self.answer("join", {5: 1, 6: 1})
        first = self.view()["speaker"]
        second = self.view()["next_speaker"]
        self.assertCountEqual([first, second], [5, 6])
        self.assertIsNone(self.view()["progress"])
        self.act(first, "speak")
        self.assertEqual(self.view()["speaker"], second)
        self.assertIsNone(self.view()["next_speaker"])
        self.act(second, "speak")
        self.act(5, "withdraw", 0)
        self.assertEqual(self.view()["progress"], {"done": 1, "total": 2})
        self.act(6, "withdraw", 0)
        self.assertEqual(self.view()["progress"], {"done": 0, "total": 10})
        self.act(1, "vote", 5)
        self.assertIsNone(self.view()["tally"])
        self.assertIsNone(self.view(1)["tally"])
        self.assertFalse(any("→5" in line and "警长投票" in line for line in self.view()["public"]))
        self.answer("vote", {2: 6})
        summary = dict(turn=self.r.turn, title="警长投票", votes={5: 1, 6: 1}, abstain=8)
        self.assertEqual(self.view()["tally"], summary)
        self.assertEqual(self.view(7)["tally"], summary)
        self.view(8)["tally"]["votes"].clear()
        self.assertEqual(self.view()["tally"], summary)
        self.assertEqual(self.view()["next_speaker"], 6)
        self.act(5, "speak")
        self.assertIsNone(self.view()["tally"])
        self.assertIsNone(self.view()["next_speaker"])
        self.act(6, "speak")
        self.assertEqual(self.view()["progress"], {"done": 0, "total": 10})
        self.answer("vote")
        self.assertEqual(self.view()["tally"]["votes"], {})
        self.assertEqual(self.view()["tally"]["abstain"], 10)
        self.assertIsNone(self.view()["progress"])

    def test_empty_unanimous_and_single_join_bypass_speeches_and_no_badge_skips_recommend(self):
        for candidates, sheriff in (([], None), (SEATS, None), ([3], 3)):
            with self.subTest(candidates=candidates):
                self.r = Referee(BOARD, self.now)
                self.night()
                self.elect(candidates)
                self.assertEqual(self.view()["sheriff"], sheriff)
                self.assertFalse(self.actors("withdraw"))
                self.assertIsNone(self.view()["tally"])
                if sheriff:
                    self.act(sheriff, "order", 1)
                self.assertEqual(self.r.phase, "speech")
                self.speeches("speech")
                self.assertEqual(self.r.phase, "recommend" if sheriff else "vote")
                if sheriff:
                    self.assertEqual(self.view()["speaker"], sheriff)
                    self.act(sheriff, "recommend", 0)
                self.assertEqual(self.view()["progress"], {"done": 0, "total": 12})

    def test_sheriff_half_vote_decides_exile_pk(self):
        self.night()
        self.elect([5, 6])
        self.answer("vote", {1: 5, 2: 6})
        self.speeches("election_pk")
        self.answer("vote", {1: 5})
        self.act(5, "order", 1)
        self.assertEqual(self.discuss(1)[-1], 5)
        with self.assertRaises(ValueError):
            self.act(1, "vote", 1)
        self.answer("vote", {1: 2, 2: 1})
        self.assertEqual(self.speeches("exile_pk"), [1, 2])
        self.assertEqual(self.actors("vote"), SEATS[2:])
        for seat, target in [(1, 2), (6, 4)]:
            with self.assertRaises(ValueError):
                self.act(seat, "vote", target)
        self.answer("vote", {5: 1, 6: 2})
        self.assertEqual(self.view()["tally"], dict(turn=self.r.turn, title="放逐 PK 投票",
                                                  votes={1: 1.5, 2: 1}, abstain=8))
        self.assertIn("1号1.5票", str(self.view()["public"]))
        self.assertEqual(self.speeches("last_words"), [1])

    def test_exile_runoff_tie_and_all_candidates(self):
        self.night()
        self.elect()
        self.discuss()
        self.answer("vote", {1: 2, 2: 1})
        self.speeches("exile_pk")
        self.answer("vote", {3: 2, 4: 1})
        self.assertEqual(self.view()["alive"], SEATS)
        self.assertEqual(self.r.phase, "guard")
        self.night()
        self.discuss()
        self.answer("vote", {s: (s % 12) + 1 for s in SEATS})
        self.assertEqual(self.speeches("exile_pk"), SEATS)
        self.assertEqual(self.r.phase, "guard")
        self.assertEqual(self.view()["alive"], SEATS)

    def test_exile_pk_allows_speaking_or_listening_wolves_to_end_the_day_but_not_votes(self):
        self.night(4)
        self.elect()
        self.advance()
        self.speeches("last_words")
        self.discuss()
        self.assertFalse(self.actors("explode"))
        with self.assertRaises(ValueError):
            self.act(3, "explode")
        self.answer("vote", {1: 2, 2: 1})
        self.assertEqual(self.r.phase, "exile_pk")
        self.assertEqual(self.actors("explode"), [1, 2, 3])
        self.assertEqual(self.actors("speak"), [1])
        for seat in (4, 5):
            with self.assertRaises(ValueError):
                self.act(seat, "explode")
        tie = copy.deepcopy(self.r)
        self.speeches("exile_pk")
        self.assertEqual(self.r.phase, "exile_runoff")
        self.assertFalse(self.actors("explode"))
        with self.assertRaises(ValueError):
            self.act(3, "explode")
        for bomber in (1, 2, 3):
            self.r = copy.deepcopy(tie)
            self.act(bomber, "explode")
            self.assertEqual(self.r.phase, "guard")
            self.assertNotIn(bomber, self.view()["alive"])
            self.assertNotIn("放逐 PK 投票", self.view()["prompt"])
            self.assertFalse(self.actors("vote"))
            self.act(12, "guard", 0)
            self.advance()
            self.assertEqual(self.actors("wolf"), [1, 2, 3])
            team = self.view(bomber)["role_info"]
            self.assertEqual(team, self.view(2)["role_info"])
            self.assertEqual((team["total"], team["alive"]), (4, 2))
            self.assertEqual(team["wolves"], [
                dict(seat=s, alive=s not in (4, bomber), lastNight=s == bomber) for s in SEATS[:4]
            ])
            self.assertIsNone(self.view(4)["role_info"])
            self.assertIsNone(self.view()["role_info"])
            self.assertIsNone(self.view(8)["role_info"])
            self.act(bomber, "wolf", 0)
            self.advance()
            self.assertIsNone(self.view(bomber)["role_info"])

    def test_double_explosion_settles_hunter_and_last_words_before_the_badge(self):
        self.night(11)
        with self.assertRaises(ValueError):
            self.act(8, "explode")
        self.act(1, "explode")
        self.assertNotIn(1, self.view()["alive"])
        self.assertIn(11, self.view()["alive"])
        self.assertNotIn("11号", str(self.view()["public"]))
        self.assertEqual(self.view()["speaker"], 1)
        self.assertIsNone(self.view()["next_speaker"])
        self.assertNotIn("白天结束", self.view()["prompt"])
        self.assertEqual(self.speeches("last_words"), [1])
        self.assertNotIn(11, self.view()["alive"])
        self.assertIn("昨夜出局的是11号", self.view()["prompt"])
        self.assertNotIn("顺延", str(self.view()["public"]))
        self.assertEqual(self.actors("shoot"), [11])
        self.act(11, "shoot", 7)
        self.advance()
        self.assertNotIn(7, self.view()["alive"])
        self.assertEqual(self.speeches("last_words"), [11])
        self.assertIn("警长竞选顺延至明天", self.view()["prompt"])
        self.act(12, "guard", 0)
        self.advance()
        self.assertEqual(self.actors("wolf"), [1, 2, 3, 4])
        self.act(1, "wolf", 0)
        self.assertEqual(self.view(1)["result"], self.view(2)["result"])
        self.advance()
        self.act(10, "skip")
        self.advance()
        self.act(9, "seer", 5)
        self.act(9, "ack_seer")
        self.advance()
        self.assertFalse(self.actors("ack_hunter"))
        self.advance()
        self.assertNotIn(11, self.actors("join"))
        self.assertEqual(self.r.phase, "join")
        self.act(2, "explode")
        self.assertEqual(self.speeches("last_words"), [2])
        self.assertIn("双爆吞警徽", str(self.view()["public"]))
        self.night()
        self.assertEqual(self.r.phase, "speech")
        self.assertNotIn(11, self.discuss())

    def test_sheriff_explodes_and_passes_badge_before_night(self):
        self.night()
        self.elect([1])
        self.act(1, "order", 2)
        self.now += 150
        self.assertEqual(self.view()["remaining"], 0)
        self.assertFalse(self.r.tick(self.now))
        self.act(1, "explode")
        self.act(1, "transfer", 6)
        self.assertEqual(self.view()["sheriff"], 6)
        self.assertEqual(self.r.phase, "guard")

    def test_each_board_respects_seat_limits_order_and_disabled_election(self):
        for count in range(8, 13):
            with self.subTest(count=count):
                roles = roles_for(count)
                self.r = Referee(roles, self.now, election=False)
                seats = list(range(1, count + 1))
                self.assertEqual(self.view()["alive"], seats)
                for seat in [count + 1, False, 0, 3.5, "1"]:
                    with self.assertRaises(ValueError):
                        self.view(seat)
                    with self.assertRaises(ValueError):
                        self.act(seat, self.r.phase, 0)
                if count <= 10:
                    self.assertEqual(self.r.phase, "wolf")
                    self.assertEqual(self.view()["prompt"], "天黑请闭眼。狼人请睁眼，相互确认并决定刀口。")
                else:
                    self.assertEqual(self.r.phase, "guard")
                    self.assertEqual(self.actors("guard"), [count])
                opener = self.r.phase
                self.night()
                self.assertFalse(self.actors("join"))
                self.assertCountEqual(self.discuss(), seats)
                self.assertEqual(self.view()["progress"]["total"], count)
                self.answer("vote")
                self.assertEqual(self.r.phase, opener)
                self.assertEqual(self.view()["round"], 2)
                self.assertEqual(self.view()["tally"]["abstain"], count)
                self.assertIsNone(self.view()["progress"])
        for bad in [0, 1, "false", None]:
            with self.assertRaises(ValueError):
                Referee(BOARD, self.now, election=bad)

    def test_small_ring_starts_after_dead_anchor_and_sheriff_finishes_speech(self):
        self.r = Referee(roles_for(8), self.now)
        self.night(8)
        self.elect([1])
        self.act(8, "shoot", 4)
        self.advance()
        self.speeches("last_words")
        original = copy.deepcopy(self.r)
        self.act(1, "order", 1)
        self.assertEqual(self.discuss(), [7, 6, 5, 3, 2, 1])
        self.r = original
        self.act(1, "order", 4)
        self.assertEqual(self.discuss(), [1, 2, 3, 5, 6, 7])

    def test_single_explosion_on_two_or_three_wolf_tables_and_hidden_same_wolf_death(self):
        for size in (8, 9, 10, 11):
            with self.subTest(size=size):
                self.r = Referee(roles_for(size), self.now)
                self.night(1)
                self.act(1, "explode")
                self.assertEqual(self.speeches("last_words"), [1])
                self.assertEqual(self.r.phase, "death")
                self.assertIn("昨夜出局的是1号", self.view()["prompt"])
                self.assertNotIn("吞警徽", str(self.view()["public"]))
                self.advance()
                self.assertEqual(self.r.phase, "guard" if size == 11 else "wolf")
                self.assertIn("单爆吞警徽", str(self.view()["public"]))
                self.assertEqual(self.view()["alive"], list(range(2, size + 1)))
                if size == 11:
                    self.act(11, "guard", 0)
                    self.advance()
                self.assertIn(1, self.actors("wolf"))
                self.act(1, "wolf", 0)
                self.advance()
                self.assertIsNone(self.view(1)["result"])
                for action, value in (("skip", None), ("seer", 2), ("ack_hunter", None)):
                    self.answer(action, default=value)
                    if action == "seer":
                        self.answer("ack_seer", default=None)
                    self.advance()
                self.assertEqual(self.r.phase, "speech")
                self.discuss()
                self.answer("vote")
                if size == 11:
                    self.act(11, "guard", 0)
                    self.advance()
                self.assertNotIn(1, self.actors("wolf"))

    def test_election_explosion_handles_empty_night_shot_victory_and_interrupted_speech(self):
        self.night()
        self.answer("join", {5: 1, 8: 1})
        self.act(1, "explode")
        self.assertIsNone(self.view()["next_speaker"])
        self.assertEqual(self.speeches("last_words"), [1])
        self.assertIn("昨夜是平安夜", self.view()["prompt"])
        self.assertEqual(self.r.phase, "guard")
        self.r = Referee(roles_for(8), self.now)
        self.night(8)
        self.act(1, "explode")
        self.speeches("last_words")
        self.act(8, "shoot", 2)
        self.advance()
        self.assertEqual(self.r.winner, "好人")
        self.assertEqual(self.r.phase, "end")
        self.assertFalse(self.actors("wolf"))
        self.assertNotIn("顺延", self.view()["prompt"])

    def test_fast_demo_keeps_required_actions_and_temporarily_shows_empty_windows(self):
        self.assertFalse(self.r.fast_demo)
        self.r.fast_demo = True
        self.assertFalse(self.r.tick(self.now + 300))
        self.act(12, "guard", 0)
        self.assertEqual(self.r.phase, "wolf")
        self.assertFalse(self.r.tick(self.now + 300))
        self.act(2, "wolf", 9)
        self.assertEqual(self.view(4)["result"], {"kind": "wolf", "target": 9})
        self.assertEqual(self.view()["remaining"], 2)
        self.r.fast_demo = False
        self.assertEqual(self.view()["remaining"], 24)
        self.assertFalse(self.r.tick(self.now + 2))
        self.r.fast_demo = True
        self.assertFalse(self.r.tick(self.now + 1.99))
        self.now += 2
        self.assertTrue(self.r.tick(self.now))
        self.assertEqual(self.r.phase, "witch")
        self.assertFalse(self.r.tick(self.now + 10))
        self.act(10, "poison", 11)
        self.act(9, "seer", 2)
        self.assertFalse(self.r.tick(self.now + 100))
        self.act(9, "ack_seer")
        self.assertFalse(self.r.tick(self.now + 100))
        self.act(11, "ack_hunter")
        self.assertEqual(self.r.phase, "join")
        self.assertFalse(self.r.tick(self.now + 300))
        self.elect()
        self.assertEqual(self.r.phase, "death")
        self.assertFalse(self.r.tick(self.now + 1.99))
        self.now += 2
        self.assertTrue(self.r.tick(self.now))
        self.assertEqual(self.speeches("last_words"), [9, 11])
        self.discuss()
        self.act(1, "vote", 0)
        self.assertFalse(self.r.tick(self.now + 999))
        self.answer("vote")
        self.act(12, "guard", 0)
        self.act(2, "wolf", 0)
        self.now += 2
        self.assertTrue(self.r.tick(self.now))
        self.act(10, "skip")
        for phase in ["seer", "hunter"]:
            self.assertEqual(self.r.phase, phase)
            self.assertFalse(self.r.tick(self.now))
            self.now += 2
            self.assertTrue(self.r.tick(self.now))
        self.assertEqual(self.r.phase, "speech")

    def test_full_good_game_terminal_cutoff_and_audit(self):
        for target in [1, 2, 3, 4]:
            self.night()
            if target == 1:
                self.elect()
            self.discuss()
            self.answer("vote", {target: 0}, default=target)
            if target != 4:
                self.speeches("last_words")
                self.advance()
        self.assertEqual(self.r.winner, "好人")
        self.assertEqual(self.r.phase, "end")
        self.assertEqual(self.view()["alive"], SEATS[4:])
        self.assertFalse(self.r.tick(self.now + 99))
        self.assertTrue(all(not self.view(s)["actions"] for s in SEATS))
        self.assertEqual(sum("放逐投票 · " in x for x in self.r.timeline), 4)
        self.assertIn("狼队落刀", str(self.r.timeline))
        self.assertNotIn("狼队落刀", str(self.view()["public"]))
        self.assertLessEqual(max(map(len, self.r.timeline)), 120)

    def test_full_wolf_game_no_last_words_after_first_night(self):
        for target in [5, 6, 7, 8]:
            self.night(kill=target, check=1)
            if target == 5:
                self.elect()
            if target != 8:
                self.advance()
                if target == 5:
                    self.speeches("last_words")
                self.discuss()
                self.answer("vote")
        self.assertEqual(self.r.winner, "狼人")
        self.assertEqual(self.r.phase, "end")
        self.assertEqual(self.view()["round"], 4)

    def test_hunter_ends_game_before_badge_or_last_words(self):
        for target in [1, 2, 3]:
            self.night()
            if target == 1:
                self.elect([11])
            self.act(11, "order", 1)
            self.discuss()
            self.answer("vote", {11: target})
            self.speeches("last_words")
            self.advance()
        self.night(11)
        self.act(11, "shoot", 4)
        self.advance()
        self.assertEqual(self.r.phase, "end")
        self.assertEqual(self.r.winner, "好人")

    def test_out_role_slot_keeps_same_public_clock(self):
        initial = self.view()
        self.night(kill=12)
        self.elect()
        self.advance()
        self.speeches("last_words")
        self.discuss()
        self.answer("vote")
        self.assertEqual(self.view()["phase"], initial["phase"])
        self.assertEqual(self.view()["remaining"], initial["remaining"])
        self.assertFalse(self.actors("guard"))
        self.assertFalse(self.r.tick(self.now))
        self.advance()
        self.assertEqual(self.r.phase, "wolf")

    def test_shuffled_deals_finish_using_only_legal_projections(self):
        """Exercise mixed paths without relying on any fixed seat assignment."""
        for seed in range(20):
            rng = Random(seed)
            roles = roles_for(8 + seed % 5)
            rng.shuffle(roles)
            self.r = Referee(roles, self.now, election=bool(seed % 2))
            seats = list(range(1, len(roles) + 1))
            self.r._game.rng.seed(seed)
            for _ in range(1000):
                if self.r.winner:
                    break
                public = self.view()
                self.assertFalse(public["actions"] or public["private"] or public["submitted"])
                for seat in rng.sample(seats, len(seats)):
                    buttons = [b for b in self.view(seat)["actions"]
                               if b["action"] != "explode" or rng.random() < .003]
                    if not buttons:
                        continue
                    button = rng.choice(buttons)
                    choices = button["choices"]
                    self.act(seat, button["action"], rng.choice(choices)["value"] if choices else None)
                    break
                else:
                    self.advance()
            self.assertIn(self.r.winner, ("好人", "狼人"), seed)
            self.assertTrue(all(0 < len(line) <= 120 and line.isprintable() for line in self.r.timeline))


if __name__ == "__main__":
    unittest.main()

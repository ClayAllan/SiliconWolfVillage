"""Deterministic twelve-player games with an injected clock and no network."""

import copy
import unittest
from random import Random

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
        return [s for s in SEATS if any(b["action"] == action for b in self.view(s)["actions"])]

    def act(self, seat, action, value=None):
        self.r.act(seat, action, value, self.now)

    def answer(self, action, values=None, default=0):
        for s in self.actors(action):
            self.act(s, action, (values or {}).get(s, default))

    def advance(self):
        turn = self.r.turn
        self.now += 30
        self.assertTrue(self.r.tick(self.now), self.r.phase)
        self.assertEqual(self.r.turn, turn + 1)

    def night(self, kill=0, guard=0, witch=("skip", None), check=5):
        for phase, action, value in [
            ("guard", "guard", guard), ("wolf", "wolf", kill), ("witch", *witch),
            ("seer", "seer", check), ("hunter", None, None),
        ]:
            self.assertEqual(self.r.phase, phase)
            if action:
                self.answer(action, default=value)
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
        if candidates:
            self.assertCountEqual(self.speeches("election_speech"), candidates)
            self.answer("withdraw", dict.fromkeys(withdraw, 1))

    def discuss(self, target=0):
        order = self.speeches("speech")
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

    def test_secret_intents_dont_vote_and_secret_night_choices(self):
        self.act(12, "guard", 7)
        self.advance()
        before = self.view()
        self.act(1, "intent", 6)
        self.assertFalse(self.view(1)["submitted"])
        self.assertIn("意向为6号", str(self.view(2)["private"]))
        self.assertIn("意向为6号", str(self.view(2)["notes"]))
        self.assertEqual(self.view(2)["marks"], {1: "狼队", 3: "狼队", 4: "狼队"})
        for who in (None, 5, 9, 12):
            self.assertFalse(self.view(who)["marks"] or self.view(who)["notes"])
        self.assertEqual(before, self.view())
        self.assertEqual(self.view(5)["private"], [])
        with self.assertRaises(ValueError):
            self.act(1, "intent", 7)
        self.act(1, "wolf", 5)
        with self.assertRaises(ValueError):
            self.act(1, "wolf", 6)
        self.answer("wolf", default=5)
        self.advance()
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
        self.advance()
        self.assertIn("具备开枪能力", str(self.view(11)["private"]))
        self.assertFalse(self.view(9)["notes"])
        self.assertIn("具备开枪能力", str(self.view(11)["notes"]))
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
        self.assertEqual(before, self.view(3))
        with self.assertRaises(ValueError):
            self.act(1, "vote", 6)
        self.answer("vote", {2: 6})
        self.assertEqual(self.speeches("election_pk"), [5, 6])
        self.assertEqual(self.actors("vote"), voters)
        self.answer("vote", {1: 5, 2: 6})
        self.assertIsNone(self.view()["sheriff"])
        self.assertEqual(self.r.phase, "speech")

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

    def test_double_explosion_suppresses_shot_and_sheriff(self):
        self.night(11)
        with self.assertRaises(ValueError):
            self.act(8, "explode")
        self.act(1, "explode")
        self.assertNotIn(1, self.view()["alive"])
        self.assertIn(11, self.view()["alive"])
        self.assertNotIn("11号", str(self.view()["public"]))
        self.assertIn("死讯未公开", str(self.view(11)["private"]))
        self.assertNotIn("死讯未公开", str(self.view(5)["private"]))
        self.act(12, "guard", 0)
        self.advance()
        self.assertEqual(self.actors("wolf"), [1, 2, 3, 4])
        self.answer("wolf")
        self.advance()
        self.act(10, "skip")
        self.advance()
        self.act(9, "seer", 5)
        self.advance()
        self.advance()
        self.assertNotIn(11, self.actors("join"))
        self.assertEqual(self.r.phase, "join")
        self.act(2, "explode")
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
        self.assertIn("狼队刀票", str(self.r.timeline))
        self.assertNotIn("狼队刀票", str(self.view()["public"]))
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
        for seed in range(8):
            rng = Random(seed)
            roles = BOARD.copy()
            rng.shuffle(roles)
            self.r = Referee(roles, self.now)
            self.r._game.rng.seed(seed)
            for _ in range(1000):
                if self.r.winner:
                    break
                public = self.view()
                self.assertFalse(public["actions"] or public["private"] or public["submitted"])
                for seat in rng.sample(SEATS, len(SEATS)):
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

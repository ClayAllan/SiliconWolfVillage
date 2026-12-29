"""Club trial rules with deterministic deals, turns and simulated clocks."""

from unittest import TestCase

from engine.club_boards import GUARD_ONLY, PRESETS, TRIAL_BOARDS, roles_for
from engine.club_referee import Referee
from service.club_reports import validate_report


class GameCase(TestCase):
    def new_game(self, size, board, *, election=False, spacing=False):
        self.now = 0
        self.roles = roles_for(size, board)
        self.r = Referee(self.roles, self.now, board=board, election=election, night_spacing=spacing)
        self.r._game.rng.seed(27)
        self.board = board
        self.election = election

    def view(self, seat=None):
        return self.r.view(seat, self.now)

    def act(self, seat, action, value=None):
        self.r.act(seat, action, value, self.now)

    def advance(self, phase=None):
        self.now += 45
        self.assertTrue(self.r.tick(self.now), self.r.phase)
        if phase is not None:
            self.assertEqual(self.r.phase, phase)

    def speeches(self, phase):
        self.assertEqual(self.r.phase, phase)
        while self.r.phase == phase:
            self.act(self.view()["speaker"], "speak")

    def vote(self, target):
        self.assertEqual(self.r.phase, "vote")
        for seat in self.view()["alive"]:
            self.act(seat, "vote", target if seat != target else 0)


class TrialGameTests(GameCase):
    def test_full_automatic_games_with_and_without_sheriff(self):
        for size, board in PRESETS:
            if board not in TRIAL_BOARDS:
                continue
            for election in (False, True):
                with self.subTest(size=size, board=board, election=election):
                    self.new_game(size, board, election=election)
                    phases = set()
                    # Vote out one wolf each day, with an empty knife at night.
                    for _ in range(150):
                        view = self.view()
                        phase = view["phase"]
                        phases.add(phase)
                        if phase == "end":
                            break
                        if phase == "join":
                            for s in view["alive"]:
                                self.act(s, "join", int(s == size))
                        elif phase == "order":
                            self.act(size, "order", 1)
                        elif phase == "recommend":
                            self.act(size, "recommend", 0)
                        elif phase in ("speech", "last_words"):
                            self.speeches(phase)
                        elif phase == "vote":
                            self.vote(min(view["alive"]))
                        elif phase == "death":
                            self.advance()
                        else:
                            self.assertTrue(view["night"])
                            for s in range(1, size + 1):
                                actions = self.view(s)["actions"]
                                if not actions:
                                    continue
                                if phase == "seer":
                                    self.act(s, "seer", min(view["alive"]))
                                    self.act(s, "ack_seer")
                                elif phase == "witch":
                                    self.act(s, "skip")
                                elif phase in ("guard", "wolf"):
                                    self.act(s, phase, 0)
                                else:
                                    self.act(s, "ack_" + phase)
                            self.advance()
                    self.assertEqual(self.r.winner, "好人")
                    for phase in ("join", "order", "recommend"):
                        self.assertEqual(phase in phases, election)
                    for phase in ("hunter", "death"):
                        self.assertEqual(phase in phases, "猎人" in self.roles)
                    report = dict(
                        schema=2, board=board, election=election, event_id="b" * 16, judge=None,
                        players=[dict(name=f"成员{s}", role=r) for s, r in enumerate(self.roles, 1)],
                        winner=self.r.winner, timeline=self.r.timeline,
                    )
                    self.assertEqual(validate_report(report), report)


class GuardOnlyTests(GameCase):
    def setUp(self):
        self.new_game(8, GUARD_ONLY)  # 1–2 wolves, 3–5 villagers, 6 seer, 7 witch, 8 guard.

    def first_night(self, guard, kill, medicine):
        self.act(8, "guard", guard)
        self.advance("wolf")
        self.act(2, "wolf", kill)
        self.advance("witch")
        self.act(7, *medicine)
        self.advance("seer")
        self.act(6, "seer", 1)
        self.act(6, "ack_seer")
        self.advance()

    def test_guard_self_save_empty_guard_no_repeat_and_no_shooting_window(self):
        self.first_night(8, 8, ("skip", None))
        self.assertEqual(self.r.phase, "speech")
        self.assertIn(8, self.view()["alive"])
        self.speeches("speech")
        self.vote(1)
        self.speeches("last_words")
        self.assertEqual(self.r.phase, "guard")
        with self.assertRaises(ValueError):
            self.act(8, "guard", 8)
        self.act(8, "guard", 0)

    def test_simultaneous_save_or_poison_still_kills_then_first_night_words(self):
        for kill, medicine in [(3, ("antidote", 3)), (0, ("poison", 3))]:
            with self.subTest(medicine=medicine):
                self.new_game(8, GUARD_ONLY)
                self.first_night(3, kill, medicine)
                self.assertEqual(self.view()["speaker"], 3)
                self.assertNotIn(3, self.view()["alive"])
                self.speeches("last_words")
                self.assertEqual(self.r.phase, "speech")
                self.assertNotIn("猎人", str(self.r.timeline))

    def test_election_explosion_still_announces_night_and_retires_badge(self):
        self.new_game(9, GUARD_ONLY, election=True)
        self.act(9, "guard", 0)
        self.advance("wolf")
        self.act(1, "wolf", 4)
        self.advance("witch")
        self.act(8, "skip")
        self.advance("seer")
        self.act(7, "seer", 1)
        self.act(7, "ack_seer")
        self.advance("join")
        self.act(1, "explode")
        self.act(1, "speak")
        self.assertEqual(self.view()["speaker"], 4)
        self.act(4, "speak")
        self.assertEqual(self.r.phase, "guard")
        self.assertIn("单爆吞警徽", str(self.view()["public"]))

    def test_guard_alone_does_not_preserve_villager_side(self):
        self.r._remove([3, 4, 5])
        self.assertTrue(self.r._end_if_won(self.now))
        self.assertEqual(self.r.winner, "狼人")

    def test_closing_cue_uses_last_real_role(self):
        self.new_game(8, GUARD_ONLY, spacing=True)
        for phase, seat, action, value in (("guard", 8, "guard", 0), ("wolf", 1, "wolf", 0),
                                           ("witch", 7, "skip", None), ("seer", 6, "seer", 1)):
            self.assertEqual(self.view()["phase"], "closing")
            self.now += 10
            self.assertEqual(self.view()["phase"], phase)
            self.act(seat, action, value)
            if phase == "seer":
                self.act(seat, "ack_seer")
            self.advance()
        self.assertEqual(self.view()["prompt"], "预言家请闭眼。")
        self.advance("speech")

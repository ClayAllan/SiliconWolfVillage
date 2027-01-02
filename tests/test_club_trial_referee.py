"""Club trial rules with deterministic deals, turns and simulated clocks."""

from unittest import TestCase

from engine.club_boards import GUARD_ONLY, PRESETS, TRIAL_BOARDS, WHITE_GRAVE, WHITE_GUARD, roles_for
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
                                elif phase == "magician":
                                    self.act(s, "magic_first", 0)
                                elif phase in ("dreamer", "beauty"):
                                    act = actions[0]
                                    self.act(s, act["action"], act["choices"][-1]["value"])
                                elif phase == "gargoyle":
                                    act = actions[0]
                                    if act["action"] == "gargoyle_kill":
                                        self.act(s, "gargoyle_kill", 0)
                                    else:
                                        self.act(s, "gargoyle_check", act["choices"][0]["value"])
                                        self.act(s, "ack_gargoyle")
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


class WhiteWolfTests(GameCase):
    def setUp(self):
        self.new_game(12, WHITE_GUARD)  # 4 king, 9 seer, 10 witch, 11 hunter, 12 guard.

    def actions(self, seat):
        return {b["action"]: [c["value"] for c in b["choices"]] for b in self.view(seat)["actions"]}

    def first_night(self, kill=0, witch=("skip", None), guard=0):
        self.act(12, "guard", guard)
        self.advance("wolf")
        self.act(4, "wolf", kill)
        self.advance("witch")
        self.act(10, *witch)
        self.advance("seer")
        self.act(9, "seer", 4)
        self.assertEqual(self.view(9)["result"]["camp"], "狼人")
        self.act(9, "ack_seer")
        self.advance("hunter")
        self.act(11, "ack_hunter")
        self.advance()

    def test_pack_recognition_and_one_knife_across_wolf_types(self):
        self.act(12, "guard", 0)
        self.advance("wolf")
        self.assertEqual(self.view(4)["marks"], {1: "狼队", 2: "狼队", 3: "狼队"})
        self.assertEqual(self.view(1)["marks"], {2: "狼队", 3: "狼队", 4: "狼队"})
        self.assertFalse(self.view(7)["marks"])
        self.assertEqual(self.view(4)["role_info"], self.view(1)["role_info"])
        self.act(1, "wolf", 5)
        with self.assertRaises(ValueError):
            self.act(4, "wolf", 7)
        self.assertEqual(self.view(4)["result"], {"kind": "wolf", "target": 5})

    def test_only_king_may_take_and_invalid_target_never_becomes_explosion(self):
        self.first_night(5)
        self.advance("last_words")
        self.act(5, "speak")
        self.assertEqual(self.r.phase, "speech")
        self.assertIn("explode", self.actions(4))
        self.assertEqual(self.actions(4)["explode_take"], [1, 2, 3, 6, 7, 8, 9, 10, 11, 12])
        self.assertNotIn("explode_take", self.actions(1))
        before = self.view()
        for who, action, target in [(4, "explode_take", value) for value in
                                    [None, 0, 4, 5, 13, -1, True, 1.0, "1", []]] + [
                                        (1, "explode_take", 6), (5, "explode_take", 6), (4, "explode", 7)]:
            with self.subTest(who=who, target=target), self.assertRaises(ValueError):
                self.act(who, action, target)
            self.assertEqual(self.view(), before)
        self.act(4, "explode_take", 8)
        self.assertEqual(self.r.phase, "death")
        self.assertNotIn(8, self.view()["alive"])
        self.assertNotIn("平民", str(self.view()["public"]))
        self.assertIn("4号白狼王带走8号", self.view()["prompt"])
        self.advance("guard")  # No duplicate first-night words.
        self.act(12, "guard", 0)
        self.advance("wolf")
        self.assertIn("wolf", self.actions(4))
        self.act(4, "wolf", 0)
        self.advance("witch")
        self.assertNotIn("wolf", self.actions(4))

    def test_no_capture_in_election_death_skills_last_words_or_votes(self):
        self.new_game(12, WHITE_GUARD, election=True)
        self.first_night(11)
        self.assertIn("explode", self.actions(4))
        self.assertNotIn("explode_take", self.actions(4))
        with self.assertRaises(ValueError):
            self.act(4, "explode_take", 5)
        for s in range(1, 13):
            self.act(s, "join", 0)
        self.assertEqual(self.r.phase, "death")
        with self.assertRaises(ValueError):
            self.act(4, "explode_take", 5)
        self.act(11, "shoot", 0)
        self.advance("last_words")
        with self.assertRaises(ValueError):
            self.act(4, "explode_take", 5)
        self.act(11, "speak")
        self.speeches("speech")
        with self.assertRaises(ValueError):
            self.act(4, "explode_take", 5)
        self.vote(4)
        self.assertNotIn("explode_take", self.actions(4))
        self.act(4, "speak")
        self.advance("guard")
        self.assertNotIn("带走", str(self.view()["public"]))

    def test_ordinary_explosion_and_election_deferred_deaths(self):
        self.first_night()
        self.act(4, "explode")
        self.assertEqual(self.r.phase, "guard")
        self.assertEqual(len(self.view()["alive"]), 11)
        self.assertNotIn("白狼王", str(self.view()["public"]))
        self.new_game(12, WHITE_GUARD, election=True)
        self.first_night(11)
        self.act(4, "explode")
        self.assertEqual(self.view()["speaker"], 4)
        self.assertIn(11, self.view()["alive"])
        self.act(4, "speak")
        self.act(11, "shoot", 0)
        self.advance("last_words")
        self.act(11, "speak")
        self.assertEqual(self.r.phase, "guard")
        self.assertIn("竞选顺延", str(self.view()["public"]))

    def test_guard_or_antidote_does_not_save_captured_hunter_shot_precedes_badge(self):
        for kill, witch, guard in [(0, ("skip", None), 11), (11, ("antidote", 11), 0)]:
            with self.subTest(kill=kill):
                self.new_game(12, WHITE_GUARD, election=True)
                self.first_night(kill, witch, guard)
                for s in range(1, 13):
                    self.act(s, "join", int(s == 11))
                self.assertEqual(self.r.phase, "order")
                self.act(4, "explode_take", 11)
                self.assertEqual(self.r.phase, "death")
                self.assertNotIn("猎人", str(self.view()["public"]))
                self.assertIn("shoot", self.actions(11))
                self.act(11, "shoot", 6)
                self.advance("transfer")
                self.assertNotIn(6, self.view()["alive"])
                self.act(11, "transfer", 10)
                self.assertEqual(self.view()["sheriff"], 10)
                self.assertEqual(self.r.phase, "guard")

    def test_tally_and_badge_do_not_delay_a_terminal_result(self):
        for remove, target, outcome in [([1, 2, 3], 11, "好人"),
                                        ([9, 10, 12], 11, "狼人"), ([1, 2], 3, "好人")]:
            with self.subTest(remove=remove):
                self.new_game(12, WHITE_GUARD)
                self.first_night()
                self.r._remove(remove)
                self.r._game.sheriff = target
                self.act(4, "explode_take", target)
                self.assertEqual(self.r.phase, "end")
                self.assertEqual(self.r.winner, outcome)
                self.assertEqual(target in self.view()["alive"], remove == [1, 2, 3])
                self.assertEqual("带走" in self.view()["prompt"], remove != [1, 2, 3])
                self.assertFalse(self.actions(target))
        self.new_game(12, WHITE_GUARD)
        self.first_night()
        self.r._remove([1, 2])
        self.r._game.sheriff = 4
        self.act(4, "explode_take", 11)
        self.act(11, "shoot", 3)
        self.advance("end")
        self.assertEqual(self.r.winner, "好人")

    def test_poison_and_night_death_never_grant_capture(self):
        for kill, witch in [(4, ("skip", None)), (0, ("poison", 4))]:
            with self.subTest(kill=kill):
                self.new_game(12, WHITE_GUARD)
                self.first_night(kill, witch)
                self.assertEqual(self.r.phase, "death")
                self.assertFalse(self.actions(4))
                self.advance("last_words")
                self.act(4, "speak")
                self.assertFalse(self.actions(4))
                self.assertNotIn("带走", str(self.view()["public"]))

    def test_recommend_and_exile_pk_allow_an_interrupt(self):
        self.new_game(12, WHITE_GUARD, election=True)
        self.first_night()
        for seat in range(1, 13):
            self.act(seat, "join", int(seat == 3))
        self.act(3, "order", 2)
        self.speeches("speech")
        self.assertEqual(self.r.phase, "recommend")
        self.assertIn("explode_take", self.actions(4))
        self.act(3, "recommend", 0)
        for seat in range(1, 13):
            self.act(seat, "vote", {1: 9, 2: 10}.get(seat, 0))
        self.assertEqual(self.r.phase, "exile_pk")
        self.act(4, "explode_take", 10)
        self.advance("guard")
        self.assertNotIn(10, self.view()["alive"])

    def test_eleven_players_retire_badge_after_one_explosion_and_guard_is_not_dual(self):
        self.new_game(11, WHITE_GUARD, election=True)
        self.act(11, "guard", 0)
        self.advance("wolf")
        self.assertEqual(self.view(3)["marks"], {1: "狼队", 2: "狼队"})
        self.act(3, "wolf", 0)
        self.advance("witch")
        self.act(9, "skip")
        self.advance("seer")
        self.act(8, "seer", 3)
        self.act(8, "ack_seer")
        self.advance("hunter")
        self.act(10, "ack_hunter")
        self.advance("join")
        self.act(3, "explode")
        self.act(3, "speak")
        self.assertIn("单爆吞警徽", str(self.view()["public"]))
        self.assertEqual(self.r.phase, "guard")
        self.r._remove([4, 5, 6, 7])
        self.assertTrue(self.r._end_if_won(self.now))
        self.assertEqual(self.r.winner, "狼人")


class GraveTests(GameCase):
    def setUp(self):
        self.new_game(12, WHITE_GRAVE)

    def to_grave(self, kill=0, *, wolf=1, witch=("skip", None)):
        self.assertEqual(self.r.phase, "wolf")
        self.act(wolf, "wolf", kill)
        self.advance("witch")
        self.act(10, *witch)
        self.advance("seer")
        self.act(9, "seer", min(self.view()["alive"]))
        self.act(9, "ack_seer")
        self.advance("grave")

    def finish_night(self):
        self.act(12, "ack_grave")
        self.advance("hunter")
        if 11 in self.view()["alive"]:
            self.act(11, "ack_hunter")
        self.advance()

    def first_exile(self, target):
        self.to_grave()
        self.finish_night()
        self.speeches("speech")
        self.vote(target)
        if target:
            self.speeches("last_words")
            if target == 11:
                self.act(11, "shoot", 6)
            self.advance("wolf")

    def test_first_night_still_requires_ack_and_old_cue_is_not_retained(self):
        self.to_grave()
        self.assertIn("首夜", str(self.view(12)["notes"]))
        self.assertEqual(self.view(12)["result"], dict(kind="grave", target=None, camp=None))
        self.assertEqual(self.view(12)["actions"], [
            dict(action="ack_grave", label="已知晓，结束查看", choices=[])])
        for seat, action, value in ((11, "ack_grave", None), (12, "ack_hunter", None), (12, "ack_grave", 0)):
            with self.assertRaises(ValueError):
                self.act(seat, action, value)
        self.assertFalse(self.r.tick(self.now + 180))
        self.now += 180
        self.assertEqual(self.view(12)["result"]["kind"], "grave")
        self.act(12, "ack_grave")
        self.assertFalse(self.view(12)["actions"] or self.view(12)["notes"])
        self.assertIsNone(self.view(12)["result"])
        self.assertIsNone(self.view(12)["role_info"])
        with self.assertRaises(ValueError):
            self.act(12, "ack_grave")
        self.advance("hunter")
        self.assertEqual(self.view()["prompt"], "守墓人请闭眼。猎人请睁眼，查看开枪状态。")

    def test_exact_last_exile_only_in_keeper_view_not_in_private_history(self):
        for target, camp in ((4, "狼人"), (11, "好人"), (5, "好人")):
            with self.subTest(target=target):
                self.new_game(12, WHITE_GRAVE)
                self.first_exile(target)
                self.to_grave()
                for viewer in (None, *range(1, 12)):
                    view = self.view(viewer)
                    self.assertIsNone(view["result"])
                    self.assertIsNone(view["role_info"])
                    self.assertFalse(view["actions"] or view["notes"])
                    self.assertNotIn("属于", str(view))
                result = dict(kind="grave", target=target, camp=camp)
                self.assertEqual(self.view(12)["result"], result)
                self.assertEqual(self.view(12)["role_info"], result)
                self.assertIn(f"{target}号属于{camp}阵营", str(self.view(12)["notes"]))
                self.view(12)["result"].clear()
                self.assertEqual(self.view(12)["result"], result)
                self.assertNotIn("属于", str(self.view(12)["private"]))
                self.assertNotIn("属于", str(self.r.timeline))
                before = self.view()
                self.act(12, "ack_grave")
                self.assertEqual(before, self.view())
                self.assertIsNone(self.view(12)["result"])
                self.assertFalse(self.r.tick(self.now + 11.99))
                self.assertTrue(self.r.tick(self.now + 12))

    def test_abstention_repeated_tie_and_all_explosions_clear_previous_exile(self):
        for mode in ("abstain", "tie", "explode", "explode_take", "pk_explode"):
            with self.subTest(mode=mode):
                self.new_game(12, WHITE_GRAVE)
                self.first_exile(5)
                self.to_grave()
                self.assertEqual(self.view(12)["result"]["target"], 5)
                self.finish_night()
                if mode.startswith("explode"):
                    self.act(4, mode, 6 if mode == "explode_take" else None)
                    if mode == "explode_take":
                        self.advance("wolf")
                else:
                    self.speeches("speech")
                    if mode == "abstain":
                        self.vote(0)
                    else:
                        for seat in self.view()["alive"]:
                            self.act(seat, "vote", {1: 7, 2: 8}.get(seat, 0))
                        if mode == "pk_explode":
                            self.act(2, "explode")
                        else:
                            self.speeches("exile_pk")
                            for seat in self.view()["alive"]:
                                if seat not in (7, 8):
                                    self.act(seat, "vote", {1: 7, 2: 8}.get(seat, 0))
                self.to_grave()
                self.assertEqual(self.view(12)["result"], dict(kind="grave", target=None, camp=None))
                self.assertIn("昨天没有投票放逐结果", str(self.view(12)["notes"]))

    def test_night_death_and_hunter_shot_are_not_ballot_results(self):
        self.to_grave(11)
        self.finish_night()
        self.act(11, "shoot", 6)
        self.advance("last_words")
        self.speeches("last_words")
        self.speeches("speech")
        self.vote(0)
        self.to_grave()
        self.assertIsNone(self.view(12)["result"]["target"])

    def test_dead_keeper_still_gets_same_cue_and_minimum_wait_without_disclosure(self):
        for fast in (False, True):
            with self.subTest(fast=fast):
                self.new_game(12, WHITE_GRAVE)
                self.to_grave()
                self.r.fast_demo = fast
                reference = self.view()
                self.assertEqual(reference["prompt"], "预言家请闭眼。守墓人请睁眼，查看昨日报告。")
                self.new_game(12, WHITE_GRAVE)
                self.r._remove([12])
                self.to_grave()
                self.r.fast_demo = fast
                # Only the public list of previously eliminated seats differs.
                self.assertEqual(self.view(), dict(reference, alive=list(range(1, 12))))
                self.assertIsNone(self.view(12)["role_info"])
                self.assertIsNone(self.view(12)["result"])
                self.assertFalse(self.view(12)["actions"] or self.view(12)["notes"])
                deadline = self.now + (2 if fast else 12)
                self.assertFalse(self.r.tick(deadline - .01))
                self.assertTrue(self.r.tick(deadline))
                self.assertEqual(self.r.phase, "hunter")

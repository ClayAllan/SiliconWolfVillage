"""Synthetic, offline cases. Default deal: 1–3 pack, 4 mechanical, 5–8 villagers,
9 medium, 10 witch, 11 hunter, 12 guard. No identity depends on display names.
"""

from random import Random
from unittest import TestCase

from engine.club_boards import MECHANICAL, roles_for, rules_for
from engine.club_mechanical import settle
from engine.club_referee import Referee


ROLES = ["狼人"] * 3 + ["机械狼"] + ["平民"] * 4 + ["通灵师", "女巫", "猎人", "守卫"]


class MechanicalRefereeTests(TestCase):
    def setUp(self):
        self.new_game()

    def new_game(self, *, election=False, spacing=False):
        self.now = 0
        self.r = Referee(ROLES, 0, board=MECHANICAL, election=election, night_spacing=spacing)
        self.r._game.rng.seed(123)

    def view(self, seat=None):
        return self.r.view(seat, self.now)

    def act(self, who, action, value=None):
        self.r.act(who, action, value, self.now)

    def actions(self, seat):
        return [a["action"] for a in self.view(seat)["actions"]]

    def advance(self, phase):
        self.now += 45
        self.assertTrue(self.r.tick(self.now), self.r.phase)
        self.assertEqual(self.r.phase, phase)

    def to_mechanic(self, kill=0, guard=0, wolf=1):
        self.act(12, "guard", guard)
        self.advance("wolf")
        if wolf:
            self.act(wolf, "wolf", kill)
        self.advance("mechanic")

    def learn(self, target):
        self.act(4, "learn", target)
        if target:
            self.assertEqual(self.actions(4), ["ack_learn"])
            self.assertEqual(self.view(4)["result"], dict(kind="learn", target=target, role=ROLES[target-1]))
            self.act(4, "ack_learn")
        self.assertEqual(self.actions(4), [])

    def check(self, target=4, witch=("skip", None)):
        self.advance("witch")
        self.act(10, *witch)
        self.advance("medium")
        self.act(9, "seer", target)
        identity = self.view(9)["result"]["camp"]
        self.act(9, "ack_seer")
        return identity

    def to_guns(self):
        self.advance("hunter")
        self.act(11, "ack_hunter")
        self.advance("mechanic_gun")
        if self.actions(4):
            self.act(4, "ack_hunter")

    def test_deal_and_separate_pack_without_information_disclosure(self):
        self.assertCountEqual(roles_for(12, MECHANICAL), ROLES)
        with self.assertRaises(ValueError):
            Referee(ROLES, 0)
        with self.assertRaises(ValueError):
            Referee(roles_for(12), 0, board=MECHANICAL)
        self.act(12, "guard", 0)
        self.advance("wolf")
        pack = self.view(1)["role_info"]
        self.assertEqual([p["seat"] for p in pack["wolves"]], [1, 2, 3])
        self.assertEqual((pack["total"], pack["alive"]), (3, 3))
        self.assertFalse(self.actions(4) or self.view(4)["marks"] or self.view(4)["role_info"])
        with self.assertRaises(ValueError):
            self.act(4, "wolf", 5)
        self.act(1, "wolf", 4)
        self.advance("mechanic")
        self.assertFalse(self.view(4)["role_info"]["hasKnife"])
        with self.assertRaises(ValueError):
            self.act(4, "learn", 4)
        self.act(4, "learn", 10)
        with self.assertRaises(ValueError):
            self.act(4, "learn", 9)
        self.assertFalse(self.r.tick(100))
        for seat in (1, 9, 10, None):
            view = self.view(seat)
            self.assertFalse(view["role_info"] or view["actions"] or view["result"] or view["notes"])
            self.assertNotIn("学习", str(view))
        self.act(4, "ack_learn")
        self.assertEqual(self.check(), "女巫")
        self.to_guns()
        self.advance("death")
        self.assertNotIn(4, self.view()["alive"])

    def test_delayed_learning_and_true_identity_on_the_same_night(self):
        self.to_mechanic()
        self.learn(0)
        self.assertEqual(self.check(), "机械狼")
        self.to_guns()
        self.advance("speech")
        self.assertNotIn("explode", self.actions(4))
        with self.assertRaises(ValueError):
            self.act(4, "explode")
        self.r._night(self.now)
        self.to_mechanic()
        self.learn(9)
        self.assertEqual(self.check(), "通灵师")
        history = self.view(9)["role_info"]["checks"]
        self.assertEqual(history, [dict(round=1, target=4, camp="机械狼"), dict(round=2, target=4, camp="通灵师")])
        history.clear()
        self.assertEqual(len(self.view(9)["role_info"]["checks"]), 2)
        self.r._night(self.now)
        self.to_mechanic()
        self.assertEqual(self.view(4)["role_info"]["checks"], [])
        self.act(4, "seer", 10)
        self.assertEqual(self.view(4)["result"], dict(kind="seer", target=10, camp="女巫"))
        self.assertIsNone(self.view(9)["result"])
        self.assertEqual(self.actions(4), ["ack_seer"])
        self.act(4, "ack_seer")
        self.assertEqual(self.check(1), "狼人")

    def test_all_six_abilities_share_the_same_public_night(self):
        cues = []
        for target in (0, 1, 5, 9, 10, 11, 12):
            self.new_game()
            self.to_mechanic()
            self.learn(target)
            identity = self.check()
            self.assertEqual(identity, ROLES[target-1] if target else "机械狼")
            self.to_guns()
            cues.append(self.view())
        for item in cues:
            self.assertEqual(item, cues[0])
            self.assertEqual(item["prompt"], "猎人请闭眼。机械狼请睁眼，确认开枪状态。")

    def test_guard_can_protect_self_cannot_repeat_and_blocks_poison_without_rebound(self):
        self.to_mechanic()
        self.learn(12)
        self.r._night(self.now)
        self.to_mechanic(kill=4)
        self.act(4, "guard", 4)
        self.check(witch=("poison", 4))
        self.to_guns()
        self.advance("speech")
        self.assertEqual(self.view()["alive"], list(range(1, 13)))
        self.assertFalse(self.r._game.roles[10].poison_available)
        self.r._night(self.now)
        self.to_mechanic()
        self.assertEqual(self.view(4)["role_info"]["previous"], 4)
        with self.assertRaises(ValueError):
            self.act(4, "guard", 4)
        self.act(4, "guard", 6)
        self.assertEqual(settle(dict(wolf_kill=6, mechanic_guard=6, witch_save=6)), {6: "wolf"})
        self.assertEqual(settle(dict(wolf_kill=6, guard_target=6, mechanic_guard=6)), {})

    def test_independent_poison_once_and_hunter_gun_state(self):
        self.to_mechanic()
        self.learn(10)
        self.check(witch=("poison", 6))
        self.r._night(self.now)
        self.to_mechanic(guard=11)
        self.act(4, "poison", 11)
        self.check()
        self.advance("hunter")
        self.assertFalse(self.view(11)["result"]["canShoot"])
        self.act(11, "ack_hunter")
        self.advance("mechanic_gun")
        self.advance("death")
        self.assertEqual(self.actions(11), [])
        self.r._night(self.now)
        self.to_mechanic()
        self.assertEqual(self.actions(4), ["ack_mechanic"])

    def test_inherited_knife_and_stored_poison_share_one_turn(self):
        self.to_mechanic()
        self.learn(10)
        self.r._remove([1, 2, 3])
        self.assertIsNone(self.r._game.check_winner())
        self.r._night(self.now)
        self.to_mechanic(wolf=None)
        self.assertTrue(self.view(4)["role_info"]["hasKnife"])
        self.act(4, "mechanic_kill", 5)
        self.assertEqual(self.actions(4), ["poison", "skip"])
        with self.assertRaises(ValueError):
            self.act(4, "mechanic_kill", 7)
        self.act(4, "poison", 6)
        self.check()
        self.to_guns()
        self.advance("death")
        self.assertEqual(self.r._deaths, {5: "wolf", 6: "poison"})

    def test_extra_knife_once_different_targets_and_legal_rescue(self):
        self.to_mechanic()
        self.learn(1)
        self.r._remove([1, 2, 3])
        self.r._night(self.now)
        self.to_mechanic(wolf=None)
        self.act(4, "mechanic_kill", 6)
        self.act(4, "pierce", 0)
        self.r._night(self.now)
        self.to_mechanic(wolf=None, guard=5)
        self.act(4, "mechanic_kill", 6)
        with self.assertRaises(ValueError):
            self.act(4, "pierce", 6)
        self.act(4, "pierce", 5)
        self.advance("witch")
        self.assertEqual(self.view(10)["role_info"]["kills"], [5, 6])
        self.assertEqual([c["value"] for c in self.view(10)["actions"][0]["choices"]], [5, 6])
        self.act(10, "antidote", 5)
        with self.assertRaises(ValueError):
            self.act(10, "antidote", 6)
        self.assertEqual(settle(self.r._game.night), {6: "wolf"})
        self.assertEqual(settle(dict(wolf_kill=6, pierce=5, guard_target=5, witch_save=6)), {5: "wolf"})
        self.r._night(self.now)
        self.to_mechanic(wolf=None)
        self.act(4, "mechanic_kill", 6)
        self.assertEqual(self.actions(4), [])

    def test_hunter_learning_is_immediate_but_poison_disables_it(self):
        self.to_mechanic(kill=4)
        self.learn(11)
        self.check(witch=("poison", 4))
        self.advance("hunter")
        self.act(11, "ack_hunter")
        self.advance("mechanic_gun")
        self.assertFalse(self.view(4)["result"]["canShoot"])
        self.act(4, "ack_hunter")
        self.advance("death")
        self.assertEqual(self.actions(4), [])

    def test_chain_in_both_directions_and_terminal_priority(self):
        for shooter, other in ((4, 11), (11, 4)):
            self.new_game()
            self.to_mechanic(kill=shooter)
            self.learn(11)
            self.check()
            self.to_guns()
            self.advance("death")
            self.act(shooter, "shoot", other)
            self.advance("death")
            self.assertIn(f"{shooter}号开枪，{other}号出局。", self.view()["prompt"])
            self.act(other, "shoot", 5)
            self.advance("death")
            self.assertEqual(self.actions(5), [])
            self.advance("last_words")
            self.assertNotIn(5, self.view()["alive"])
        self.new_game()
        self.to_mechanic(kill=11)
        self.learn(11)
        self.check()
        self.to_guns()
        self.advance("death")
        self.r._remove([1, 2, 3])
        self.act(11, "shoot", 4)
        self.advance("end")
        self.assertEqual(self.r.winner, "好人")
        self.assertFalse(self.actions(4))

    def test_last_pack_explosion_retains_one_normal_knife_before_handover(self):
        self.to_mechanic()
        self.learn(5)
        self.check()
        self.to_guns()
        self.advance("speech")
        self.r._remove([1, 2])
        self.act(3, "explode")
        self.to_mechanic(wolf=3, kill=6)
        self.assertFalse(self.view(4)["role_info"]["hasKnife"])
        self.assertEqual(self.actions(4), ["ack_mechanic"])
        self.r._night(self.now)
        self.to_mechanic(wolf=None)
        self.assertEqual(self.actions(4), ["mechanic_kill"])

    def test_public_morning_report_follows_election_or_explosion_last_words(self):
        for path in ("immediate", "elected", "exploded", "peaceful"):
            with self.subTest(path=path):
                race = path in ("elected", "exploded")
                self.new_game(election=race)
                self.to_mechanic(kill=0 if path == "peaceful" else 8)
                self.learn(0)
                self.check(witch=("skip", None) if path == "peaceful" else ("poison", 5))
                self.to_guns()
                if race:
                    self.advance("join")
                    self.assertNotIn("昨夜", self.view()["prompt"])
                    if path == "exploded":
                        self.act(1, "explode")
                        self.assertNotIn("昨夜", self.view()["prompt"])
                        self.act(1, "speak")
                    else:
                        for seat in range(1, 13):
                            self.act(seat, "join", int(seat == 2))
                        self.assertIn("2号当选警长", self.view()["prompt"])
                else:
                    self.advance("speech" if path == "peaceful" else "death")
                expected = "昨夜是平安夜。" if path == "peaceful" else "昨夜出局的是5号、8号。"
                prompt = self.view()["prompt"]
                self.assertEqual(prompt.count(expected), 1)
                self.assertNotIn("毒", prompt)
                self.assertNotIn("刀", prompt)

    def test_badge_and_night_order_on_each_mechanical_board(self):
        labels = {"guard": "守卫", "wolf": "普狼", "mechanic": "机械狼", "witch": "女巫",
                  "medium": "通灵师", "hunter": "猎人验枪", "mechanic_gun": "机械狼验枪"}
        for size, explosions in ((9, 1), (10, 1), (11, 2), (12, 2)):
            with self.subTest(size=size):
                self.now = 0
                self.r = Referee(roles_for(size, MECHANICAL), 0, board=MECHANICAL)
                seats = self.r._game.role_seats
                machine = seats["机械狼"]
                order = list(labels) if size >= 11 else list(labels)[1:]
                self.assertEqual(tuple(labels[p] for p in order), rules_for(size, MECHANICAL).night_order)
                for wolf in range(1, explosions + 1):
                    self.assertEqual(self.r.phase, order[0])
                    if size >= 11:
                        self.act(seats["守卫"], "guard", 0)
                        self.advance("wolf")
                    else:
                        self.assertIn("天黑请闭眼。狼人请睁眼", self.view()["prompt"])
                        self.assertNotIn("守卫", self.view()["prompt"])
                    self.assertEqual(self.view(wolf)["role_info"]["total"], 2 if size < 11 else 3)
                    self.assertFalse(self.actions(machine))
                    self.act(wolf, "wolf", 0)
                    self.advance("mechanic")
                    self.act(machine, "learn", 0)
                    self.advance("witch")
                    self.act(seats["女巫"], "skip")
                    self.advance("medium")
                    self.act(seats["通灵师"], "seer", machine)
                    self.assertEqual(self.view(seats["通灵师"])["result"]["camp"], "机械狼")
                    self.act(seats["通灵师"], "ack_seer")
                    self.advance("hunter")
                    self.act(seats["猎人"], "ack_hunter")
                    self.advance("mechanic_gun")
                    self.advance("join")
                    self.assertNotIn("explode", self.actions(machine))
                    self.act(wolf, "explode")
                    self.act(wolf, "speak")
                    self.assertEqual(self.r.phase, order[0])
                    if wolf < explosions:
                        self.assertIn("警长竞选顺延", self.r.prompt)
                self.assertIn(("双" if explosions == 2 else "单") + "爆吞警徽", str(self.view()["public"]))

    def test_every_eleven_seat_endgame_counts_the_original_guard_on_both_sides(self):
        roles = roles_for(11, MECHANICAL)
        Random(123).shuffle(roles)
        game = Referee(roles, 0, board=MECHANICAL)._game
        game.roles[game.role_seats["机械狼"]].learn(game, game.role_seats["守卫"])
        for mask in range(1 << 11):
            alive = set()
            for seat, player in game.players.items():
                player["alive"] = bool(mask & (1 << (seat - 1)))
                if player["alive"]:
                    alive.add(player["role"])
            expected = None
            if not alive.intersection({"机械狼", "狼人"}):
                expected = "好人"
            elif "守卫" not in alive and ("平民" not in alive or not alive.intersection({"猎人", "女巫", "通灵师"})):
                expected = "狼人"
            self.assertEqual(game.check_winner(), expected, alive)
        for size, board in ((11, None), (12, None), (12, MECHANICAL)):
            roles = roles_for(size, board)
            referee = Referee(roles, 0, board=board)
            referee._remove([s for s, role in enumerate(roles, 1) if role == "平民"])
            self.assertEqual(referee._game.check_winner(), "狼人")

    def test_dual_guard_keeps_election_open_until_an_edge_is_really_lost(self):
        for guard_dead in (False, True):
            self.now = 0
            self.r = Referee(roles_for(11, MECHANICAL), 0, board=MECHANICAL)
            self.r._remove([5, 6])
            self.r._game.night = {"wolf_kill": 7, "witch_poison": 11 if guard_dead else None}
            self.r._settle_dawn(0)
            if guard_dead:
                self.assertEqual(self.r.winner, "狼人")
                self.assertEqual(self.r.phase, "end")
            else:
                self.assertEqual(self.r.phase, "join")
                self.assertNotIn("昨夜", self.view()["prompt"])
                for seat in self.view()["alive"]:
                    self.act(seat, "join", 0)
                self.assertEqual(self.r.phase, "death")
                self.advance("last_words")
                self.act(7, "speak")
                for _ in self.view()["alive"]:
                    self.act(self.r.speaker, "speak")
                self.assertEqual(self.r.phase, "vote")
                for seat in self.view()["alive"]:
                    self.act(seat, "vote", 11 if seat != 11 else 0)
                self.assertEqual(self.r.winner, "狼人")

    def test_long_closing_calls_cover_poll_and_full_silence(self):
        self.new_game(spacing=True)
        for expected in ("guard", "wolf", "mechanic", "witch", "medium", "hunter", "mechanic_gun"):
            self.assertEqual(self.r.phase, expected)
            if expected in ("witch", "hunter"):
                self.assertTrue(self.r.closing(self.now + 7.9))
                self.assertFalse(self.r.closing(self.now + 8))
            self.now += 10
            for actor in range(1, 13):
                while self.actions(actor):
                    move = self.view(actor)["actions"][0]
                    options = move["choices"]
                    self.act(actor, move["action"], options[0]["value"] if options else None)
            self.now += 45
            self.assertTrue(self.r.tick(self.now))
        self.assertEqual(self.r.phase, "closing")
        self.assertFalse(self.r.tick(self.now + 7.9))
        self.assertTrue(self.r.tick(self.now + 8))

    def test_randomized_tables_with_gaps_and_no_private_leaks(self):
        for seed in range(24):
            rng = Random(seed)
            size = 12 if seed < 12 else 9 + seed % 3
            roles = roles_for(size, MECHANICAL)
            rng.shuffle(roles)
            self.r = Referee(roles, 0, board=MECHANICAL, election=bool(seed % 2), night_spacing=True)
            self.r._game.rng.seed(seed)
            self.r.fast_demo = bool(seed % 3)
            self.now = 0
            for _ in range(900):
                if self.r.winner:
                    break
                public = self.view()
                self.assertFalse(any(public[k] for k in ("private", "marks", "actions", "role_info", "result")))
                if public["phase"] == "closing":
                    for seat in range(1, size + 1):
                        self.assertEqual(self.view(seat), public)
                for seat in rng.sample(range(1, size + 1), size):
                    moves = [a for a in self.view(seat)["actions"] if a["action"] != "explode"]
                    if moves:
                        action = rng.choice(moves)
                        options = action["choices"]
                        self.act(seat, action["action"], rng.choice(options)["value"] if options else None)
                        break
                else:
                    self.now += 45
                    self.r.tick(self.now)
            self.assertIn(self.r.winner, ("狼人", "好人"), seed)
            self.assertTrue(all(len(line) <= 120 and line.isprintable() for line in self.r.timeline))

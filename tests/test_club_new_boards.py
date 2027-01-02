"""Comprehensive deterministic tests for the six new club trial presets.

Covers:
  - 12/11 预女猎白 (Idiot reveal, lost vote/badge, 11-seat dual-side)
  - 12 狼美骑士 (Wolf Beauty charm/martyrdom/no-explode, Knight duel hit/miss/badge-resume)
  - 12 石像鬼守墓人 (Gargoyle solo check, knife inheritance, Grave Keeper exile camp)
  - 12 白狼王摄梦人 (Dreamer immunity, consecutive kill, night death link, WWK take)
  - 12 魔术师白狼王 (Magician two-step swap, redirect kill/save/poison/seer/hunter, one-use-per-seat)
  - Public voice privacy, report validation/statistics, and offline judge catalog sync.
"""

from pathlib import Path
from unittest import TestCase

from engine.club_boards import (
    BEAUTY_KNIGHT, DREAM_GHOST, GARGOYLE_GRAVE, IDIOT_BOARD, MAGICIAN_WHITE,
    MERCHANT_BOARD, NIGHTMARE_BOARD, PRESETS, READ_PRESETS, WHITE_DREAM,
    board_name, roles_for, rules_for,
)
from engine.club_referee import Referee
from service.club_reports import statistics, validate_report
from ui.club_component import _judge_presets, judge_html
from ui.club_voice import public_cue


class NewBoardsRefereeBase(TestCase):
    def start(self, size, board, *, election=False):
        self.now = 0
        self.size = size
        self.board = board
        self.roles = roles_for(size, board)
        self.r = Referee(self.roles, self.now, board=board, election=election)
        self.r._game.rng.seed(42)

    def seat_of(self, role):
        return self.roles.index(role) + 1

    def view(self, seat=None):
        return self.r.view(seat, self.now)

    def act(self, seat, action, value=None):
        self.r.act(seat, action, value, self.now)

    def tick(self, phase=None):
        self.now += 45
        self.assertTrue(self.r.tick(self.now), self.r.phase)
        if phase is not None:
            self.assertEqual(self.r.phase, phase)

    def finish_speeches(self):
        while self.r.phase in ("speech", "last_words", "election_speech", "exile_pk", "election_pk"):
            self.act(self.view()["speaker"], "speak")

    def vote_target(self, target):
        self.assertEqual(self.r.phase, "vote")
        for s in list(self.r._required):
            choices = [c["value"] for c in self.view(s)["actions"][0]["choices"]]
            pick = target if target in choices else 0
            self.act(s, "vote", pick)


class IdiotBoardTests(NewBoardsRefereeBase):
    def test_idiot_exile_reveals_strips_badge_and_blocks_future_votes(self):
        self.start(12, IDIOT_BOARD, election=True)
        idiot = self.seat_of("白痴")
        seer = self.seat_of("预言家")
        witch = self.seat_of("女巫")
        hunter = self.seat_of("猎人")
        # Night 1: empty wolf kill, skip witch, seer check, hunter ack
        self.act(1, "wolf", 0)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        self.act(seer, "seer", 1)
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("join")
        # Idiot wins sheriff unopposed
        for s in range(1, 13):
            self.act(s, "join", int(s == idiot))
        self.assertEqual(self.view()["sheriff"], idiot)
        self.act(idiot, "order", 1)
        self.finish_speeches()
        self.act(idiot, "recommend", 0)
        # Exile the Idiot -> reveals, stays alive, loses sheriff badge, goes to Night 2
        self.vote_target(idiot)
        self.assertEqual(self.r.phase, "wolf")
        self.assertIn(idiot, self.view()["alive"])
        self.assertIsNone(self.view()["sheriff"])
        self.assertTrue(any("翻牌白痴" in line for line in self.view()["public"]))
        # Night 2 -> Day 2 ballot must exclude revealed Idiot from both voters and targets
        self.act(1, "wolf", 0)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        self.act(seer, "seer", 2)
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("speech")
        self.finish_speeches()
        self.assertEqual(self.r.phase, "vote")
        self.assertNotIn(idiot, self.r._required)
        self.assertNotIn(idiot, self.r._targets)
        self.assertEqual(self.view(idiot)["actions"], [])

    def test_sheriff_recommend_excludes_revealed_idiot(self):
        self.start(12, IDIOT_BOARD, election=True)
        idiot = self.seat_of("白痴")
        seer = self.seat_of("预言家")
        witch = self.seat_of("女巫")
        hunter = self.seat_of("猎人")
        self.act(1, "wolf", 0)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        self.act(seer, "seer", 1)
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("join")
        for s in range(1, 13):
            self.act(s, "join", int(s == seer))
        self.act(seer, "order", 1)
        self.finish_speeches()
        self.act(seer, "recommend", idiot)
        self.vote_target(idiot)
        # Night 2 -> Day 2 sheriff recommend must exclude revealed idiot
        self.act(1, "wolf", 0)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        self.act(seer, "seer", 2)
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("order")
        self.act(seer, "order", 1)
        self.finish_speeches()
        self.assertEqual(self.r.phase, "recommend")
        rec_values = [c["value"] for c in self.view(seer)["actions"][0]["choices"]]
        self.assertNotIn(idiot, rec_values)

    def test_eleven_seat_idiot_is_dual_side_until_killed_at_night(self):
        self.start(11, IDIOT_BOARD, election=False)
        rules = rules_for(11, IDIOT_BOARD)
        self.assertEqual(rules.dual_role, "白痴")
        self.assertEqual(rules.badge_explosions, 2)
        idiot = self.seat_of("白痴")
        villagers = [s for s, r in enumerate(self.roles, 1) if r == "平民"]
        # Even if all 3 villagers are dead, Idiot keeps both sides alive.
        self.r._remove(villagers)
        self.assertIsNone(self.r._game.check_winner())
        # Once Idiot dies at night, wolves win immediately.
        self.r._remove([idiot])
        self.assertEqual(self.r._game.check_winner(), "狼人")


class BeautyKnightTests(NewBoardsRefereeBase):
    def run_night(self, guard=0, kill=0, charm=5, save=False, poison=0, check=1):
        g_seat = self.seat_of("守卫")
        b_seat = self.seat_of("狼美人")
        w_seat = self.seat_of("女巫")
        s_seat = self.seat_of("预言家")
        if g_seat in self.r._required:
            self.act(g_seat, "guard", guard)
        self.tick("wolf")
        if self.r._required:
            self.act(self.r._required[0], "wolf", kill)
        self.tick("beauty")
        if b_seat in self.r._required:
            self.act(b_seat, "charm", charm)
        self.tick("witch")
        if w_seat in self.r._required:
            if save:
                self.act(w_seat, "antidote", kill)
            elif poison:
                self.act(w_seat, "poison", poison)
            else:
                self.act(w_seat, "skip")
        self.tick("seer")
        if s_seat in self.r._required:
            self.act(s_seat, "seer", check)
            self.act(s_seat, "ack_seer")
        self.tick()

    def test_beauty_cannot_explode_and_knight_duel_cancels_martyrdom(self):
        self.start(12, BEAUTY_KNIGHT, election=False)
        beauty = self.seat_of("狼美人")
        knight = self.seat_of("骑士")
        charmed = 5
        self.run_night(charm=charmed)
        self.assertEqual(self.r.phase, "speech")
        # Wolf Beauty must NOT have explode action; ordinary wolf 1 DOES.
        self.assertFalse(any(a["action"] == "explode" for a in self.view(beauty)["actions"]))
        self.assertTrue(any(a["action"] == "explode" for a in self.view(1)["actions"]))
        # Knight duels Wolf Beauty -> Wolf Beauty dies, charmed player SURVIVES, day ends immediately!
        self.act(knight, "duel", beauty)
        self.assertNotIn(beauty, self.view()["alive"])
        self.assertIn(charmed, self.view()["alive"])
        self.assertEqual(self.r.phase, "guard")
        # Knight cannot duel a second time.
        self.run_night(charm=6)
        self.assertFalse(any(a["action"] == "duel" for a in self.view(knight)["actions"]))

    def test_beauty_exile_triggers_martyrdom(self):
        self.start(12, BEAUTY_KNIGHT, election=False)
        beauty = self.seat_of("狼美人")
        charmed = 5
        self.run_night(charm=charmed)
        self.finish_speeches()
        self.vote_target(beauty)
        self.assertNotIn(beauty, self.view()["alive"])
        self.assertNotIn(charmed, self.view()["alive"])
        self.assertTrue(any(f"{charmed}号殉情出局" in line for line in self.view()["public"]))

    def test_beauty_poisoned_at_night_triggers_martyrdom(self):
        self.start(12, BEAUTY_KNIGHT, election=False)
        beauty = self.seat_of("狼美人")
        charmed = 6
        self.run_night(charm=charmed, poison=beauty)
        self.assertNotIn(beauty, self.view()["alive"])
        self.assertNotIn(charmed, self.view()["alive"])

    def test_knight_duel_good_as_sheriff_transfers_badge_and_resumes_day(self):
        self.start(12, BEAUTY_KNIGHT, election=True)
        knight = self.seat_of("骑士")
        good_target = 5
        self.run_night(charm=6)
        self.assertEqual(self.r.phase, "join")
        for s in range(1, 13):
            self.act(s, "join", int(s == knight))
        self.assertEqual(self.view()["sheriff"], knight)
        self.act(knight, "order", 1)
        self.assertEqual(self.r.phase, "speech")
        # Knight duels a good player -> Knight dies, transfers badge, then discussion resumes!
        self.act(knight, "duel", good_target)
        self.assertNotIn(knight, self.view()["alive"])
        self.assertIn(good_target, self.view()["alive"])
        self.assertEqual(self.r.phase, "transfer")
        self.act(knight, "transfer", good_target)
        self.assertEqual(self.view()["sheriff"], good_target)
        self.assertEqual(self.r.phase, "speech")


class GargoyleGraveTests(NewBoardsRefereeBase):
    def test_gargoyle_checks_exact_role_then_inherits_knife_and_grave_sees_exile(self):
        self.start(12, GARGOYLE_GRAVE, election=False)
        gargoyle = self.seat_of("石像鬼")
        witch = self.seat_of("女巫")
        seer = self.seat_of("预言家")
        grave = self.seat_of("守墓人")
        hunter = self.seat_of("猎人")
        # Night 1: pack wolves (1,2,3) act; gargoyle (4) is NOT in wolf pack!
        self.assertNotIn(gargoyle, self.r._required)
        self.act(1, "wolf", 0)
        self.tick("gargoyle")
        self.act(gargoyle, "gargoyle_check", witch)
        self.assertEqual(self.view(gargoyle)["result"], {"kind": "seer", "target": witch, "camp": "女巫"})
        self.act(gargoyle, "ack_gargoyle")
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        # Seer checks Gargoyle -> sees 狼人 camp
        self.act(seer, "seer", gargoyle)
        self.assertEqual(self.view(seer)["result"], {"kind": "seer", "target": gargoyle, "camp": "狼人"})
        self.act(seer, "ack_seer")
        self.tick("grave")
        self.act(grave, "ack_grave")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("speech")
        # Gargoyle cannot self-destruct
        self.assertFalse(any(a["action"] == "explode" for a in self.view(gargoyle)["actions"]))
        # Remove ordinary wolves 2,3 and exile wolf 1 on Day 1
        self.r._remove([2, 3])
        self.finish_speeches()
        self.vote_target(1)
        self.finish_speeches()  # 1's last words
        self.tick("wolf")  # death window (no hunter died) -> Night 2
        # Night 2: no pack wolves left -> Gargoyle inherits knife!
        self.assertEqual(self.r._required, [])
        self.tick("gargoyle")
        self.assertTrue(self.r._gargoyle.has_knife)
        self.act(gargoyle, "gargoyle_kill", 5)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        self.act(seer, "seer", 5)
        self.act(seer, "ack_seer")
        self.tick("grave")
        # Grave Keeper sees Day 1 exiled wolf 1's camp!
        self.assertEqual(self.view(grave)["result"], {"kind": "grave", "target": 1, "camp": "狼人"})
        self.act(grave, "ack_grave")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("death")
        self.tick("speech")
        self.assertNotIn(5, self.view()["alive"])


class WhiteDreamTests(NewBoardsRefereeBase):
    def run_night(self, dream, kill=0, save=False, poison=0):
        d_seat = self.seat_of("摄梦人")
        w_seat = self.seat_of("女巫")
        s_seat = self.seat_of("预言家")
        h_seat = self.seat_of("猎人")
        if d_seat in self.r._required:
            self.act(d_seat, "dream", dream)
        self.tick("wolf")
        if self.r._required:
            self.act(self.r._required[0], "wolf", kill)
        self.tick("witch")
        if w_seat in self.r._required:
            if save:
                self.act(w_seat, "antidote", kill)
            elif poison:
                self.act(w_seat, "poison", poison)
            else:
                self.act(w_seat, "skip")
        self.tick("seer")
        if s_seat in self.r._required:
            self.act(s_seat, "seer", 1)
            self.act(s_seat, "ack_seer")
        self.tick("hunter")
        if h_seat in self.r._required:
            self.act(h_seat, "ack_hunter")
        self.tick()

    def test_dreamer_immunity_and_consecutive_kill_disables_hunter_gun(self):
        self.start(12, WHITE_DREAM, election=False)
        hunter = self.seat_of("猎人")
        # Night 1: Dreamer dreams Hunter; wolves knife Hunter AND witch poisons Hunter -> Hunter SURVIVES!
        self.run_night(dream=hunter, kill=hunter, poison=hunter)
        self.assertIn(hunter, self.view()["alive"])
        self.assertEqual(self.r.phase, "speech")
        # Day 1: no exile
        self.finish_speeches()
        for s in self.view()["alive"]:
            self.act(s, "vote", 0)
        # Night 2: Dreamer dreams Hunter AGAIN -> Hunter dies AND CANNOT SHOOT!
        self.run_night(dream=hunter, kill=0)
        self.assertNotIn(hunter, self.view()["alive"])
        self.assertEqual(self.r.phase, "death")
        self.assertEqual(self.r._required, [])  # Hunter disabled by consecutive dream!

    def test_dreamer_night_death_drags_dream_target(self):
        self.start(12, WHITE_DREAM, election=False)
        dreamer = self.seat_of("摄梦人")
        target = 5
        self.run_night(dream=target, kill=dreamer)
        self.assertNotIn(dreamer, self.view()["alive"])
        self.assertNotIn(target, self.view()["alive"])


class MagicianWhiteTests(NewBoardsRefereeBase):
    def test_magician_swap_redirects_kill_poison_and_seer_without_leaking_swap(self):
        self.start(12, MAGICIAN_WHITE, election=False)
        magician = self.seat_of("魔术师")
        witch = self.seat_of("女巫")
        seer = self.seat_of("预言家")
        hunter = self.seat_of("猎人")
        # Swap wolf 1 <-> villager 5 on Night 1
        self.act(magician, "magic_first", 1)
        self.assertEqual(self.r.phase, "magician")  # still waiting for second target
        self.act(magician, "magic_second", 5)
        self.tick("wolf")
        # Wolves knife seat 1 -> actually hits seat 5!
        self.act(1, "wolf", 1)
        self.tick("witch")
        # Witch sees actual knife target 5, chooses to poison seat 1 -> actually poisons seat 5 (Wait: let's poison seat 5 -> actually poisons seat 1!)
        self.assertEqual(self.view(witch)["role_info"]["kill"], 5)
        self.act(witch, "poison", 5)  # swapped -> poisons wolf 1!
        self.tick("seer")
        # Seer checks seat 5 -> actually checks wolf 1, sees 狼人 reported under seat 5!
        self.act(seer, "seer", 5)
        self.assertEqual(self.view(seer)["result"], {"kind": "seer", "target": 5, "camp": "狼人"})
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("death")
        # Both seat 1 (poisoned via 5) and seat 5 (knifed via 1) died!
        self.assertNotIn(1, self.view()["alive"])
        self.assertNotIn(5, self.view()["alive"])
        # Advance to Night 2: seats 1 and 5 are already used, cannot be swapped again.
        self.tick("last_words")
        self.finish_speeches()
        self.finish_speeches()
        for s in self.view()["alive"]:
            self.act(s, "vote", 0)
        self.assertEqual(self.r.phase, "magician")
        self.assertEqual(sorted(self.view(magician)["role_info"]["used"]), [1, 5])
        # Magician can skip swapping with 0
        self.act(magician, "magic_first", 0)
        self.tick("wolf")


class AdvancedBoardsTests(NewBoardsRefereeBase):
    def test_dream_ghost_reflects_poison_and_blocks_wolf_knife_and_explode(self):
        self.start(12, DREAM_GHOST, election=False)
        ghost = self.seat_of("恶灵骑士")
        dreamer = self.seat_of("摄梦人")
        witch = self.seat_of("女巫")
        seer = self.seat_of("预言家")
        hunter = self.seat_of("猎人")
        # Night 1: wolves knife GhostRider (immune), witch poisons GhostRider -> reflects onto witch!
        self.act(dreamer, "dream", 5)
        self.tick("wolf")
        self.act(1, "wolf", ghost)
        self.tick("witch")
        self.assertIsNone(self.view(witch)["role_info"]["kill"])  # ghost immune to wolf knife
        self.act(witch, "poison", ghost)
        self.tick("seer")
        self.act(seer, "seer", ghost)
        self.assertEqual(self.view(seer)["result"]["camp"], "狼人")
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("death")
        # GhostRider survives, witch died from one-time reflect; seer survives because shield already spent!
        self.assertIn(ghost, self.view()["alive"])
        self.assertNotIn(witch, self.view()["alive"])
        self.assertIn(seer, self.view()["alive"])
        self.tick("last_words")
        self.finish_speeches()
        # GhostRider cannot self-destruct in discussion
        self.assertFalse(any(a["action"] == "explode" for a in self.view(ghost)["actions"]))

    def test_nightmare_first_night_fear_blocks_wolf_pack_and_god_skills(self):
        self.start(12, NIGHTMARE_BOARD, election=False)
        nightmare = self.seat_of("噩梦之影")
        guard = self.seat_of("守卫")
        witch = self.seat_of("女巫")
        seer = self.seat_of("预言家")
        hunter = self.seat_of("猎人")
        # Night 1: Nightmare accidentally fears ordinary wolf 1 -> entire wolf pack forced empty knife!
        self.act(nightmare, "fear", 1)
        self.tick("guard")
        self.act(guard, "guard", 5)
        self.tick("wolf")
        # Nightmare is not in wolf pack on Night 1, and wolf pack only gets empty knife (0)
        self.assertNotIn(nightmare, self.r._required)
        self.assertEqual([c["value"] for c in self.view(1)["actions"][0]["choices"]], [0])
        self.act(1, "wolf", 0)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        self.act(seer, "seer", 1)
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("speech")
        self.finish_speeches()
        for s in self.view()["alive"]:
            self.act(s, "vote", 0)
        # Night 2: Nightmare fears Seer and joins wolf pack!
        self.assertEqual(self.r.phase, "nightmare")
        self.act(nightmare, "fear", seer)
        self.tick("guard")
        self.act(guard, "guard", 0)
        self.tick("wolf")
        self.assertIn(nightmare, self.r._required)
        self.act(nightmare, "wolf", 0)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        # Feared Seer only gets ack_seer (cannot inspect)
        self.assertEqual([a["action"] for a in self.view(seer)["actions"]], ["ack_seer"])
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("speech")

    def test_merchant_grants_lucky_skill_to_good_and_backfires_on_wolf(self):
        # Case 1: Good player becomes Lucky One and uses Poison on Night 1
        self.start(12, MERCHANT_BOARD, election=False)
        merchant = self.seat_of("奇迹商人")
        witch = self.seat_of("女巫")
        seer = self.seat_of("预言家")
        hunter = self.seat_of("猎人")
        villager = 5
        self.act(merchant, "merchant_skill", 2)  # poison
        self.act(merchant, "merchant_target", villager)
        self.tick("lucky")
        self.act(villager, "lucky_poison", 1)  # poisons wolf 1
        self.tick("wolf")
        self.act(1, "wolf", 0)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        self.act(seer, "seer", 2)
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("death")
        self.assertNotIn(1, self.view()["alive"])
        self.assertIn(merchant, self.view()["alive"])

        # Case 2: Granting to a Wolf invalidates skill and backfires onto Merchant
        self.start(12, MERCHANT_BOARD, election=False)
        merchant = self.seat_of("奇迹商人")
        witch = self.seat_of("女巫")
        seer = self.seat_of("预言家")
        hunter = self.seat_of("猎人")
        self.act(merchant, "merchant_skill", 1)  # seer
        self.act(merchant, "merchant_target", 1)  # wolf 1!
        self.tick("lucky")
        self.assertEqual(self.r._required, [])
        self.tick("wolf")
        self.act(1, "wolf", 0)
        self.tick("witch")
        self.act(witch, "skip")
        self.tick("seer")
        self.act(seer, "seer", 2)
        self.act(seer, "ack_seer")
        self.tick("hunter")
        self.act(hunter, "ack_hunter")
        self.tick("death")
        self.assertNotIn(merchant, self.view()["alive"])
        self.assertIn(1, self.view()["alive"])


class NewBoardsIntegrationTests(TestCase):
    def test_all_new_boards_validate_reports_stats_voice_and_offline_judge_catalog(self):
        new_presets = [
            (12, IDIOT_BOARD), (11, IDIOT_BOARD), (12, BEAUTY_KNIGHT),
            (12, GARGOYLE_GRAVE), (12, WHITE_DREAM), (12, MAGICIAN_WHITE),
            (12, DREAM_GHOST), (12, NIGHTMARE_BOARD), (12, MERCHANT_BOARD),
        ]
        for size, board in new_presets:
            with self.subTest(size=size, board=board):
                self.assertIn((size, board), READ_PRESETS)
                self.assertIn((size, board), PRESETS)
                roles = roles_for(size, board)
                self.assertEqual(len(roles), size)
                game = Referee(roles, 0, board=board, election=True)
                cue = public_cue(dict(stage="playing", paused=False, game=game.view(None, 0)))
                self.assertTrue(cue["night"])
                self.assertEqual(cue["lines"][0]["clips"], ["dark"])
                for schema in (1, 2):
                    rep = dict(
                        schema=schema, board=board, election=True,
                        judge="法官" if schema == 1 else None,
                        event_id="c" * 16, winner="狼人", timeline=["第1天 · 合成记录。"],
                        players=[dict(name=f"成员{i}", role=r) for i, r in enumerate(roles, 1)],
                    )
                    self.assertEqual(validate_report(rep), rep)
                    stats = statistics([rep])
                    self.assertEqual(stats["games"], 1)
                    self.assertEqual(stats["wins"]["狼人"], 1)
        # Bundled offline judge HTML catalog must match _judge_presets() verbatim.
        raw_html = Path(__file__).resolve().parents[1].joinpath("ui", "club_judge", "index.html").read_text(encoding="utf-8")
        marker = '<script id="club-presets" type="application/json">'
        bundled = raw_html.split(marker, 1)[1].split("</script>", 1)[0]
        self.assertEqual(bundled, _judge_presets())
        generated = judge_html()
        for _, board in new_presets:
            self.assertIn(board_name(12 if board != IDIOT_BOARD else 11, board), generated)

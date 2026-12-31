"""Mobile hand payloads, local practice and fresh command checks for trial decks."""

from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from engine.club_boards import GUARD_ONLY, PRESETS, TRIAL_BOARDS, WHITE_GRAVE, WHITE_GUARD, roles_for
from engine.club_referee import Referee
from service.club_practice import _bot_choice, practice_step
from service.club_table import table_action, table_view
from ui.club_table import _club_face, _hand
from ui.club_ui import _demo
from ui.moon_cards import face_html


def projection(referee, board, seat, *, now=0, move=None, submit=None):
    """Collect the JSON the real hand widget receives, using an engine view."""
    players = referee._game.players
    view = dict(stage="playing", seat=seat, ready=[], read=list(players), controller=False,
                role=players[seat]["role"] if seat else None, seats=[f"成员{i}" for i in players],
                mode="auto", board=board, game=referee.view(seat, now))
    with patch("ui.club_table._widget") as widget:
        widget.return_value.return_value = SimpleNamespace(move=move)
        _hand(view, f"{board}_{seat}_{referee.turn}", submit, seat is None, False, False)
        return widget.return_value.call_args.kwargs["data"]


def king_game():
    r = Referee(roles_for(12, WHITE_GUARD), 0, board=WHITE_GUARD, election=False)
    r._game.rng.seed(4)
    r._remove([5])
    r._discussion(0, None)
    return r


def grave_game(exile):
    r = Referee(roles_for(12, WHITE_GRAVE), 0, board=WHITE_GRAVE, election=False)
    if exile:
        r._remove([exile])
        r._exiled = exile
        r._night(0)
    r._night_step("grave", 0)
    return r


class TrialHandTests(TestCase):
    def test_private_cards_are_scoped_to_club_rules_only(self):
        for board in (WHITE_GUARD, WHITE_GRAVE):
            self.assertIn("竞选只能普通自爆", _club_face("白狼王", 4, board))
            self.assertIn("白狼王带走", _club_face("猎人", 11, board))
        self.assertEqual(_club_face("猎人", 11, None), face_html("猎人", 11))
        self.assertIn("前一天被放逐玩家的阵营", _club_face("守墓人", 12, WHITE_GRAVE))

    @skipUnless((12, WHITE_GUARD) in PRESETS, "Requires White Wolf King")
    def test_only_a_current_action_can_be_submitted_and_bots_never_explode(self):
        r = king_game()
        send = Mock()
        for move in (dict(action="explode_take", value=v) for v in (None, True, 0, 4, 5, 13, "6")):
            with patch("ui.club_table.st.warning") as warn:
                projection(r, WHITE_GUARD, 4, move=move, submit=send)
                warn.assert_called_once()
            send.assert_not_called()
        for viewer in (None, 1, 11):
            with patch("ui.club_table.st.warning"):
                hand = projection(r, WHITE_GUARD, viewer, move=dict(action="explode_take", value=11),
                                  submit=send)
            self.assertNotIn("explode_take", str(hand))
            send.assert_not_called()
        for action, value in (("explode", None), ("explode_take", 11)):
            hand = projection(r, WHITE_GUARD, 4, move=dict(action=action, value=value), submit=send)
            send.assert_called_once_with("game:" + action, value)
            send.reset_mock()
            expected = ("speak", None) if r.speaker == 4 else None
            self.assertEqual(_bot_choice(4, r.view(4, 0)), expected)
            self.assertEqual(hand["seat"], 4)
        r._ballot("vote", r._alive(), r._alive(), 0)
        with patch("ui.club_table.st.warning") as warn:
            projection(r, WHITE_GUARD, 4, move=dict(action="explode_take", value=11), submit=send)
            warn.assert_called_once()
        send.assert_not_called()

    @skipUnless((12, WHITE_GRAVE) in PRESETS, "Requires Grave Keeper")
    def test_grave_result_is_scoped_and_acknowledged_without_public_side_effects(self):
        r = grave_game(4)
        public = projection(r, WHITE_GRAVE, None)
        for viewer in (None, *range(1, 12)):
            hand = projection(r, WHITE_GRAVE, viewer)
            self.assertFalse(any(hand[k] for k in ("actions", "result", "roleInfo", "notes")))
            self.assertNotIn("4号属于", str(hand))
        self.assertFalse(public["back"] or public["face"] or public["seat"])
        self.assertEqual(projection(r, WHITE_GRAVE, 12)["result"],
                         dict(kind="grave", target=4, camp="狼人"))
        r.act(12, "ack_grave", None, 0)
        self.assertEqual(projection(r, WHITE_GRAVE, None), public)
        hand = projection(r, WHITE_GRAVE, 12)
        self.assertFalse(any(hand[k] for k in ("actions", "result", "roleInfo", "notes")))

    def test_every_selectable_trial_role_practice_reaches_archive(self):
        now = 0
        with patch("service.club_table.monotonic", side_effect=lambda: now):
            for size, board in PRESETS:
                if board not in TRIAL_BOARDS:
                    continue
                for role in sorted(set(roles_for(size, board))):
                    with self.subTest(size=size, board=board, role=role):
                        with patch("service.club_table.secrets.SystemRandom.shuffle", return_value=None):
                            club, actors, eid = _demo("auto", size, size >= 10, practice=role, board=board)
                        rid = club.store.read()["events"][eid]["round_id"]
                        player, other = actors["席位"][:2]
                        with self.assertRaises(PermissionError):
                            table_view(club, other, eid, rid)
                        view = table_view(club, player, eid, rid)
                        self.assertEqual(view["role"], role)
                        table_action(club, player, eid, rid, view["token"], "read")
                        club.tables.tables[eid].game._game.rng.seed(104)
                        for step in range(500):
                            now += 30
                            practice_step(club, eid, rid, fast=bool(step % 2))
                            hand = table_view(club, player, eid, rid)
                            if hand["archived"]:
                                break
                            game = hand["game"]
                            if board == GUARD_ONLY:
                                self.assertNotIn(game["phase"], ("hunter", "death"))
                                self.assertNotIn("猎人", game["prompt"])
                            choices = [a for a in game["actions"]
                                       if a["action"] not in ("explode", "explode_take", "antidote", "poison")]
                            if choices:
                                action = choices[0]
                                values = [c["value"] for c in action["choices"]]
                                value = 0 if 0 in values else (values or [None])[0]
                                table_action(club, player, eid, rid, hand["token"], "game:" + action["action"], value)
                        else:
                            self.fail(f"Unfinished practice {game['phase']}")
                        report = club.report(player, eid)
                        self.assertEqual(report["players"][0]["role"], role)
                        self.assertEqual(report["board"], board)
                        self.assertIn(report["winner"], ("好人", "狼人"))

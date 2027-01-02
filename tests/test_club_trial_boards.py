"""The new reader must remain compatible even when trial creation is paused."""

from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import (
    BEAUTY_KNIGHT, DREAM_GHOST, GARGOYLE_GRAVE, GUARD_ONLY, IDIOT_BOARD,
    MAGICIAN_WHITE, MECHANICAL, MERCHANT_BOARD, NIGHTMARE_BOARD, PRESETS,
    READ_PRESETS, WHITE_DREAM, WHITE_GRAVE, WHITE_GUARD,
    board_name, boards_for, require_playable, roles_for, rules_for,
)
from engine.club_referee import Referee
from service.club_reports import validate_report
from service.club_table import _deal


LEGACY = tuple((n, None) for n in range(8, 13)) + tuple((n, MECHANICAL) for n in range(9, 13))
TRIALS = (
    (8, GUARD_ONLY, 2, 3), (9, GUARD_ONLY, 3, 3), (10, GUARD_ONLY, 3, 4),
    (12, WHITE_GUARD, 3, 4), (11, WHITE_GUARD, 2, 4), (12, WHITE_GRAVE, 3, 4),
)
NEW_TRIALS = (
    (12, IDIOT_BOARD), (11, IDIOT_BOARD), (12, BEAUTY_KNIGHT),
    (12, GARGOYLE_GRAVE), (12, WHITE_DREAM), (12, MAGICIAN_WHITE),
    (12, DREAM_GHOST), (12, NIGHTMARE_BOARD), (12, MERCHANT_BOARD),
)


class TrialReaderTests(TestCase):
    def test_both_archives_and_all_six_decks(self):
        self.assertEqual(READ_PRESETS, LEGACY + tuple((n, b) for n, b, *_ in TRIALS) + NEW_TRIALS)
        self.assertEqual(PRESETS[:9], LEGACY)
        for size, board, wolves, villagers in TRIALS:
            with self.subTest(size=size, board=board):
                guard = board != WHITE_GRAVE
                king = board != GUARD_ONLY
                spec = rules_for(size, board)
                deck = (["狼人"] * wolves + ["白狼王"] * king + ["平民"] * villagers
                        + ["预言家", "女巫"] + ["猎人"] * king + ["守卫" if guard else "守墓人"])
                self.assertEqual(list(spec.roles), deck)
                self.assertEqual(spec.wolves, wolves + king)
                self.assertEqual(spec.badge_explosions, 2 if size == 12 else 1)
                self.assertFalse(spec.dual_guard)
                self.assertEqual(list(spec.night_order),
                                 ["守卫"] * guard + ["狼人", "女巫", "预言家"]
                                 + ["守墓人"] * (not guard) + ["猎人验枪"] * king)
                for schema in (1, 2):
                    game = dict(schema=schema, board=board, judge="法官" if schema == 1 else None,
                                event_id="a" * 16, winner="好人", timeline=["第1天 · 合成结果。"],
                                players=[dict(name=f"玩家{i}", role=r) for i, r in enumerate(deck, 1)])
                    self.assertEqual(validate_report(game), game)
                    with self.assertRaises(ValueError):
                        validate_report(dict(game, board=board_name(size)))

    def test_reader_and_restricted_writes_are_independent(self):
        for size, board in READ_PRESETS:
            with self.subTest(size=size, board=board):
                name = board_name(size, board)
                self.assertEqual(boards_for(size)[0], board_name(size))
                if (size, board) in PRESETS:
                    self.assertEqual(require_playable(size, board), name)
                else:
                    with self.assertRaises(ValueError):
                        require_playable(size, board)
        with patch("engine.club_boards.PRESETS", LEGACY):
            for size, board, *_ in TRIALS:
                roles = roles_for(size, board)
                self.assertEqual(len(roles), size)
                self.assertNotIn(board, boards_for(size))
                with self.assertRaises(ValueError):
                    _deal(size, board)
                with self.assertRaises(ValueError):
                    Referee(roles, 0, board=board)

    def test_invalid_names_sizes_and_implicit_nearby_presets_do_not_coerce(self):
        for n in range(8, 13):
            for board in (GUARD_ONLY, WHITE_GUARD, WHITE_GRAVE, "预女守 ", "白狼王", [], 0, True):
                if (n, board) in READ_PRESETS:
                    continue
                with self.subTest(size=n, board=board), self.assertRaises(ValueError):
                    rules_for(n, board)
            self.assertEqual(board_name(n), "预女猎守" if n >= 11 else "预女猎")
            self.assertNotIn("白狼王", roles_for(n))
            self.assertIn("猎人", roles_for(n))
            self.assertEqual("守卫" in roles_for(n), n >= 11)
        for invalid in (12.0, 7, 13, "8", False, None):
            with self.assertRaises(ValueError):
                boards_for(invalid)

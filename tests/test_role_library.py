"""Lobby portraits advertise only playable roles and their actual presets."""

from unittest import TestCase

from engine.club_boards import MECHANICAL, PRESETS, board_name, roles_for
from engine.config import GAME_BOARDS
from engine.roles import ROLE_CLASSES
from ui.moon_cards import role_art
from ui.role_assets import PORTRAITS
from ui.role_library import catalogue


class RoleLibraryTests(TestCase):
    def test_union_of_both_engines_with_distinct_illustrated_slots(self):
        cards = catalogue()
        club = {role for preset in PRESETS for role in roles_for(*preset)}
        self.assertCountEqual((c["name"] for c in cards), set(ROLE_CLASSES) | club)
        self.assertEqual(len(cards), 20)
        self.assertEqual(set(c["index"] for c in cards), set(range(20)))
        for card in cards:
            name = card["name"]
            self.assertEqual(name, PORTRAITS[card["index"]])
            self.assertTrue(card["cue"])
            self.assertNotEqual(role_art(name), role_art("未知"))
            self.assertEqual(bool(card["skill"]), name in club)
            self.assertEqual(card["ai"], [key for key, deck in GAME_BOARDS.items() if name in deck])
            for size, board in PRESETS:
                listed = card["club"].get(board_name(size, board), [])
                self.assertEqual(size in listed, name in roles_for(size, board))

    def test_club_only_roles_do_not_extend_the_ai_deck_or_leak_to_unsupported_sizes(self):
        cards = {c["name"]: c for c in catalogue()}
        self.assertEqual({name for name, c in cards.items() if not c["ai"]},
                         {"机械狼", "通灵师", "白痴", "石像鬼", "噩梦之影", "奇迹商人"})
        for name in ("机械狼", "通灵师"):
            self.assertNotIn(name, ROLE_CLASSES)
            self.assertEqual(cards[name]["club"], {MECHANICAL: [9, 10, 11, 12]})
        self.assertEqual(cards["白痴"]["camp"], "好人")
        self.assertEqual(cards["石像鬼"]["camp"], "狼人")
        self.assertEqual(cards["噩梦之影"]["camp"], "狼人")
        self.assertEqual(cards["奇迹商人"]["camp"], "好人")
        self.assertEqual(cards["恶灵骑士"]["camp"], "狼人")
        self.assertEqual(cards["守卫"]["club"][MECHANICAL], [11, 12])
        self.assertEqual(cards["机械狼"]["camp"], "狼人")
        self.assertEqual(cards["通灵师"]["camp"], "好人")
        self.assertEqual(cards["丘比特"]["camp"], "特殊")
        self.assertCountEqual(cards["白狼王"]["club"]["白狼王守卫"], [11, 12])
        self.assertEqual(cards["守墓人"]["club"], {"白狼王守墓人": [12], "石像鬼守墓人": [12]})

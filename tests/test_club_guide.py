"""Public field guide, opening summary and practice boundary."""
from collections import UserDict
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urljoin

from engine.club_boards import MECHANICAL, PRESETS, rules_for
from ui.club_picker import _choice, _valid
from ui.club_rules import _ART, _SKILLS, _preset, atlas_url, highlights, practice_request


class GuideTests(TestCase):
    def test_art_resolves_under_the_app_mount(self):
        with patch("ui.role_assets.runtime") as runtime:
            register = runtime.get_instance.return_value.media_file_mgr.add
            for path in ("/media/atlas.jpg", "./media/atlas.jpg"):
                register.return_value = path
                for base in ("https://example.org/", "https://example.org/~/+/"):
                    self.assertEqual(urljoin(base + "?play=club", atlas_url()), base + "media/atlas.jpg")
            runtime.exists.return_value = False
            self.assertTrue(atlas_url().startswith("data:image/jpeg;base64,"))

    def test_all_public_presets_match_real_decks_and_legal_practice(self):
        self.assertCountEqual(_ART, _SKILLS)
        for index, (size, board) in enumerate(PRESETS):
            with self.subTest(size=size, board=board):
                p = _preset(size, board)
                rules = rules_for(size, board)
                self.assertEqual(p["roles"], {role: rules.roles.count(role) for role in rules.roles})
                self.assertEqual(p["order"], rules.night_order)
                self.assertEqual(p["election"], size >= 10)
                self.assertEqual(p["dual"], _choice(index, size, board)["dual"])
                self.assertTrue(_valid(index))
                for role in [None, *p["roles"]]:
                    self.assertTrue(role is None or role in _ART)
                    value = UserDict(size=size, board=board, role=role)
                    self.assertEqual(practice_request(value), (size, size >= 10, role, board))

    def test_house_rules_adapt_to_actual_election_and_guard(self):
        for size, board in PRESETS:
            with self.subTest(size=size, board=board):
                if "猎人" not in rules_for(size, board).roles:
                    self.assertNotIn("猎人", str(_preset(size, board)))
                    self.assertNotIn("开枪", str(_preset(size, board)))
                if "守卫" not in rules_for(size, board).roles:
                    self.assertNotIn("守卫", str(_preset(size, board)))
                on, off = (_preset(size, board, enabled) for enabled in (True, False))
                self.assertTrue(on["election"])
                self.assertFalse(off["election"])
                self.assertEqual(off["tags"][0], "不竞选警长")
                double = size == 12 or (size == 11 and board == MECHANICAL)
                self.assertEqual(on["tags"][0], "双爆吞警徽" if double else "单爆吞警徽")
                self.assertEqual("守卫双边" in highlights(size, board, True), size == 11 and board == MECHANICAL)
                if board is None:
                    self.assertNotIn("机械狼", str(on))

    def test_unknown_combinations_and_untrusted_values_do_not_launch(self):
        for value in [-1, True, len(PRESETS), 1.0, None, "0", []]:
            self.assertFalse(_valid(value))
        default = dict(size=9, mechanical=True, role="机械狼")
        for value in [None, [], {}, dict(default, seat=1), dict(default, size=9.0), dict(default, size=8),
                      dict(default, role="守卫"), dict(default, role=[]), dict(default, role="预言家"),
                      dict(default, mechanical=1), dict(default, mechanical=False)]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                practice_request(value)

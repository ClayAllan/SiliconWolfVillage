"""Offline checks for the identity guide and the player's private card."""

import base64
import re
import unittest
from xml.etree import ElementTree

from streamlit.testing.v1 import AppTest

from engine.roles import ROLE_CLASSES
from ui.moon_cards import face_html, role_art, stylesheet


class MoonCardTests(unittest.TestCase):
    def test_registered_roles_have_unique_self_contained_illustrations(self):
        drawings = set()
        for name in ROLE_CLASSES:
            with self.subTest(role=name):
                face = face_html(name)
                self.assertIn(f"<strong>{name}</strong>", face)
                art = role_art(name)
                self.assertNotEqual(art, role_art("未知"))
                self.assertNotIn(art, drawings)
                drawings.add(art)
                svg = ElementTree.fromstring(art)
                self.assertEqual(svg.attrib["viewBox"], "0 0 120 120")
                self.assertTrue(all(element.tag.rsplit("}", 1)[-1] in {"svg", "path", "circle", "ellipse"}
                                    for element in svg.iter()))
                self.assertNotIn("href", art)
                data = re.search(r'data:image/svg\+xml;base64,([^"]+)', face).group(1)
                self.assertEqual(base64.b64decode(data, validate=True).decode(), art)

    def test_unknown_roles_share_one_back_and_cannot_interpolate_markup(self):
        for role in [None, "", [], "未知", '<img src=x onerror="alert(1)">', "狼人<script>"]:
            self.assertEqual(face_html(role, 3), face_html("未知", 3))
            self.assertEqual(role_art(role), role_art("未知"))
        for seat in (0, 13, True, "<img>", 1.0):
            with self.assertRaises(ValueError):
                face_html("女巫", seat)

    def test_reveal_is_scoped_to_the_same_game_and_seat(self):
        app = AppTest.from_string("""
import streamlit as st
from ui.moon_cards import render_card
seat = st.selectbox("座位", [1, 2])
game = st.selectbox("对局", ["game-one", "game-two"])
render_card(st, "守卫" if seat == 1 else "狼人", seat, game)
""").run()

        def card():
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("html")), 1)
            return app.get("html")[0].proto.body

        back = card()
        self.assertNotIn("守卫", back)
        self.assertNotIn("game-one", app.toggle[0].key)
        self.assertIn("wv-identity-back", back)
        app.toggle[0].set_value(True).run()
        self.assertIn("1 号 · 守卫", card())
        app.run()
        self.assertIn("1 号 · 守卫", card())
        app.toggle[0].set_value(False).run()
        self.assertEqual(card(), back)
        app.toggle[0].set_value(True).run()
        app.selectbox[1].select("game-two").run()
        self.assertEqual(card(), back)
        app.toggle[0].set_value(True).run()
        app.selectbox[0].select(2).run()
        self.assertEqual(card(), face_html("未知", 2))
        self.assertFalse(app.toggle[0].value)

    def test_unknown_projection_does_not_offer_reveal(self):
        app = AppTest.from_string("""
import streamlit as st
from ui.moon_cards import render_card
render_card(st, "未知", 1, "view")
""").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.toggle)
        self.assertFalse(app.get("html"))
        self.assertIn("身份未公开", app.caption[0].value)
        self.assertIn("prefers-reduced-motion:no-preference", stylesheet())

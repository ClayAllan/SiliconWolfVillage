"""Offline UI protections. No real credentials, rooms, or game services."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree

from streamlit.testing.v1 import AppTest

from agent.ai_agent import AgentManager
from engine import config
from service.view_projection import project_view
from ui import moonlight, ui_design, ui_preview

ROOT = Path(__file__).resolve().parents[1]


class SceneTests(TestCase):
    def test_artwork_is_packaged_and_local(self):
        css = moonlight.scene_css()
        self.assertIn("data:image/jpeg;base64,", css)
        self.assertIn("data:image/svg+xml;base64,", css)
        self.assertNotIn("https://", css)
        ElementTree.parse(moonlight.ASSETS / "dawn.svg")

    def test_seat_details_ignore_invalid_legacy_seats_and_escape_speeches(self):
        engine = ui_preview.preview_engine()
        for seat in ([], {}, True, "3", 0, 13):
            engine.public_log.append({"kind": "player", "seat": seat, "text": "bad-seat"})
        engine.public_log.append({"kind": "player", "seat": 7, "text": '<img src=x>\n![t](https://bad)'})
        engine.players[4]["alive"] = None
        markup = ui_design.stage(engine.players, 7, engine=engine)
        self.assertNotIn("bad-seat", markup)
        self.assertNotIn("<img", markup)
        self.assertNotIn("![", markup)
        self.assertIn('aria-label="4号 平民 未公布"', markup)
        self.assertEqual(markup.count("<summary "), 12)

    def test_private_night_and_terminal_examples_are_isolated(self):
        night = ui_preview.preview_engine("夜幕降临")
        night.current_speaker = 3
        view = project_view(night, 7)
        markup = ui_design.stage(view.players, view.current_speaker, engine=view)
        self.assertIn("wv-stage night", markup)
        self.assertNotIn("03 号的回合", markup)
        self.assertNotIn("预言家", markup)
        end = ui_preview.preview_engine("终局复盘")
        self.assertEqual(end.winner, end.check_winner())
        self.assertEqual(sum(e["kind"] == "votechart" for e in end.public_log), 3)
        self.assertIsNone(night.winner)
        self.assertTrue(night.players[6]["alive"])

    def test_lobby_moves_settings_and_preserves_board_without_creating_client(self):
        with patch.object(AgentManager, "__init__", side_effect=AssertionError("unexpected model client")):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
            def click(label):
                next(b for b in app.button if b.label == label).click().run()
                self.assertFalse(app.exception)

            alternate = next(b for b in config.GAME_BOARDS if b != config.DEFAULT_BOARD)
            app.selectbox(key="next_board").select(alternate).run()
            click("选择座位")
            self.assertTrue(app.toggle(key="next_human").value)
            self.assertEqual(app.selectbox(key="human_board").value, config.DEFAULT_BOARD)
            self.assertTrue(app.selectbox(key="human_board").disabled)
            click("返回大厅")
            click("配置观战")
            self.assertFalse(app.toggle(key="next_human").value)
            self.assertEqual(app.selectbox(key="next_board").value, alternate)
            click("查看示例 · 零 API")
            app.segmented_control(key="v_chapter").set_value("夜幕降临").run()
            self.assertFalse(app.exception)
            def stage():
                return next(m.value for m in app.markdown if 'class="wv-stage ' in m.value)
            self.assertIn('aria-label="7号 未知 存活"', stage())
            next(t for t in app.toggle if t.label == "查看身份牌").set_value(True).run()
            self.assertIn('aria-label="7号 平民 存活"', stage())
            app.segmented_control(key="v_chapter").set_value("终局复盘").run()
            recap = next(e.proto.body for e in app.get("html") if 'class="wv-recap"' in e.proto.body)
            self.assertIn("3 轮投票", recap)
            self.assertEqual(recap.count("<summary>第2天</summary>"), 1)
            click("退出示例")
            self.assertIsNone(app.session_state["engine"])
            self.assertIsNone(app.session_state["game_service"])

    def test_live_human_does_not_inherit_spectator_toggles(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        paths = [Path(temp.name) / d for d in ("saves", "replays")]
        for folder in paths:
            folder.mkdir()
        with patch("storage.session_storage.storage_paths", return_value=tuple(map(str, paths))), \
                patch.object(AgentManager, "_execute_response", side_effect=AssertionError("unexpected request")):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
            def click(label):
                next(b for b in app.button if b.label == label).click().run()
                self.assertFalse(app.exception)

            click("查看示例 · 零 API")
            app.radio(key="viewer_mode").set_value("单一视角").run()
            app.checkbox(key="reveal_factions").check().run()
            click("退出示例")
            click("选择座位")
            next(c for c in app.checkbox if "自动推演" in c.label).uncheck().run()
            app.text_input(key="model_api_key").set_value("test-offline").run()
            click("🎬 开始新游戏")
            service = app.session_state["game_service"]
            self.addCleanup(service.close, "test_cleanup")
            active = service.snapshot().engine
            self.assertEqual(active.human_seat, 1)
            control = next(c for c in app.checkbox if c.label == "显示全知阵营人数")
            self.assertFalse(control.value)
            self.assertNotEqual(control.key, "reveal_factions")
            self.assertFalse(next(t for t in app.toggle if t.label == "查看身份牌").value)
            self.assertEqual(app.selectbox(key="sel_seat").options, ["01 号 · 未知"])
            next(t for t in app.toggle if t.label == "查看身份牌").set_value(True).run()
            self.assertEqual(app.selectbox(key="sel_seat").options, ["01 号 · " + active.players[1]["role"]])
            self.assertIs(app.session_state["game_service"], service)

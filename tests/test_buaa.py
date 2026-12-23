"""Offline checks for the campus launcher, main workbench and model boundary."""
from pathlib import Path
from types import SimpleNamespace as NS
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import buaa_play
from agent import buaa
from agent.ai_agent import AgentManager
from agent.model_protocol import validate_base_url
from engine import config


def completion(content):
    return NS(model=buaa.MODELS[0], choices=[NS(
        finish_reason="stop", message=NS(content=content))],
        usage={"prompt_tokens": 43, "completion_tokens": 6, "total_tokens": 49})


class CampusTests(unittest.TestCase):
    def setUp(self):
        network = patch("openai.resources.chat.completions.Completions.create",
                        side_effect=AssertionError("offline test"))
        self.create = network.start()
        self.addCleanup(network.stop)
        mode = patch.object(buaa, "enabled", True)
        mode.start()
        self.addCleanup(mode.stop)
        self.options = dict(base_url=buaa.BASE_URL, good_model=buaa.MODELS[0],
                            wolf_model=buaa.MODELS[-1], api_key="synthetic-campus")

    def test_launcher_opts_in_on_loopback_only(self):
        with patch.object(buaa, "enabled", False), patch.object(sys, "argv", ["test"]), \
                patch("streamlit.web.cli.main") as main, patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                validate_base_url(buaa.BASE_URL)
            buaa_play.launch(8510)
            main.assert_called_once()
            self.assertIn("--server.address=127.0.0.1", sys.argv)
            self.assertIn("--server.port=8510", sys.argv)
            self.assertEqual(validate_base_url(buaa.BASE_URL), buaa.BASE_URL)

    def test_only_fixed_endpoint_campus_models_and_explicit_key(self):
        with patch.dict(os.environ, {"SWV_ALLOW_PRIVATE_MODEL_URLS": "1"}), \
                patch("agent.ai_agent.OpenAI") as client:
            for url in [config.BASE_URL, "http://127.0.0.1", buaa.BASE_URL + "/other",
                        buaa.BASE_URL + "?url=other", buaa.BASE_URL + "#fragment"]:
                with self.subTest(url=url), self.assertRaises(ValueError):
                    validate_base_url(url)
            for field, value in [("good_model", "deepseek-flash"), ("wolf_model", "unknown"),
                                 ("api_key", "  ")]:
                with self.subTest(field=field), self.assertRaises(ValueError):
                    AgentManager(**{**self.options, field: value})
            del self.options["api_key"]
            with self.assertRaises(ValueError):
                AgentManager(**self.options)
            client.assert_not_called()

    def test_camp_routing_summary_and_missing_model_never_use_official_fallback(self):
        manager = AgentManager(**self.options, provider_mode="deepseek",
                               fallback_model="deepseek-flash")
        self.addCleanup(manager.shutdown)
        self.assertEqual(manager.provider, "buaa")
        self.assertFalse(manager.client._client.follow_redirects)
        self.assertEqual(str(manager.client.base_url).rstrip("/"), buaa.BASE_URL)
        self.assertEqual(manager.summary_model, buaa.MODELS[0])
        self.assertFalse(manager.fallback_model)
        manager.init_agent(1, "狼人", "冷静", "无")
        self.assertEqual(manager._model_for(1), buaa.MODELS[-1])
        error = RuntimeError("model does not exist")
        error.status_code = 404
        self.create.side_effect = error
        result = manager._execute_response("synthetic", 1, "vote", manager._build_messages(1),
                                           manager._model_for(1))
        self.assertTrue(result["_is_fallback"])
        self.create.assert_called_once()
        args = self.create.call_args.kwargs
        self.assertEqual(args["model"], buaa.MODELS[-1])
        self.assertFalse({"reasoning_effort", "extra_body", "response_format"} & args.keys())
        self.assertNotIn("synthetic-campus", json.dumps(manager.export_state()))

    def test_diagnostic_rejects_unusable_votes_without_retry(self):
        manager = AgentManager(**self.options)
        self.addCleanup(manager.shutdown)
        for body in ['{"vote_target":9}', '{"vote_target":7,"targets":[2]}', '{"ok":1}', "invalid"]:
            self.create.side_effect = [completion(body)]
            ok, _, diagnostic = manager.diagnose_connection()
            self.assertFalse(ok)
            self.assertIn(diagnostic["category"], {"invalid_json", "invalid_action"})
            self.create.assert_called_once()
            self.create.reset_mock()

    def test_workbench_diagnostic_and_manual_game(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "storage.session_storage.storage_paths", return_value=(folder, folder)
        ), patch.dict(os.environ, {"DEEPSEEK_API_KEY": "unused-personal"}):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"),
                                    default_timeout=20).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.text_input[0].label, "北航 API Key")
            self.assertEqual(app.text_input[0].value, "")
            self.assertNotIn("Base URL", [i.label for i in app.text_input])
            self.assertFalse(next(c for c in app.checkbox if "自动推演" in c.label).value)
            good = next(box for box in app.selectbox if "好人阵营模型" in box.label)
            self.assertEqual(good.options, list(buaa.MODELS))
            good.select(buaa.MODELS[1]).run()
            app.text_input[0].set_value("synthetic-campus").run()
            self.create.assert_not_called()
            self.create.side_effect = [completion('{"vote_target":2}')]
            next(b for b in app.button if "测试连接" in b.label).click().run()
            self.assertFalse(app.exception)
            self.create.assert_called_once()
            args = self.create.call_args.kwargs
            self.assertEqual(args["model"], buaa.MODELS[1])
            self.assertEqual(args["max_tokens"], 256)
            self.assertIn("模拟狼人杀投票", args["messages"][0]["content"])
            self.assertTrue(app.session_state["connection_diagnostic"][0])
            self.assertTrue(any("49 Token" in c.value for c in app.caption))
            self.assertTrue(any("上次测试" in c.value and "秒" in c.value for c in app.caption))
            next(b for b in app.button if "开始新游戏" in b.label).click().run()
            service = app.session_state["game_service"]
            try:
                self.assertFalse(app.exception)
                self.assertEqual(service._engine.manager.summary_model, buaa.MODELS[1])
                previous = service._engine.manager
                next(b for b in app.button if "暂停" in b.label and "应用" not in b.label).click().run()
                apply = next(b for b in app.button if "应用模型设置" in b.label)
                self.assertFalse(apply.disabled)
                apply.click().run()
                self.assertIsNot(previous, service._engine.manager)
                self.assertFalse(app.exception)
                self.assertEqual(service._engine.manager.base_url, buaa.BASE_URL)
                self.create.assert_called_once()
            finally:
                service.close("test_cleanup")

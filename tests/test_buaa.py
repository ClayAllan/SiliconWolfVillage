"""Offline checks for the campus launcher, main workbench and model boundary."""
from pathlib import Path
from types import SimpleNamespace as NS
import json
import os
import subprocess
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


class MeterTests(unittest.TestCase):
    def test_isolated_budget_and_sdk_checks(self):
        # The standalone tools modify process-wide logging and import paths.
        root = Path(__file__).resolve().parents[1]
        subprocess.run([sys.executable, "tools/buaa/offline_checks.py"],
                       cwd=root, check=True, timeout=90)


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

    def test_vote_compaction_only_removes_identical_same_night_context(self):
        memo = {"role": "user", "content": "【狼队第2夜讨论纪要】甲\n乙"}
        prompt = {"role": "user", "content": "【第2夜·狼人落刀·盲投】决策\n狼队讨论：\n甲\n乙\n规则"}
        chain = [{"role": "system", "content": "rules"}, memo, prompt]
        self.assertEqual(buaa.compact_vote(chain), [chain[0], prompt])
        self.assertEqual(len(chain), 3)
        for changed in ({**memo, "role": "assistant"}, {**memo, "content": "【狼队第1夜讨论纪要】甲\n乙"},
                        {**memo, "content": "【狼队第2夜讨论纪要】丙"}):
            pair = [changed, prompt]
            self.assertIs(buaa.compact_vote(pair), pair)

    def test_campus_completion_wakes_only_the_matching_automatic_wait(self):
        from concurrent.futures import Future
        from service.game_service import GameService

        for event, field in (("waiting", "_active_request_id"),
                             ("compress_waiting", "_active_compression_id")):
            for case in ("ready", "immediate", "paused", "manual", "closed", "stale", "other"):
                with self.subTest(event=event, case=case):
                    manager = AgentManager(**self.options)
                    self.addCleanup(manager.shutdown)
                    engine = NS(manager=manager, winner=None, **{field: "current"})
                    service = GameService(engine, None, generator=iter(()))
                    service._running = True
                    service._last_event_type = event
                    service._next_due = 42.0
                    future = Future()
                    if event == "waiting":
                        manager._pending["current"] = {"future": future}
                    else:
                        manager._compression_pending["current"] = future
                    if case == "other":
                        manager.provider = "generic"
                    if case == "immediate":
                        future.set_result(None)
                    with service._condition, patch.object(future, "add_done_callback",
                                                           wraps=future.add_done_callback) as add:
                        service._watch_campus_request()
                        service._watch_campus_request()
                        self.assertEqual(add.call_count, 0 if case == "other" else 1)
                    if case == "paused":
                        service.pause()
                    if case == "manual":
                        service._automatic = False
                    if case == "closed":
                        service._closed = True
                    if case == "stale":
                        setattr(engine, field, "replacement")
                    if not future.done():
                        future.set_result(None)
                    self.assertEqual(service._next_due, 0 if case in ("ready", "immediate") else 42)
                    self.assertEqual(manager.get_usage_snapshot()["total_tokens"], 0)
                    manager._pending.clear()
                    manager._compression_pending.clear()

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

    def test_standard_private_opt_in_does_not_enable_campus(self):
        from urllib.parse import urlsplit

        host = urlsplit(buaa.BASE_URL).hostname
        with patch.object(buaa, "enabled", False), patch.dict(
            os.environ, {"SWV_ALLOW_PRIVATE_MODEL_URLS": "1", "SWV_ALLOWED_MODEL_HOSTS": host}
        ), patch("agent.ai_agent.OpenAI") as client:
            for url in (buaa.BASE_URL, f"https://{host}/", f"http://{host}.:3000/v1/",
                        f"http://[::ffff:{host}]:3000/v1"):
                with self.subTest(url=url), self.assertRaisesRegex(ValueError, "校园版"):
                    AgentManager(api_key="offline", base_url=url)
            self.assertEqual(validate_base_url("http://127.0.0.1:11434/v1"),
                             "http://127.0.0.1:11434/v1")
            client.assert_not_called()

    def test_campus_process_never_opens_hosted_rooms(self):
        with patch("ui.remote_table.render_remote") as remote, \
                patch("ui.club_release.current_club") as club, \
                patch("storage.session_storage.storage_paths") as storage:
            for mode in ("remote", "club"):
                with self.subTest(play=mode):
                    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
                    app.query_params.update(play=mode)
                    app.run()
                    self.assertFalse(app.exception)
                    self.assertTrue(any("校园版仅支持本机" in w.value for w in app.warning))
                    self.assertFalse(app.text_input)
            remote.assert_not_called()
            club.assert_not_called()
            storage.assert_not_called()
            self.create.assert_not_called()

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
        self.assertFalse(manager.client._client.trust_env)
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

    def test_summary_refusal_pauses_before_next_action_and_skips_queued_calls(self):
        import threading
        from engine.game_engine import GameEngine
        from service.game_service import GameService

        manager = AgentManager(**self.options)
        self.addCleanup(manager.shutdown)
        engine = GameEngine(manager)
        engine.rng.seed(4)
        engine.setup()
        engine.day, engine._resume = 1, True
        for seat in engine.alive_seats():
            manager.agent_memory[seat]["recent"] = [{"role": "user", "content": "synthetic"}] * 4
        failure = RuntimeError("synthetic private detail")
        failure.status_code = 403
        self.create.side_effect = failure
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(config, "MEMORY_COMPRESS_MIN_CHARS", 1),
              patch("agent.ai_agent._MODEL_REQUEST_SLOTS", threading.BoundedSemaphore(1)),
              patch.object(manager, "_record_api") as record,
              patch.object(GameService, "_archive_locked")):
            service = GameService(engine, tmp, automatic=False)
            try:
                for event in ("resume", "night", "compress"):
                    self.assertTrue(service.step())
                    self.assertEqual(service._last_event_type, event)
                manager._compression_pending[engine._active_compression_id].result(timeout=5)
                self.assertTrue(service.step())
                self.assertEqual(service._last_event_type, "compress_done")
                self.assertIn("403", service._error)
                self.assertFalse(service._running)
                self.assertFalse(service._done)
                diagnostic = manager.get_health_snapshot()["last_diagnostic"]
                self.assertEqual((diagnostic["response_kind"], diagnostic["status_code"]),
                                 ("memory_summary", 403))
                self.assertNotIn("synthetic private detail", str(diagnostic))
                self.create.assert_called_once()
                self.assertNotIn("synthetic private detail", str(record.call_args_list))
                self.assertTrue(all(len(mem["recent"]) == 4 for mem in manager.agent_memory.values()))
            finally:
                service.close()

    def test_refusal_is_scoped_to_one_campus_summary_batch(self):
        for status in (401, 402, 403):
            with self.subTest(status=status), patch.object(config, "MEMORY_COMPRESS_MIN_CHARS", 1):
                manager = AgentManager(**self.options)
                self.addCleanup(manager.shutdown)
                manager.init_agent(1, "狼人", "冷静", "无")
                manager.agent_memory[1]["recent"] = [{"role": "user", "content": "synthetic"}] * 4
                failure = RuntimeError("offline")
                failure.status_code = status
                self.create.side_effect = [failure, completion("整理后的摘要")]
                failed = manager.compress_memories([1])
                self.assertIn(str(status), failed["fatal_error"])
                self.assertEqual(failed["fallback"], 0)
                self.assertEqual(len(manager.agent_memory[1]["recent"]), 4)
                recovered = manager.compress_memories([1])
                self.assertEqual(recovered["compressed"], 1)
                self.assertNotIn("fatal_error", recovered)

    def test_campus_summary_timeout_still_uses_fifo(self):
        manager = AgentManager(**self.options)
        self.addCleanup(manager.shutdown)
        manager.init_agent(1, "狼人", "冷静", "无")
        manager.agent_memory[1]["recent"] = [{"role": "user", "content": "synthetic"}] * 4
        self.create.side_effect = TimeoutError()
        with patch.object(config, "MEMORY_COMPRESS_MIN_CHARS", 1):
            stats = manager.compress_memories([1])
        self.assertEqual(stats["fallback"], 1)
        self.assertNotIn("fatal_error", stats)
        self.assertEqual(len(manager.agent_memory[1]["recent"]), 2)

    def test_optional_campus_thinking_flag_does_not_affect_other_models(self):
        from agent.model_protocol import request_options

        with patch.object(buaa, "disable_ds_thinking", False), patch.object(sys, "argv", ["test"]), \
                patch("streamlit.web.cli.main"):
            options = dict(budget=256, temperature=0.8)
            model = "deepseek-v4-flash-0731"
            self.assertNotIn("extra_body", request_options("buaa", "vote", model=model, **options))
            buaa_play.launch(8510, disable_ds_thinking=True)
            for kind in ("vote", "speech", "memory_summary"):
                for name in buaa.MODELS:
                    actual = request_options("buaa", kind, model=name, **options)
                    self.assertEqual(actual.get("extra_body"),
                                     {"thinking": {"type": "disabled"}} if name == model else None)
            self.assertNotIn("extra_body", request_options("generic", "vote", model=model, **options))

    def test_only_campus_deepseek_diagnostic_disables_thinking_explicitly(self):
        self.create.side_effect = [completion('{"vote_target":2}') for _ in buaa.MODELS]
        for model in buaa.MODELS:
            manager = AgentManager(**{**self.options, "good_model": model})
            self.addCleanup(manager.shutdown)
            self.assertTrue(manager.diagnose_connection()[0])
            self.assertEqual(self.create.call_args.kwargs.get("extra_body"),
                             {"thinking": {"type": "disabled"}}
                             if model == "deepseek-v4-flash-0731" else None)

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

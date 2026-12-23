"""Offline single-seat request lifecycle and trust boundaries."""
import tempfile
import unittest
from unittest.mock import patch

from engine.game_engine import GameEngine, _HumanExplodeInterrupt
from service.game_service import GameService
from test_runtime_regressions import MemoryOnlyManager


class HumanActionTests(unittest.TestCase):
    def setUp(self):
        self.engine = GameEngine(MemoryOnlyManager())
        self.engine.manager.has_pending = lambda: False
        self.engine.human_seat = 1
        self.engine.rng.seed(4)
        self.engine.setup()
        self.engine.day = 1
        self.engine.phase = "第1天"

    def tearDown(self):
        self.assertEqual(self.engine.manager.submitted, [])

    def vote(self):
        gen = self.engine._ask(1, "prompt", "投票", response_kind="vote", allowed_targets=[0, 2])
        self.addCleanup(gen.close)
        self.assertEqual(next(gen)["type"], "human_input_required")
        return gen, self.engine.pending_human_action["action_id"]

    def test_current_game_turn_and_seat_must_still_match(self):
        engine = self.engine
        gen, token = self.vote()
        for field, value in (("human_seat", 2), ("human_seat", True), ("current_speaker", 2),
                             ("game_id", "other"), ("day", 2), ("phase", "夜晚"), ("winner", "狼人")):
            with self.subTest(field=field), patch.object(engine, field, value):
                with self.assertRaises(ValueError):
                    engine.submit_human_action(token, {"vote_target": 2})
        for field, value in (("seat", 2), ("kind", "speech"), ("action_id", "other")):
            with self.subTest(field=field), patch.dict(engine.pending_human_action, {field: value}):
                with self.assertRaises(ValueError):
                    engine.submit_human_action(token, {"vote_target": 2})
        self.assertEqual(next(gen)["type"], "human_waiting")
        self.assertEqual(engine.reasoning_log[1], [])

    def test_illegal_payloads_keep_original_targets_and_allow_one_retry(self):
        engine = self.engine
        gen, token = self.vote()
        engine.pending_human_action["allowed_targets"].append(3)
        for payload in (None, {}, {"vote_target": 3}, {"vote_target": 3, "targets": [2]},
                        {"vote_target": 2, "seat": 1}, {"vote_target": 2, "seat": 2},
                        {"vote_target": 2, "kind": "vote"}, {"vote_target": 2, "_fatal_error": "x"},
                        {"vote_target": 2, "decision_source": "ai"}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                engine.submit_human_action(token, payload)
        self.assertTrue(engine.submit_human_action(token, {"vote_target": 2}))
        with self.assertRaises(RuntimeError):
            engine.submit_human_action(token, {"vote_target": 0})
        self.assertEqual(next(gen)["type"], "done")
        self.assertEqual(engine._last_resp["vote_target"], 2)
        self.assertEqual(engine._last_resp["decision_source"], "human")
        self.assertEqual(len(engine.reasoning_log[1]), 1)
        self.assertIsNone(engine._pending_human_context)

    def test_context_and_form_cannot_change_skill_validation_after_issue(self):
        engine = self.engine
        context = {"allowed_flags": ["is_duel"], "skill_targets": [2], "explosion_requires_target": False}
        with patch.object(engine, "_action_context", return_value=context):
            gen = engine._ask(1, "prompt", "决斗", response_kind="react_duel")
            next(gen)
        form = engine.pending_human_action
        form["allowed_flags"].clear()
        context["allowed_flags"].clear()
        context["skill_targets"].append(3)
        with self.assertRaises(ValueError):
            engine.submit_human_action(form["action_id"], {"is_duel": True, "duel_target": 3})
        engine.submit_human_action(form["action_id"], {"is_duel": True, "duel_target": 2})
        self.assertEqual(next(gen)["type"], "done")

    def test_snapshot_has_only_detached_form_and_cannot_submit(self):
        engine = self.engine
        gen, token = self.vote()
        with tempfile.TemporaryDirectory() as folder:
            service = GameService(engine, folder, automatic=False, generator=gen)
            try:
                view = service.snapshot().engine
                self.assertIsNone(view._pending_human_context)
                form = view.pending_human_action
                self.assertTrue({"skill_targets", "explosion_requires_target"}.isdisjoint(form))
                form["allowed_targets"].append(3)
                with self.assertRaises(RuntimeError):
                    view.submit_human_action(token, {"vote_target": 2})
                with self.assertRaises(ValueError):
                    service.submit_human_action(token, {"vote_target": 3})
                self.assertEqual(engine.pending_human_action["allowed_targets"], [0, 2])
            finally:
                service.close()
        self.assertIsNone(engine.pending_human_action)
        self.assertIsNone(engine._pending_human_context)
        with self.assertRaises(RuntimeError):
            engine.submit_human_action(token, {"vote_target": 2})

    def test_restored_turn_is_independent_of_previous_generator_and_token(self):
        engine = self.engine
        old, stale = self.vote()
        state = engine.export_state()
        self.assertNotIn("_pending_human_context", state)
        self.assertNotIn("pending_human_action", state)
        engine.load_state(state)
        fresh, token = self.vote()
        with self.assertRaises(ValueError):
            engine.submit_human_action(stale, {"vote_target": 2})
        engine.submit_human_action(token, {"vote_target": 2})
        with self.assertRaisesRegex(RuntimeError, "取消"):
            next(old)
        self.assertEqual(next(fresh)["type"], "done")
        self.assertEqual(len(engine.reasoning_log[1]), 1)

    def test_restart_and_generator_close_invalidate_requests(self):
        engine = self.engine
        old, stale = self.vote()
        engine.setup()
        fresh, token = self.vote()
        old.close()
        with self.assertRaises(ValueError):
            engine.submit_human_action(stale, {"vote_target": 2})
        fresh.close()
        with self.assertRaises(RuntimeError):
            engine.submit_human_action(token, {"vote_target": 2})

    def test_explosion_preempts_pending_or_just_submitted_speech(self):
        engine = self.engine
        seat = engine.human_seat = engine.wolves[0]
        engine._human_explode_window = "discussion"
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                engine._human_explode_requested = False
                gen = engine._ask(seat, "prompt", "发言", public=True)
                next(gen)
                token = engine.pending_human_action["action_id"]
                if accepted:
                    engine.submit_human_action(token, {"speech": "未完成"})
                engine.request_human_explode()
                with self.assertRaises(RuntimeError):
                    engine.submit_human_action(token, {"speech": "重复"})
                with self.assertRaises(_HumanExplodeInterrupt):
                    next(gen)
                self.assertIsNone(engine._last_resp)
                self.assertIsNone(engine._pending_human_context)
                self.assertEqual(engine.reasoning_log[seat], [])

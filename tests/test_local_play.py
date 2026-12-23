"""Deterministic loopback tables. No Streamlit server or provider in unit tests."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engine import config
from service import local_game
from service.local_game import LocalTables
from test_player_room import RoomFixture


class LifecycleTests(RoomFixture):
    def setUp(self):
        super().setUp()
        self.room.control(self.owner, self.revision(), "start")
        with self.service._condition:
            self.assertTrue(self.service._condition.wait_for(lambda: self.engine.pending_human_action, 5))
        self.form = self.room.read(self.a, "A")["action"]

    def test_deadline_keeps_turn_and_rejects_late_submission(self):
        self.room.timeout = 10
        self.now = 11
        with self.assertRaises(RuntimeError):
            self.room.submit(self.a, "A", self.form["action_id"], self.form["revision"], {"vote_target": 5})
        state = self.room.status(self.owner)
        self.assertEqual(state["reason"], "等待行动超时")
        self.assertEqual(state["elapsed"], 11)
        self.assertEqual(self.engine.manager.submitted, [])
        self.room.control(self.owner, state["revision"], "resume")
        self.assertNotEqual(self.room.read(self.a, "A")["action"]["action_id"], self.form["action_id"])

    def test_disconnect_reconnect_does_not_advance_or_recreate_service(self):
        gen = self.service._generator
        start = self.service.revision
        self.now = 20
        self.room.status(self.owner)
        self.now = 31
        state = self.room.status(self.owner)
        self.assertTrue(state["disconnected"])
        self.assertFalse(state["paused"])
        with self.assertRaises(PermissionError):
            self.room.read(self.a, "A")
        token = self.room.join(self.one, "A2", replace=True)
        new = self.room.read(token, "A2")
        self.assertIsNotNone(new["action"])
        self.assertIs(gen, self.service._generator)
        self.assertEqual(start, self.service.revision)
        self.assertFalse(self.engine.manager.submitted)
        self.now = 62
        self.assertEqual(self.room.status(self.owner)["reason"], "房主已离线")

    def test_spectator_polling_never_grants_actions_or_advances(self):
        secret = self.room.public_invite(self.owner, self.revision())
        observer = self.room.watch(secret, "read")
        before = self.service.revision
        for _ in range(100):
            packet = self.room.replay(observer, "read", observer=True)
            self.assertEqual(packet["view"]["view"], "public")
            self.assertNotIn("action", packet["view"])
        self.assertEqual(before, self.service.revision)
        self.assertFalse(self.engine.manager.submitted)
        with self.assertRaises(PermissionError):
            self.room.submit(observer, "read", self.form["action_id"], self.form["revision"], {})
        with self.assertRaises(PermissionError):
            self.room.watch(self.one, "other")
        self.room.public_revoke(self.owner, self.revision())
        with self.assertRaises(PermissionError):
            self.room.replay(observer, "read", observer=True)


class LocalTableTests(unittest.TestCase):
    def test_no_hosted_enablement_or_automatic_restart(self):
        with tempfile.TemporaryDirectory() as root:
            first = LocalTables(root)
            with patch.object(local_game, "_tables", first):
                for address in (None, "", "::", "0.0.0.0", "localhost", "example.com"):
                    with self.assertRaises(PermissionError):
                        local_game.local_tables(address)
                self.assertIs(local_game.local_tables("127.0.0.1"), first)
            with patch.object(local_game, "_tables", None), self.assertRaises(PermissionError):
                local_game.local_tables("127.0.0.1")
            key, owner = first.create(config.DEFAULT_BOARD, [1, 2])
            room = first.room(key)
            invite = room.invite(owner, 0, 1)
            with self.assertRaises(PermissionError):
                LocalTables(root).room(key)
            first.close(key, owner, 1)
            with self.assertRaises(PermissionError):
                room.join(invite, "A")
            with self.assertRaises(PermissionError):
                first.room(key)
            self.assertTrue(list(Path(root).rglob("events.jsonl")))

    def test_all_boards_to_terminal_public_replay_and_private_audit(self):
        for board in config.GAME_BOARDS:
            with self.subTest(board=board), tempfile.TemporaryDirectory() as root:
                tables = LocalTables(root, seed=4)
                key, owner = tables.create(board, [1, 2])
                room = tables.room(key)
                service = room._service
                engine = service._engine
                auth = {}
                for seat in room.seats:
                    invite = room.invite(owner, room.status(owner)["revision"], seat)
                    auth[seat] = room.join(invite, str(seat))
                # Drive the same generator deterministically, replacing only its wall clock scheduler.
                with patch.object(service, "_ensure_worker_locked"), service._condition:
                    room.control(owner, room.status(owner)["revision"], "start")
                    for _ in range(2000):
                        if service._done:
                            break
                        if not engine.pending_human_action:
                            self.assertTrue(service._advance_locked(), service._error)
                            continue
                        seat = engine.pending_human_action["seat"]
                        form = room.read(auth[seat], str(seat))["action"]
                        payload = answer(form)
                        room.submit(auth[seat], str(seat), form["action_id"], form["revision"], payload)
                    self.assertTrue(engine.winner, service._error)
                    self.assertTrue(service._done)
                    self.assertFalse(service._archive_error)
                view = room.replay(auth[1], "1")["view"]
                self.assertTrue(view["winner"])
                self.assertEqual({p["role"] for p in view["players"].values()}, {"未知"})
                self.assertFalse(view["reasoning_log"])
                with self.assertRaises(RuntimeError):
                    room.submit(auth[1], "1", "old", 0, {})
                events = engine.recorder.read_jsonl("events")
                audit = [x for x in events if x["event"] == "local_action"]
                self.assertTrue(audit)
                self.assertTrue(any(x["event"] == "local_access" for x in events))
                for row in audit:
                    self.assertEqual(row["actor_source"], "human" if row["seat"] in auth else "ai")
                    self.assertEqual(row["audit_schema"], 1)
                    self.assertNotIn("response", row)
                self.assertTrue(all(secret not in str(events) for secret in [key, owner, invite, *auth.values()]))
                tables.close(key, owner, room.status(owner)["revision"])


def answer(form):
    kind = form["kind"]
    choices = form["allowed_targets"] or []
    if kind in ("link", "swap"):
        return {"targets": choices[:2]}
    if kind in ("join_police", "withdraw"):
        return {kind: False}
    if kind in ("antidote", "react_duel", "react_explode"):
        field = {"antidote": "use_antidote", "react_duel": "is_duel", "react_explode": "is_explode"}[kind]
        return {field: False}
    if kind in ("speech", "order", "ack"):
        return {"speech": "警左" if kind == "order" else "已确认"}
    if kind == "badge_target":
        return {"badge_target": 0}
    if kind == "consolidation":
        return {"speech": "过", "vote_target": 0}
    return {"vote_target": choices[0]}

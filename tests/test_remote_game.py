"""Synthetic in-process remote games with real authorization and no model access."""
import gc
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch
import weakref

from engine import config
from engine.game_logging import game_logger
from service.game_service import GameService
from engine.game_engine import GameEngine
from service.remote_game import HEARTBEAT, IDLE, LIFETIME, MAX_ROOMS, RemoteTables, usable_key
from test_local_play import answer


class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.key = secrets.token_urlsafe(32)
        self.tables = RemoteTables(lambda: self.key, clock=lambda: self.now)
        self.addCleanup(self.expire)

    def expire(self):
        self.now += LIFETIME
        self.tables._sweep()

    def create(self):
        with patch("service.remote_game.secrets.randbits", return_value=4):
            self.locator, self.owner = self.tables.create(self.key, config.DEFAULT_BOARD, [1, 2])
        self.handle = self.tables.room(self.locator)
        self.service = self.tables._rooms[self.locator].room._service

    def seats(self):
        self.invites = {n: self.handle.invite(self.owner, n - 1, n) for n in (1, 2)}
        self.tokens = {n: self.handle.join(self.invites[n], str(n)) for n in (1, 2)}

    def revision(self):
        return self.handle.status(self.owner)["revision"]

    def test_no_default_rotation_and_separate_owner(self):
        for weak in (None, 42, "x" * 64, "a" * 31, "0123456789abcdef" * 2, "abcdefghijklmnopqrstuvwxyz123456"):
            self.assertFalse(usable_key(weak))
            with self.assertRaises(PermissionError):
                RemoteTables(lambda: weak).create(weak, config.DEFAULT_BOARD, [1, 2])
        self.create()
        with self.assertRaises(PermissionError):
            self.handle.status(self.key)
        previous = self.key
        self.key = secrets.token_urlsafe(32)
        with self.assertRaises(PermissionError):
            self.tables.create(previous, config.DEFAULT_BOARD, [1, 2])
        self.assertEqual(self.revision(), 0)
        self.create()
        self.assertEqual(len(self.tables._rooms), 2)

    def test_input_creation_capacity_and_rate(self):
        for invalid in ([1], [True, 2], [1, 1], [1, 13]):
            with self.assertRaises(ValueError):
                self.tables.create(self.key, config.DEFAULT_BOARD, invalid)
        for _ in range(MAX_ROOMS):
            self.create()
        with self.assertRaises(RuntimeError):
            self.create()
        for _ in range(3):
            with self.assertRaises(PermissionError):
                self.tables.create("", config.DEFAULT_BOARD, [1, 2])
        with self.assertRaises(ValueError):
            self.create()
        with self.assertRaises(ValueError):
            self.handle.submit("", "", "", 0, {"speech": "x" * 1601})
        for _ in range(60):
            with self.assertRaises(PermissionError):
                self.handle.join("invalid", "browser")
        with self.assertRaises(ValueError):
            self.handle.join("invalid", "browser")

    def test_lost_session_must_rejoin_same_seat(self):
        self.create()
        self.seats()
        self.now = HEARTBEAT - 1
        self.handle.read(self.tokens[1], "1")
        self.now += 2
        self.handle.read(self.tokens[1], "1")
        with self.assertRaises(PermissionError):
            self.handle.read(self.tokens[2], "2")
        self.handle.join(self.invites[2], "replacement", replace=True)
        self.handle.revoke(self.owner, self.revision(), 2)
        with self.assertRaises(PermissionError):
            self.handle.join(self.invites[2], "2")
        self.assertIs(self.service, self.tables._rooms[self.locator].room._service)

    def test_observer_exit_releases_only_own_slot_and_never_renews_room(self):
        self.create()
        invitation = self.handle.public_invite(self.owner, self.revision())
        sessions = [self.handle.watch(invitation, str(i)) for i in range(32)]
        with self.assertRaises(PermissionError):
            self.handle.watch(invitation, "waiting")
        self.handle.unwatch(sessions[0], "wrong-browser")
        self.handle.replay(sessions[0], "0", observer=True)
        self.handle.unwatch(sessions[0], "0")
        with self.assertRaises(PermissionError):
            self.handle.replay(sessions[0], "0", observer=True)
        new = self.handle.watch(invitation, "waiting")
        self.handle.replay(new, "waiting", observer=True)
        self.handle.replay(sessions[1], "1", observer=True)
        self.now = IDLE - 1
        self.handle.unwatch(new, "waiting")
        self.now = IDLE
        with self.assertRaises(PermissionError):
            self.handle.replay(sessions[1], "1", observer=True)

    def test_observers_and_invalid_operations_never_renew(self):
        self.create()
        self.seats()
        invite = self.handle.public_invite(self.owner, self.revision())
        self.now = IDLE - 1
        public = self.handle.watch(invite, "viewer")
        self.handle.replay(public, "viewer", observer=True)
        for op in (lambda: self.handle.status(invite),
                   lambda: self.handle.join(public, "viewer"),
                   lambda: self.handle.read(public, "viewer"),
                   lambda: self.handle.status(self.locator)):
            with self.assertRaises(PermissionError):
                op()
        self.now = IDLE
        with self.assertRaises(PermissionError):
            self.handle.replay(public, "viewer", observer=True)
        self.assertTrue(self.service._closed)
        self.assertFalse(self.tables._rooms)

    def test_hard_limit_even_with_heartbeats(self):
        self.create()
        for self.now in range(0, LIFETIME, 600):
            self.revision()
        self.now = LIFETIME
        with self.assertRaises(PermissionError):
            self.revision()

    def test_background_expiry_without_any_reads(self):
        self.create()
        self.now = IDLE
        timer = self.tables._timer
        timer.join(timeout=8)
        self.assertFalse(timer.is_alive())
        self.assertFalse(self.tables._rooms)
        self.assertTrue(self.service._closed)

    def test_close_stops_worker_revokes_and_releases_old_handles(self):
        self.create()
        self.seats()
        watcher = self.handle.watch(self.handle.public_invite(self.owner, self.revision()), "viewer")
        self.handle.control(self.owner, self.revision(), "start")
        worker = self.service._worker
        old = weakref.ref(self.service._engine)
        with self.assertRaises(PermissionError):
            self.tables.close(self.locator, watcher, self.revision())
        self.tables.close(self.locator, self.owner, self.revision())
        if worker:
            self.assertFalse(worker.is_alive())
        with self.assertRaises(PermissionError):
            self.handle.read(self.tokens[1], "1")
        with self.assertRaises(PermissionError):
            self.handle.replay(watcher, "viewer", observer=True)
        with self.assertRaises(PermissionError):
            self.revision()
        del self.service
        gc.collect()
        self.assertIsNone(old())

    def test_real_game_public_replay_without_disk_logging_or_private_frames(self):
        with tempfile.TemporaryDirectory() as root, patch.object(config, "get_logger") as log, \
                patch("service.game_service.archive_game") as archive, patch("engine.game_engine.GameRecorder") as record:
            self.create()
            self.seats()
            service = self.service
            engine = service._engine
            self.assertIsNone(engine.recorder)
            self.assertIsNone(service.display_replay.directory)
            with self.assertRaises(ValueError):
                GameService(engine, root)
            for fn in (lambda: engine.enable_recording(root), lambda: service.save(root), engine.export_state):
                with self.assertRaises(PermissionError):
                    fn()
            public = self.handle.watch(self.handle.public_invite(self.owner, self.revision()), "viewer")
            with patch.object(service, "_ensure_worker_locked"):
                self.handle.control(self.owner, self.revision(), "start")
                for _ in range(2000):
                    if service._done:
                        break
                    if not engine.pending_human_action:
                        with service._condition:
                            self.assertTrue(service._advance_locked())
                        continue
                    n = engine.pending_human_action["seat"]
                    form = self.handle.read(self.tokens[n], str(n))["action"]
                    self.handle.submit(self.tokens[n], str(n), form["action_id"], form["revision"], answer(form))
            self.assertTrue(engine.winner)
            self.assertTrue(service._done)
            self.assertFalse(service._error)
            replay = self.handle.replay(public, "viewer", observer=True)
            self.assertTrue(replay["view"]["winner"])
            self.assertFalse(replay["view"]["reasoning_log"])
            self.assertEqual({p["role"] for p in replay["view"]["players"].values()}, {"未知"})
            self.assertEqual(list(service.display_replay.timelines), ["public"])
            self.assertGreater(service.display_replay.bytes, 0)
            service.archive()
            self.tables.close(self.locator, self.owner, self.revision())
            self.assertFalse(any(Path(root).iterdir()))
            self.assertFalse(log.called or archive.called or record.called)
            self.assertFalse(engine.replay_logs)
            # An ordinary game retains its existing logger even in this same process.
            self.assertIs(game_logger(GameEngine(None)), log.return_value)

    def test_worker_error_and_capacity_fail_closed(self):
        self.create()
        service = self.service
        replay = service.display_replay
        replay.MAX_BYTES = replay.bytes
        with self.assertRaises(OSError):
            replay._append("frame", {})
        replay.MAX_FRAMES = replay.frames
        self.assertFalse(service._publish_display())
        self.assertFalse(service._running)
        replay.issue = ""
        with patch.object(config, "get_logger") as log, patch("service.game_service.archive_game") as archive:
            with service._condition:
                service._generator.close()
                service._generator = iter([None])
                self.assertFalse(service._advance_locked())
                service._generator = None
            self.assertEqual(service._error, "引擎异常")
            self.assertFalse(log.called or archive.called)

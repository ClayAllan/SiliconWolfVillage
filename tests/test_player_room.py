import tempfile
import unittest

from engine.game_engine import GameEngine
from service.game_service import GameService
from service.player_room import PlayerRoom
from service.room_registry import RoomRegistry
from test_runtime_regressions import MemoryOnlyManager


class RoomFixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now = 0
        self.engine = GameEngine(MemoryOnlyManager())
        self.engine.rng.seed(4)
        self.engine.setup()
        self.service = GameService(self.engine, folder.name, record_display=True)
        self.addCleanup(self.service.close)
        self.room, self.owner = PlayerRoom.create(self.service, [1, 2], clock=lambda: self.now)
        self.one = self.room.invite(self.owner, 0, 1, hours=1)
        self.two = self.room.invite(self.owner, 1, 2)
        self.a = self.room.join(self.one, "A")
        self.b = self.room.join(self.two, "B")

    def revision(self):
        return self.room.status(self.owner)["revision"]


class PlayerAccessTests(RoomFixture):
    def test_static_seats_and_minimal_projection(self):
        self.room._started = True
        for seat, token, browser in [(1, self.a, "A"), (2, self.b, "B")]:
            view = self.room.read(token, browser)
            self.assertEqual(view["viewer_seat"], seat)
            self.assertEqual(view["players"][str(seat)]["role"], self.engine.players[seat]["role"])
            self.assertEqual(view["players"][str(3-seat)]["role"], "未知")
            for secret in (self.one, self.two, self.a, self.b, self.owner):
                self.assertNotIn(secret, str(view) + str(self.room.status(self.owner)) + repr(vars(self.room)))
        for seats in [[1, 1], [True, 2], [0, 12], [1], [1, 13]]:
            with self.assertRaises(ValueError):
                PlayerRoom.create(self.service, seats)

    def test_spectator_owner_and_player_are_disjoint(self):
        registry = RoomRegistry()
        room_id, owner = registry.register(self.service)
        _, invite = registry.issue(room_id, owner, "seat", 1)
        spectator = registry.join(room_id, invite, "A")
        for value in (self.room.room_id, self.owner, spectator, invite, self.b, self.a, None):
            with self.assertRaises(PermissionError):
                self.room.join(value, "C")
            with self.assertRaises(PermissionError):
                self.room.read(value, "C")
        with self.assertRaises(PermissionError):
            registry.join(room_id, self.one, "A")
        with self.assertRaises(PermissionError):
            self.room.revoke(self.a, self.revision(), 2)
        with self.assertRaises(PermissionError):
            self.room.status(self.one)
        with self.assertRaises(PermissionError):
            self.room.read(self.a, "B")

    def test_replacement_leave_and_revoke(self):
        for secret, browser, replace in [(self.one, "C", False), (self.two, "A", True)]:
            with self.assertRaises(PermissionError):
                self.room.join(secret, browser, replace=replace)
        c = self.room.join(self.one, "C", replace=True)
        with self.assertRaises(PermissionError):
            self.room.read(self.a, "A")
        self.room.leave(c, "C")
        d = self.room.join(self.one, "D")
        with self.assertRaises(ValueError):
            self.room.revoke(self.owner, 0, 1)
        self.room.revoke(self.owner, self.revision(), 1)
        self.room.invite(self.owner, self.revision(), 1)
        with self.assertRaises(PermissionError):
            self.room.read(d, "D")
        with self.assertRaises(PermissionError):
            self.room.join(self.one, "D")
        self.assertEqual(self.room.read(self.b, "B")["viewer_seat"], 2)

    def test_expiry_room_and_game_binding(self):
        with self.assertRaises(ValueError):
            PlayerRoom.create(self.service, [1, 2])
        engine = GameEngine(MemoryOnlyManager())
        engine.setup()
        service = GameService(engine, self.service._replay_directory)
        self.addCleanup(service.close)
        other, _ = PlayerRoom.create(service, [1, 2])
        with self.assertRaises(PermissionError):
            other.read(self.a, "A")
        self.now = 3600
        with self.assertRaises(PermissionError):
            self.room.read(self.a, "A")
        with self.assertRaises(PermissionError):
            self.room.join(self.one, "C", replace=True)
        self.engine.game_id = "other"
        with self.assertRaises(PermissionError):
            self.room.read(self.b, "B")

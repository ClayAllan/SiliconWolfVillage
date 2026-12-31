"""Authenticated table commands across simulated devices and stale turns."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import WHITE_GRAVE, WHITE_GUARD, roles_for
from engine.club_referee import Referee
from service.club import Club, Identity
from service.club_table import demo_focus, table_action, table_view
from storage.club_store import MemoryStore


class TrialSessionTests(TestCase):
    def setUp(self):
        self.now = 100
        clock = patch("service.club_table.monotonic", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.store = MemoryStore()
        self.people = {i: Identity(f"玩家{i}", f"test-{i}") for i in range(1, 13)}
        self.host = self.people[1]
        self.eid = "a" * 16
        self.rid = "b" * 16

    def phone(self):
        return Club(self.store, "Ab3-Gh7_90M", "XZ1_456-k9E")

    def open_table(self, board):
        # Inject the same in-memory roster and read cache for every phone.
        # No access-control, table action or view is mocked.
        roster = [p.name for p in self.people.values()]
        event = dict(mode="auto", roster=roster, status="进行中", round_id=self.rid,
                     judge=None, board=board, creator=self.host.name, election=False)
        runtime = self.phone().tables
        runtime._auth = dict(events={self.eid: event}, members={
            p.name: sha256(p.key.encode()).hexdigest() for p in self.people.values()
        })
        runtime._until = self.now + 10000
        runtime.open(self.eid, event)
        table = runtime.tables[self.eid]
        table.seats = roster
        table.ready = table.read = set(self.people)
        table.roles = roles_for(12, board)
        table.game = Referee(table.roles, self.now, election=False, board=board)
        table.game._game.rng.seed(12)
        return table.game

    def view(self, seat, public=False):
        return table_view(self.phone(), self.people[seat], self.eid, self.rid, public=public)

    def act(self, seat, token, action, value=None):
        table_action(self.phone(), self.people[seat], self.eid, self.rid, token, action, value)

    def test_adjacent_speeches_pause_and_two_phones_invalidating_the_same_take(self):
        game = self.open_table(WHITE_GUARD)
        game._discussion(self.now, None)
        token = self.view(4)["token"]
        speaker = self.view(1, public=True)["game"]["speaker"]
        self.assertEqual(demo_focus(self.phone(), self.eid, self.rid), speaker)
        self.act(speaker, self.view(speaker)["token"], "game:speak")
        with self.assertRaises(ValueError):
            self.act(4, token, "game:explode_take", 11)
        token = self.view(4)["token"]
        self.act(1, self.view(1)["token"], "pause")
        self.assertFalse(self.view(4)["game"]["actions"])
        self.act(1, self.view(1)["token"], "resume")
        with self.assertRaises(ValueError):
            self.act(4, token, "game:explode_take", 11)
        token = self.view(4)["token"]
        for target in (None, 4, False, "7"):
            with self.assertRaises(ValueError):
                self.act(4, token, "game:explode_take", target)
        self.assertEqual(len(self.view(4)["game"]["alive"]), 12)

        def submit(target):
            try:
                self.act(4, token, "game:explode_take", target)
                return target
            except ValueError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, (7, 11)))
        self.assertEqual(results.count(None), 1)
        taken = next(t for t in results if t)
        public = self.view(1, public=True)["game"]
        self.assertEqual(set(self.people) - set(public["alive"]), {4, taken})
        self.assertEqual(public["phase"], "death")
        self.assertFalse(public["actions"] or public["result"] or public["private"])
        self.assertNotIn("猎人", str(public))
        self.assertEqual(str(public["public"]).count("带走"), 1)
        self.assertEqual(bool(self.view(11)["game"]["actions"]), taken == 11)

    def test_grave_reconnect_pause_and_stale_confirmation(self):
        game = self.open_table(WHITE_GRAVE)
        game._exiled = 4
        game._remove([4])
        game._night(self.now)
        game._night_step("grave", self.now)
        token = self.view(12)["token"]
        expected = {"kind": "grave", "target": 4, "camp": "狼人"}
        for _ in range(2):
            self.assertEqual(self.view(12)["game"]["result"], expected)
        before = self.view(1, public=True)["game"]
        self.assertIsNone(before["result"])
        for seat in range(1, 12):
            private = self.view(seat)["game"]
            self.assertIsNone(private["result"])
            self.assertFalse(private["role_info"] or private["notes"])
        self.act(1, self.view(1)["token"], "pause")
        self.assertIsNone(self.view(12)["game"]["result"])
        self.now += 6
        self.act(1, self.view(1)["token"], "resume")
        self.assertIsNone(self.view(12)["game"]["result"])
        self.now += 9
        self.assertEqual(self.view(12)["game"]["result"], expected)
        with self.assertRaises(ValueError):
            self.act(12, token, "game:ack_grave")
        token = self.view(12)["token"]
        self.act(12, token, "game:ack_grave")
        with self.assertRaises(ValueError):
            self.act(12, token, "game:ack_grave")
        self.assertIsNone(self.view(12)["game"]["result"])
        self.assertEqual(self.view(1, public=True)["game"]["prompt"], before["prompt"])

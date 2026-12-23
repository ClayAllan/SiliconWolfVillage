from concurrent.futures import ThreadPoolExecutor

from test_player_room import RoomFixture


class ArbitrationTests(RoomFixture):
    def setUp(self):
        super().setUp()
        self.engine.manager.ready = True
        self.service.configure(automatic=True, delay=0, turbo=True)

        def script():
            yield from self.engine._ask(1, "a", "发言", public=True)
            yield from self.engine._ask(3, "ai", "发言", public=True)
            yield from self.engine._ask(2, "b", "投票", response_kind="vote", allowed_targets=[0, 3])
            yield self.engine._ev("end", "结束")

        self.service._generator = script()

    def wait(self, seat):
        with self.service._condition:
            self.assertTrue(self.service._condition.wait_for(
                lambda: self.service._done or (seat is not None and
                    (self.engine.pending_human_action or {}).get("seat") == seat),
                timeout=4))
            self.assertEqual(self.service._done, seat is None)

    def start(self):
        self.room.control(self.owner, self.revision(), "start")
        self.wait(1)
        return self.room.read(self.a, "A")["action"]

    def submit(self, token, browser, form, payload=None):
        return self.room.submit(token, browser, form["action_id"], form["revision"],
                                {"speech": "过"} if payload is None else payload)

    def test_repeated_reads_and_concurrent_submissions(self):
        a = self.start()
        rev = self.service.revision
        for _ in range(100):
            self.assertEqual(self.room.read(self.a, "A")["action"], a)
            self.assertIsNone(self.room.read(self.b, "B")["action"])
            with self.assertRaises(ValueError):
                self.submit(self.b, "B", a)
        with self.assertRaises(PermissionError):
            self.submit(self.owner, "A", a)
        with self.assertRaises(PermissionError):
            self.service.submit_human_action(self.engine.pending_human_action["action_id"], {"speech": "过"})
        self.assertEqual(self.service.revision, rev)
        self.assertFalse(self.engine.manager.submitted)

        def send(_):
            try:
                return self.submit(self.a, "A", a)
            except (ValueError, RuntimeError):
                return False

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(send, range(100))), 1)
        self.wait(2)
        self.assertEqual([x[0] for x in self.engine.manager.submitted], [3])
        b = self.room.read(self.b, "B")["action"]
        with self.assertRaises(ValueError):
            self.submit(self.b, "B", b, {"vote_target": 4})
        self.submit(self.b, "B", b, {"vote_target": 3})
        self.wait(None)
        with self.assertRaises(RuntimeError):
            self.submit(self.b, "B", b)
        for seat in (1, 2, 3):
            rows = self.engine.reasoning_log[seat]
            self.assertEqual([r["actor_source"] for r in rows], ["ai" if seat == 3 else "human"])

    def test_pause_replacement_and_revocation_invalidate_forms(self):
        a = self.start()
        self.room.control(self.owner, self.revision(), "pause")
        with self.assertRaises(RuntimeError):
            self.submit(self.a, "A", a)
        self.room.control(self.owner, self.revision(), "resume")
        with self.assertRaises(ValueError):
            self.submit(self.a, "A", a)
        fresh = self.room.read(self.a, "A")["action"]
        c = self.room.join(self.one, "C", replace=True)
        with self.assertRaises(PermissionError):
            self.submit(self.a, "A", fresh)
        current = self.room.read(c, "C")["action"]
        with self.assertRaises(ValueError):
            self.submit(c, "C", fresh)
        self.room.revoke(self.owner, self.revision(), 1)
        with self.assertRaises(PermissionError):
            self.submit(c, "C", current)
        self.assertEqual(self.engine.reasoning_log[1], [])
        self.assertFalse(self.engine.manager.submitted)

    def test_start_and_save_guards(self):
        self.room.leave(self.b, "B")
        with self.assertRaises(ValueError):
            self.room.control(self.owner, self.revision(), "start")
        with self.assertRaises(RuntimeError):
            self.service.save(self.service._replay_directory)
        with self.assertRaises(RuntimeError):
            self.engine.load_state({})
        self.assertNotIn("players", self.room.read(self.a, "A"))
        self.engine.reasoning_log[2].append({"actor_source": "ai"})
        self.assertIn("02", self.service._human_action_integrity_error())

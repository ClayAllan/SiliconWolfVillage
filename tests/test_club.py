"""No remote services or real identities."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from engine.config import DEFAULT_BOARD, GAME_BOARDS
from engine.club_boards import board_name, roles_for
from service.club import Club, Identity, empty_club, rotation, validate
from storage.club_store import GitHubStore, MemoryStore


class ClubTest(TestCase):
    def setUp(self):
        self.group = "testing-group-capability-000001234"
        self.admin = Identity("", "testing-owner-capability-000001234")
        self.people = [Identity(f"玩家{n}", f"legacy_fixture_{n}") for n in range(14)]
        seed = empty_club()
        seed["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in self.people}
        self.club = Club(MemoryStore(seed), self.group, self.admin.key)
        self.judge = self.people.pop()
        self.event = self.club.create(self.admin, "2027-01-03 18:30", "模拟厅")
        self.club.signup(self.judge, self.event, "担任法官")

    def view(self):
        return self.club.view(self.admin)["events"][self.event]

    def test_compact_club_keys_validate_and_preserve_legacy_access(self):
        group = "Abcdef_12345-kLMnoPQrg"
        owner = Identity("", "XyZ-89231_mnopqrSTUvwA")
        compact = Club(self.club.store, group, owner.key)
        compact.view(owner)
        compact.view(self.judge)
        for value in (group[:-1], group + "A", group[:-1] + "B", "A" * 22, "!" + group[1:]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Club(self.club.store, value, owner.key)
            with self.assertRaises(ValueError):
                Club(self.club.store, group, value)
        with self.assertRaises(ValueError):
            Club(self.club.store, group, group)
        with self.assertRaises(PermissionError):
            compact.register(self.group, "旧码", "abcdefgh")
        with self.assertRaises(PermissionError):
            self.club.view(Identity("", self.admin.key[:22]))

    def test_mobile_club_keys_and_mixed_config(self):
        group, admin = "Ab3-Gh7_90M", "XZ1_456-k9E"
        for other in (admin, "XyZ-89231_mnopqrSTUvwA", self.admin.key):
            club = Club(self.club.store, group, other)
            club.view(Identity("", other))
            with self.assertRaises(PermissionError):
                club.view(Identity("", other[:10]))
        for value in (group[:-1], group + "A", group[:-1] + "B", "A" * 11, "!" + group[1:]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Club(self.club.store, value, admin)
            with self.assertRaises(ValueError):
                Club(self.club.store, group, value)
        with self.assertRaises(ValueError):
            Club(self.club.store, admin, admin)

    def test_legacy_login_and_self_change(self):
        name = self.judge.name
        for token in ("Ab3-Gh7_90M", "XyZ-89231_mnopqrSTUvwA", "legacy_member_0123456789ABCDEFGH"):
            self.club.store.update(
                lambda data: data["members"].update({name: sha256(token.encode()).hexdigest()})
            )
            old = self.club.login(name, token)
            self.club.set_organizer(self.admin, name, True)
            with self.assertRaises(PermissionError):
                self.club.change_password(old, "incorrect", "new-pass")
            actor = self.club.change_password(old, token, "new-pass")
            self.assertTrue(self.club.view(actor)["can_organize"])
            self.assertEqual(self.view()["judge"], name)
            self.assertEqual(self.club.login(name, "new-pass"), actor)
            with self.assertRaises(PermissionError):
                self.club.login(name, token)
            with self.assertRaises(PermissionError):
                self.club.view(old)

    def test_password_boundaries_and_verifiers(self):
        for invalid in (None, 12345678, "", " " * 8, "1234567", "12345678901234567", "abcdefg\n"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.club.register(self.group, "新成员", invalid)
        for n, password in enumerate(("八个字的测试密码", "aBcdef12" * 2)):
            name = f"新成员{n}"
            user = self.club.register(self.group, name, password)
            other = self.club.register(self.group, name + "乙", password)
            self.assertNotEqual(user.key, other.key)
            record = self.club.store.read()["members"][name]
            self.assertNotIn(password, record)
            self.assertNotIn(user.key, record)
            self.assertNotIn(record, str(self.club.view(user)))
            self.assertNotEqual(user.key, password)
            self.assertEqual(self.club.login(name, password), user)
            with self.assertRaises(PermissionError):
                self.club.view(Identity(name, record.split("$")[-1]))
            for value in (record, user.key, password + "x", self.group):
                with self.assertRaises(PermissionError):
                    self.club.login(name, value)
            with self.assertRaises(ValueError):
                self.club.register(self.group, name, "otherpass")
            self.assertEqual(self.club.login(name, password), user)
            for malformed in (record + "a", record.replace("600000", "1"), record[:-1], "plaintext"):
                data = self.club.store.read()
                data["members"][name] = malformed
                with self.assertRaises(ValueError):
                    validate(data)
        with self.assertRaises(ValueError):
            self.club.login("", self.admin.key)
        with self.assertRaises(PermissionError):
            self.club.login("无此成员", self.admin.key)

    def test_login_throttled_before_storage_and_recovers(self):
        name = self.judge.name
        with patch("service.club._attempts", {}), patch("service.club.monotonic") as clock:
            clock.return_value = 123
            for _ in range(6):
                with self.assertRaises(PermissionError):
                    self.club.login(name, "wrong-password")
            demo = Club(MemoryStore(self.club.store.read()), self.group, self.admin.key)
            demo.reset_password(self.admin, name, "demo-pass")
            self.assertEqual(demo.login(name, "demo-pass").name, name)
            with patch.object(self.club.store, "read") as read, self.assertRaisesRegex(PermissionError, "一分钟"):
                self.club.login(name, self.judge.key)
            read.assert_not_called()
            clock.return_value += 61
            self.assertEqual(self.club.login(name, self.judge.key), self.judge)

    def test_repository_login_limit_survives_reruns_and_varied_names(self):
        from service.club import _limit_login

        first = GitHubStore("fixture/Example", "x" * 40)
        other = GitHubStore("fixture/example", "y" * 40)
        club = Club(other, self.group, self.admin.key)
        with patch("service.club._attempts", {}), patch.object(other, "read") as read:
            for index in range(60):
                _limit_login(first.login_scope, f"测试{index}")
            with self.assertRaisesRegex(PermissionError, "请求过多"):
                club.login("新成员", "test-password")
            read.assert_not_called()
            self.assertEqual(self.club.login(self.judge.name, self.judge.key), self.judge)

    def test_password_change_conflict_does_not_undo_owner_reset(self):
        actor = self.people[1]
        self.club.set_organizer(self.admin, actor.name, True)
        stale = self.club.store.read()
        original = self.club.store.update

        def retry(mutate):
            mutate(stale)
            with patch.object(self.club.store, "update", original):
                self.club.reset_password(self.admin, actor.name, "reset-pass")
            return original(mutate)

        with patch.object(self.club.store, "update", side_effect=retry), self.assertRaises(PermissionError):
            self.club.change_password(actor, actor.key, "new-pass")
        refreshed = self.club.login(actor.name, "reset-pass")
        self.assertFalse(self.club.view(refreshed)["can_organize"])

    def test_activity_only_delegation_and_old_document(self):
        actor = self.people[0]
        self.assertNotIn("organizers", self.club.store.read())
        self.assertFalse(self.club.view(actor)["can_organize"])
        with self.assertRaises(PermissionError):
            self.club.set_organizer(actor, actor.name, True)
        self.club.set_organizer(self.admin, actor.name, True)
        self.club.set_organizer(self.admin, actor.name, True)
        self.assertEqual(self.club.view(self.admin)["organizers"], [actor.name])
        self.assertTrue(self.club.view(actor)["can_organize"])
        with self.assertRaises(PermissionError):
            self.club.set_organizer(actor, self.people[1].name, True)
        with self.assertRaises(PermissionError):
            self.club.reset_password(actor, self.people[1].name, "abcdefgh")
        self.club.signup(actor, self.event, "确定参加")
        another = self.club.create(actor, "2027-01-10 19:30", "周末桌")
        old = (self.view()["when"], self.view()["place"])
        with self.assertRaises(ValueError):
            self.club.reschedule(actor, self.event, "2027-01-10 19:30", "周末桌", previous=old)
        self.club.reschedule(actor, self.event, "2027-01-10 20:30", "周末桌", previous=old)
        with self.assertRaises(ValueError):
            self.club.reschedule(actor, self.event, *old, previous=old)
        self.assertEqual(self.view()["queue"], [actor.name])
        self.assertEqual(self.view()["judge"], self.judge.name)
        self.club.manage(actor, another, "取消活动")
        self.club.manage(actor, self.event, "解除法官")
        self.assertIsNone(self.view()["judge"])
        self.club.set_organizer(self.admin, actor.name, False)
        with self.assertRaises(PermissionError):
            self.club.manage(actor, self.event, "取消活动")
        own = self.club.create(actor, *old)
        self.assertIn(own, self.club.view(actor)["created_events"])
        self.assertFalse(self.club.view(actor)["can_organize"])
        self.assertEqual(self.view()["queue"], [actor.name])

    def test_member_publish_and_manage_only_own_open_event(self):
        creator, other = self.people[:2]
        details = ("2027-01-04 18:30", "另一桌")
        for actor in (None, Identity("", self.group), Identity(creator.name, other.key)):
            with self.assertRaises(PermissionError):
                self.club.create(actor, *details)
        self.assertEqual(self.club.view(creator)["created_events"], [])
        eid = self.club.create(creator, *details)
        view = self.club.view(creator)
        self.assertEqual(view["created_events"], [eid])
        self.assertFalse(view["can_organize"])
        self.assertNotIn("creator", self.club.view(other)["events"][eid])
        self.assertEqual(self.club.view(other)["created_events"], [])
        self.assertIsNone(view["events"][eid]["judge"])
        self.assertEqual(view["events"][eid]["queue"], [])
        self.club.signup(other, eid, "确定参加")
        self.club.signup(self.judge, eid, "担任法官")
        for actor in (other, self.judge):
            with self.assertRaises(PermissionError):
                self.club.reschedule(actor, eid, *details, previous=details)
            for action in ("解除法官", "取消活动"):
                with self.assertRaises(PermissionError):
                    self.club.manage(actor, eid, action)
        self.club.reschedule(creator, eid, "2027-01-05 19:00", "新厅", previous=details)
        before = self.club.view(creator)["events"][eid]
        self.assertEqual((before["place"], before["queue"]), ("新厅", [other.name]))
        self.club.manage(creator, eid, "解除法官", previous=before)
        self.club.signup(other, eid, "担任法官")
        for action in ("解除法官", "取消活动"):
            with self.assertRaises(ValueError):
                self.club.manage(creator, eid, action, previous=before)
        self.assertEqual(self.club.view(creator)["events"][eid]["judge"], other.name)
        self.club.manage(creator, eid, "取消活动")
        cancelled = self.club.store.read()["events"][eid]
        self.assertEqual(cancelled["status"], "已取消")
        self.assertNotIn("creator", cancelled)

    def test_creator_lock_race_reopen_revocation_and_archive(self):
        creator = self.people[-1]
        self.club.set_organizer(self.admin, creator.name, True)
        self.event = self.club.create(creator, "2027-01-05 18:30", "新厅")
        self.club.set_organizer(self.admin, creator.name, False)
        self.club.signup(self.judge, self.event, "担任法官")
        for person in self.people[:12]:
            self.club.signup(person, self.event, "确定参加")
        roster = self.view()["queue"]
        with self.assertRaises(ValueError):
            self.club.start(creator, self.event, roster)
        stale = self.club.store.read()
        self.club.start(self.judge, self.event, roster)
        fresh = self.club.store.read()

        def retry(mutate):
            mutate(stale)
            return mutate(fresh)

        with patch.object(self.club.store, "update", side_effect=retry), self.assertRaises(PermissionError):
            self.club.manage(creator, self.event, "取消活动")
        self.assertEqual(fresh, self.club.store.read())
        for action in ("重新开放", "解除法官", "取消活动"):
            with self.assertRaises(PermissionError):
                self.club.manage(creator, self.event, action)
        old = ("2027-01-05 18:30", "新厅")
        with self.assertRaises(PermissionError):
            self.club.reschedule(creator, self.event, *old, previous=old)
        delegate = self.people[0]
        self.club.set_organizer(self.admin, delegate.name, True)
        self.club.manage(delegate, self.event, "重新开放", previous=self.view())
        self.club.reschedule(creator, self.event, old[0], "大厅", previous=old)
        self.club.start(self.judge, self.event, roster)
        report = dict(
            schema=1, board="预女猎守", judge=self.judge.name, event_id=self.event,
            winner="狼人", timeline=[],
            players=[dict(name=n, role=r) for n, r in zip(roster, GAME_BOARDS[DEFAULT_BOARD])],
        )
        with self.assertRaises(ValueError):
            self.club.finish(creator, self.event, report)
        self.club.finish(self.judge, self.event, report)
        self.assertNotIn("creator", self.club.store.read()["events"][self.event])

    def test_creator_metadata_validation(self):
        self.assertNotIn("creator", self.club.store.read()["events"][self.event])
        for extra in ({"creator": None}, {"creator": []}, {"creator": ""}, {"creator": "未注册"},
                      {"creator": self.judge.name, "admin": True}):
            data = self.club.store.read()
            data["events"][self.event].update(extra)
            with self.assertRaises(ValueError):
                validate(data)

    def test_delegate_reopens_for_substitution_without_archive_rights(self):
        actor = self.people[0]
        self.club.set_organizer(self.admin, actor.name, True)
        for p in self.people:
            self.club.signup(p, self.event, "确定参加")
        roster = self.view()["queue"][:12]
        self.club.start(self.judge, self.event, roster)
        for ordinary in (self.people[1], self.judge):
            with self.assertRaises(PermissionError):
                self.club.manage(ordinary, self.event, "重新开放")
        with self.assertRaises(ValueError):
            self.club.manage(actor, self.event, "取消活动")
        with self.assertRaises(ValueError):
            self.club.reschedule(
                actor,
                self.event,
                "2027-01-10 19:30",
                "周末桌",
                previous=(self.view()["when"], self.view()["place"]),
            )
        report = dict(
            schema=1,
            board="预女猎守",
            judge=self.judge.name,
            event_id=self.event,
            winner="狼人",
            timeline=[],
            players=[dict(name=n, role=r) for n, r in zip(roster, GAME_BOARDS[DEFAULT_BOARD])],
        )
        with self.assertRaises(ValueError):
            self.club.finish(actor, self.event, report)
        self.assertEqual(self.view()["status"], "进行中")
        self.assertFalse(self.club.view(actor)["reports"])
        locked = self.view()
        self.club.manage(actor, self.event, "重新开放", previous=locked)
        self.assertEqual(self.view(), dict(locked, roster=[], status="报名中"))
        with self.assertRaises(ValueError):
            self.club.manage(actor, self.event, "重新开放")
        with self.assertRaises(ValueError):
            self.club.start(actor, self.event, roster)
        replacement = locked["queue"][1:]
        self.club.start(self.judge, self.event, replacement)
        with self.assertRaisesRegex(ValueError, "名单已变化"):
            self.club.manage(actor, self.event, "重新开放", previous=locked)
        with self.assertRaisesRegex(ValueError, "名单不符"):
            self.club.finish(self.judge, self.event, report)
        report["players"][0]["name"] = replacement[-1]
        self.club.finish(self.judge, self.event, report)
        with self.assertRaises(ValueError):
            self.club.manage(actor, self.event, "重新开放")
        self.assertEqual(self.view()["status"], "已归档")

    def test_reopen_checks_revocation_on_retry_and_keeps_tentative_players(self):
        actor = self.people[-1]
        self.club.set_organizer(self.admin, actor.name, True)
        for p in self.people[:12]:
            self.club.signup(p, self.event, "确定参加")
        self.club.signup(actor, self.event, "暂定")
        self.club.start(self.judge, self.event, self.view()["queue"])
        locked = self.view()
        stale = self.club.store.read()
        self.club.set_organizer(self.admin, actor.name, False)
        fresh = self.club.store.read()

        def retry(mutate):
            mutate(stale)
            return mutate(fresh)

        with patch.object(self.club.store, "update", side_effect=retry), self.assertRaises(PermissionError):
            self.club.manage(actor, self.event, "重新开放", previous=locked)
        self.assertEqual(fresh["events"][self.event], locked)
        self.club.manage(self.admin, self.event, "重新开放")
        self.assertEqual(self.view(), dict(locked, roster=[], status="报名中"))
        self.club.manage(self.admin, self.event, "取消活动")
        self.club.set_organizer(self.admin, actor.name, True)
        with self.assertRaises(ValueError):
            self.club.manage(actor, self.event, "重新开放")
        self.assertEqual(self.view()["status"], "已取消")

    def test_organizer_validation_reset_and_conflict(self):
        actor = self.people[0]
        for invalid in (None, ["未注册"], [actor.name, actor.name], {"x": 1}, [True]):
            with self.assertRaises(ValueError):
                validate(dict(self.club.store.read(), organizers=invalid))
        self.club.set_organizer(self.admin, actor.name, True)
        self.club.reset_password(self.admin, actor.name, "abcdefgh")
        replacement = self.club.login(actor.name, "abcdefgh")
        self.assertFalse(self.club.view(replacement)["can_organize"])
        self.club.set_organizer(self.admin, actor.name, True)
        stale = self.club.store.read()
        self.club.set_organizer(self.admin, actor.name, False)
        # Simulate the store replaying the same operation after a conflicting revocation.
        fresh = self.club.store.read()

        def retry(mutate):
            mutate(stale)
            return mutate(fresh)

        with patch.object(self.club.store, "update", side_effect=retry), self.assertRaises(PermissionError):
            self.club.manage(replacement, self.event, "取消活动")
        self.assertEqual(fresh["events"][self.event]["status"], "报名中")

    def test_pending_cancellation_cannot_release_a_newly_promoted_seat(self):
        for actor in self.people:
            self.club.signup(actor, self.event, "确定参加")
        last = self.people[-1]
        self.club.signup(self.people[0], self.event, "取消报名")
        with self.assertRaisesRegex(ValueError, "状态已变化"):
            self.club.signup(last, self.event, "取消报名", previous="候补第 1 位")
        self.assertEqual(self.view()["queue"][-1], last.name)
        self.club.signup(last, self.event, "取消报名", previous="正选第 12 位")
        self.assertNotIn(last.name, self.view()["queue"])

    def test_tie_for_last_place_and_promotion(self):
        for p in self.people[:11]:
            self.club.signup(p, self.event, "确定参加")
        with ThreadPoolExecutor(2) as pool:
            result = list(pool.map(lambda p: self.club.signup(p, self.event, "确定参加"), self.people[11:]))
        self.assertCountEqual(result, ["候补第 1 位", "正选第 12 位"])
        queue = self.view()["queue"]
        self.club.signup(self.people[0], self.event, "确定参加")
        self.assertEqual(queue, self.view()["queue"])
        self.club.signup(self.people[0], self.event, "暂定")
        self.assertEqual(queue[1:], self.view()["queue"])
        self.assertEqual("玩家0", self.view()["maybe"][0])
        with self.assertRaises(ValueError):
            self.club.signup(self.people[1], self.event, "担任法官")
        self.assertEqual(queue[1:], self.view()["queue"])
        self.club.signup(self.judge, self.event, "取消报名")
        self.club.signup(self.people[0], self.event, "担任法官")
        self.assertEqual("玩家0", self.view()["judge"])
        self.assertFalse(self.view()["maybe"])

    def test_permissions_and_replacement(self):
        for actor in (Identity("玩家1", self.people[0].key), Identity("", self.group)):
            with self.assertRaises(PermissionError):
                self.club.view(actor)
            with self.assertRaises(PermissionError):
                self.club.manage(actor, self.event, "取消活动")
        with self.assertRaises(PermissionError):
            self.club.register("wrong", "他人", "abcdefgh")
        with self.assertRaises(ValueError):
            self.club.register(self.group, "玩家1", "abcdefgh")
        p = self.people[2]
        replacement = "new-pass!"
        self.club.reset_password(self.admin, p.name, replacement)
        with self.assertRaises(PermissionError):
            self.club.signup(p, self.event, "暂定")
        data = self.club.view(self.club.login(p.name, replacement))
        self.assertNotIn(replacement, str(data))
        self.assertNotIn(self.group, str(data))
        self.assertIsInstance(data["members"], list)
        with self.assertRaises(PermissionError):
            self.club.create(p, "2027-01-04 18:30", "another")
        with self.assertRaises(PermissionError):
            self.club.reset_password(self.people[0], p.name, "abcdefgh")

    def test_capacity_preserves_queue_and_requires_fresh_configuration(self):
        creator, other, delegate = self.people[:3]
        self.event = self.club.create(creator, "2027-02-03 18:30", "小厅", size=9, election=False)
        for p in self.people[:12]:
            self.club.signup(p, self.event, "确定参加")
        original = self.view()
        self.assertEqual(self.club.signup(self.people[9], self.event, "确定参加"), "候补第 1 位")
        with self.assertRaises(PermissionError):
            self.club.configure(other, self.event, 10, True, previous=original)
        self.club.configure(creator, self.event, 10, True, previous=original)
        with self.assertRaises(ValueError):
            self.club.configure(self.admin, self.event, 8, True, previous=original)
        self.assertEqual(self.club.signup(self.people[9], self.event, "确定参加"), "正选第 10 位")
        self.club.set_organizer(self.admin, delegate.name, True)
        self.club.configure(delegate, self.event, 8, False, previous=self.view())
        self.assertEqual(self.view()["queue"], original["queue"])
        self.assertEqual(self.club.signup(self.people[9], self.event, "确定参加"), "候补第 2 位")
        self.club.signup(self.judge, self.event, "担任法官")
        previous = self.view()
        roster = previous["queue"][:9]
        with self.assertRaises(ValueError):
            self.club.start(self.judge, self.event, roster, size=9)
        with self.assertRaises(ValueError):
            self.club.start(self.judge, self.event, roster, size=9, previous=original)
        with self.assertRaises(ValueError):
            self.club.start(self.judge, self.event, roster, previous=previous)
        self.club.start(self.judge, self.event, roster, size=9, previous=previous)
        self.assertEqual((self.view()["size"], self.view()["election"]), (9, False))
        with self.assertRaises(ValueError):
            self.club.configure(self.admin, self.event, 10, True, previous=self.view())
        report = dict(schema=1, board=board_name(9), judge=self.judge.name, event_id=self.event,
                      winner="好人", timeline=[], players=[dict(name=n, role=r) for n, r in zip(roster, roles_for(9))])
        for wrong in (report, dict(report, election=True)):
            with self.assertRaises(ValueError):
                self.club.finish(self.judge, self.event, wrong)
        self.club.finish(self.judge, self.event, dict(report, election=False))
        self.assertEqual(self.view()["status"], "已归档")

    def test_invalid_board_metadata_fails_closed_without_backfilling_v1(self):
        snapshot = self.club.store.read()
        self.assertNotIn("size", snapshot["events"][self.event])
        self.assertNotIn("election", snapshot["events"][self.event])
        for bad in (dict(size=9), dict(election=True), dict(size=True, election=False),
                    dict(size=8.0, election=True), dict(size=7, election=True),
                    dict(size=13, election=False), dict(size=10, election=1)):
            edited = self.club.store.read()
            edited["events"][self.event].update(bad)
            with self.assertRaises(ValueError):
                validate(edited)
        for n, e in [(8, 1), (8, None), (12.0, False), ("9", True), (13, False), (0, True)]:
            with self.assertRaises(ValueError):
                self.club.create(self.admin, "2027-02-04 18:30", "试验桌", size=n, election=e)
        self.assertEqual(self.club.store.read(), snapshot)

    def test_attendance_and_archive(self):
        for p in self.people:
            self.club.signup(p, self.event, "确定参加")
        roster = self.view()["queue"][1:]
        with self.assertRaises(ValueError):
            self.club.start(self.people[0], self.event, roster)
        with self.assertRaises(ValueError):
            self.club.start(self.judge, self.event, roster[:-1] + ["旁观者"])
        self.club.start(self.judge, self.event, roster)
        with self.assertRaises(ValueError):
            self.club.signup(self.people[5], self.event, "取消报名")
        report = dict(
            schema=1,
            board="预女猎守",
            judge=self.judge.name,
            event_id=self.event,
            winner="狼人",
            timeline=["首夜平安。"],
            players=[dict(name=n, role=r) for n, r in zip(reversed(roster), GAME_BOARDS[DEFAULT_BOARD])],
        )
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.event, dict(report, event_id="0" * 16))
        with self.assertRaises(ValueError):
            self.club.finish(self.people[3], self.event, report)
        bad = [*report["players"]]
        bad[0] = {**bad[0], "name": "玩家0"}
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.event, dict(report, players=bad))
        self.assertFalse(self.club.view(self.admin)["reports"])
        self.club.finish(self.judge, self.event, report)
        self.club.finish(self.admin, self.event, report)
        with self.assertRaises(ValueError):
            self.club.finish(self.admin, self.event, dict(report, winner="好人"))
        with self.assertRaises(ValueError):
            self.club.manage(self.admin, self.event, "重新开放")
        data = self.club.view(self.people[0])
        self.assertEqual(data["reports"], {self.event: report})
        self.assertEqual(
            rotation(data, dict(queue=[self.judge.name, "玩家0"], maybe=[])), ["玩家0", self.judge.name]
        )

    def test_corrupt_snapshot_stays_intact(self):
        self.club.store.update(lambda d: d["events"][self.event]["maybe"].append(self.judge.name))
        previous = self.club.store.read()
        with self.assertRaises(ValueError):
            self.club.signup(self.judge, self.event, "暂定")
        self.assertEqual(previous, self.club.store.read())
        with self.assertRaises(ValueError):
            validate(dict(empty_club(), version=True))

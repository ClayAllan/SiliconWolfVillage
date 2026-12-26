"""No remote services or real identities."""

from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase

from engine.config import DEFAULT_BOARD, GAME_BOARDS
from service.club import Club, Identity, empty_club, rotation, validate
from storage.club_store import MemoryStore


class ClubTest(TestCase):
    def setUp(self):
        self.group = "testing-group-capability-000001234"
        self.admin = Identity("", "testing-owner-capability-000001234")
        self.club = Club(MemoryStore(empty_club()), self.group, self.admin.key)
        self.people = [self.club.register(self.group, f"玩家{n}") for n in range(14)]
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
            compact.register(self.group, "旧码")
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

    def test_old_member_key_and_compact_replacement(self):
        from hashlib import sha256

        old = Identity(self.judge.name, "legacy_member_0123456789ABCDEFGH")
        self.club.store.update(
            lambda data: data["members"].update({old.name: sha256(old.key.encode()).hexdigest()})
        )
        self.club.view(old)
        with self.assertRaises(PermissionError):
            self.club.view(Identity(old.name, old.key[:22]))
        replacement = self.club.replace_key(self.admin, old.name)
        self.assertRegex(replacement, r"^[A-Za-z0-9_-]{10}[AEIMQUYcgkosw048]$")
        self.club.view(Identity(old.name, replacement))
        with self.assertRaises(PermissionError):
            self.club.view(old)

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
            self.club.replace_key(actor, self.people[1].name)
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
        with self.assertRaises(PermissionError):
            self.club.create(actor, *old)
        self.assertFalse(self.club.view(actor)["can_organize"])
        self.assertEqual(self.view()["queue"], [actor.name])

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
        from unittest.mock import patch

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
        key = self.club.replace_key(self.admin, actor.name)
        replacement = Identity(actor.name, key)
        self.assertFalse(self.club.view(replacement)["can_organize"])
        self.club.set_organizer(self.admin, actor.name, True)
        stale = self.club.store.read()
        self.club.set_organizer(self.admin, actor.name, False)
        # Simulate the store replaying the same operation after a conflicting revocation.
        from unittest.mock import patch

        fresh = self.club.store.read()

        def retry(mutate):
            mutate(stale)
            return mutate(fresh)

        with patch.object(self.club.store, "update", side_effect=retry), self.assertRaises(PermissionError):
            self.club.manage(replacement, self.event, "取消活动")
        self.assertEqual(fresh["events"][self.event]["status"], "报名中")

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
            self.club.register("wrong", "他人")
        with self.assertRaises(ValueError):
            self.club.register(self.group, "玩家1")
        p = self.people[2]
        replacement = self.club.replace_key(self.admin, p.name)
        with self.assertRaises(PermissionError):
            self.club.signup(p, self.event, "暂定")
        data = self.club.view(Identity(p.name, replacement))
        self.assertNotIn(replacement, str(data))
        self.assertNotIn(self.group, str(data))
        self.assertIsInstance(data["members"], list)
        with self.assertRaises(PermissionError):
            self.club.create(self.people[0], "2027-01-04 18:30", "another")
        with self.assertRaises(PermissionError):
            self.club.replace_key(self.people[0], p.name)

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

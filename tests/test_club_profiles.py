"""Profile edits use the same transactions as live tables, on synthetic members only."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from service.club import Club, Identity, empty_v2
from service.club_avatar_ids import AVATARS, NEUTRAL_AVATAR, legacy_default_avatar
from service.club_codec import encode, decode
from service.club_profiles import FEATURES, HOLD, WEEK, RETENTION, normalize
from storage.club_store import MemoryStore, ClubStoreError


def op(n):
    return f"{n:032x}"


class ProfileTests(TestCase):
    def setUp(self):
        self.at = 1800000000
        clock = patch("service.club_profiles.now", side_effect=lambda: self.at)
        clock.start()
        self.addCleanup(clock.stop)
        self.owner = Identity("", "Abcd987-66A")
        self.group = "HG39-S8_wz4"
        self.old = "original-code"
        data = empty_v2()
        self.names = ["Alice", "alice", "原始名", "另一名", *[f"合成{i}" for i in range(10)]]
        for i, name in enumerate(self.names):
            data["members"][name] = sha256(self.old.encode()).hexdigest()
            data["ids"][name] = "m_" + op(i)
        self.store = MemoryStore(data)
        self.club = Club(self.store, self.group, self.owner.key, features=FEATURES)
        self.me = self.club.login("原始名", self.old)
        self.other = self.club.login("另一名", self.old)

    def rename(self, who, nickname, n, rev=0):
        return self.club.edit_profile(who, revision=rev, operation_id=op(n), nickname=nickname, password=self.old)

    def test_normalized_names_and_legacy_collisions(self):
        self.assertEqual(normalize("　ＡlＥx_１ "), "AlEx_1")
        for invalid in ("", "  ", "A B", "蓝\n", "a\u200bb", "\u202eAB", "-___", "主持\t人", "群主",
                        "官方管理员", "aDmIn", "自动法官", "系统", "空位", "x" * 17, "🐺", None):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                normalize(invalid)
        a = self.club.login("Alice", self.old)
        b = self.club.login("alice", self.old)
        self.assertNotEqual(a.member_id, b.member_id)
        self.assertEqual(self.club.profile(a)["nickname"], "Alice")
        for n in ("ALICE", "Ａｌｉｃｅ", "另一名"):
            with self.assertRaises(ValueError):
                self.rename(self.me, n, 1)
        self.assertEqual(self.club.profile(self.me)["profile_revision"], 0)

    def test_registration_and_later_writes_preserve_profiles(self):
        owner = self.owner
        before = self.store.read()
        member = self.club.register(self.group, "member1", "safe-pass", nickname="月色")
        self.assertEqual(self.club.profile(member)["nickname"], "月色")
        self.assertEqual(self.club.profile(member)["next_change_at"], 0)
        self.club.set_organizer(owner, member.name, True)
        eid = self.club.create(member, "2030-02-01 18:00", "模拟场地")
        self.club.signup(member, eid, "确定参加")
        self.club.edit_profile(member, revision=1, operation_id=op(2), nickname="月光", password="safe-pass",
                               avatar_id="forest_03")
        stored = self.store.read()["profiles"][member.member_id]
        self.assertIn(eid, self.club.view(member)["created_events"])
        self.assertTrue(self.club.view(member)["can_organize"])
        updated = self.club.change_password(member, "safe-pass", "next-pass")
        self.assertEqual(updated.member_id, member.member_id)
        self.assertTrue(self.club.view(updated)["can_organize"])
        self.club.reset_password(owner, member.name, "last-pass")
        with self.assertRaises(PermissionError):
            self.club.view(updated)
        current = self.club.login("member1", "last-pass")
        self.assertFalse(self.club.view(current)["can_organize"])
        after = self.store.read()
        self.assertEqual(after["profiles"][current.member_id], stored)
        self.assertTrue(before["ids"].items() <= after["ids"].items())
        self.assertEqual(after["events"][eid]["queue"], ["member1"])
        manifest, _ = encode(after)
        self.assertEqual(decode(manifest), after)
        self.assertEqual(set(manifest["members"][self.me.member_id]), {"login_name", "nickname", "credential"})

    def test_cooldown_hold_and_retention_boundaries(self):
        self.assertFalse(self.rename(self.me, self.me.name, 1))
        self.assertTrue(self.rename(self.me, "月光", 2))
        self.assertTrue(self.rename(self.me, "月光", 2))
        self.assertTrue(self.club.view(self.me)["cards"][self.me.name]["recent"])
        self.at += WEEK - 1
        with self.assertRaises(ValueError):
            self.rename(self.me, "月影", 3, 1)
        self.at += 1
        self.assertFalse(self.club.view(self.me)["cards"][self.me.name]["recent"])
        self.rename(self.me, "月影", 4, 1)
        self.at += HOLD - 1
        with self.assertRaises(ValueError):
            self.rename(self.other, "月光", 5)
        self.at += 1
        self.rename(self.other, "月光", 6)
        with self.assertRaises(ValueError):
            self.rename(self.other, "原始名", 7, 1)
        self.at += RETENTION
        self.assertEqual(self.club.profile(self.me)["history"], [])
        self.club.set_organizer(self.owner, self.me.name, True)
        self.assertEqual(self.store.read()["profiles"][self.me.member_id]["history"], [])
        with self.assertRaises(ValueError):
            self.rename(self.other, "原始名", 8, 1)

    def test_owner_and_no_admin_escalation(self):
        self.club.set_organizer(self.owner, self.other.name, True)
        self.rename(self.me, "星星", 1)
        with self.assertRaises(PermissionError):
            self.club.profile(self.other, self.me.name)
        with self.assertRaises(PermissionError):
            self.club.moderate_profile(self.other, self.me.name, revision=1, operation_id=op(2),
                                       reason="演示", reset=True)
        self.club.moderate_profile(self.owner, self.me.name, revision=1, operation_id=op(3),
                                   reason="演示处理", nickname="小星")
        self.club.moderate_profile(self.owner, self.me.name, revision=2, operation_id=op(4),
                                   reason="演示恢复", reset=True)
        profile = self.club.profile(self.owner, self.me.name)
        self.assertEqual(profile["next_change_at"], 0)
        self.assertEqual([row["action"] for row in profile["history"]], ["rename", "moderate", "reset"])
        self.rename(self.me, "星星", 5, 3)
        self.assertEqual(self.club.login(self.me.name, self.old), self.me)

    def test_locked_participants_only_and_stale_roster(self):
        people = [self.me, *[self.club.login(n, self.old) for n in self.names[4:11]]]
        eid = self.club.create(self.me, "2030-02-01 18:00", "合成桌", size=8)
        for person in people:
            self.club.signup(person, eid, "确定参加")
        self.club.signup(self.other, eid, "担任法官")
        old = self.club.view(self.other)
        self.club.edit_profile(self.me, revision=0, operation_id=op(1), avatar_id="forest_05")
        players = [p.name for p in people]
        with self.assertRaises(ValueError):
            self.club.start(self.other, eid, players, profile_revisions=old["profile_revisions"])
        self.club.start(self.other, eid, players, profile_revisions=self.club.view(self.me)["profile_revisions"])
        for person in (self.me, self.other):
            self.assertTrue(self.club.profile(person)["locked"])
            with self.assertRaises(ValueError):
                self.club.edit_profile(person, revision=self.club.profile(person)["profile_revision"],
                                       operation_id=op(3), avatar_id="forest_01")
        self.rename(self.club.login("合成9", self.old), "新人", 4)
        self.assertEqual(self.club.view(self.me)["snapshot_cards"][eid][self.me.name]["avatar_id"], "forest_05")

    def test_two_devices_and_simultaneous_names(self):
        def race(args):
            try:
                return self.rename(*args)
            except ValueError:
                return False
        with ThreadPoolExecutor(2) as executor:
            self.assertEqual(sum(executor.map(race, [(self.me, "春风", 1), (self.other, "春风", 2)])), 1)
            third = self.club.login("合成3", self.old)
            self.assertEqual(sum(executor.map(race, [(third, "小寒", 3), (third, "小暑", 4)])), 1)
        self.assertEqual(len(self.club.profile(third)["history"]), 1)

    def test_failed_and_unknown_result_no_blind_replay(self):
        put = self.store.update

        def lost(callback):
            put(callback)
            raise ClubStoreError("unknown")
        with patch.object(self.store, "update", side_effect=ClubStoreError("offline")) as update:
            with self.assertRaises(ClubStoreError):
                self.rename(self.me, "小雨", 1)
            self.assertEqual(update.call_count, 1)
        self.assertEqual(self.club.profile(self.me)["next_change_at"], 0)
        with patch.object(self.store, "update", side_effect=lost) as update:
            self.assertTrue(self.rename(self.me, "小雨", 2))
            self.assertEqual(update.call_count, 1)
        self.assertEqual(len(self.club.profile(self.me)["history"]), 1)

    def test_invalid_fields_and_rollback_reader(self):
        self.rename(self.me, "夜晚", 1)
        closed = Club(self.store, self.group, self.owner.key)
        self.assertEqual(closed.profile(self.me)["nickname"], "夜晚")
        with self.assertRaises(ValueError):
            closed.edit_profile(self.me, revision=1, operation_id=op(2), avatar_id="forest_01")
        with self.assertRaises(ValueError):
            closed.register(self.group, "夜晚", "12345678")
        manifest, _ = encode(self.store.read())
        for bad in ({"avatar_id": "evil/01"}, {"profile_revision": True}, {"profile_version": 2},
                    {"nickname": "另一个"}, {"nickname_changed_at": "bad"}, {"unexpected": []},
                    {"history": [None]}, {"last_operation": "a"}):
            changed = deepcopy(manifest)
            changed["members"][self.me.member_id].update(bad)
            with self.assertRaises(ValueError):
                decode(changed)

    def test_no_choice_rename_explicit_old_default_and_reset(self):
        self.assertNotIn(self.me.member_id, self.store.read().get("profiles", {}))
        self.assertEqual(self.club.profile(self.me)["avatar_id"], NEUTRAL_AVATAR)
        new = self.club.register(self.group, "山海", "safe-pass", nickname="晓月")
        self.assertEqual(self.club.profile(new)["avatar_id"], NEUTRAL_AVATAR)
        self.rename(self.me, "初秋", 1)
        self.assertEqual(self.club.profile(self.me)["avatar_id"], NEUTRAL_AVATAR)
        old = legacy_default_avatar(self.me.member_id)
        self.club.edit_profile(self.me, revision=1, operation_id=op(2), avatar_id=old)
        self.assertEqual(self.club.profile(self.me)["avatar_id"], old)
        self.assertEqual(self.club.view(new)["cards"][self.me.name]["avatar_id"], old)
        self.club.edit_profile(self.me, revision=2, operation_id=op(3), avatar_id="")
        self.assertIsNone(self.store.read()["profiles"][self.me.member_id]["avatar_id"])
        self.assertEqual(self.club.view(new)["cards"][self.me.name]["avatar_id"], NEUTRAL_AVATAR)

    def test_all_36_choices_and_restoration(self):
        for i, choice in enumerate(AVATARS):
            with self.subTest(choice=choice):
                self.club.edit_profile(self.me, revision=2*i, operation_id=op(2*i+1), avatar_id=choice)
                self.assertEqual(self.club.profile(self.me)["avatar_id"], choice)
                self.club.edit_profile(self.me, revision=2*i+1, operation_id=op(2*i+2), avatar_id="")
                self.assertEqual(self.club.profile(self.me)["avatar_id"], NEUTRAL_AVATAR)
                self.assertIsNone(self.store.read()["profiles"][self.me.member_id]["avatar_id"])

    def test_older_reader_keeps_its_existing_default(self):
        with patch("service.club_codec.NEUTRAL_AVATAR_READER", 0):
            self.assertEqual(self.club.profile(self.me)["avatar_id"], legacy_default_avatar(self.me.member_id))

    def test_avatar_reset_and_no_password_bypass(self):
        first = self.club.profile(self.me)
        with self.assertRaises(PermissionError):
            self.club.edit_profile(self.me, revision=0, operation_id=op(1), nickname="新名", password="incorrect")
        self.club.edit_profile(self.me, revision=0, operation_id=op(2), avatar_id="fantasy_04")
        self.club.edit_profile(self.me, revision=1, operation_id=op(3), avatar_id="")
        self.assertEqual(self.club.profile(self.me)["avatar_id"], first["default_avatar_id"])
        self.assertEqual(self.club.profile(self.me)["next_change_at"], 0)

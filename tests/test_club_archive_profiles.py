"""Synthetic lock, seat, profile and immutable archive integration tests."""
from copy import deepcopy
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import board_name, roles_for
from service.club import Club, Identity, empty_v2
from service.club_codec import decode, encode, hydrate, hydrate_replay, path_for, snapshot_cards
from service.club_avatar_ids import AVATARS, NEUTRAL_AVATAR, legacy_default_avatar
from service.club_profiles import default_avatar
from service.club_reports import statistics
from service.club_table import judge_seed, table_action, table_view
from storage.club_store import MemoryStore, _encode
from test_club_store_v2 import FakeGit


_FEATURES = {"snapshots", "profiles", "avatars", "admin"}


class ProfileArchives(TestCase):
    def make_club(self, *, memory=False, features=_FEATURES, mode="paper"):
        self.owner = Identity("", "XZ1_456-k9E")
        self.users = [Identity(f"模拟{i}", f"fixture-{i}", f"m_{i:032x}") for i in range(10)]
        self.host, self.judge, self.other = self.users[0], self.users[-2], self.users[-1]
        self.names = [p.name for p in self.users[:8]]
        data = empty_v2()
        data["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in self.users}
        data["ids"] = {p.name: p.member_id for p in self.users}
        self.store = MemoryStore(data) if memory else FakeGit(_encode(encode(data)[0]))
        self.club = Club(self.store, "Ab3-Gh7_90M", self.owner.key, features=features)
        self.gid = self.club.create(self.host, "2030-01-02 17:00", "合成测试", size=8,
                                    election=False, mode=mode)
        for p in self.users[:8]:
            self.club.signup(p, self.gid, "确定参加")
        if mode != "auto":
            self.club.signup(self.judge, self.gid, "担任法官")

    def rename(self, who, nickname, avatar, revision=0):
        self.club.edit_profile(who, nickname=nickname, password=who.key, avatar_id=avatar,
                               revision=revision, operation_id=f"{revision+1:032x}")

    def lock(self, gid):
        return self.club.start(self.judge, gid, self.names)

    def report(self, gid, attempt, names, judge=None):
        return dict(schema=1, event_id=gid, attempt_id=attempt, judge=judge or self.judge.name,
                    board=board_name(8), election=False, winner="好人", timeline=["第1天 · 测试"],
                    players=[dict(name=n, role=r) for n, r in zip(names, roles_for(8))])

    def test_two_games_changed_names_avatars_and_judge_merge_by_id_in_both_stores(self):
        for memory in (True, False):
            with self.subTest(memory=memory):
                self.make_club(memory=memory)
                first = self.gid
                attempt = self.lock(first)
                old = self.report(first, attempt, self.names[::-1])
                self.club.finish(self.judge, first, old)
                before = self.club.replay(self.host, first)
                self.assertEqual(before[1][self.host.name], default_avatar(self.host.member_id))
                if not memory:
                    original = self.store.snapshots[self.store.head][path_for(first)]
                self.rename(self.host, "蓝桉", "forest_02")
                self.rename(self.judge, "晚钟", "traveler_03")
                self.assertEqual(self.club.login(self.host.name, self.host.key), self.host)
                self.club.finish(self.judge, first, old)  # Retried by the first phone after both renames.
                view = self.club.view(self.host)
                second = self.club.next_game(self.host, first, previous=view["gatherings"][first])
                self.assertEqual(self.store.read()["events"][second]["proposed"], self.names[::-1])
                locked = self.lock(second)
                new = self.report(second, locked, ["蓝桉", *self.names[1:]], "晚钟")
                self.club.finish(self.judge, second, new)
                self.assertEqual(self.club.replay(self.host, first), before)
                report, avatars = self.club.replay(self.host, second)
                self.assertEqual(report["players"], new["players"])
                self.assertEqual((report["judge"], avatars["晚钟"], avatars["蓝桉"]),
                                 ("晚钟", "traveler_03", "forest_02"))
                self.assertNotIn(self.host.name, str((report, avatars)))
                self.assertNotIn(self.host.member_id, str((report, avatars)))
                self.assertEqual(self.club.report(self.host, second)["players"][0]["name"], self.host.name)
                if not memory:
                    self.assertEqual(self.store.snapshots[self.store.head][path_for(first)], original)
                    self.assertNotIn("snapshots", self.store.raw_snapshot()[1])
                    self.store.calls.clear()
                data = self.store.read()
                score = statistics(list(data["reports"].values()), gatherings=data["gatherings"], ids=data["ids"])
                self.assertEqual(score["players"][self.host.member_id]["games"], 2)
                self.assertEqual(score["players"][self.host.member_id]["activities"], 1)
                judge = score["players"][self.judge.member_id]
                self.assertEqual((judge["activities"], judge["games"], judge["judged"], judge["win_rate"]),
                                 (1, 0, 2, None))
                self.assertEqual(score["titles"]["幕后功臣"], [self.judge.member_id])
                if not memory:
                    self.assertFalse(any("/reports/" in path for _, path in self.store.calls))

    def test_locked_people_only_stale_revision_reopen_and_exact_import(self):
        self.make_club()
        revisions = dict.fromkeys(self.names + [self.judge.name], 0)
        self.rename(self.judge, "青岚", "forest_03")
        with self.assertRaises(ValueError):
            self.club.start(self.judge, self.gid, self.names, profile_revisions=revisions)
        revisions[self.judge.name] = 1
        attempt = self.club.start(self.judge, self.gid, self.names, profile_revisions=revisions)
        self.rename(self.other, "赤桐", "fantasy_12")
        for member in (self.host, self.judge):
            with self.assertRaises(ValueError):
                self.club.edit_profile(member, avatar_id="forest_04", revision=revisions[member.name],
                                       operation_id="b" * 32)
        old = self.report(self.gid, attempt, self.names, "青岚")
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.gid, dict(old, judge=self.judge.name))
        self.club.manage(self.owner, self.gid, "重新开放")
        self.assertNotIn("snapshots", self.store.raw_snapshot()[1])
        self.rename(self.host, "新客", "forest_04")
        new = self.lock(self.gid)
        for bad in (old, dict(old, attempt_id=new)):
            with self.assertRaises(ValueError):
                self.club.finish(self.judge, self.gid, bad)
        report = self.report(self.gid, new, ["新客", *self.names[1:]], "青岚")
        self.club.finish(self.owner, self.gid, report)
        self.club.finish(self.judge, self.gid, report)
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.gid, dict(report, timeline=["另一局"]))

    def test_old_and_neutral_locks_survive_rename_archive_and_replay(self):
        self.make_club()
        old_choice = legacy_default_avatar(self.host.member_id)
        self.rename(self.host, "蓝桉", old_choice)
        self.rename(self.judge, "晚钟", None)
        # Build a pre-upgrade lock with a renamed judge, explicit old choice
        # and unedited accounts. Reading this must never rewrite the snapshot.
        with patch("service.club_profiles.default_avatar", legacy_default_avatar):
            attempt = self.lock(self.gid)
        manifest = self.store.raw_snapshot()[1]
        cards = manifest["snapshots"][self.gid]["cards"]
        for mid, card in cards.items():
            self.assertEqual(card["avatar_id"], legacy_default_avatar(mid))
        self.assertEqual(encode(decode(manifest), manifest), (manifest, {}))
        self.club.finish(self.judge, self.gid, self.report(self.gid, attempt, ["蓝桉", *self.names[1:]], "晚钟"))
        old = self.club.replay(self.host, self.gid)[1]
        self.assertEqual(old["晚钟"], legacy_default_avatar(self.judge.member_id))
        self.assertEqual(old["蓝桉"], old_choice)
        second = self.club.next_game(self.host, self.gid,
                                     previous=self.club.view(self.host)["gatherings"][self.gid])
        with patch("service.club_profiles.default_avatar", return_value=NEUTRAL_AVATAR):
            attempt = self.lock(second)
        current = self.store.raw_snapshot()[1]
        self.assertEqual(encode(decode(current), current), (current, {}))
        frozen = snapshot_cards(self.store.read(), second)
        self.assertEqual(frozen[self.host.name]["avatar_id"], old_choice)
        self.assertEqual(frozen[self.judge.name]["avatar_id"], NEUTRAL_AVATAR)
        self.club.finish(self.judge, second, self.report(second, attempt, ["蓝桉", *self.names[1:]], "晚钟"))
        self.assertEqual(self.club.replay(self.host, self.gid)[1], old)
        self.assertEqual(self.club.replay(self.host, second)[1]["晚钟"], NEUTRAL_AVATAR)

    def test_only_exact_defaults_valid_for_unselected_accounts(self):
        self.make_club()
        mid, judge = self.host.member_id, self.judge.member_id
        self.rename(self.host, "蓝桉", legacy_default_avatar(mid))
        self.lock(self.gid)
        manifest = self.store.raw_snapshot()[1]
        unexpected = next(a for a in AVATARS if a != legacy_default_avatar(judge))
        for member, value in [(mid, NEUTRAL_AVATAR), (judge, unexpected), (judge, None),
                              (judge, "Neutral"), (judge, "neutral_01"), (judge, []), (judge, "../neutral")]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                bad = deepcopy(manifest)
                bad["snapshots"][self.gid]["cards"][member]["avatar_id"] = value
                decode(bad)
        with self.assertRaises(ValueError):
            manifest["members"][mid]["avatar_id"] = NEUTRAL_AVATAR
            decode(manifest)
        with self.assertRaises(ValueError):
            self.club.edit_profile(self.other, revision=0, operation_id="b" * 32, avatar_id=NEUTRAL_AVATAR)

    def test_prior_lock_keeps_schema_three_after_rollout(self):
        self.make_club(features=())
        attempt = self.lock(self.gid)
        self.assertNotIn("snapshots", self.store.raw_snapshot()[1])
        upgraded = Club(self.store, self.club.group, self.owner.key, features=_FEATURES)
        old = self.report(self.gid, attempt, self.names)
        upgraded.finish(self.judge, self.gid, old)
        self.assertEqual(self.store.read_file(self.store.head, path_for(self.gid))["schema"], 3)
        self.assertEqual(upgraded.replay(self.host, self.gid), (upgraded.report(self.host, self.gid), {}))

    def test_lock_and_report_bindings_reject_corruption_even_when_file_digest_is_updated(self):
        self.make_club()
        self.rename(self.host, "蓝桉", "forest_02")
        attempt = self.lock(self.gid)
        manifest = self.store.raw_snapshot()[1]
        for mutate in (lambda lock: lock.update(schema=True),
                       lambda lock: lock.update(attempt_id="c" * 16),
                       lambda lock: lock["cards"].pop(self.host.member_id),
                       lambda lock: lock["cards"][self.host.member_id].update(avatar_id="bad"),
                       lambda lock: lock["cards"][self.host.member_id].update(nickname=self.judge.name)):
            bad = deepcopy(manifest)
            mutate(bad["snapshots"][self.gid])
            with self.assertRaises(ValueError):
                decode(bad)
        self.club.finish(self.judge, self.gid, self.report(self.gid, attempt, ["蓝桉", *self.names[1:]]))
        manifest = self.store.raw_snapshot()[1]
        raw = self.store.read_file(self.store.head, path_for(self.gid))
        self.assertEqual(raw["schema"], 4)
        self.assertEqual(encode(decode(manifest), manifest), (manifest, {}))
        for mutate in (lambda r: r["player_ids"].reverse(),
                       lambda r: r.update(schema=3),
                       lambda r: r["source"]["players"][0].update(name="假名"),
                       lambda r: r["source"].update(judge="冒名"),
                       lambda r: r["cards"][self.host.member_id].update(avatar_id="fantasy_07"),
                       lambda r: r.update(attempt_id=self.gid),
                       lambda r: r["source"]["players"].reverse()):
            bad = deepcopy(raw)
            mutate(bad)
            manifest["report_index"][self.gid]["sha256"] = sha256(_encode(bad)).hexdigest()
            for read in (hydrate, hydrate_replay):
                with self.assertRaises(ValueError):
                    read(manifest, self.gid, bad)

    def test_electronic_final_order_and_aliases_survive_switching_off_editors(self):
        self.make_club(mode="digital")
        self.rename(self.host, "桥灯", "forest_02")
        self.rename(self.judge, "橡果", "traveler_01")
        self.club = Club(self.store, self.club.group, self.owner.key)
        game = self.store.read()["events"][self.gid]
        self.club.arrange(self.judge, self.gid, self.names, previous={k: v for k, v in game.items() if k != "creator"})
        rid = self.lock(self.gid)
        self.assertEqual(snapshot_cards(self.store.read(), self.gid)[self.host.name]["nickname"], "桥灯")

        def act(member, action, value=None):
            view = table_view(self.club, member, self.gid, rid)
            table_action(self.club, member, self.gid, rid, view["token"], action, value)

        act(self.host, "swap", 2)
        act(self.users[1], "swap", 1)
        with patch("service.club_table._deal", return_value=list(roles_for(8))):
            for action in ("ready", "read"):
                for player in self.users[:8]:
                    act(player, action)
        seed = judge_seed(self.club, self.judge, self.gid, rid)
        self.assertEqual(seed["players"][:2], [self.users[1].name, "桥灯"])
        self.assertEqual(seed["judge"], "橡果")
        report = self.report(self.gid, rid, seed["players"], seed["judge"])
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.gid, dict(report, players=report["players"][::-1]), round_id=rid)
        self.club.finish(self.judge, self.gid, report, round_id=rid)
        raw = self.store.read_file(self.store.head, path_for(self.gid))
        self.assertEqual(raw["player_ids"][:2], [self.users[1].member_id, self.host.member_id])
        self.assertEqual(self.club.replay(self.host, self.gid)[1]["桥灯"], "forest_02")

    def test_automatic_reopen_and_terminal_archive_use_no_private_deal_in_lock(self):
        self.make_club(mode="auto")
        self.rename(self.host, "竹林", "fantasy_07")
        first = self.club.start(self.host, self.gid, self.names)
        view = self.club.view(self.host)
        self.club.reopen_table(self.host, self.gid, previous=view["events"][self.gid])
        self.assertNotIn("snapshots", self.store.raw_snapshot()[1])
        rid = self.club.start(self.host, self.gid, self.names)
        self.assertNotEqual(first, rid)

        def act(member, action, value=None):
            view = table_view(self.club, member, self.gid, rid)
            table_action(self.club, member, self.gid, rid, view["token"], action, value)

        with patch("service.club_table._deal", return_value=list(roles_for(8))):
            for i, player in enumerate(self.users[:8], 1):
                act(player, "seat", i)
                act(player, "ready")
        for player in self.users[:8]:
            act(player, "read")
        doc = self.store.raw_snapshot()[1]
        self.assertFalse(doc["report_index"])
        self.assertNotIn("roles", doc["games"][self.gid])
        lock = doc["snapshots"][self.gid]
        self.assertEqual(set(lock), {"schema", "attempt_id", "cards"})
        self.assertTrue(all(set(card) == {"nickname", "avatar_id"} for card in lock["cards"].values()))
        game = self.club.tables.tables[self.gid]
        game.game._remove([s for s, p in game.game._game.players.items() if p["role"] == "平民"])
        self.assertTrue(game.game._end_if_won(game.time()))
        self.assertTrue(table_view(self.club, self.host, self.gid, rid)["archived"])
        report, avatars = self.club.replay(self.host, self.gid)
        self.assertIsNone(report["judge"])
        self.assertEqual(report["players"][0]["name"], "竹林")
        self.assertEqual(avatars["竹林"], "fantasy_07")
        self.assertEqual(self.store.read_file(self.store.head, path_for(self.gid))["schema"], 4)

    def test_statistics_reject_ambiguous_or_missing_id_not_current_labels(self):
        self.make_club()
        report = self.report(self.gid, self.lock(self.gid), self.names)
        ids = self.store.read()["ids"]
        with self.assertRaises(ValueError):
            statistics([report], ids={**ids, self.host.name: self.judge.member_id})
        with self.assertRaises(ValueError):
            statistics([report], ids={n: mid for n, mid in ids.items() if n != self.judge.name})

"""Isolated profile rollout, rollback and concurrent changes in a synthetic private store."""
import json
from unittest import TestCase
from unittest.mock import patch

import test_club_archive_profiles as archives
from test_club_store_v2 import FakeGit
from service.club import Club
from service.club_rollout import PATH, STAGES, RolloutStore, read_stage
from service.club_reports import statistics
from storage.club_store import ClubStoreError


class StageGit(RolloutStore, FakeGit):
    mode = "100644"

    def set_stage(self, stage):
        self.snapshots[self.head][PATH] = json.dumps(dict(schema=1, stage=stage)).encode()

    def _request(self, path, body=None, *, method=None):
        if path == "/git/trees/" + "e" * 40:
            entries = [dict(path=p, mode=self.mode, type="blob", sha="b" * 40)
                       for p in self.snapshots[self.head]]
            return 200, dict(sha="e" * 40, tree=entries, truncated=self.truncated)
        return super()._request(path, body, method=method)


class RolloutTests(TestCase):
    def test_strict_file_only(self):
        store = StageGit(b"{}")
        self.assertEqual(read_stage(store), "off")
        for raw in (b"{}", b"[]", b'{"schema":true,"stage":"full"}',
                    b'{"schema":1,"stage":"full","stage":"full"}',
                    b'{"schema":1,"stage":"full","extra":0}',
                    b'{"schema":1,"stage":"FULL"}', b" " * 129, b"\xff"):
            store.snapshots[store.head][PATH] = raw
            self.assertEqual(read_stage(store), "unavailable")
        store.set_stage("full")
        self.assertEqual(read_stage(store), "full")
        for attr, value in [("mode", "120000"), ("private", False), ("truncated", True)]:
            with patch.object(store, attr, value):
                self.assertEqual(read_stage(store), "unavailable")
        with patch.object(store, "_request", side_effect=ClubStoreError("offline")):
            self.assertEqual(read_stage(store), "unavailable")

    def test_override_and_uncached_admin(self):
        from ui import club_ui
        settings = {"SWV_CLUB_" + k: v for k, v in zip(
            ("REPO", "TOKEN", "GROUP", "ADMIN"), ("fixture/fiction", "token", "Ab3-Gh7_90M", "XZ1_456-k9E"))}
        session = {}
        with patch.object(club_ui.st, "secrets", settings), patch.object(club_ui.st, "session_state", session), \
                patch.object(club_ui, "_preview_stage", return_value="full") as preview, \
                patch.object(club_ui, "read_stage", return_value="off") as live:
            for setting in ("", "invalid", "profiles"):
                settings["SWV_CLUB_PROFILE_FEATURES"] = setting
                self.assertFalse(club_ui._configured().features)
            preview.assert_not_called()
            del settings["SWV_CLUB_PROFILE_FEATURES"]
            self.assertTrue(club_ui._configured().registration_profiles_enabled)
            session["club_identity"] = archives.Identity("", "fixture")
            self.assertFalse(club_ui._configured().features)
            preview.assert_called_once()
            live.assert_called_once()

    def setup_stage(self, stage):
        c = self.c = archives.ProfileArchives()
        c.make_club()
        c.store = StageGit(c.store.snapshots[c.store.head]["club.json"])
        self.enable(stage)
        return c

    def enable(self, stage):
        c = self.c
        c.store.set_stage(stage)
        c.store.stage = read_stage(c.store)
        c.club = Club(c.store, c.club.group, c.owner.key, features=STAGES[c.store.stage])

    def test_stale_registration_lock_and_profile_are_blocked(self):
        c = self.setup_stage("full")
        c.store.set_stage("off")
        original = c.store.read()
        with self.assertRaises(ClubStoreError):
            c.club.register(c.club.group, "成员新", "password-8aJ", nickname="星光")
        with self.assertRaises(ClubStoreError):
            c.lock(c.gid)
        with self.assertRaises(ClubStoreError):
            c.rename(c.host, "新名字", "forest_01")
        self.assertEqual(c.store.read(), original)
        c.club.signup(c.other, c.gid, "确定参加")

    def test_unavailable_blocks_new_locks_but_preserves_existing_archive(self):
        c = self.setup_stage("snapshots")
        c.store.truncated = True
        with self.assertRaisesRegex(ClubStoreError, "暂时无法核对"):
            c.lock(c.gid)
        c.store.truncated = False
        attempt = c.lock(c.gid)
        c.store.snapshots[c.store.head][PATH] = b"{}"
        self.assertEqual(read_stage(c.store), "unavailable")
        c.club.finish(c.judge, c.gid, c.report(c.gid, attempt, c.names))
        self.assertEqual(len(c.club.replay(c.host, c.gid)[1]), 9)

    def test_concurrent_config_commit_between_validation_and_publish(self):
        c = self.setup_stage("full")
        def race(proposed):
            c.store.interrupt = None
            new = "9" * 40
            c.store.snapshots[new] = dict(c.store.snapshots[c.store.head])
            c.store.head = new
            c.store.set_stage("off")
            return 422, {}
        c.store.interrupt = race
        with self.assertRaises(ClubStoreError):
            c.rename(c.host, "新名字", "forest_01")
        self.assertFalse(c.store.read().get("profiles"))
        self.assertEqual(read_stage(c.store), "off")

    def test_three_games_and_rollback(self):
        c = self.setup_stage("snapshots")
        first = c.gid

        def record(labels):
            attempt = c.lock(c.gid)
            c.club.finish(c.judge, c.gid, c.report(c.gid, attempt, labels))
            return c.club.replay(c.host, c.gid)

        def next_game():
            previous = c.club.view(c.host)["gatherings"][first]
            c.gid = c.club.next_game(c.host, c.gid, previous=previous)

        original = record(c.names)
        self.assertEqual(len(original[1]), 9)
        self.enable("avatars")
        c.club.edit_profile(c.host, revision=0, avatar_id="forest_02", operation_id="1"*32)
        with self.assertRaises(ValueError):
            c.rename(c.host, "新名字", "forest_01", 1)
        next_game()
        second = c.gid
        portrait = record(c.names)
        self.assertEqual(portrait[1][c.host.name], "forest_02")
        self.enable("full")
        c.rename(c.host, "新名字", "fantasy_01", 1)
        self.assertEqual(c.club.login(c.host.name, c.host.key), c.host)
        next_game()
        changed = record(["新名字", *c.names[1:]])
        self.assertEqual(changed[1]["新名字"], "fantasy_01")
        self.assertEqual(c.club.profile(c.owner, c.host.name)["nickname"], "新名字")
        data = c.store.read()
        scores = statistics(list(data["reports"].values()), ids=data["ids"], gatherings=data["gatherings"])
        row = scores["players"][c.host.member_id]
        self.assertEqual((row["games"], row["activities"]), (3, 1))
        self.enable("off")
        for gid, expected in [(first, original), (second, portrait), (c.gid, changed)]:
            self.assertEqual(c.club.replay(c.host, gid), expected)
        with self.assertRaises(ValueError):
            c.club.edit_profile(c.host, revision=2, avatar_id="", operation_id="2"*32)
        self.assertEqual(c.club.view(c.host)["cards"][c.host.name]["nickname"], "新名字")

"""Operator procedures exercised with isolated Git trees and dummy local encryption."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from service import club_migration as migration
from service.club import Club, Identity
from service.club_codec import path_for
from service.club_table import table_view
from storage.club_store import ClubStoreError, _encode
from test_club_store_v2 import GAME, FakeGit, fixture


class MigrationTests(TestCase):
    def setUp(self):
        self.data = fixture()[0]
        self.data["reports"][GAME]["timeline"] = ["第3天 · 投票"]
        self.original = _encode(self.data) + b"\n"
        self.store = FakeGit(self.original)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sealed"
        for func in ("protect", "unprotect"):
            mock = patch.object(migration, func, lambda raw: raw[::-1])
            mock.start()
            self.addCleanup(mock.stop)

    def test_readback_recovery_and_reusable_ids(self):
        migration.rehearse(self.store, self.path)
        migration.rehearse(self.store, self.path)
        self.assertTrue(all(method == "GET" for method, _ in self.store.calls))
        with self.assertRaises(ClubStoreError):
            migration.stage(self.store, self.path, lambda: False)
        staged = migration.stage(self.store, self.path, lambda: True)
        ids = self.store.read()["ids"]
        with self.assertRaises(ClubStoreError):
            migration.enable(self.store, self.path, staged, lambda: False)
        self.assertFalse(self.store.raw_snapshot()[1]["writable"])
        restored = migration.rollback_fenced(self.store, self.path, staged)
        self.assertEqual(self.store.read_bytes(restored), self.original)
        new = self.path.with_suffix(".retry")
        migration.rehearse(self.store, new, prior_backup=self.path)
        second = migration.stage(self.store, new, lambda: True)
        migration.enable(self.store, new, second, lambda: True)
        self.assertTrue(self.store.raw_snapshot()[1]["writable"])
        self.assertEqual(self.store.read()["ids"], ids)
        with self.assertRaises(ClubStoreError):
            migration.rollback_fenced(self.store, new, self.store.head)
        club = Club(self.store, "Ab3-Gh7_90M", "XZ1_456-k9E")
        owner = Identity("", club.admin)
        self.assertEqual(table_view(club, owner, GAME, GAME, public=True)["game"]["round"], 3)
        self.store.calls.clear()
        with self.assertRaises(PermissionError):
            club.report(Identity("", "expired"), GAME)
        self.assertFalse(any(path_for(GAME) in path for _, path in self.store.calls))

    def test_corrupt_archive_never_enables(self):
        migration.rehearse(self.store, self.path)
        head = migration.stage(self.store, self.path, lambda: True)
        self.store.snapshots[head][path_for(GAME)] = b"{}"
        with self.assertRaises((ClubStoreError, ValueError)):
            migration.enable(self.store, self.path, head, lambda: True)
        self.assertFalse(self.store.raw_snapshot()[1]["writable"])
        migration.rollback_fenced(self.store, self.path, head)
        self.assertEqual(self.store.read_bytes(self.store.head), self.original)

    def test_stale_backup_wrong_target_and_in_progress_are_rejected(self):
        migration.rehearse(self.store, self.path)
        previous = self.store.head
        self.store.snapshots[previous]["club.json"] = self.original + b" "
        with self.assertRaises(ClubStoreError):
            migration.stage(self.store, self.path, lambda: True)
        self.store.login_scope = "other/synthetic"
        with self.assertRaises(ClubStoreError):
            migration.rehearse(self.store, self.path)
        del self.data["reports"][GAME]
        self.data["events"][GAME].update(status="进行中", round_id="a" * 32)
        with self.assertRaises((ClubStoreError, ValueError)):
            migration.rehearse(FakeGit(_encode(self.data)), self.path.with_suffix(".active"))
        self.assertEqual(self.store.head, previous)

"""Protected V2 rehearsal with synthetic repositories and a dummy DPAPI boundary."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from service import club_profile_backup as backup
from service.club_codec import encode, freeze_cards, path_for
from storage.club_store import ClubStoreError, MAX_CLUB_BYTES, _encode
from test_club_store_v2 import FakeGit, GAME, fixture


class ProfileBackupTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sealed.bin"
        self.legacy, data = fixture()
        other = "b" * 16
        data["events"][other] = dict(deepcopy(data["events"][GAME]), attempt_id=other)
        data["gatherings"][GAME]["games"].append(other)
        data["reports"][other] = dict(deepcopy(data["reports"][GAME]), event_id=other)
        freeze_cards(data, other, True)
        self.doc, files = encode(data)
        self.raw = json.dumps(self.doc, ensure_ascii=False, indent=2).encode() + b"\n"
        self.store = FakeGit(self.raw)
        self.tree = self.store.snapshots[self.store.head]
        self.tree.update({p: _encode(file) + b"\n" for p, file in files.items()})
        for fn, effect in (("protect", lambda raw: b"!" + raw[::-1]),
                           ("unprotect", lambda blob: blob[1:][::-1])):
            mock = patch.object(backup, fn, side_effect=effect)
            mock.start()
            self.addCleanup(mock.stop)

    def tearDown(self):
        self.assertTrue(all(method == "GET" for method, _ in self.store.calls))

    def test_roundtrip_mixed_schemas_exact_bytes_read_only_and_no_overwrite(self):
        original = deepcopy(self.tree)
        head = self.store.head
        expected = dict(head=head, reports=2, manifest_bytes=len(self.raw),
                        remaining_bytes=MAX_CLUB_BYTES - len(self.raw), writable=True, multi=True)
        self.assertEqual(backup.preflight(self.store, self.path, expected_head=head), expected)
        self.assertEqual(backup.verify(self.store, self.path, expected_head=head), expected)
        self.assertEqual(self.tree, original)
        saved = self.path.read_bytes()
        self.assertNotIn(b"credential", saved)
        self.assertNotIn(self.store.login_scope.encode(), saved)
        with self.assertRaises(ClubStoreError):
            backup.preflight(self.store, self.path)
        self.assertEqual(self.path.read_bytes(), saved)
        for path in ("club.json", path_for(GAME)):
            self.tree[path] += b" "
            with self.assertRaises(ClubStoreError):
                backup.verify(self.store, self.path)
            self.tree[path] = original[path]
        for corrupt in (saved[:-1], saved + b"x", b"\xff" * 4, b"legacy-backup"):
            self.path.write_bytes(corrupt)
            with self.assertRaises(ClubStoreError):
                backup.verify(self.store, self.path)

    def test_fenced_and_single_game_flags_are_not_toggled(self):
        self.tree["club.json"] = _encode(dict(self.doc, writable=False, multi=False))
        result = backup.preflight(self.store, self.path)
        self.assertFalse(result["writable"] or result["multi"])

    def test_missing_or_unindexed_report_damaged_index_invalid_id_and_legacy_rejected(self):
        original = deepcopy(self.tree)
        for change in (
            lambda: self.tree.pop(path_for(GAME)),
            lambda: self.tree.update({path_for("c" * 16): b"{}"}),
            lambda: self.tree.update({path_for(GAME): b"{}"}),
            lambda: self.tree.update({"club.json": _encode(self.legacy)}),
            lambda: self.tree.update({"club.json": _encode(dict(self.doc, members={}))}),
            lambda: self.tree.update({"club.json": _encode(dict(self.doc, report_index={}))}),
        ):
            change()
            with self.assertRaises(ClubStoreError):
                backup.preflight(self.store, self.path)
            self.assertFalse(self.path.exists())
            self.tree.clear()
            self.tree.update(original)
        self.store.truncated = True
        with self.assertRaises(ClubStoreError):
            backup.preflight(self.store, self.path)

    def test_wrong_scope_public_store_stale_head_and_concurrent_branch_change(self):
        self.store.private = False
        with self.assertRaises(ClubStoreError):
            backup.preflight(self.store, self.path)
        self.store.private = True
        with self.assertRaises(ClubStoreError):
            backup.preflight(self.store, self.path, expected_head="e" * 40)
        original = self.store.head
        new = "d" * 40
        self.store.snapshots[new] = deepcopy(self.tree)
        reader = self.store.read_bytes

        def race(head, path="club.json"):
            if path.startswith("reports/"):
                self.store.head = new
            return reader(head, path)

        with patch.object(self.store, "read_bytes", side_effect=race), self.assertRaises(ClubStoreError):
            backup.preflight(self.store, self.path)
        self.assertFalse(self.path.exists())
        self.store.head = original
        backup.preflight(self.store, self.path)
        self.store.head = new
        with self.assertRaises(ClubStoreError):
            backup.verify(self.store, self.path)
        self.store.head = original
        self.store._repo = self.store.login_scope = "fixture/different"
        with self.assertRaises(ClubStoreError):
            backup.verify(self.store, self.path)

    def test_locked_game_and_dpapi_failure_stop_without_plaintext_or_remote_writes(self):
        data = fixture()[1]
        data["reports"].clear()
        data["gatherings"][GAME].update(closed=False)
        data["events"][GAME].update(status="进行中", round_id=GAME)
        locked, _ = encode(data)
        self.tree["club.json"] = _encode(locked)
        with self.assertRaisesRegex(ClubStoreError, "锁定"):
            backup.preflight(self.store, self.path)
        self.tree["club.json"] = self.raw
        with patch.object(backup, "protect", side_effect=RuntimeError("private-value")):
            with self.assertRaises(ClubStoreError) as error:
                backup.preflight(self.store, self.path)
            self.assertNotIn("private-value", str(error.exception))
        self.assertFalse(self.path.exists())
        with patch.object(backup, "unprotect", return_value=b"broken"), self.assertRaises(ClubStoreError):
            backup.preflight(self.store, self.path)

    def test_no_repository_local_target(self):
        with self.assertRaises(ClubStoreError):
            backup.preflight(self.store, Path(__file__).parent / "not-created-test-backup")
        self.assertFalse(self.store.calls)

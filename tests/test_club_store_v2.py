"""Synthetic private-repository snapshots, optimistic commits, cutover and recovery."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
import json
from unittest import TestCase
from unittest.mock import Mock

from engine.club_boards import board_name, roles_for
from service.club import Club, Identity
from service.club_codec import encode, migrate, path_for
from storage.club_store import ClubStoreError, GitHubStore, MemoryStore, _encode


GAME = "a" * 16


def fixture():
    names = [f"演示{i}" for i in range(8)]
    ids = {name: f"m_{i:032x}" for i, name in enumerate(names)}
    members = {name: f"{i:064x}" for i, name in enumerate(names)}
    event = dict(status="已归档", roster=names, queue=names, maybe=[], judge=None,
                 when="2026-01-01 17:30", place="合成", size=8, election=False, mode="auto")
    report = dict(schema=2, event_id=GAME, board=board_name(8), judge=None, winner="狼人",
                  players=[dict(name=n, role=r) for n, r in zip(names, roles_for(8))],
                  timeline=["合成记录"], election=False)
    doc = dict(version=1, members=members, events={GAME: event}, reports={GAME: report})
    return doc, migrate(doc, ids)


class FakeGit(GitHubStore):
    """Keep trees separate from reachable history. Never open a connection."""
    def __init__(self, original):
        super().__init__("fixture/fiction", "mock-value-not-real")
        self.head = "a" * 40
        self.snapshots = {self.head: {"club.json": original, "other.txt": b"preserve"}}
        self.parents = {}
        self.tree = {}
        self.calls = []
        self.interrupt = None
        self.truncated = False
        self.private = True

    def _request(self, path, body=None, *, method=None):
        verb = method or ("GET" if body is None else "PUT")
        self.calls.append((verb, path))
        if path == "":
            return 200, dict(full_name=self._repo, private=self.private, default_branch="release/test")
        if path == "/git/ref/heads/release/test":
            return 200, dict(ref="refs/heads/release/test", object=dict(type="commit", sha=self.head))
        if path.startswith("/contents/") and verb == "GET":
            key, _, sha = path[len("/contents/"):].partition("?ref=")
            raw = self.snapshots[sha or self.head].get(key)
            if raw is None:
                return 404, {}
            return 200, dict(path=key, type="file", size=len(raw), sha="b" * 40,
                             content=b64encode(raw).decode(), encoding="base64")
        if path.startswith("/git/commits/"):
            sha = path.split("/")[-1]
            return 200, dict(sha=sha, tree=dict(sha="e" * 40),
                             parents=[dict(sha=self.parents[sha])] if sha in self.parents else [])
        if path == "/git/trees/" + "e" * 40 + "?recursive=1":
            return 200, dict(sha="e" * 40, truncated=self.truncated,
                             tree=[dict(path=k, mode="100644") for k in self.snapshots[self.head]])
        if path == "/git/trees" and verb == "POST":
            assert body["base_tree"] == "e" * 40
            self.tree = dict(self.snapshots[self.head])
            self.tree.update({e["path"]: e["content"].encode() for e in body["tree"]})
            return 201, dict(sha="f" * 40)
        if path == "/git/commits" and verb == "POST":
            assert body["parents"] == [self.head] and body["tree"] == "f" * 40
            sha = f"{len(self.snapshots):040x}"
            self.snapshots[sha] = self.tree
            self.parents[sha] = self.head
            return 201, dict(sha=sha)
        if path == "/git/refs/heads/release/test" and verb == "PATCH":
            assert body["force"] is False
            if self.interrupt:
                return self.interrupt(body["sha"])
            self.head = body["sha"]
            return 200, dict(object=dict(sha=self.head))
        if path == "/contents/club.json" and verb == "PUT":
            assert body["sha"] == "b" * 40
            self.snapshots[self.head]["club.json"] = b64decode(body["content"])
            return 200, {}
        raise AssertionError((verb, path))


class ClubV2StoreTests(TestCase):
    def setUp(self):
        self.old, self.logical = fixture()
        self.manifest, self.files = encode(self.logical)
        self.manifest["writable"] = False
        self.original = json.dumps(self.old, ensure_ascii=False, indent=2).encode()
        self.store = FakeGit(self.original)

    def cutover(self):
        return self.store.promote(self.store.head, self.manifest, self.files)

    def seed_for_archive(self):
        # A fresh V2 club without the completed game.
        data = deepcopy(self.logical)
        for k in ("gatherings", "events", "reports"):
            data[k].clear()
        self.store.snapshots[self.store.head]["club.json"] = _encode(encode(data)[0])
        return Mock(side_effect=lambda d: d.update(deepcopy(self.logical)))

    def test_cutover_is_atomic_fenced_and_reversible(self):
        head = self.cutover()
        self.assertEqual(self.store.snapshots[head]["other.txt"], b"preserve")
        self.assertEqual(self.store.read()["reports"][GAME]["timeline"], [])
        self.assertEqual(self.store.report(GAME), self.old["reports"][GAME])
        self.assertIn(("GET", "/contents/" + path_for(GAME) + "?ref=" + head), self.store.calls)
        mutation = Mock()
        with self.assertRaises(ClubStoreError):
            self.store.update(mutation)
        mutation.assert_not_called()
        with self.assertRaises(ClubStoreError):
            self.store.restore(head, _encode(self.old))  # equal JSON but not the same bytes
        restored = self.store.restore(head, self.original)
        self.assertEqual(self.store.read_bytes(restored), self.original)
        self.assertEqual(self.store.report(GAME), self.old["reports"][GAME])
        self.cutover()  # byte-identical reports can be referenced again

    def test_only_flag_commits_after_migration_and_no_stale_rollback(self):
        head = self.cutover()
        with self.assertRaises(ClubStoreError):
            self.store.promote(head, dict(self.manifest, organizers=[]), {})
        current = self.store.promote(head, dict(self.manifest, writable=True), {})
        for expected in (head, current):
            with self.assertRaises(ClubStoreError):
                self.store.restore(expected, self.original)
        self.store.update(lambda d: d.update(organizers=["演示1"]))
        self.assertEqual(self.store.calls[-1], ("PUT", "/contents/club.json"))
        self.assertEqual(self.store.read()["organizers"], ["演示1"])
        again = self.store.promote(current, dict(self.store.raw_snapshot()[1], writable=False), {})
        with self.assertRaises(ClubStoreError):
            self.store.restore(again, self.original)  # parent is already V2

    def test_conflict_replays_on_fresh_snapshot_only(self):
        mutation = self.seed_for_archive()

        def collision(_sha):
            self.store.interrupt = None
            self.store.snapshots["c" * 40] = dict(self.store.snapshots[self.store.head],
                                                   unrelated=b"another change")
            self.store.head = "c" * 40
            return 422, {}

        self.store.interrupt = collision
        self.store.update(mutation)
        self.assertEqual(mutation.call_count, 2)
        self.assertIn("unrelated", self.store.snapshots[self.store.head])
        self.assertEqual(self.store.report(GAME), self.old["reports"][GAME])

    def test_unknown_outcome_is_not_replayed(self):
        def lost(_):
            raise ClubStoreError("unknown")

        mutation = self.seed_for_archive()
        head = self.store.head
        self.store.interrupt = lost
        with self.assertRaises(ClubStoreError):
            self.store.update(mutation)
        self.assertEqual(mutation.call_count, 1)
        self.assertEqual(self.store.head, head)
        self.assertNotIn(path_for(GAME), self.store.snapshots[head])

        def committed_but_disconnected(sha):
            self.store.head = sha
            raise ClubStoreError("unknown")

        self.store.interrupt = committed_but_disconnected
        self.store.update(mutation)
        self.assertEqual(mutation.call_count, 2)
        self.assertEqual(self.store.report(GAME), self.old["reports"][GAME])

    def test_mismatch_truncated_tree_and_corrupt_file_fail_closed(self):
        original = self.store.head
        self.store.truncated = True
        with self.assertRaises(ClubStoreError):
            self.cutover()
        self.store.truncated = False
        self.store.snapshots[original][path_for(GAME)] = b"{}"
        with self.assertRaises(ClubStoreError):
            self.cutover()
        self.assertEqual(self.store.head, original)
        del self.store.snapshots[original][path_for(GAME)]
        head = self.cutover()
        self.store.snapshots[head][path_for(GAME)] = b"{}"
        with self.assertRaises(ValueError):
            self.store.report(GAME)
        del self.store.snapshots[head][path_for(GAME)]
        with self.assertRaises(ClubStoreError):
            self.store.report(GAME)

    def test_pin_path_and_privacy_guards(self):
        for head, path in ((self.store.head, "reports/../club.json"), (None, "club.json"),
                           ("..", "club.json"), (self.store.head, "/workflows/test")):
            with self.assertRaises(ClubStoreError):
                self.store.read_bytes(head, path)
        self.store.private = False
        with self.assertRaises(ClubStoreError):
            self.store.raw_snapshot()
        self.assertTrue(all(call == ("GET", "") for call in self.store.calls))

    def test_memory_full_history_and_nested_copy(self):
        store = MemoryStore(self.logical)

        def retried(data):
            self.assertEqual(store.report(GAME), data["reports"][GAME])
            store.report(GAME)["timeline"].clear()

        store.update(retried)
        self.assertEqual(store.report(GAME), self.old["reports"][GAME])

    def test_live_service_uses_immutable_archive_after_following_game_starts(self):
        self.seed_for_archive()
        club = Club(self.store, "Ab3-Gh7_90M", "XZ1_456-k9E")
        owner = Identity("", club.admin)
        people = [Identity(n, "test-" + n, uid) for n, uid in self.logical["ids"].items()]
        self.store.update(lambda data: data["members"].update(
            {p.name: sha256(p.key.encode()).hexdigest() for p in people}))
        judge = club.register(club.group, "合成法官", "test-password")
        gid = club.create(owner, "2027-01-01 19:00", "模拟桌", size=8, election=False)
        for player in people:
            club.signup(player, gid, "确定参加")
        club.signup(judge, gid, "担任法官")
        attempt = club.start(judge, gid, [p.name for p in people])
        report = dict(self.old["reports"][GAME], schema=1, event_id=gid, judge=judge.name,
                      attempt_id=attempt)
        club.finish(judge, gid, report)
        view = club.view(owner)
        self.assertEqual(view["reports"][gid]["timeline"], [])
        self.assertEqual(club.report(owner, gid)["timeline"], report["timeline"])
        next_id = club.next_game(owner, gid, previous=view["gatherings"][gid])
        head = self.store.head
        club.finish(judge, gid, report)
        self.assertEqual(self.store.head, head)
        self.assertIn(next_id, club.view(owner)["events"])
        with self.assertRaises(ValueError):
            club.finish(judge, gid, dict(report, timeline=["另一份结算"]))

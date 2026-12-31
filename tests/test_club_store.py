"""Offline tests. All GitHub exchanges are synthetic, including conflicting writes."""
from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
import json
import unittest
from unittest.mock import Mock, patch

from storage.club_store import ClubStoreError, GitHubStore, MAX_CLUB_BYTES, MemoryStore


_REPO = "example/village-data"
_TOKEN = "fake-token-for-tests"
_META = {"full_name": _REPO, "private": True}
_CONTENTS = f"/repos/{_REPO}/contents/club.json"


def file(raw, **edits):
    fields = dict(type="file", path="club.json", encoding="base64", size=len(raw),
                  sha="e" * 40, content=b64encode(raw).decode("ascii") + "\n")
    fields.update(edits)
    return fields


def response(status, obj=None):
    reply = Mock(status=status)
    reply.read.return_value = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
    return reply


class GitHubStoreTests(unittest.TestCase):
    def setUp(self):
        fake = patch("storage.club_store.HTTPSConnection")
        self.http = fake.start()
        self.addCleanup(fake.stop)
        self.conn = self.http.return_value
        self.store = GitHubStore(_REPO, _TOKEN)

    def queue(self, *responses):
        self.conn.getresponse.side_effect = list(responses)

    def puts(self):
        return [json.loads(c.kwargs["body"]) for c in self.conn.request.call_args_list
                if c.args[0] == "PUT"]

    def test_init_only_after_explicit_missing_check_and_never_replaces(self):
        self.queue(response(200, _META), response(404), response(200, _META), response(201))
        seed = {"name": "演示", "events": []}
        self.store.initialize(seed)
        body, = self.puts()
        self.assertNotIn("sha", body)
        self.assertEqual(json.loads(b64decode(body["content"])), seed)
        self.assertNotIn("演示", body["message"])
        for conn, request in zip(self.http.call_args_list, self.conn.request.call_args_list):
            self.assertEqual(conn.args, ("api.github.com",))
            self.assertIn(request.args[1], (f"/repos/{_REPO}", _CONTENTS))
            self.assertEqual(request.kwargs["headers"]["Authorization"], "Bearer " + _TOKEN)
        for code in (200, 403, 422, 502):
            with self.subTest(code=code):
                self.queue(response(200, _META), response(code, {}))
                with self.assertRaises(ClubStoreError):
                    self.store.initialize(seed)
        self.assertEqual(len(self.puts()), 1)

    def test_wrong_target_public_redirect_and_changed_visibility_are_refused(self):
        for repo in ("a/SiliconWolfVillage", "b/siliconwolfvillage", "a/..", "a/.", "b/c/d",
                     "https://example.org/b", "a/b?ref=c", "a/b%2fc", "a/b#c", "", None):
            with self.assertRaises(ClubStoreError):
                GitHubStore(repo, _TOKEN)
        for token in ("", "x\r\ny", None):
            with self.assertRaises(ClubStoreError):
                GitHubStore(_REPO, token)
        self.http.assert_not_called()
        for meta in (dict(_META, private=False), dict(_META, private=1),
                     dict(_META, full_name="someone/other"), {}):
            self.queue(response(200, meta))
            with self.assertRaises(ClubStoreError):
                self.store.initialize({})
        self.queue(response(301, {"location": "https://elsewhere.invalid/"}))
        with self.assertRaises(ClubStoreError):
            self.store.read()
        self.queue(response(200, _META), response(200, file(b"{}")),
                   response(200, dict(_META, private=False)))
        with self.assertRaises(ClubStoreError):
            self.store.update(lambda d: d.update(a=1))
        self.assertFalse(self.puts())

    def test_racing_registration_replays_against_the_latest_queue(self):
        self.queue(response(200, _META), response(200, file(b'{"players":[]}')),
                   response(200, _META), response(409),
                   response(200, _META), response(200, file(b'{"players":["A"]}', sha="b" * 40)),
                   response(200, _META), response(200))

        def join(data):
            data["players"].append("小白")
            return len(data["players"])

        self.assertEqual(self.store.update(join), 2)
        self.assertEqual([body["sha"] for body in self.puts()], ["e" * 40, "b" * 40])
        self.assertEqual(json.loads(b64decode(self.puts()[1]["content"])), {"players": ["A", "小白"]})

    def test_conflicts_bounded_and_unknown_commit_never_replayed(self):
        first = [response(200, _META), response(200, file(b"{}")), response(200, _META)]
        self.queue(*(first + [response(409)]) * 3)
        with self.assertRaisesRegex(ClubStoreError, "多人"):
            self.store.update(lambda d: d.update(a=1))
        self.assertEqual(len(self.puts()), 3)
        for err in (TimeoutError(_TOKEN), response(422), response(500), response(307)):
            self.queue(*first, err)
            with self.assertRaises(ClubStoreError) as caught:
                self.store.update(lambda d: d.update(a=1))
            self.assertNotIn(_TOKEN, str(caught.exception))
        self.assertEqual(len(self.puts()), 7)

    def test_read_corruption_or_size_error_stops_before_write(self):
        failures = [response(404), response(403), response(503), TimeoutError(_TOKEN),
                    response(200, b"not json"), response(200, b" " * (2 * 1024 * 1024 + 1))]
        failures.extend(response(200, file(raw)) for raw in
                        (b'[1]', b'{"key":1, "key":2}', b'{"n":NaN}', b'{"n":1e900}',
                         b'{"bad":"\xff"}', b'{'))
        for bad in ({"size": MAX_CLUB_BYTES + 1}, {"size": 1}, {"type": "symlink"},
                    {"path": "different"}, {"content": "%%"}, {"sha": "fake"}):
            failures.append(response(200, file(b"{}", **bad)))
        mutator = Mock()
        for bad in failures:
            self.queue(response(200, _META), bad)
            with self.assertRaises(ClubStoreError) as caught:
                self.store.update(mutator)
            self.assertNotIn(_TOKEN, str(caught.exception))
        mutator.assert_not_called()
        self.assertFalse(self.puts())

    def test_noop_errors_and_oversize_never_commit(self):
        def reject(data):
            data["list"].append("partial")
            raise ValueError("已停止报名")

        self.queue(*[response(200, _META), response(200, file(b'{ "list": [] }'))] * 3)
        self.assertEqual(self.store.update(lambda d: len(d["list"])), 0)
        with self.assertRaisesRegex(ValueError, "停止报名"):
            self.store.update(reject)
        with self.assertRaises(ClubStoreError):
            self.store.update(lambda d: d.update(note="大" * (MAX_CLUB_BYTES // 3)))
        self.assertFalse(self.puts())


class MemoryStoreTests(unittest.TestCase):
    def test_initialization_copy_on_read_and_result_rollback(self):
        store = MemoryStore()
        with self.assertRaises(ClubStoreError):
            store.read()
        with self.assertRaises(ClubStoreError):
            store.update(lambda d: d.clear())
        orig = {"seats": []}
        store.initialize(orig)
        orig["seats"].append(1)
        store.read()["seats"].append(2)
        store.update(lambda d: d["seats"]).append(3)
        with self.assertRaises(ClubStoreError):
            store.initialize({})
        for value in ({"secret": float("nan")}, {"secret": "x" * MAX_CLUB_BYTES},
                      {"secret": {1: 2}}, {"secret": (1,)}):
            with self.assertRaises(ClubStoreError):
                store.update(lambda d: d.update(value))

        def reject(d):
            d["seats"].append(4)
            raise ValueError("报名已满")

        with self.assertRaisesRegex(ValueError, "报名已满"):
            store.update(reject)
        self.assertEqual(store.read(), {"seats": []})

    def test_concurrent_memory_changes(self):
        store = MemoryStore({"queue": []})
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda n: store.update(lambda d: d["queue"].append(n)), range(40)))
        self.assertEqual(sorted(store.read()["queue"]), list(range(40)))

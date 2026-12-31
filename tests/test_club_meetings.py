"""Shared meeting reads under synthetic concurrent sessions. No network or real credentials."""

from concurrent.futures import ThreadPoolExecutor
from copy import copy
from threading import Event
from unittest import TestCase
from unittest.mock import patch

import test_club_archive_profiles as archives
from service.club import Identity
from service.club_meetings import MeetingClub, feed_for
from storage.club_store import ClubStoreError
from ui import club_sync


def client(fixture, store=None):
    return MeetingClub(store or fixture.store, fixture.club.group, fixture.owner.key, features=fixture.club.features)


class MeetingSyncTests(TestCase):
    def fixture(self, memory=True):
        x = archives.ProfileArchives()
        x.make_club(memory=memory)
        x.club = client(x)
        return x

    def test_twelve_phones_share_one_private_read_and_zero_idle_requests(self):
        x = self.fixture(memory=False)
        people = x.users + [x.owner, x.other]
        with patch.object(x.store, "_request", wraps=x.store._request) as api:
            phones = [client(x, copy(x.store)) for _ in people]
            feed = feed_for(x.club)
            feed.changed()
            version = feed.version
            for phone in phones:
                self.assertIs(feed_for(phone), feed)
            for _ in range(150):
                for phone in phones:
                    self.assertEqual(feed_for(phone).version, version)
            api.assert_not_called()
            with ThreadPoolExecutor(max_workers=12) as workers:
                results = list(workers.map(feed.read, phones, people))
            self.assertEqual(api.call_count, 2)  # private repo check + club.json
            self.assertTrue(all(rev == version for rev, _ in results))
            self.assertTrue(results[-2][1]["can_organize"])
            self.assertFalse(results[-1][1]["can_organize"])
            with self.assertRaises(PermissionError):
                feed.read(phones[0], Identity(x.host.name, "wrong", x.host.member_id))
            results[0][1]["events"][x.gid]["queue"].clear()
            self.assertEqual(feed.read(x.club, x.other)[1]["events"][x.gid]["queue"], x.names)
            self.assertEqual(api.call_count, 2)
            x.club.signup(x.other, x.gid, "确定参加")
            self.assertGreater(feed.version, version)
            api.reset_mock()
            for who in people:
                _, data = feed.read(x.club, who)
                self.assertIn(x.other.name, data["events"][x.gid]["queue"])
            self.assertEqual(api.call_count, 2)

    def test_revoke_and_reset_invalidate_cached_identity_and_permissions(self):
        x = self.fixture()
        feed = feed_for(x.club)
        self.assertIsNot(feed_for(self.fixture().club), feed)
        x.club.set_organizer(x.owner, x.other.name, True)
        self.assertTrue(feed.read(x.club, x.other)[1]["can_organize"])
        x.club.set_organizer(x.owner, x.other.name, False)
        self.assertFalse(feed.read(x.club, x.other)[1]["can_organize"])
        x.club.reset_password(x.owner, x.other.name, "new-password-8aJ")
        with self.assertRaises(PermissionError):
            feed.read(x.club, x.other)

    def test_indeterminate_commit_invalidates_once_and_never_replays(self):
        x = self.fixture()
        feed = feed_for(x.club)
        rev, before = feed.read(x.club, x.host)
        update = x.store.update

        def lost(mutate):
            update(mutate)
            raise ClubStoreError("lost response")

        with patch.object(x.store, "update", side_effect=lost) as write:
            with self.assertRaises(ClubStoreError):
                x.club.signup(x.other, x.gid, "确定参加")
            after_rev, after = feed.read(x.club, x.host)
            self.assertGreater(after_rev, rev)
            self.assertNotEqual(club_sync.signature(before, x.gid), club_sync.signature(after, x.gid))
            self.assertEqual(after["events"][x.gid]["queue"].count(x.other.name), 1)
            write.assert_called_once()

    def test_shared_failure_backoff_and_retry(self):
        x = self.fixture()
        feed = feed_for(x.club)
        with patch("service.club_meetings.monotonic", return_value=10), patch.object(
                x.store, "read", side_effect=ClubStoreError("offline")) as read:
            for who in x.users:
                with self.assertRaises(ClubStoreError):
                    feed.read(x.club, who)
            read.assert_called_once()
        with patch("service.club_meetings.monotonic", return_value=26):
            self.assertIn(x.gid, feed.read(x.club, x.host)[1]["events"])

    def test_write_during_fetch_does_not_publish_the_old_revision(self):
        x = self.fixture()
        feed = feed_for(x.club)
        captured, release = Event(), Event()
        read = x.store.read

        def delayed():
            original = read()
            captured.set()
            self.assertTrue(release.wait(10))
            return original

        with ThreadPoolExecutor(max_workers=1) as workers, patch.object(x.store, "read", side_effect=delayed):
            pending = workers.submit(feed.read, x.club, x.host)
            try:
                self.assertTrue(captured.wait(10))
                x.club.signup(x.other, x.gid, "确定参加")
            finally:
                release.set()
            with self.assertRaises(ClubStoreError):
                pending.result(timeout=10)
        self.assertIn(x.other.name, feed.read(x.club, x.host)[1]["events"][x.gid]["queue"])

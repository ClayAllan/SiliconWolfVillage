"""Local change notifications for the shared Streamlit process. No timer writes or external broker."""

import copy
from hashlib import sha256
from threading import Lock
from time import monotonic
from weakref import WeakKeyDictionary

from service import club_profiles, club_series as series
from service.club import Club, _event_view, validate
from storage.club_store import ClubStoreError, GitHubStore


def project(club, who, data):
    """Authorize each viewer separately, including on shared snapshot hits."""
    club._check(data, who)
    view = {
        "members": sorted(data["members"]),
        "organizers": sorted(data.get("organizers", [])) if not who.name else [],
        "can_organize": not who.name or who.name in data.get("organizers", []),
        "created_events": [eid for eid, e in data["events"].items() if e.get("creator") == who.name],
        "events": {eid: _event_view(e) for eid, e in data["events"].items()},
        "reports": copy.deepcopy(data["reports"]),
    }
    view["features"] = club.features if "ids" in data else frozenset()
    if not who.name:
        view["manifest_bytes"] = getattr(club.store, "manifest_bytes", None)
    view["cards"] = {n: club_profiles.card(data, n) for n in data["members"]}
    view["profile_revisions"] = {n: c["profile_revision"] for n, c in view["cards"].items()}
    view["snapshot_cards"] = {}
    if "gatherings" in data:
        from service.club_codec import snapshot_cards
        view["ids"] = data["ids"].copy()
        view["snapshot_cards"] = {gid: snapshot_cards(data, gid) for gid, game in data["events"].items()
                                  if game["status"] == "进行中"}
        view.update(multi=data["multi"], gatherings={
            eid: series.public_group(g) for eid, g in data["gatherings"].items()})
        view["created_events"] = [g["games"][-1] for g in data["gatherings"].values()
                                  if g.get("creator") == who.name and not g["closed"]]
    return view


class MeetingFeed:
    """One short-lived read per burst, isolated by the existing club runtime."""

    def __init__(self):
        self.identity = object()
        self._lock = Lock()
        self._reader = Lock()
        self._version = 0
        self._data = None
        self._until = self._retry = 0
        self._scope = None

    @property
    def version(self):
        with self._lock:
            if self._data is not None and monotonic() >= self._until:
                self._data = None
            return self._version

    def changed(self):
        with self._lock:
            self._data = None
            self._version += 1

    def read(self, club, who):
        scope = sha256(club.store._token.encode()).digest() if isinstance(club.store, GitHubStore) else None
        with self._reader:
            with self._lock:
                now = monotonic()
                if now < self._retry:
                    raise ClubStoreError("名单同步暂不可用。")
                version = self._version
                data = self._data if scope == self._scope and now < self._until else None
            if data is None:
                try:
                    data = validate(club.store.read())
                except (ClubStoreError, ValueError):
                    self._retry = monotonic() + 15
                    raise
                # Never hold the table or invalidation lock over network I/O.
                with self._lock:
                    if self._version != version:
                        raise ClubStoreError("名单正在更新。")
                    self._scope = scope
                    self._data = data
                    self._until = monotonic() + 15
        return version, project(club, who, data)


_feeds = WeakKeyDictionary()
_registry_lock = Lock()


def read_feed(feed, club, who):
    # Reuse the counter, cache and locks, but project with the current reader.
    return MeetingFeed.read(feed, club, who)


def feed_for(club):
    with _registry_lock:
        if club.tables not in _feeds:
            _feeds[club.tables] = MeetingFeed()
        return _feeds[club.tables]


# A rolling Streamlit update can keep an older Club class alive. Preserve
# its table registry and hook its writes until the worker naturally rotates.
if hasattr(Club, "_notify_meetings"):
    MeetingClub = Club
else:
    class MeetingClub(Club):
        def _write(self, who, operation, *, registration=False):
            try:
                return super()._write(who, operation, registration=registration)
            finally:
                feed_for(self).changed()

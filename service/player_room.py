"""In-process player gateway. Lock order: room, then GameService, then engine."""
from dataclasses import dataclass, field
import secrets
import threading
import time

from service.room_registry import digest
from service.room_view import project_room


def _hash(value):
    if type(value) is not str or not value.isascii() or not 1 <= len(value) <= 128:
        raise PermissionError("凭证无效")
    return digest(value)


@dataclass(frozen=True)
class PlayerGrant:
    room_id: str
    game_id: str
    seat: int
    revision: int
    created: float
    expires: float
    secret_hash: str = field(repr=False)


@dataclass
class PlayerSession:
    grant: PlayerGrant
    browser_hash: str = field(repr=False)
    token_hash: str = field(repr=False)
    last_seen: float


class PlayerRoom:
    """Own exactly one service. No public method accepts a seat for player reads."""

    @classmethod
    def create(cls, service, seats, *, clock=time.monotonic):
        owner = secrets.token_urlsafe(32)
        return cls(service, seats, _hash(owner), clock), owner

    def __init__(self, service, seats, owner_hash, clock):
        seats = tuple(seats)
        if (not 2 <= len(seats) <= 12 or any(type(s) is not int or not 1 <= s <= 12 for s in seats)
                or len(set(seats)) != len(seats)):
            raise ValueError("请选择不同的真人席位")
        self._lock = threading.RLock()
        self._service = service
        self._clock = clock
        self._owner_hash = owner_hash
        self.room_id = secrets.token_urlsafe(12)
        self.game_id = service._engine.game_id
        self.seats = tuple(sorted(seats))
        self._revision = 0
        self._grants: dict[int, PlayerGrant] = {}
        self._sessions: dict[int, PlayerSession] = {}

    def _owner(self, owner):
        if not secrets.compare_digest(self._owner_hash, _hash(owner)):
            raise PermissionError("需要房主管理凭证")

    def _check_revision(self, expected):
        if type(expected) is not int or expected != self._revision:
            raise ValueError("房间已更新，请刷新后重试")

    def _active(self, grant):
        return (grant is not None and self._grants.get(grant.seat) is grant
                and grant.room_id == self.room_id and grant.game_id == self.game_id
                and self._clock() < grant.expires)

    def _state(self, seat):
        grant = self._grants.get(seat)
        if not grant:
            return "未邀请"
        if not self._active(grant):
            return "已过期"
        return "已入座" if seat in self._sessions else "待加入"

    def status(self, owner):
        with self._lock:
            self._owner(owner)
            return {"revision": self._revision, "seats": {s: self._state(s) for s in self.seats}}

    def invite(self, owner, expected, seat, *, hours=24):
        with self._lock:
            self._owner(owner)
            self._check_revision(expected)
            if type(seat) is not int or seat not in self.seats:
                raise ValueError("无效的真人席位")
            if type(hours) is not int or not 1 <= hours <= 168:
                raise ValueError("有效期须为 1 至 168 小时")
            if self._active(self._grants.get(seat)):
                raise ValueError("请先撤销原邀请")
            secret = secrets.token_urlsafe(32)
            now = self._clock()
            self._revision += 1
            self._sessions.pop(seat, None)
            self._grants[seat] = PlayerGrant(self.room_id, self.game_id, seat, self._revision,
                                             now, now + hours * 3600, _hash(secret))
            return secret

    def revoke(self, owner, expected, seat):
        with self._lock:
            self._owner(owner)
            self._check_revision(expected)
            if type(seat) is not int or seat not in self._grants:
                raise ValueError("没有该席位的邀请")
            del self._grants[seat]
            self._sessions.pop(seat, None)
            self._revision += 1

    def join(self, secret, browser, *, replace=False):
        with self._lock:
            key, browser_hash = _hash(secret), _hash(browser)
            grant = next((g for g in self._grants.values()
                          if self._active(g) and secrets.compare_digest(key, g.secret_hash)), None)
            if grant is None:
                raise PermissionError("玩家邀请无效、已撤销或过期")
            if grant.seat in self._sessions and replace is not True:
                raise PermissionError("席位已占用，请明确选择替换旧会话")
            if any(s.browser_hash == browser_hash and s.grant is not grant and self._active(s.grant)
                   for s in self._sessions.values()):
                raise PermissionError("此会话已有其他席位")
            token = secrets.token_urlsafe(32)
            self._sessions[grant.seat] = PlayerSession(grant, browser_hash, _hash(token), self._clock())
            self._revision += 1
            return token

    def _session(self, token, browser):
        key, browser_hash = _hash(token), _hash(browser)
        session = next((s for s in self._sessions.values()
                        if secrets.compare_digest(key, s.token_hash) and s.browser_hash == browser_hash), None)
        if session is None or not self._active(session.grant):
            raise PermissionError("玩家会话已失效，请重新加入")
        return session

    def leave(self, token, browser):
        with self._lock:
            del self._sessions[self._session(token, browser).grant.seat]
            self._revision += 1

    def _engine(self):
        engine = self._service._engine
        if self._service._closed or engine.game_id != self.game_id:
            raise PermissionError("房间不可用，请重新开局")
        return engine

    def read(self, token, browser):
        with self._lock, self._service._condition:
            session = self._session(token, browser)
            session.last_seen = self._clock()
            seat = session.grant.seat
            engine = self._engine()
            view = project_room(engine, include_reasoning=False)
            view["viewer_seat"] = seat
            view["players"][str(seat)]["role"] = engine.players[seat]["role"]
            return view

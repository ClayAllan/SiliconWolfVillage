"""In-process player gateway. Lock order: room, then GameService, then engine."""
from dataclasses import dataclass, field
import secrets
import threading
import time

from service.room_registry import RoomRegistry, digest
from service.player_view import explosion_targets, player_form, player_view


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
    explosion_window: tuple = ()
    explosion_id: str = field(default="", repr=False)
    pending_id: str = field(default="", repr=False)
    form_revision: int = -1
    form_id: str = field(default="", repr=False)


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
        with service._condition:
            engine = service._engine
            if (service.revision or service._running or service._closed or service._done
                    or engine.human_seat is not None or engine.local_seats or engine.pending_human_action
                    or not service._automatic or not set(seats) <= engine.players.keys()):
                raise ValueError("需要独立、未启动的自动对局")
            engine.local_seats = frozenset(self.seats)
        service._input_clock = clock
        self.heartbeat = 30
        self.timeout = 300
        self._owner_seen = clock()
        self._pause_reason = ""
        self._audit_failed = False
        self._observers = RoomRegistry(clock=clock)
        self._public = None
        self._started = False
        self._paused = False
        self._revision = 0
        self._grants: dict[int, PlayerGrant] = {}
        self._sessions: dict[int, PlayerSession] = {}

    def _audit(self, event, seat=None):
        recorder = self._service._engine.recorder
        if recorder:
            try:
                recorder.record_event("local_access", audit_schema=1, operation=event,
                                      seat=seat, revision=self._revision)
            except OSError:
                self._audit_failed = True

    def _owner(self, owner):
        if self._service._closed or not secrets.compare_digest(self._owner_hash, _hash(owner)):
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
        session = self._sessions.get(seat)
        if session and self._clock() - session.last_seen >= self.heartbeat:
            return "已断线"
        return "已入座" if session else "待加入"

    def _pause(self, reason):
        self._paused = True
        self._pause_reason = reason
        for session in self._sessions.values():
            session.explosion_window = ()
        self._service.pause()

    def _refresh(self):
        """The worker already stops on input. Enforce deadlines even on a late submit."""
        service = self._service
        engine = self._engine()
        now = self._clock()
        waiting = engine.pending_human_action and service._input_since is not None
        elapsed = max(0, now - service._input_since) if waiting else 0
        if self._started and not self._paused and not service._done:
            if now - self._owner_seen >= self.heartbeat:
                self._pause("房主已离线")
            elif waiting and elapsed >= self.timeout:
                self._pause("等待行动超时")
            if self._paused:
                self._revision += 1
                self._audit("automatic_pause")
        return int(elapsed)

    def status(self, owner):
        with self._lock, self._service._condition:
            self._owner(owner)
            elapsed = self._refresh()
            self._owner_seen = self._clock()
            service = self._service
            waiting = service._engine.pending_human_action
            return {"waiting": bool(waiting), "elapsed": elapsed, "reason": self._pause_reason,
                    "disconnected": bool(waiting and self._state(waiting["seat"]) != "已入座"),
                    "failed": bool(service._error), "archive_error": bool(service._archive_error or self._audit_failed),
                    "watching": self._public is not None,
                    "revision": self._revision, "seats": {s: self._state(s) for s in self.seats},
                    "started": self._started, "paused": self._paused, "done": self._service._done}

    def control(self, owner, expected, command):
        service = self._service
        with self._lock, service._condition:
            self._owner(owner)
            self._refresh()
            self._check_revision(expected)
            self._owner_seen = self._clock()
            engine = self._engine()
            if service._done:
                raise RuntimeError("对局已结束")
            if command == "start" and not self._started:
                if not all(self._state(s) == "已入座" for s in self.seats):
                    raise ValueError("请等待所有真人入座")
                self._started = True
                service.play()
            elif command == "pause" and self._started and not self._paused:
                self._pause("房主暂停")
            elif command == "resume" and self._paused:
                self._paused = False
                self._pause_reason = ""
                if engine.pending_human_action:
                    service._input_since = self._clock()
                    service.revision += 1  # New form, same suspended yield.
                else:
                    service.play()
            else:
                raise ValueError("当前不能执行该操作")
            self._revision += 1
            self._audit(command)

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
            self._audit("invite", seat)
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
            self._audit("revoke", seat)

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
            replacing = grant.seat in self._sessions
            token = secrets.token_urlsafe(32)
            self._sessions[grant.seat] = PlayerSession(grant, browser_hash, _hash(token), self._clock())
            self._revision += 1
            self._audit("replace" if replacing else "join", grant.seat)
            return token

    def _session(self, token, browser):
        key, browser_hash = _hash(token), _hash(browser)
        session = next((s for s in self._sessions.values()
                        if secrets.compare_digest(key, s.token_hash) and s.browser_hash == browser_hash), None)
        if (session is None or not self._active(session.grant)
                or self._state(session.grant.seat) == "已断线"):
            raise PermissionError("玩家会话已失效，请重新加入")
        return session

    def leave(self, token, browser):
        with self._lock:
            seat = self._session(token, browser).grant.seat
            del self._sessions[seat]
            self._revision += 1
            self._audit("leave", seat)

    def _engine(self):
        engine = self._service._engine
        if (self._service._closed or engine.game_id != self.game_id
                or engine.local_seats != frozenset(self.seats)):
            raise PermissionError("房间不可用，请重新开局")
        return engine

    def read(self, token, browser):
        with self._lock, self._service._condition:
            session = self._session(token, browser)
            self._refresh()
            session.last_seen = self._clock()
            seat = session.grant.seat
            engine = self._engine()
            if not self._started:
                return {"viewer_seat": seat, "started": False}
            service = self._service
            view = player_view(engine, seat)
            view.update(started=True, paused=self._paused, done=service._done, action=None,
                        reason=self._pause_reason, failed=bool(service._error))
            action = engine._pending_human_context
            if (not self._paused and not service._done and not service._error
                    and action and action.seat == seat and engine.pending_human_action):
                if session.form_revision != service.revision or session.pending_id != action.action_id:
                    session.pending_id = action.action_id
                    session.form_revision = service.revision
                    session.form_id = secrets.token_urlsafe(24)
                form = player_form(engine, action)
                form.update(action_id=session.form_id, revision=session.form_revision)
                view["action"] = form
            if not (self._paused or service._done or service._error):
                targets = explosion_targets(engine, seat)
                if targets:
                    window = (engine.day, engine._human_explode_window)
                    if session.explosion_window != window:
                        session.explosion_window = window
                        session.explosion_id = secrets.token_urlsafe(24)
                    view["explode"] = {"id": session.explosion_id, "targets": targets}
            return view

    def submit(self, token, browser, action_id, revision, payload):
        """Linearize grant checks and consumption. Never advance the generator here."""
        service = self._service
        with self._lock, service._condition:
            session = self._session(token, browser)
            self._refresh()
            engine = self._engine()
            action = engine._pending_human_context
            if not self._started or self._paused or service._error or service._done:
                raise RuntimeError("对局未运行")
            if (not action or action.seat != session.grant.seat or action.action_id != session.pending_id
                    or type(revision) is not int or revision != service.revision
                    or revision != session.form_revision or type(action_id) is not str
                    or not session.form_id or action_id != session.form_id):
                raise ValueError("行动请求无效或已过期")
            return service._submit_locked(action.action_id, payload)

    def explode(self, token, browser, window_id, target=0):
        service = self._service
        with self._lock, service._condition:
            session = self._session(token, browser)
            self._refresh()
            engine = self._engine()
            seat = session.grant.seat
            if (not self._started or self._paused or service._done or service._error
                    or type(window_id) is not str or not window_id or window_id != session.explosion_id
                    or session.explosion_window != (engine.day, engine._human_explode_window)
                    or type(target) is not int or target not in explosion_targets(engine, seat)):
                raise ValueError("自爆请求无效或已过期")
            engine._queue_human_explode(seat, target)
            self._audit("explode", seat)
            return service._resume_explosion_locked()

    def public_invite(self, owner, expected):
        """Only a public replay grant. No spectator ever receives a player session."""
        with self._lock:
            self._owner(owner)
            self._check_revision(expected)
            if self._public:
                self._observers.release(*self._public)
            self._public = self._observers.register(replay=self._service.display_replay)
            _, secret = self._observers.issue(*self._public, "public")
            self._revision += 1
            self._audit("public_invite")
            return secret

    def public_revoke(self, owner, expected):
        with self._lock:
            self._owner(owner)
            self._check_revision(expected)
            if not self._public:
                raise ValueError("没有观战邀请")
            self._observers.release(*self._public)
            self._public = None
            self._revision += 1
            self._audit("public_revoke")

    def watch(self, secret, browser):
        with self._lock:
            if not self._public:
                raise PermissionError("观战邀请无效")
            return self._observers.join(self._public[0], secret, browser)

    def unwatch(self, token, browser):
        """Release only this browser's spectator session, keeping the invitation valid."""
        with self._lock:
            if self._public:
                self._observers.leave(self._public[0], token, browser)

    def replay(self, token, browser, cursor=None, *, observer=False):
        with self._lock:
            with self._service._condition:
                self._engine()
            if observer:
                if not self._public:
                    raise PermissionError("观战已关闭")
                packet = self._observers.read(self._public[0], token, browser, cursor)
                with self._service._condition:
                    packet.update(done=self._service._done, running=self._service._running)
                return packet
            session = self._session(token, browser)
            session.last_seen = self._clock()
            return self._service.display_replay.read_packet("public", cursor)

    def close(self, owner, expected):
        with self._lock:
            self._owner(owner)
            self._check_revision(expected)
            self._shutdown()

    def _shutdown(self):
        """Internal teardown for an authorized close or the server's expiry timer."""
        with self._lock:
            self._audit("close")
            self._sessions.clear()
            self._grants.clear()
            if self._public:
                self._observers.release(*self._public)
                self._public = None
            self._service.close()

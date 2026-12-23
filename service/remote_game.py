"""Process-only hosted rooms. The UI retains locators and grants, never game objects."""
from collections import deque
from dataclasses import dataclass
from functools import partial
import re
import secrets
import string
import threading
import time

from agent.offline_players import OfflinePlayers
from engine import config
from engine.game_engine import GameEngine
from service.game_service import GameService
from service.player_room import PlayerRoom


IDLE = 30 * 60
LIFETIME = 6 * 3600
HEARTBEAT = 180
MAX_ROOMS = 4
UNAVAILABLE = "房间不可用，可能已关闭、超时或服务已重启。"


def usable_key(value):
    """Reject short, repetitive and obvious sample values. Use a random secret."""
    return (type(value) is str and 32 <= len(value) <= 128
            and value.isascii() and value.isprintable() and " " not in value
            and len(set(value)) >= 10 and value not in (value + value)[1:-1]
            and not any(sequence[i:i+12] in value.lower()
                        for sequence in (string.ascii_lowercase, string.ascii_lowercase[::-1])
                        for i in range(len(sequence) - 11))
            and not any(word in value.lower() for word in ("example", "changeme", "replace_me", "password")))


def valid_locator(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9_-]{16}", value) is not None


class _Window:
    def __init__(self, limit, seconds):
        self.times = deque()
        self.limit = limit
        self.seconds = seconds

    def take(self, now):
        while self.times and now - self.times[0] >= self.seconds:
            self.times.popleft()
        if len(self.times) >= self.limit:
            raise ValueError("请求过于频繁，请稍后再试。")
        self.times.append(now)


@dataclass(repr=False)
class _Entry:
    room: PlayerRoom
    created: float
    active: float
    attempts: _Window
    operations: _Window

    def expired(self, now):
        return now - self.active >= IDLE or now - self.created >= LIFETIME


def _validate_payload(payload):
    if type(payload) is not dict or not 1 <= len(payload) <= 2:
        raise ValueError("行动内容无效")
    for key, value in payload.items():
        if type(key) is not str or len(key) > 32:
            raise ValueError("行动字段无效")
        if key == "speech":
            valid = type(value) is str and len(value) <= 1600
        elif key == "targets":
            valid = (type(value) is list and len(value) == 2
                     and all(type(x) is int and 1 <= x <= 12 for x in value))
        else:
            valid = type(value) is bool or (type(value) is int and 0 <= value <= 12)
        if not valid:
            raise ValueError("行动内容超出范围")


class RemoteHandle:
    """Resolve every operation afresh so even a retained handle cannot extend a room."""
    _methods = frozenset({
        "status", "control", "invite", "revoke", "public_invite", "public_revoke",
        "join", "leave", "read", "watch", "unwatch", "explode",
    })

    def __init__(self, tables, locator):
        self._tables = tables
        self._locator = locator

    def __getattr__(self, name):
        if name not in self._methods:
            raise AttributeError(name)
        return partial(self._tables._call, self._locator, name)

    def submit(self, token, browser, key, revision, payload):
        _validate_payload(payload)
        return self._tables._call(self._locator, "submit", token, browser, key, revision, payload)

    def replay(self, token, browser, cursor=None, *, observer=False):
        return self._tables._call(self._locator, "replay", token, browser, cursor, observer=observer)


class RemoteTables:
    """One directory per process. Lock order: directory -> room -> service -> replay."""

    def __init__(self, key_reader, *, clock=time.monotonic):
        self._key_reader = key_reader
        self._clock = clock
        self._lock = threading.RLock()
        self._rooms = {}
        self._creation = _Window(12, 60)
        self._timer = None

    def configured(self):
        return usable_key(self._key_reader())

    def create(self, supplied, board, seats, minutes=5):
        with self._lock:
            self._creation.take(self._clock())
            expected = self._key_reader()
            if not usable_key(expected):
                raise PermissionError("远程开房暂未启用，请联系网站负责人检查密钥配置。")
            if (type(supplied) is not str or len(supplied) > 128 or not supplied.isascii()
                    or not secrets.compare_digest(expected, supplied)):
                raise PermissionError("开房密钥无效。")
            if (type(board) is not str or board not in config.GAME_BOARDS
                    or type(minutes) is not int or not 1 <= minutes <= 60
                    or type(seats) not in (list, tuple) or not 2 <= len(seats) <= 12
                    or any(type(s) is not int or not 1 <= s <= 12 for s in seats)
                    or len(set(seats)) != len(seats)):
                raise ValueError("请检查板子、真人席位与等待时间。")
            self._sweep()
            if len(self._rooms) >= MAX_ROOMS:
                raise RuntimeError("远程房间已满，请稍后再试。")
            seed = secrets.randbits(63)
            engine = GameEngine(OfflinePlayers(seats, seed), memory_only=True)
            engine.random_seed = seed
            engine.rng.seed(seed)
            engine.board_name = board
            engine.setup(config.GAME_BOARDS[board])
            service = GameService(engine, None, automatic=True, turbo=True, memory_only=True)
            room, owner = PlayerRoom.create(service, seats, clock=self._clock)
            room.heartbeat = HEARTBEAT
            room.timeout = minutes * 60
            room._observers.max_sessions = 32
            if room.room_id in self._rooms:
                room._shutdown()
                raise RuntimeError("创建失败，请重试。")
            now = self._clock()
            self._rooms[room.room_id] = _Entry(room, now, now, _Window(60, 60), _Window(120, 1))
            if self._timer is None:
                self._timer = threading.Thread(target=self._reap, daemon=True, name="remote-room-expiry")
                try:
                    self._timer.start()
                except RuntimeError:
                    self._timer = None
                    self._remove(room.room_id)
                    raise RuntimeError("无法启动房间清理。") from None
            return room.room_id, owner

    def room(self, locator):
        if not valid_locator(locator):
            raise PermissionError(UNAVAILABLE)
        return RemoteHandle(self, locator)

    def close(self, locator, owner, revision):
        self._call(locator, "close", owner, revision)

    def _call(self, locator, method, *args, **kwargs):
        with self._lock:
            entry = self._rooms.get(locator) if valid_locator(locator) else None
            if entry is None:
                raise PermissionError(UNAVAILABLE)
            now = self._clock()
            if entry.expired(now):
                self._remove(locator)
                raise PermissionError(UNAVAILABLE)
            entry.operations.take(now)
            if method in ("join", "watch"):
                entry.attempts.take(now)
            if any(type(value) is str and len(value) > 128 for value in args):
                raise ValueError("输入过长。")
            if method == "close":
                owner, revision = args
                entry.room._owner(owner)
                entry.room._check_revision(revision)
                self._remove(locator)
                return
            if method in ("watch", "unwatch") and any(type(x) is not str or not x or not x.isascii() for x in args):
                raise PermissionError("观战邀请无效。")
            result = getattr(entry.room, method)(*args, **kwargs)
            # Only successfully authorized host or player operations count as activity.
            if method not in ("watch", "unwatch") and not (method == "replay" and kwargs.get("observer")):
                entry.active = now
            return result

    def _remove(self, locator):
        room = self._rooms.pop(locator).room
        with room._service._condition:
            worker = room._service._worker
        room._shutdown()
        if worker is not None:
            worker.join()

    def _sweep(self):
        with self._lock:
            now = self._clock()
            for locator, entry in list(self._rooms.items()):
                if entry.expired(now):
                    self._remove(locator)
                else:
                    with entry.room._lock, entry.room._service._condition:
                        entry.room._refresh()

    def _reap(self):
        while True:
            time.sleep(5)
            with self._lock:
                self._sweep()
                if not self._rooms:
                    self._timer = None
                    return

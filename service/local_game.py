"""Process-local directory. No rooms are reconstructed from disk or client input."""
import secrets
import threading
from pathlib import Path

from agent.offline_players import OfflinePlayers
from engine import config
from engine.game_engine import GameEngine
from service.game_service import GameService
from service.player_room import PlayerRoom


class LocalTables:
    def __init__(self, root, *, seed=None, heartbeat=30):
        self._root = Path(root)
        self._lock = threading.Lock()
        self._rooms = {}
        self._seed = seed
        self._heartbeat = heartbeat

    def create(self, board, seats, minutes=5):
        if board not in config.GAME_BOARDS or type(minutes) is not int or not 1 <= minutes <= 60:
            raise ValueError("板子或等待时间无效")
        if (not isinstance(seats, (list, tuple)) or not 2 <= len(seats) <= 12
                or any(type(s) is not int or not 1 <= s <= 12 for s in seats) or len(set(seats)) != len(seats)):
            raise ValueError("请至少选择两个不同的真人席位")
        with self._lock:
            if len(self._rooms) >= 8:
                raise ValueError("请先由房主关闭不用的房间")
        seed = self._seed if self._seed is not None else secrets.randbits(63)
        engine = GameEngine(OfflinePlayers(seats, seed))
        engine.random_seed = seed
        engine.rng.seed(seed)
        engine.board_name = board
        engine.enable_recording(self._root)
        engine.setup(config.GAME_BOARDS[board])
        service = GameService(engine, self._root, automatic=True, turbo=True, record_display=True)
        room, owner = PlayerRoom.create(service, seats)
        room.heartbeat = self._heartbeat
        room.timeout = minutes * 60
        with self._lock:
            if len(self._rooms) < 8 and room.room_id not in self._rooms:
                self._rooms[room.room_id] = room
                return room.room_id, owner
        service.close()
        raise ValueError("房间已满，请稍后重试")

    def room(self, room_id):
        with self._lock:
            room = self._rooms.get(room_id)
        if room is None:
            raise PermissionError("房间不可用。服务重启或房间关闭后需要重新开局。")
        return room

    def close(self, room_id, owner, expected):
        room = self.room(room_id)
        room.close(owner, expected)
        with self._lock:
            self._rooms.pop(room_id, None)


_tables = None


def enable_local(root, **settings):
    global _tables
    _tables = LocalTables(root, **settings)


def local_tables(server_address):
    if _tables is None or server_address != "127.0.0.1":
        raise PermissionError("仅限本机。请通过 python local_play.py 启动。")
    return _tables

"""One volatile electronic table per locked club event.

Only the roster lock and a fresh round identifier are durable before the result.
A new process never recreates a missing deal from the roster.
"""
from __future__ import annotations

import copy
import json
import re
import secrets
from threading import Lock, RLock
from time import monotonic
from weakref import WeakKeyDictionary

from engine.club_boards import board_name, roles_for
from service.club_reports import validate_report
from storage.club_store import ClubStoreError, GitHubStore, MemoryStore

_routers = {}
_demos = WeakKeyDictionary()
_registry_lock = Lock()


def runtime(store):
    # Cloud sessions construct separate store wrappers for the same repository.
    # In-memory demo runtimes die with their own session, never with another demo.
    with _registry_lock:
        if isinstance(store, GitHubStore):
            registry, key = _routers, store.login_scope
        else:
            registry, key = _demos, store
        if key not in registry:
            registry[key] = _Runtime()
        return registry[key]


def _require(ok, reason="牌局已变化，请刷新后再试。"):
    if not ok:
        raise ValueError(reason)


def controller(data, who, e):
    if not who.name or who.name in data.get("organizers", []):
        return True
    if e["mode"] == "auto":
        return who.name == e.get("creator")
    return who.name == e["judge"]


def _summary(report):
    """Cache only public end-state fields, including the day for a reconnect."""
    summary = {"schema": report["schema"], "winner": report["winner"]}
    if report["schema"] == 2:
        for line in reversed(report["timeline"]):
            day = re.match(r"第([1-9][0-9]*)天 · ", line)
            if day:
                summary["round"] = int(day[1])
                break
    return summary


class _Runtime:
    def __init__(self):
        self.lock = RLock()
        self.tables = {}
        self.invalidate()

    def invalidate(self):
        self._auth = None
        self._until = 0

    def read(self, club):
        from service.club import validate
        now = monotonic()
        if self._auth is None or now >= self._until:
            # One private-store read per club, not per phone or per poll.
            # All local credential/role/roster writes invalidate this immediately.
            doc = validate(club.store.read())
            self._auth = {k: doc[k] for k in ("events", "members", "organizers") if k in doc}
            self._auth["reports"] = {eid: _summary(r) for eid, r in doc["reports"].items()}
            self._until = now + 30
            for eid, table in list(self.tables.items()):
                if not table.matches(doc["events"].get(eid, {})):
                    self.drop(eid)
        return self._auth

    def open(self, eid, e):
        self.tables[eid] = _Table(e)

    def drop(self, eid):
        self.tables.pop(eid, None)

    def get(self, eid, e):
        table = self.tables.get(eid)
        return table if table and table.matches(e) else None


def _deal(size):
    roles = roles_for(size)
    secrets.SystemRandom().shuffle(roles)
    return roles


class _Table:
    def __init__(self, e):
        self.round_id = e["round_id"]
        self.mode = e["mode"]
        self.judge = e["judge"]
        self.roster = tuple(e["roster"])
        self.election = e.get("election", True)
        self.seats = [None] * len(self.roster)
        self.ready = set()
        self.read = set()
        self.roles = []
        self.game = None
        self.fast_demo = False
        self.pause_at = None
        self.offset = 0
        self.epoch = 0
        self.serial = {}
        self.draft = None
        self.error = ""

    def matches(self, e):
        return (e.get("round_id") == self.round_id and e.get("status") == "进行中"
                and e.get("election", True) == self.election and e["mode"] == self.mode
                and tuple(e["roster"]) == self.roster and e["judge"] == self.judge)

    @property
    def stage(self):
        if self.game is not None:
            return "ended" if self.game.winner else "playing"
        if not self.roles:
            return "seating"
        return "judge" if len(self.read) == len(self.seats) else "cards"

    def seat(self, name):
        return self.seats.index(name) + 1 if name in self.seats else None

    def time(self):
        return (monotonic() if self.pause_at is None else self.pause_at) - self.offset

    def token(self, name):
        # Other players' simultaneous votes and seat reservations stay valid.
        turn = self.game.turn if self.game else 0
        actor = self.roster.index(name) if name in self.roster else "host"
        return f"{self.round_id}-{self.stage}-{turn}-{self.epoch}-{actor}-{self.serial.get(name, 0)}"

    def tick(self):
        if self.stage == "playing" and self.pause_at is None:
            self.game.tick(self.time())

    def apply(self, name, admin, action, value):
        if action in ("pause", "resume"):
            if not admin or self.mode != "auto":
                raise PermissionError("仅本场组织者能控制自动主持。")
            _require(self.stage == "playing")
            if action == "pause":
                _require(self.pause_at is None)
                self.pause_at = monotonic()
            else:
                _require(self.pause_at is not None)
                self.offset += monotonic() - self.pause_at
                self.pause_at = None
            self.epoch += 1
            return
        if name not in self.roster:
            raise PermissionError("只有名单内的本人可以操作座位。")
        _require(self.pause_at is None, "对局已暂停。")
        seat = self.seat(name)
        if action == "seat" and self.stage == "seating":
            _require(type(value) is int and 1 <= value <= len(self.seats),
                     f"请选择 1 至 {len(self.seats)} 号座位。")
            _require(seat not in self.ready, "请先取消就绪。")
            _require(self.seats[value - 1] is None, "这个座位已有人，请重新选择。")
            if seat:
                self.seats[seat - 1] = None
            self.seats[value - 1] = name
        elif action in ("ready", "unready") and self.stage == "seating":
            _require(seat is not None, "请先入座。")
            _require((seat in self.ready) == (action == "unready"))
            if action == "ready":
                self.ready.add(seat)
                if len(self.ready) == len(self.seats):
                    self.roles = _deal(len(self.seats))
            else:
                self.ready.remove(seat)
        elif action == "read" and self.stage == "cards":
            _require(seat and seat not in self.read)
            self.read.add(seat)
            if self.mode == "auto" and len(self.read) == len(self.seats):
                from engine.club_referee import Referee
                self.game = Referee(self.roles.copy(), self.time(), election=self.election)
                self.game.fast_demo = self.fast_demo
        elif action.startswith("game:") and self.stage == "playing":
            self.game.act(seat, action[5:], value, self.time())
        else:
            raise ValueError("该操作不属于当前阶段，请核对。")
        self.serial[name] = self.serial.get(name, 0) + 1

    def players(self):
        return [dict(name=n, role=r) for n, r in zip(self.seats, self.roles)]


def _access(club, who, eid, rid):
    data = club.tables.read(club)
    club._check(data, who)
    e = data["events"].get(eid)
    if not e or e.get("round_id") != rid or not rid:
        return None, False, "closed"
    admin = controller(data, who, e)
    if not admin and who.name not in e["roster"]:
        raise PermissionError("本场仅向到场成员和主持人员开放。")
    table = club.tables.get(eid, e)
    return table, admin, "lost" if not table else table.stage


def _report_lines(lines):
    # A long run of repeated abstentions must not permanently block archiving.
    if len(lines) <= 1000:
        return lines
    return [*lines[:499], f"第 500 至 {len(lines)-500} 条共 {len(lines)-999} 条记录因长度限制省略。", *lines[-500:]]


def _archive(club, who, eid, table):
    # A terminal record is derived solely from authoritative in-memory state.
    def save(data, event):
        from service.club import _match
        _require(table.matches(event) and table.mode == "auto" and table.stage == "ended")
        if who.name not in table.roster and not controller(data, who, event):
            raise PermissionError("已无本场访问权限。")
        report = validate_report(dict(schema=2, event_id=eid, judge=None, board=board_name(len(table.seats)),
                                      election=table.election,
                                      players=table.players(), winner=table.game.winner,
                                      timeline=_report_lines(table.game.timeline)))
        _match(report, eid, event)
        data["reports"][eid] = report
        event.update(status="已归档")
        event.pop("creator", None)
        event.pop("round_id")

    try:
        club._event(who, eid, save)
    except (ClubStoreError, ValueError, PermissionError) as exc:
        table.error = str(exc)
        return False
    club.tables.drop(eid)
    return True


def demo_focus(club, eid, rid, *, fast=False):
    """Find the next simulated seat under the table lock, without submitting any choice."""
    if type(club.store) is not MemoryStore:
        raise PermissionError("仅限示例。")
    _require(type(fast) is bool)
    with club.tables.lock:
        event = club.tables.read(club)["events"].get(eid, {})
        if not rid or event.get("round_id") != rid or event.get("mode") != "auto":
            return None
        table = club.tables.get(eid, event)
        if table is None or table.pause_at is not None:
            return None
        if table.stage == "cards":
            # The last reader's submission may immediately enter a live night.
            table.fast_demo = fast
            return next((s for s in range(1, len(table.seats) + 1) if s not in table.read), None)
        if table.stage != "playing":
            return None
        game = table.game
        game.fast_demo = fast
        table.tick()
        if table.stage != "playing":
            return None
        now = table.time()
        for seat in range(1, len(table.seats) + 1):
            game_view = game.view(seat, now)
            if any(a["action"] != "explode" for a in game_view["actions"]):
                return seat
            if not fast and game_view["phase"] == "witch" and game_view["notes"] and not game_view["submitted"]:
                return seat
        return None


def table_view(club, who, eid, rid, public=False):
    with club.tables.lock:
        table, admin, stage = _access(club, who, eid, rid)
        result = dict(stage=stage, mode="", seats=[], ready=[], read=[], seat=None, role=None,
                      controller=False, paused=False, token="", game=None, archived=False, error="")
        if not table:
            data = club.tables.read(club)
            result["seats"] = [None] * data["events"].get(eid, {}).get("size", 12)
            report = data.get("reports", {}).get(eid)
            if stage == "closed" and report and report["schema"] == 2:
                winner = report["winner"]
                result.update(stage="ended", mode="auto", archived=True, game={
                    "winner": winner, "round": report.get("round"), "turn": -1,
                    "prompt": f"游戏结束，{winner}阵营获胜。",
                    "public": [], "private": [], "alive": [], "actions": [],
                })
            return result
        if public and not admin:
            raise PermissionError("请由本场组织者开启公屏。")
        table.tick()
        seat = None if public else table.seat(who.name)
        result.update(stage=table.stage, mode=table.mode, seats=table.seats.copy(), ready=sorted(table.ready),
                      read=sorted(table.read), seat=seat, controller=admin and not public and table.mode == "auto",
                      role=table.roles[seat - 1] if seat and table.roles else None,
                      paused=table.pause_at is not None, token="" if public else table.token(who.name))
        if table.game:
            result["game"] = copy.deepcopy(table.game.view(seat, table.time()))
        if table.stage == "ended":
            if not table.error:
                result["archived"] = _archive(club, who, eid, table)
            result["error"] = table.error
        return result


def table_action(club, who, eid, rid, token, action, value=None):
    with club.tables.lock:
        table, admin, _ = _access(club, who, eid, rid)
        _require(table and isinstance(action, str))
        table.tick()
        _require(token == table.token(who.name), "阶段或操作已变化，请核对后重新提交。")
        if action == "archive":
            _require(table.stage == "ended")
            if not _archive(club, who, eid, table):
                raise ValueError(table.error)
            return
        # Reject malformed/partial transitions without corrupting the shared table.
        updated = copy.deepcopy(table)
        updated.apply(who.name, admin, action, value)
        club.tables.tables[eid] = updated
        if updated.stage == "ended":
            _archive(club, who, eid, updated)


def judge_seed(club, who, eid, rid):
    with club.tables.lock:
        table, _, stage = _access(club, who, eid, rid)
        if stage != "judge" or not table or table.mode != "digital" or table.judge != who.name:
            raise PermissionError("需要本场真人法官身份和全员看牌确认。")
        return dict(event_id=eid, judge=who.name, board=board_name(len(table.seats)),
                    election=table.election, round_id=rid, players=table.seats.copy(), roles=table.roles.copy())


def judge_draft(club, who, eid, rid, draft=None):
    """Access only the live judge's scratchpad, never a submitted game result."""
    with club.tables.lock:
        judge_seed(club, who, eid, rid)
        table = club.tables.tables[eid]
        if draft is None:
            return copy.deepcopy(table.draft)
        _require(type(draft) is dict and set(draft) == {"round_id", "seq", "state", "writer", "base"}
                 and draft["round_id"] == rid and type(draft["seq"]) is int
                 and type(draft["base"]) is int and 0 <= draft["base"] < draft["seq"] < 2**53
                 and type(draft["writer"]) is str and re.fullmatch("[0-9a-f]{24}", draft["writer"])
                 and (draft["state"] is None or type(draft["state"]) is dict))
        try:
            encoded = json.dumps(draft, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError, RecursionError):
            raise ValueError("无法读取法官草稿。") from None
        _require(len(encoded) <= 2 * 1024 * 1024, "法官草稿过大，请保留当前页面。")
        if table.draft and table.draft == draft:
            return
        # A fast series of clicks may coalesce into one frame. Accept skipped
        # revisions only on the same branch, never a stale tab's newer counter.
        old = table.draft
        current = old["seq"] if old else 0
        continuing = old and (draft["writer"], draft["base"]) == (old["writer"], old["base"])
        _require(draft["seq"] > current and (continuing or draft["base"] == current),
                 "另一页面已保存新进度，请刷新后核对。")
        table.draft = json.loads(encoded)


def check_judge_report(club, eid, event, rid, report):
    table = club.tables.get(eid, event)
    _require(table and table.stage == "judge" and table.round_id == rid
             and table.players() == report["players"], "电子牌座次或身份与本轮不符，请使用本场助手的战报。")

"""One volatile electronic table per locked club event.

Only the roster lock and a fresh round identifier are durable before the result.
A new process never recreates a missing deal from the roster.
"""
from __future__ import annotations

import copy
import json
import re
import secrets
from math import ceil
from threading import Lock, RLock
from time import monotonic
from weakref import WeakKeyDictionary

from engine.club_boards import board_name, require_playable, roles_for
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
            self._auth = {k: doc[k] for k in ("events", "members", "organizers", "ids", "snapshots") if k in doc}
            self._auth["reports"] = {eid: _summary(r) for eid, r in doc["reports"].items()}
            self._until = now + 30
            for eid, table in list(self.tables.items()):
                if not table.matches(doc["events"].get(eid, {})):
                    self.drop(eid)
        return self._auth

    def open(self, eid, e):
        self.tables[eid] = _Table(e)

    def drop(self, eid, rid=None):
        if rid is None or getattr(self.tables.get(eid), "round_id", None) == rid:
            self.tables.pop(eid, None)

    def get(self, eid, e):
        table = self.tables.get(eid)
        return table if table and table.matches(e) else None


def open_table(router, eid, event):
    # A retained router owns the lock and live deals. New deals use this release.
    _Runtime.open(router, eid, event)


def _deal(size, board=None):
    require_playable(size, board)
    roles = roles_for(size, board)
    secrets.SystemRandom().shuffle(roles)
    return roles


_BREAK_ACTIONS = {"request_pause", "dismiss_pause", "pause", "extend", "resume"}
_COVER_SECONDS = 5


class _Table:
    def __init__(self, e):
        self.round_id = e["round_id"]
        self.mode = e["mode"]
        self.judge = e["judge"]
        self.roster = tuple(e["roster"])
        self.board = e.get("board")
        self.election = e.get("election", True)
        self.seats = [None] * len(self.roster)
        self.v2 = "attempt_id" in e
        if self.v2 and "proposed" in e:
            self.seats = list(e["proposed"])
        self.swaps = {}
        self.ready = set()
        self.read = set()
        self.roles = []
        self.game = None
        self.fast_demo = False
        self.practice = False
        self.pause_at = None
        self.break_phase = "live"
        self.break_until = None
        self.rest_until = None
        self.break_night = False
        self.requested = False
        self.request_version = 0
        self.next_request = {}
        self.requests_open = 0
        self.offset = 0
        self.epoch = 0
        self.serial = {}
        self.draft = None
        self.error = ""

    def matches(self, e):
        return (e.get("round_id") == self.round_id and e.get("status") == "进行中"
                and e.get("board") == self.board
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

    def token(self, name, admin=False):
        # Other players' simultaneous votes and seat reservations stay valid.
        turn = self.game.turn if self.game else 0
        actor = self.roster.index(name) if name in self.roster else "host"
        request = self.request_version if admin else 0
        if self.v2 and self.stage == "seating" and (seat := self.seat(name)):
            incoming = sorted(n for n, target in self.swaps.items() if target == seat)
            request = f"{request}-{seat}-{self.swaps.get(seat, 0)}-" + ".".join(map(str, incoming))
        return f"{self.round_id}-{self.stage}-{turn}-{self.epoch}-{actor}-{self.serial.get(name, 0)}-{request}"

    def _finish_break(self, when):
        self.offset += when - self.pause_at
        self.break_phase = "live"
        self.break_night = False
        self.pause_at = self.break_until = self.rest_until = None
        self.epoch += 1

    def tick(self):
        # Wall time runs through the break. Logical game time resumes only after
        # the closing-eyes countdown, even when no device polls the boundary.
        if self.pause_at is not None and self.break_until is not None and monotonic() >= self.break_until:
            if self.break_phase == "closing":
                self.break_phase = "rest"
                self.break_until = self.rest_until
                self.epoch += 1
            elif self.break_phase == "resuming":
                self._finish_break(self.break_until)
        if self.stage == "playing" and self.pause_at is None:
            self.game.tick(self.time())

    def _may_request(self, name, now):
        return (name in self.roster and not self.requested and self.pause_at is None
                and now >= max(self.requests_open, self.next_request.get(name, 0)))

    def break_view(self, name, admin):
        now = monotonic()
        enabled = self.stage in ("playing", "judge")
        left = None if self.break_until is None else max(0, ceil(self.break_until - now))
        return dict(phase=self.break_phase, remaining=left,
                    overdue=self.break_phase == "rest" and left == 0,
                    night=self.break_night, epoch=self.epoch,
                    requested=enabled and admin and self.requested,
                    can_request=enabled and not admin and self._may_request(name, now))

    def break_action(self, name, admin, action, minutes):
        """All input checks precede the mutation, serialized by the table lock."""
        if action != "request_pause" and not admin:
            raise PermissionError("仅本场主持人员可处理暂停。")
        _require(self.stage in ("playing", "judge"), "请在全员确认身份后使用暂停。")
        if action in ("pause", "extend"):
            _require(minutes is None or (type(minutes) is int and minutes in (1, 3, 5, 10)),
                     "请选择 1、3、5、10 分钟或手动恢复。")
        else:
            _require(minutes is None)
        now = monotonic()
        if action == "request_pause":
            _require(not admin and self._may_request(name, now), "已有申请或申请过于频繁，请稍后再试。")
            self.requested = True
            self.next_request[name] = now + 60
            self.serial[name] = self.serial.get(name, 0) + 1
            self.request_version += 1
            return
        if action == "dismiss_pause":
            _require(self.requested and self.pause_at is None)
            self.requested = False
            self.requests_open = now + 15
            self.request_version += 1
            return
        if action == "pause":
            _require(self.pause_at is None)
            # A human judge's saved phase is only a hint for the shared cover
            # interval. Never expose the draft or use it to grant any action.
            snapshot = (self.draft or {}).get("state")
            draft = snapshot.get("state") if isinstance(snapshot, dict) else None
            self.break_night = (bool(self.game.view(None, self.time())["night"]) if self.game else
                                isinstance(draft, dict) and draft.get("phase") == "action")
            self.pause_at = now
            self.requested = False
            self.break_phase = "closing" if self.break_night else "rest"
            start = now + _COVER_SECONDS if self.break_night else now
            self.rest_until = None if minutes is None else start + minutes * 60
            self.break_until = start if self.break_night else self.rest_until
        elif action == "extend":
            _require(self.break_phase == "rest")
            _require(minutes is None or self.break_until is not None, "已设为手动恢复。")
            self.break_until = None if minutes is None else max(self.break_until, now) + minutes * 60
        else:
            _require(action == "resume" and self.break_phase == "rest")
            if not self.break_night:
                self._finish_break(now)
                return
            self.break_phase = "resuming"
            self.break_until = now + 9  # resume instruction, 3s silence and one poll
        self.epoch += 1

    def apply(self, name, admin, action, value):
        if name not in self.roster:
            raise PermissionError("只有名单内的本人可以操作座位。")
        _require(self.pause_at is None, "对局已暂停。")
        seat = self.seat(name)
        if action == "swap" and self.stage == "seating" and self.v2:
            _require(seat and type(value) is int and 1 <= value <= len(self.seats)
                     and value != seat and self.seats[value - 1] and seat not in self.ready
                     and value not in self.ready, "请双方先取消就绪再交换。")
            if self.swaps.get(value) == seat:
                self.seats[seat - 1], self.seats[value - 1] = self.seats[value - 1], name
                self._clear_swaps(seat, value)
                self.epoch += 1
            elif self.swaps.get(seat) == value:
                self.swaps.pop(seat)
            else:
                self.swaps[seat] = value
        elif action == "seat" and self.stage == "seating":
            _require(type(value) is int and 1 <= value <= len(self.seats),
                     f"请选择 1 至 {len(self.seats)} 号座位。")
            _require(seat not in self.ready, "请先取消就绪。")
            _require(self.seats[value - 1] is None, "这个座位已有人，请重新选择。")
            if seat:
                self._clear_swaps(seat)
                self.seats[seat - 1] = None
            self.seats[value - 1] = name
        elif action in ("ready", "unready") and self.stage == "seating":
            _require(seat is not None, "请先入座。")
            _require((seat in self.ready) == (action == "unready"))
            if action == "ready":
                self._clear_swaps(seat)
                self.ready.add(seat)
                if len(self.ready) == len(self.seats):
                    size = len(self.seats)
                    self.roles = _deal(size) if self.board is None else _deal(size, self.board)
            else:
                self.ready.remove(seat)
        elif action == "read" and self.stage == "cards":
            _require(seat and seat not in self.read)
            self.read.add(seat)
            if self.mode == "auto" and len(self.read) == len(self.seats):
                from engine.club_referee import Referee
                self.game = Referee(self.roles.copy(), self.time(), election=self.election, night_spacing=True,
                                    board=self.board)
                self.game.fast_demo = self.fast_demo
        elif action.startswith("game:") and self.stage == "playing":
            self.game.act(seat, action[5:], value, self.time())
        else:
            raise ValueError("该操作不属于当前阶段，请核对。")
        self.serial[name] = self.serial.get(name, 0) + 1

    def _clear_swaps(self, *seats):
        self.swaps = {a: b for a, b in self.swaps.items() if a not in seats and b not in seats}

    def players(self):
        return [dict(name=n, role=r) for n, r in zip(self.seats, self.roles)]


def _access(club, who, eid, rid):
    data = club.tables.read(club)
    club._check(data, who)
    e = data["events"].get(eid)
    if not e or e.get("round_id") != rid or not rid:
        return None, False, "closed", data
    admin = controller(data, who, e)
    if not admin and who.name not in e["roster"]:
        raise PermissionError("本场仅向到场成员和主持人员开放。")
    table = club.tables.get(eid, e)
    if table and table.practice and who.name != table.seats[0]:
        raise PermissionError("身份体验仅开放本人 1 号座位。")
    return table, admin, "lost" if not table else table.stage, data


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
        report = validate_report(dict(schema=2, event_id=eid, judge=None,
                                      board=board_name(len(table.seats), table.board),
                                      election=table.election,
                                      players=table.players(), winner=table.game.winner,
                                      timeline=_report_lines(table.game.timeline)))
        _match(report, eid, event)
        data["reports"][eid] = report
        from service.club_series import finish_game
        finish_game(data, eid, event)

    try:
        club._event(who, eid, save)
    except (ClubStoreError, ValueError, PermissionError) as exc:
        table.error = str(exc)
        return False
    club.tables.drop(eid, table.round_id)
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
        if table is None:
            return None
        if table.pause_at is not None:
            table.tick()
            if table.pause_at is not None:
                return None
        if table.practice:
            return 1 if table.stage in ("cards", "playing") else None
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
            if any(a["action"] not in ("explode", "explode_take") for a in game_view["actions"]):
                return seat
            if not fast and game_view["phase"] == "witch" and game_view["notes"] and not game_view["submitted"]:
                return seat
        return None


def _display_roster(data, eid, table, *, with_judge=False):
    """Project only occupied seats; authorization and reports keep the login keys."""
    from service.club_codec import snapshot_cards
    cards = snapshot_cards(data, eid) if eid in data.get("snapshots", {}) else {}
    if not cards:
        # A pre-profile lock has no avatar snapshot. Do not consult today's names.
        return table.seats.copy(), table.judge if with_judge else None, {}
    names = [cards[name]["nickname"] if name else None for name in table.seats]
    people = [name for name in table.seats if name]
    if with_judge:
        people.append(table.judge)
    avatars = {cards[name]["nickname"]: cards[name]["avatar_id"] for name in people}
    return names, cards[table.judge]["nickname"] if with_judge else None, avatars


def table_view(club, who, eid, rid, public=False):
    with club.tables.lock:
        table, admin, stage, data = _access(club, who, eid, rid)
        result = dict(stage=stage, mode="", seats=[], ready=[], read=[], seat=None, role=None,
                      controller=False, paused=False, token="", game=None, archived=False, error="",
                      break_state=dict(phase="live", remaining=None, overdue=False, night=False, epoch=0,
                                       requested=False, can_request=False))
        if not table:
            event = data["events"].get(eid, {})
            result["seats"] = [None] * event.get("size", 12)
            result["board"] = event.get("board")
            report = data.get("reports", {}).get(eid)
            if (stage == "closed" and report and report["schema"] == 2
                    and event.get("attempt_id", rid) == rid):
                winner = report["winner"]
                if "round" not in report and "ids" in data:
                    report.update(_summary(club.report(who, eid)))
                    report.setdefault("round", None)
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
        if table.v2 and seat and stage == "seating" and not public and not table.pause_at:
            result["swap"] = dict(incoming=[n for n, target in table.swaps.items() if target == seat],
                                  outgoing=table.swaps.get(seat))
        paused = table.pause_at is not None
        names, _, avatars = _display_roster(data, eid, table)
        result.update(stage=table.stage, mode=table.mode, board=table.board,
                      seats=names, avatars=avatars, ready=sorted(table.ready),
                      read=sorted(table.read), seat=seat, controller=admin and not public,
                      role=table.roles[seat - 1] if seat and table.roles and not paused else None,
                      paused=paused, token="" if public else table.token(who.name, admin),
                      break_state=table.break_view(None if public else who.name, admin and not public))
        if table.game:
            # Discard all role-specific actions, signals and old private messages
            # while the phone is on the rest screen, including on reconnection.
            result["game"] = copy.deepcopy(table.game.view(None if paused else seat, table.time()))
            if result["game"]["phase"] == "closing":
                result["role"] = None
        if table.stage == "ended":
            if not table.error:
                result["archived"] = _archive(club, who, eid, table)
            result["error"] = table.error
        return result


def table_action(club, who, eid, rid, token, action, value=None):
    with club.tables.lock:
        table, admin, _, _ = _access(club, who, eid, rid)
        _require(table and isinstance(action, str))
        table.tick()
        _require(token == table.token(who.name, admin), "阶段或操作已变化，请核对后重新提交。")
        if action in _BREAK_ACTIONS:
            table.break_action(who.name, admin, action, value)
            return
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
        table, _, stage, data = _access(club, who, eid, rid)
        if stage != "judge" or not table or table.mode != "digital" or table.judge != who.name:
            raise PermissionError("需要本场真人法官身份和全员看牌确认。")
        names, judge, avatars = _display_roster(data, eid, table, with_judge=True)
        return dict(event_id=eid, judge=judge, board=board_name(len(table.seats), table.board),
                    **({"attempt_id": rid} if table.v2 else {}),
                    **({"avatars": avatars} if avatars else {}),
                    election=table.election, round_id=rid, players=names, roles=table.roles.copy())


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
    _require(table and table.stage == "judge" and table.pause_at is None and table.round_id == rid
             and table.players() == report["players"], "电子牌座次或身份与本轮不符，请使用本场助手的战报。")

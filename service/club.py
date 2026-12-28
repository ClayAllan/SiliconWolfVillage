"""Invite-only physical tables. None of the hosted game capabilities grant club rights."""

import copy
import hashlib
import re
import secrets
from threading import Lock
from time import monotonic
from dataclasses import dataclass
from datetime import datetime

from engine.club_boards import MECHANICAL, board_name, valid_size
from service.club_reports import BOARD, validate_name, validate_report
from service import club_table

SIGNUPS = ("确定参加", "暂定", "担任法官", "取消报名")
CLOSED = ("已归档", "已取消")
MODES = {"paper": "实体牌 · 真人法官", "digital": "电子牌 · 真人法官", "auto": "电子牌 · 自动法官"}
_UNCHANGED = object()


@dataclass(frozen=True, repr=False)
class Identity:
    name: str
    key: str


def empty_club():
    return {"version": 1, "members": {}, "events": {}, "reports": {}}


def _require(ok, reason="俱乐部数据格式有误，请群主核查。"):
    if not ok:
        raise ValueError(reason)


def _valid_club_secret(value):
    # Preserve all previously valid secrets. Compact ones must encode exactly
    # 8 or 16 bytes as unpadded base64url, including zero padding bits at the end.
    return (
        isinstance(value, str)
        and (
            32 <= len(value) <= 160
            or re.fullmatch(r"[A-Za-z0-9_-]{21}[AQgw]", value) is not None
            or re.fullmatch(r"[A-Za-z0-9_-]{10}[AEIMQUYcgkosw048]", value) is not None
        )
        and value.isascii()
        and value.isprintable()
        and not value.isspace()
        and len(set(value)) >= 8
    )


def _digest(key):
    # Only for random capabilities and already-derived session keys.
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _matches(first, second):
    return isinstance(first, str) and secrets.compare_digest(_digest(first), _digest(second))


# The work factor is fixed by the server, never read from untrusted data.
_PASSWORD = re.compile(r"pbkdf2_sha256\$600000\$([a-f0-9]{32})\$([a-f0-9]{64})")
_LOGIN_ERROR = "昵称或密码不正确。"
_attempts = {}
_attempt_lock = Lock()


def _limit_login(scope, name):
    """Bound concurrent guesses before reading GitHub. Shared by sessions in this process."""
    now = monotonic()
    with _attempt_lock:
        for key, (_, until) in list(_attempts.items()):
            if until <= now:
                del _attempts[key]
        # Bound failed and in-flight lookups across different names in one club as well.
        if sum(n for (club, _), (n, _) in _attempts.items() if club == scope) >= 60:
            raise PermissionError("登录请求过多，请稍后再试。")
        count, until = _attempts.get((scope, name), (0, now + 60))
        if count >= 6:
            raise PermissionError("登录尝试过多，请一分钟后再试。")
        _attempts[scope, name] = count + 1, until


def _clear_attempts(scope, name):
    with _attempt_lock:
        _attempts.pop((scope, name), None)


def _derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


def _new_password(name, password):
    _require(
        isinstance(password, str)
        and 8 <= len(password) <= 16
        and password.isprintable()
        and not password.isspace(),
        "密码请填写 8–16 个可见字符，不能全为空格。",
    )
    salt = secrets.token_hex(16)
    key = _derive(password, salt)
    # Only the digest of the session key is persisted. A verifier cannot start a session.
    return Identity(name, key), f"pbkdf2_sha256$600000${salt}${_digest(key)}"


def _names(items):
    _require(isinstance(items, list))
    return [validate_name(x) for x in items]


def _details(when, place):
    _require(isinstance(when, str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", when), "请检查活动时间。")
    try:
        datetime.strptime(when, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError("请检查活动时间。") from None
    _require(
        isinstance(place, str)
        and 0 < len(place) <= 48
        and place == place.strip()
        and place.isprintable()
        and not set("<>") & set(place),
        "请填写 1–48 字的地点。",
    )


def _set_board(event, size, election, board):
    _require(valid_size(size) and type(election) is bool, "请选择 8 至 12 人，并确认是否竞选警长。")
    selected = board_name(size, event.get("board") if board is _UNCHANGED else board)
    if selected == MECHANICAL:
        event["board"] = selected
    else:
        event.pop("board", None)
    # Legacy events and default boards keep their old v1 representation.
    if (size, election) != (12, True) or "size" in event:
        event.update(size=size, election=election)


def _match(report, eid, event):
    _require(
        report["event_id"] == eid
        and report["judge"] == event["judge"]
        and len(report["players"]) == event.get("size", 12)
        and report["board"] == board_name(event.get("size", 12), event.get("board"))
        and report.get("election", True) == event.get("election", True)
        and sorted(p["name"] for p in report["players"]) == sorted(event["roster"]),
        "活动编号、板子、警长设置、法官或到场名单不符，请核对原始对局。",
    )


def validate(data):
    """Validate the entire snapshot before mutation, including on every conflict retry."""
    _require(
        isinstance(data, dict)
        and set(data) in (set(empty_club()), set(empty_club()) | {"organizers"})
        and type(data["version"]) is int
        and data["version"] == 1
    )
    members, events, reports = (data[k] for k in ("members", "events", "reports"))
    _require(
        all(isinstance(x, dict) for x in (members, events, reports)) and reports.keys() <= events.keys()
    )
    for name, key in members.items():
        validate_name(name)
        _require(
            isinstance(key, str)
            and (re.fullmatch("[a-f0-9]{64}", key) or _PASSWORD.fullmatch(key))
        )
    # A pre-delegation v1 document grants no organizer powers by default.
    organizers = _names(data.get("organizers", []))
    _require(len(organizers) == len(set(organizers)) and set(organizers) <= members.keys())
    for eid, event in events.items():
        _require(isinstance(eid, str) and re.fullmatch("[a-f0-9]{16}", eid) and isinstance(event, dict))
        fields = {"when", "place", "queue", "maybe", "judge", "roster", "status"}
        mode = event.get("mode", "paper")
        _require(isinstance(mode, str) and mode in MODES)
        if mode != "paper":
            fields.add("mode")
            if event.get("status") == "进行中":
                fields.add("round_id")
                rid = event.get("round_id")
                _require(isinstance(rid, str) and re.fullmatch("[a-f0-9]{16}", rid))
        if "size" in event or "election" in event:
            fields.update(("size", "election"))
            _require(valid_size(event.get("size")) and type(event.get("election")) is bool)
        if "board" in event:
            fields.add("board")
            _require(board_name(event.get("size", 12), event["board"]) == MECHANICAL)
        _require(set(event) in (fields, fields | {"creator"}))
        if "creator" in event:
            _require(validate_name(event["creator"]) in members and event["status"] not in CLOSED)
        _details(event["when"], event["place"])
        queue, maybe, roster = (_names(event[x]) for x in ("queue", "maybe", "roster"))
        judge = event["judge"]
        _require(mode != "auto" or judge is None)
        all_names = queue + maybe + ([] if judge is None else [validate_name(judge)])
        _require(len(set(all_names)) == len(all_names) and set(all_names) <= members.keys())
        status = event["status"]
        _require(status in ("报名中", "进行中", *CLOSED) and (eid in reports) == (status == "已归档"))
        if status in ("进行中", "已归档"):
            _require((mode == "auto" or judge) and len(roster) == len(set(roster)) == event.get("size", 12)
                     and set(roster) <= set(queue + maybe))
        else:
            _require(not roster)
        if eid in reports:
            _match(validate_report(reports[eid]), eid, event)
    return data


def _event_view(event):
    # Creator identity is private authorization metadata, not part of the attendance record.
    return {k: copy.deepcopy(v) for k, v in event.items() if k != "creator"}


def signup_status(event, name):
    if name == event["judge"]:
        return "本局法官"
    if name in event["maybe"]:
        return "暂定"
    if name in event["queue"]:
        n = event["queue"].index(name)
        size = event.get("size", 12)
        return f"正选第 {n+1} 位" if n < size else f"候补第 {n+1-size} 位"
    return "未报名"


def rotation(data, event):
    """Only currently signed-up people, fewest previous assignments then oldest last turn."""
    counts = {n: [] for n in event["queue"] + event["maybe"]}
    for eid, report in data["reports"].items():
        if report["judge"] in counts:
            counts[report["judge"]].append(data["events"][eid]["when"])
    return sorted(counts, key=lambda n: (len(counts[n]), max(counts[n], default="")))


class Club:
    def __init__(self, store, group, admin):
        _require(
            _valid_club_secret(group) and _valid_club_secret(admin) and group != admin,
            "请分别配置随机注册邀请码和群主管理密钥。",
        )
        self.store, self.group, self.admin = store, group, admin
        self.tables = club_table.runtime(store)

    def _owner(self, key):
        if not _matches(key, self.admin):
            raise PermissionError("群主管理密钥无效。")

    def initialize(self, admin):
        self._owner(admin)
        self.store.initialize(empty_club())

    def _check(self, data, who):
        if not isinstance(who, Identity):
            raise PermissionError("请先登录。")
        if not who.name:
            self._owner(who.key)
        else:
            expected = data["members"].get(who.name, "").rsplit("$", 1)[-1]
            if not isinstance(who.key, str) or not secrets.compare_digest(_digest(who.key), expected):
                raise PermissionError("登录已失效，请退出后重新登录。")

    def login(self, name, password):
        validate_name(name)
        if not isinstance(password, str) or not 1 <= len(password) <= 160 or not password.isprintable():
            raise PermissionError(_LOGIN_ERROR)
        _limit_login(self.store.login_scope, name)
        data = validate(self.store.read())
        record = data["members"].get(name, "")
        match = _PASSWORD.fullmatch(record)
        # Do equivalent work for unknown names and legacy accounts. Only legacy records
        # accept an issued key directly, including the longer pre-mobile credentials.
        derived = _derive(password, match[1] if match else "0" * 32)
        who = Identity(name, derived if match else password)
        try:
            self._check(data, who)
        except PermissionError:
            raise PermissionError(_LOGIN_ERROR) from None
        _clear_attempts(self.store.login_scope, name)
        return who

    def view(self, who):
        data = validate(self.store.read())
        self._check(data, who)
        return {
            "members": sorted(data["members"]),
            "organizers": sorted(data.get("organizers", [])) if not who.name else [],
            "can_organize": not who.name or who.name in data.get("organizers", []),
            "created_events": [eid for eid, e in data["events"].items() if e.get("creator") == who.name],
            "events": {eid: _event_view(e) for eid, e in data["events"].items()},
            "reports": copy.deepcopy(data["reports"]),
        }

    def _write(self, who, operation, *, registration=False):
        def transaction(data):
            validate(data)
            if not registration:
                self._check(data, who)
            result = operation(data)
            validate(data)
            return result

        # All writes in this process serialize with live commands. Never retain
        # cached membership after a successful or indeterminate remote write.
        with self.tables.lock:
            try:
                return self.store.update(transaction)
            finally:
                self.tables.invalidate()

    def register(self, group, name, password):
        if not _matches(group, self.group):
            raise PermissionError("注册邀请码不正确，请核对群里分享的邀请码。")
        name = validate_name(name)
        who, record = _new_password(name, password)

        def add(data):
            _require(name not in data["members"], "该昵称已登记，请选择「成员登录」。")
            _require(len(data["members"]) < 200, "成员人数已满。")
            data["members"][name] = record

        self._write(None, add, registration=True)
        _clear_attempts(self.store.login_scope, name)
        return who

    def change_password(self, who, current, password):
        validate_name(who.name)
        self.login(who.name, current)
        updated, record = _new_password(who.name, password)

        def change(data):
            data["members"][who.name] = record

        # Recheck the original session on every retry, even after successful login.
        self._write(who, change)
        return updated

    def reset_password(self, who, name, password):
        self._owner(who.key)
        _require(not who.name, "请使用群主管理身份。")
        validate_name(name)
        _, record = _new_password(name, password)

        def rotate(data):
            _require(name in data["members"], "成员不存在。")
            data["members"][name] = record
            if name in data.get("organizers", []):
                data["organizers"].remove(name)

        self._write(who, rotate)
        _clear_attempts(self.store.login_scope, name)

    def set_organizer(self, who, name, enabled):
        """Grant or revoke management of other members' events and locked tables."""
        self._owner(who.key)
        _require(not who.name and type(enabled) is bool, "请使用群主管理身份。")
        validate_name(name)

        def change(data):
            _require(name in data["members"], "请先让该成员完成注册。")
            organizers = data.setdefault("organizers", [])
            if enabled and name not in organizers:
                organizers.append(name)
            elif not enabled and name in organizers:
                organizers.remove(name)

        self._write(who, change)

    def _organizer(self, data, who, event=None):
        # Recheck ownership, status and delegation against the latest snapshot on every retry.
        if not who.name:
            self._owner(who.key)
        elif event and event["status"] == "报名中" and event.get("creator") == who.name:
            return
        elif who.name not in data.get("organizers", []):
            raise PermissionError("你只能调整自己发起且仍在报名的活动。请刷新或联系群主、代管员。")

    @staticmethod
    def _available(data, when, place, exclude=None):
        _require(
            not any(
                eid != exclude
                and event["when"] == when
                and event["place"] == place
                and event["status"] != "已取消"
                for eid, event in data["events"].items()
            ),
            "此时此地已安排活动。",
        )

    def create(self, who, when, place, *, mode="paper", size=12, election=True, board=None):
        _require(isinstance(mode, str) and mode in MODES, "请选择主持模式。")
        _details(when, place)
        eid = secrets.token_hex(8)

        def add(data):
            _require(eid not in data["events"], "请刷新后重新创建。")
            self._available(data, when, place)
            data["events"][eid] = dict(
                when=when, place=place, status="报名中", queue=[], maybe=[], judge=None, roster=[]
            )
            _set_board(data["events"][eid], size, election, board)
            if mode != "paper":
                data["events"][eid]["mode"] = mode
            if who.name:
                data["events"][eid]["creator"] = who.name

        self._write(who, add)
        return eid

    def _event(self, who, eid, change):
        def operation(data):
            _require(eid in data["events"], "找不到活动，请刷新。")
            return change(data, data["events"][eid])

        return self._write(who, operation)

    def signup(self, who, eid, intent, *, previous=None):
        _require(who.name and intent in SIGNUPS, "请使用成员身份报名。")

        def apply(data, event):
            _require(event["status"] == "报名中", "活动已锁定，请刷新。")
            name = who.name
            if previous is not None:
                _require(signup_status(event, name) == previous, "报名状态已变化，请刷新后重新确认。")
            if intent == "担任法官":
                _require(event.get("mode") != "auto", "这场由系统主持，无需真人法官。")
                _require(event["judge"] in (None, name), "已有法官，请刷新名单。")
            if intent == "确定参加" and name in event["queue"]:
                return signup_status(event, name)
            for line in (event["queue"], event["maybe"]):
                if name in line:
                    line.remove(name)
            if event["judge"] == name:
                event["judge"] = None
            if intent == "担任法官":
                event["judge"] = name
            elif intent == "确定参加":
                event["queue"].append(name)
            elif intent == "暂定":
                event["maybe"].append(name)
            return signup_status(event, name)

        return self._event(who, eid, apply)

    def reschedule(self, who, eid, when, place, *, previous):
        _details(when, place)

        def apply(data, e):
            self._organizer(data, who, e)
            _require(e["status"] == "报名中", "只能修改仍在报名的活动。")
            _require((e["when"], e["place"]) == previous, "时间或地点已被修改，请刷新后再试。")
            self._available(data, when, place, eid)
            e.update(when=when, place=place)

        self._event(who, eid, apply)

    def configure(self, who, eid, size, election, *, previous, board=_UNCHANGED):
        def apply(data, e):
            self._organizer(data, who, e)
            _require(e["status"] == "报名中" and _event_view(e) == previous, "活动已变化，请刷新核对。")
            _set_board(e, size, election, board)

        self._event(who, eid, apply)

    def change_mode(self, who, eid, mode, *, previous):
        _require(isinstance(mode, str) and mode in MODES, "请选择主持模式。")

        def apply(data, e):
            self._organizer(data, who, e)
            _require(e["status"] == "报名中" and _event_view(e) == previous, "活动已变化，请刷新核对。")
            e.pop("mode", None)
            if mode != "paper":
                e["mode"] = mode
            if mode == "auto":
                e["judge"] = None

        self._event(who, eid, apply)

    def manage(self, who, eid, action, *, previous=None):
        def apply(data, e):
            self._organizer(data, who, e if action in ("取消活动", "解除法官") else None)
            _require(previous is None or previous == _event_view(e), "名单已变化，请刷新后重新核对。")
            if action == "重新开放" and e["status"] == "进行中":
                _require("mode" not in e, "电子牌请从本场的换人或作废入口操作。")
                e.update(roster=[], status="报名中")
            elif action == "取消活动" and e["status"] == "报名中":
                e["status"] = "已取消"
                e.pop("creator", None)
            elif action == "解除法官" and e["status"] == "报名中":
                e["judge"] = None
            else:
                raise ValueError("活动状态已变化，请刷新。")

        self._event(who, eid, apply)

    def start(self, who, eid, roster, *, previous=None, size=None, election=None, board=_UNCHANGED):
        rid = secrets.token_hex(8)

        def apply(data, e):
            _require(e["status"] == "报名中", "名单已经锁定。")
            _require(previous is None or previous == _event_view(e), "活动已变化，请刷新后核对到场名单。")
            if e.get("mode") == "auto":
                self._organizer(data, who, e)
            else:
                _require(e["judge"] == who.name, "只有本局法官可确认到场。")
            if size is not None or election is not None or board is not _UNCHANGED:
                _require(previous is not None, "调整配置前请刷新核对活动。")
                _set_board(e, e.get("size", 12) if size is None else size,
                           e.get("election", True) if election is None else election, board)
            count = e.get("size", 12)
            _require(
                len(_names(roster)) == len(set(roster)) == count
                and set(roster) <= set(e["queue"] + e["maybe"]),
                f"请选择 {count} 位已报名的实际到场玩家。",
            )
            e.update(roster=list(roster), status="进行中")
            if "mode" in e:
                e["round_id"] = rid
                return dict(e)

        # Publish the live table only after the durable roster wins its SHA race.
        with self.tables.lock:
            locked = self._event(who, eid, apply)
            if locked:
                self.tables.open(eid, locked)
                return rid

    def reopen_table(self, who, eid, *, previous, void=False):
        def apply(data, e):
            _require(e["status"] == "进行中" and "round_id" in e and previous == _event_view(e),
                     "场次已变化，请刷新。")
            if not club_table.controller(data, who, e):
                raise PermissionError("没有本场管理权限。")
            live = self.tables.get(eid, e)
            if live is None or live.roles:
                _require(void is True, "发牌后或会话丢失只能确认作废后重开。")
            _require(not (live and live.game and live.game.winner), "本局已结束，请先重试保存战报。")
            e.pop("round_id")
            e.update(roster=[], status="报名中")

        with self.tables.lock:
            self._event(who, eid, apply)
            self.tables.drop(eid)

    def finish(self, who, eid, report, *, round_id=None):
        clean = validate_report(report)

        def apply(data, e):
            _require(e.get("mode") != "auto", "自动场只能由系统按实际结果保存。")
            _require(e["judge"] == who.name or not who.name, "仅本局法官或群主可归档。")
            if e.get("mode") == "digital":
                _require(e["judge"] == who.name, "电子牌仅由本局法官确认战报。")
                club_table.check_judge_report(self, eid, e, round_id, clean)
            _match(clean, eid, e)
            if data["reports"].get(eid) == clean:
                return
            _require(e["status"] == "进行中", "本局未锁定或已有不同战报，禁止覆盖。")
            data["reports"][eid] = clean
            e["status"] = "已归档"
            e.pop("creator", None)
            e.pop("round_id", None)

        with self.tables.lock:
            self._event(who, eid, apply)
            self.tables.drop(eid)

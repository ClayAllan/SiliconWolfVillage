"""Invite-only physical tables. None of the hosted game capabilities grant club rights."""

import copy
import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime

from service.club_reports import validate_name, validate_report

BOARD = "预女猎守"
SIGNUPS = ("确定参加", "暂定", "担任法官", "取消报名")
CLOSED = ("已归档", "已取消")


@dataclass(frozen=True, repr=False)
class Identity:
    name: str
    key: str


def empty_club():
    return {"version": 1, "members": {}, "events": {}, "reports": {}}


def _require(ok, reason="俱乐部数据格式有误，请群主核查。"):
    if not ok:
        raise ValueError(reason)


def _digest(key):
    # Keys are high-entropy, randomly generated bearer capabilities, never passwords.
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _matches(first, second):
    return isinstance(first, str) and secrets.compare_digest(_digest(first), _digest(second))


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


def _match(report, eid, event):
    _require(
        report["event_id"] == eid
        and report["judge"] == event["judge"]
        and sorted(p["name"] for p in report["players"]) == sorted(event["roster"]),
        "活动编号、法官或到场名单不符，请核对原始对局。",
    )


def validate(data):
    """Validate the entire snapshot before mutation, including on every conflict retry."""
    _require(
        isinstance(data, dict)
        and data.keys() == empty_club().keys()
        and type(data["version"]) is int
        and data["version"] == 1
    )
    members, events, reports = (data[k] for k in ("members", "events", "reports"))
    _require(
        all(isinstance(x, dict) for x in (members, events, reports)) and reports.keys() <= events.keys()
    )
    for name, key in members.items():
        validate_name(name)
        _require(isinstance(key, str) and re.fullmatch("[a-f0-9]{64}", key))
    for eid, event in events.items():
        _require(isinstance(eid, str) and re.fullmatch("[a-f0-9]{16}", eid) and isinstance(event, dict))
        _require(set(event) == {"when", "place", "queue", "maybe", "judge", "roster", "status"})
        _details(event["when"], event["place"])
        queue, maybe, roster = (_names(event[x]) for x in ("queue", "maybe", "roster"))
        judge = event["judge"]
        all_names = queue + maybe + ([] if judge is None else [validate_name(judge)])
        _require(len(set(all_names)) == len(all_names) and set(all_names) <= members.keys())
        status = event["status"]
        _require(status in ("报名中", "进行中", *CLOSED) and (eid in reports) == (status == "已归档"))
        if status in ("进行中", "已归档"):
            _require(judge and len(roster) == len(set(roster)) == 12 and set(roster) <= set(queue + maybe))
        else:
            _require(not roster)
        if eid in reports:
            _match(validate_report(reports[eid]), eid, event)
    return data


def signup_status(event, name):
    if name == event["judge"]:
        return "本局法官"
    if name in event["maybe"]:
        return "暂定"
    if name in event["queue"]:
        n = event["queue"].index(name)
        return f"正选第 {n+1} 位" if n < 12 else f"候补第 {n-11} 位"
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
            all(
                isinstance(k, str)
                and 32 <= len(k) <= 160
                and k.isascii()
                and k.isprintable()
                and not k.isspace()
                and len(set(k)) >= 8
                for k in (group, admin)
            )
            and group != admin,
            "请分别配置随机入群码和管理密钥。",
        )
        self.store, self.group, self.admin = store, group, admin

    def _owner(self, key):
        if not _matches(key, self.admin):
            raise PermissionError("管理密钥无效。")

    def initialize(self, admin):
        self._owner(admin)
        self.store.initialize(empty_club())

    def _check(self, data, who):
        if not isinstance(who, Identity):
            raise PermissionError("请先登录。")
        if not who.name:
            self._owner(who.key)
        elif not _matches(_digest(who.key), data["members"].get(who.name, "")):
            raise PermissionError("昵称或个人凭证无效。")

    def view(self, who):
        data = validate(self.store.read())
        self._check(data, who)
        return {
            "members": sorted(data["members"]),
            "events": copy.deepcopy(data["events"]),
            "reports": copy.deepcopy(data["reports"]),
        }

    def _write(self, who, operation):
        def transaction(data):
            validate(data)
            if who is not None:
                self._check(data, who)
            result = operation(data)
            validate(data)
            return result

        return self.store.update(transaction)

    def register(self, group, name):
        if not _matches(group, self.group):
            raise PermissionError("入群码无效。请联系群主。")
        name = validate_name(name)
        key = secrets.token_urlsafe(24)

        def add(data):
            _require(name not in data["members"], "该昵称已登记，请使用个人凭证登录。")
            _require(len(data["members"]) < 200, "成员人数已满。")
            data["members"][name] = _digest(key)

        self._write(None, add)
        return Identity(name, key)

    def replace_key(self, who, name):
        self._owner(who.key)
        key = secrets.token_urlsafe(24)

        def rotate(data):
            _require(name in data["members"], "成员不存在。")
            data["members"][name] = _digest(key)

        self._write(who, rotate)
        return key

    def create(self, who, when, place):
        self._owner(who.key)
        _details(when, place)
        eid = secrets.token_hex(8)

        def add(data):
            _require(
                eid not in data["events"]
                and not any(
                    e["when"] == when and e["place"] == place and e["status"] != "已取消"
                    for e in data["events"].values()
                ),
                "此时此地已安排活动。",
            )
            data["events"][eid] = dict(
                when=when, place=place, status="报名中", queue=[], maybe=[], judge=None, roster=[]
            )

        self._write(who, add)
        return eid

    def _event(self, who, eid, change):
        def operation(data):
            _require(eid in data["events"], "找不到活动，请刷新。")
            return change(data, data["events"][eid])

        return self._write(who, operation)

    def signup(self, who, eid, intent):
        _require(who.name and intent in SIGNUPS, "请使用成员身份报名。")

        def apply(data, event):
            _require(event["status"] == "报名中", "活动已锁定，请刷新。")
            name = who.name
            if intent == "担任法官":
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

    def manage(self, who, eid, action):
        self._owner(who.key)

        def apply(data, e):
            if action == "重新开放" and e["status"] == "进行中":
                e.update(roster=[], status="报名中")
            elif action == "取消活动" and e["status"] == "报名中":
                e["status"] = "已取消"
            elif action == "解除法官" and e["status"] == "报名中":
                e["judge"] = None
            else:
                raise ValueError("活动状态已变化，请刷新。")

        self._event(who, eid, apply)

    def start(self, who, eid, roster):
        def apply(data, e):
            _require(e["judge"] == who.name and e["status"] == "报名中", "只有本局法官可确认到场。")
            _require(
                len(_names(roster)) == len(set(roster)) == 12
                and set(roster) <= set(e["queue"] + e["maybe"]),
                "请选择 12 位已报名的实际到场玩家。",
            )
            e.update(roster=list(roster), status="进行中")

        self._event(who, eid, apply)

    def finish(self, who, eid, report):
        clean = validate_report(report)

        def apply(data, e):
            _require(e["judge"] == who.name or not who.name, "仅本局法官或群主可归档。")
            _match(clean, eid, e)
            if data["reports"].get(eid) == clean:
                return
            _require(e["status"] == "进行中", "本局未锁定或已有不同战报，禁止覆盖。")
            data["reports"][eid] = clean
            e["status"] = "已归档"

        self._event(who, eid, apply)

"""Frozen, server-side choices. Recheck on every authenticated storage attempt."""
from dataclasses import dataclass

from engine.club_boards import board_name
from service import club_series as series
from service.club import SIGNUPS, _require, signup_status


class Changed(ValueError):
    """The same member may reconsider this action against the new arrangement."""


@dataclass(frozen=True)
class Choice:
    game: str  # One unique eid per game, even within the same gathering.
    member: str
    member_id: str | None
    intent: str
    status: str
    when: str
    place: str
    size: int
    board: str
    election: bool
    mode: str
    waitlist: bool

    def matches(self, who, eid, intent):
        return (self.game, self.member, self.member_id, self.intent) == (eid, who.name, who.member_id, intent)


def choice(who, eid, event, intent):
    size = event.get("size", 12)
    # A rank change within the same line does not alter the choice. A
    # promotion does. Legacy callers that pass previous still check exact rank.
    status = signup_status(event, who.name).split("第", 1)[0]
    return Choice(eid, who.name, who.member_id, intent, status,
                  event["when"], event["place"], size, board_name(size, event.get("board")),
                  event.get("election", True), event.get("mode", "paper"),
                  intent == "确定参加" and len(event["queue"]) >= size)


def submit(club, who, eid, intent, *, previous=None, seen=None):
    _require(who.name and intent in SIGNUPS, "请使用成员身份报名。")

    def apply(data, event):
        _require(event["status"] not in ("已取消", "已归档"), "本局已取消或结束。")
        _require(event["status"] == "报名中", "活动已锁定，请刷新。")
        name = who.name
        if seen is not None:
            _require(isinstance(seen, Choice) and seen.matches(who, eid, intent), "请重新选择本局报名方式。")
            current = choice(who, eid, event, intent)
            _require(current.status == seen.status, "你的报名状态已变化，请核对后重新选择。")
            if intent != "取消报名" and current != seen:
                raise Changed("安排或名额已变化，本次未提交。")
        group = series.group_for(data, eid)
        if group and name in group["away"] and intent != "取消报名":
            group["away"].remove(name)
        if group and name in group.get("bench", []) and intent != "取消报名":
            group["bench"].remove(name)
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
            if name in event.get("proposed", []):
                event["proposed"][event["proposed"].index(name)] = None
        series.refresh_seats(event)
        return signup_status(event, name)

    return club._event(who, eid, apply)

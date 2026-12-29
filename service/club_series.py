"""One gathering, sequential games. All writes run inside Club's authenticated transaction."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import re
import secrets

from engine.club_boards import require_playable
from service.club_reports import validate_name


def now():
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")


def require(test, text="活动或对局已变化，请刷新后核对。"):
    if not test:
        raise ValueError(text)


def new_group(gid, creator):
    group = dict(games=[gid], closed=False, away=[], resting=[], waiting=[])
    if creator:
        group["creator"] = creator
    return group


def public_group(group):
    return {k: deepcopy(v) for k, v in group.items() if k != "creator"}


def group_for(data, gid):
    if "gatherings" in data:
        return next((g for g in data["gatherings"].values() if gid in g["games"]), None)
    return None


def current(data, gid, previous=None):
    group = group_for(data, gid)
    require(group and not group["closed"] and group["games"][-1] == gid)
    require(previous is None or public_group(group) == previous)
    return group


def validate_groups(data):
    members = data["members"]
    ids = data["ids"]
    require(type(data["multi"]) is bool and type(ids) is dict and ids.keys() == members.keys())
    require(all(isinstance(x, str) and re.fullmatch("m_[0-9a-f]{32}", x) for x in ids.values()))
    require(len(ids) == len(set(ids.values())) and type(data["gatherings"]) is dict)
    seen = set()
    for eid, group in data["gatherings"].items():
        keys = {"games", "closed", "resting", "away", "waiting"}
        require(type(group) is dict and keys <= group.keys() <= keys | {"creator", "bench"})
        games = group["games"]
        require(type(games) is list and games and games[0] == eid and type(group["closed"]) is bool)
        if "creator" in group:
            require(not group["closed"] and validate_name(group["creator"]) in members)
        people = []
        for key in ("waiting", "away", "resting", "bench"):
            if key == "bench" and key not in group:
                continue
            require(type(group[key]) is list)
            people.extend(validate_name(n) for n in group[key])
        require(len(people) == len(set(people)) and set(people) <= members.keys())
        latest = data["events"].get(games[-1], {})
        require(not set(group.get("bench", [])) & set(
            latest.get("queue", []) + latest.get("maybe", []) + [latest.get("judge")]))
        for gid in games:
            require(isinstance(gid, str) and gid in data["events"] and gid not in seen)
            seen.add(gid)
            e = data["events"][gid]
            first = data["events"][eid]
            require((e["when"], e["place"]) == (first["when"], first["place"]))
            if gid != games[-1]:
                require(e["status"] == "已归档")
            if e["status"] in ("进行中", "报名中"):
                require(not group["closed"] and e.get("creator") == group.get("creator"))
            if e["status"] == "已取消":
                require(group["closed"])
    require(seen == data["events"].keys())


def reseat(old, size, eligible):
    """Keep valid numbers, then fill gaps from out-of-range seats in order."""
    allowed = set(eligible)
    seats = [n if n in allowed else None for n in old[:size]]
    seats.extend([None] * (size - len(seats)))
    for name in old[size:]:
        if name in allowed and None in seats:
            seats[seats.index(None)] = name
    return seats


def refresh_seats(e):
    if "proposed" in e:
        e["proposed"] = reseat(e["proposed"], e.get("size", 12), e["queue"] + e["maybe"])


def release(e):
    if "proposed" in e and e["judge"]:
        e["queue"].append(e["judge"])
    e["judge"] = None


def finish_game(data, gid, e):
    e["status"] = "已归档"
    e.pop("creator", None)
    e.pop("round_id", None)
    if "gatherings" in data:
        e.pop("proposed", None)
        e["ended_at"] = now()
        if not data["multi"]:
            group = current(data, gid)
            group["closed"] = True
            group.pop("creator", None)


class Series:
    def _series_manager(self, data, who, group):
        if not who.name or group.get("creator") != who.name:
            self._organizer(data, who)

    def participate(self, who, gid, intent, *, previous):
        require(who.name and intent in ("继续参加", "本局休息", "提前离场", "申请加入"))

        def change(data, e):
            group = current(data, gid, previous)
            require(data["multi"] and e["status"] in ("已归档", "进行中"))
            for key in ("resting", "away", "waiting"):
                if who.name in group[key]:
                    group[key].remove(who.name)
            if who.name in group.get("bench", []):
                group["bench"].remove(who.name)
            if intent == "提前离场":
                group["away"].append(who.name)
            elif intent == "本局休息":
                group["resting"].append(who.name)
            elif who.name not in e["queue"] and who.name != e["judge"]:
                group["waiting"].append(who.name)
        self._event(who, gid, change)

    def next_game(self, who, last_gid, *, previous):
        new_id = secrets.token_hex(8)

        def create(data, old):
            group = current(data, last_gid, previous)
            self._series_manager(data, who, group)
            require(data["multi"] and old["status"] == "已归档" and new_id not in data["events"])
            # This projection resolves the final seat positions through the
            # original member IDs. A replay's historical labels can be reused
            # by different members and must never be used for seating.
            order = [p["name"] for p in data["reports"][last_gid]["players"]]
            excluded = set(group["away"] + group["resting"])
            e = {k: old[k] for k in ("when", "place", "size", "board", "mode", "election") if k in old}
            require_playable(e.get("size", 12), e.get("board"))
            judge = old["judge"] if old["judge"] not in excluded else None
            queue = list(dict.fromkeys(order + old["queue"] + group.pop("bench", []) + group["waiting"]))
            queue = [n for n in queue if n not in excluded and n != judge]
            maybe = [n for n in old["maybe"] if n not in queue and n != judge and n not in excluded]
            if group["resting"]:
                group["bench"] = group["resting"].copy()
            e.update(status="报名中", roster=[], queue=queue, maybe=maybe, judge=judge,
                     proposed=reseat(order, len(order), queue))
            if "creator" in group:
                e["creator"] = group["creator"]
            group.update(waiting=[], resting=[])
            group["games"].append(new_id)
            data["events"][new_id] = e
            return new_id

        return self._event(who, last_gid, create)

    def arrange(self, who, gid, seats, *, previous):
        from service.club import _event_view

        def apply(data, e):
            group = current(data, gid)
            require(data["multi"] and e["status"] == "报名中" and _event_view(e) == previous)
            if not who.name or e["judge"] != who.name:
                self._series_manager(data, who, group)
            count = e.get("size", 12)
            require(isinstance(seats, list) and len(seats) == count, "座位数量与板子不符。")
            chosen = [validate_name(n) for n in seats if n is not None]
            require(len(chosen) == len(set(chosen)) and set(chosen) <= set(e["queue"] + e["maybe"]),
                    "座位重复或成员不在候选名单。")
            e["proposed"] = list(seats)
        self._event(who, gid, apply)

    def end_gathering(self, who, last_gid, *, previous, event_snapshot=None):
        from service.club import _event_view

        def close(data, e):
            group = current(data, last_gid, previous)
            self._series_manager(data, who, group)
            if e["status"] == "报名中" and len(group["games"]) > 1:
                require(event_snapshot == _event_view(e))
                e.update(status="已取消")
                e.pop("creator", None)
                e.pop("proposed", None)
            else:
                require(e["status"] == "已归档", "请先完成本局归档。")
            group.update(closed=True, waiting=[], resting=[], away=[])
            group.pop("bench", None)
            group.pop("creator", None)
        self._event(who, last_gid, close)

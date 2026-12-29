"""Validation and post-game summaries for the club's in-person boards."""

import json
import re
from collections import Counter, defaultdict

from engine.club_boards import WOLF_ROLES, board_name, roles_for, valid_size


BOARD = board_name(12)
_FIELDS = {"schema", "event_id", "board", "judge", "players", "winner", "timeline"}
_NAME = re.compile(r"[一-鿿㐀-䶿a-zA-Z0-9_-]{1,16}")
MAX_REPORT_BYTES = 256 * 1024


def validate_name(name: str) -> str:
    """Keep one exact spelling for registration, seating and statistics."""
    if type(name) is not str or not _NAME.fullmatch(name):
        raise ValueError("昵称限 1 至 16 个汉字、英文字母、数字、下划线或短横线。")
    return name


def validate_report(report: dict) -> dict:
    """Check a terminal record and detach the returned value from mutable input.

    The judge confirms the outcome. Free-form notes cannot establish who won,
    which players attended, or who may archive a report for this event.
    """
    if type(report) is not dict or report.keys() - {"attempt_id"} not in (_FIELDS, _FIELDS | {"election"}):
        raise ValueError("战报字段不完整或包含额外内容。")
    if "attempt_id" in report and (type(report["attempt_id"]) is not str or not re.fullmatch(
            r"[a-f0-9]{16}", report["attempt_id"]) or report["schema"] != 1):
        raise ValueError("请使用本局助手导出的战报。")
    if type(report["schema"]) is not int or report["schema"] not in (1, 2):
        raise ValueError("不支持此战报版本。")
    event_id = report["event_id"]
    if type(event_id) is not str or not re.fullmatch(r"[0-9a-f]{16}", event_id):
        raise ValueError("活动编号应为 16 位小写十六进制字符。")
    seated = report["players"]
    if type(seated) is not list or not valid_size(len(seated)):
        raise ValueError("战报需要按座位顺序记录 8 至 12 名玩家。")
    size = len(seated)
    if type(report.get("election", True)) is not bool:
        raise ValueError("请核对警长竞选设置。")
    if type(report["board"]) is not str:
        raise ValueError("战报板子与本局人数不符。")
    if type(report["winner"]) is not str or report["winner"] not in ("好人", "狼人"):
        raise ValueError("请确认好人或狼人获胜。")
    roles = Counter(roles_for(size, report["board"]))
    auto = report["schema"] == 2
    if auto and report["judge"] is not None:
        raise ValueError("自动法官战报不能指定真人法官。")
    names = set() if auto else {validate_name(report["judge"])}
    players = []
    for player in seated:
        if type(player) is not dict or player.keys() != {"name", "role"}:
            raise ValueError("每个座位只需记录昵称和身份。")
        name = validate_name(player["name"])
        if name in names:
            raise ValueError("玩家与法官的昵称不能重复。")
        names.add(name)
        role = player["role"]
        if type(role) is not str or role not in roles:
            raise ValueError("玩家身份不属于所选板子。")
        players.append({"name": name, "role": role})
    if Counter(player["role"] for player in players) != roles:
        raise ValueError(f"请核对 {size} 人板子的身份数量。")

    timeline = report["timeline"]
    limit = 1000 if auto else 160
    if type(timeline) is not list or len(timeline) > limit:
        raise ValueError(f"战报时间线最多记录 {limit} 条。")
    for entry in timeline:
        if (type(entry) is not str or not 1 <= len(entry) <= 120 or not entry.strip()
                or not entry.replace("　", " ").isprintable() or "<" in entry or ">" in entry):
            raise ValueError("每条记录限 1 至 120 个可见字符，请去掉换行、控制符和尖括号。")
    return {**report, "players": players, "timeline": timeline.copy()}


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("战报字段重复。")
        obj[key] = value
    return obj


def parse_report(data: bytes) -> dict:
    """Accept only a bounded UTF-8 JSON export with no ambiguous fields."""
    if type(data) is not bytes or not data or len(data) > MAX_REPORT_BYTES:
        raise ValueError("请选择有效的 JSON 战报文件，大小须在 256 KiB 以内。")
    try:
        parsed = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_object)
    except (ValueError, RecursionError):
        raise ValueError("无法读取战报，请检查 UTF-8 编码、JSON 格式和重复字段。") from None
    return validate_report(parsed)


def battle_text(report: dict) -> str:
    """Post-game plaintext for copying, including all revealed seats in order."""
    game = validate_report(report)
    sheriff = "有警长竞选" if game.get("election", True) else "无警长竞选"
    lines = [f"硅基狼村 · {len(game['players'])}人{game['board']} · {game['winner']}获胜",
             f"法官　{game['judge'] or '自动法官'} · {sheriff}", "", "终局身份"]
    for seat, player in enumerate(game["players"], 1):
        lines.append(f"{seat:02} 号　{player['name']} · {player['role']}")
    if game["timeline"]:
        lines.extend(["", "对局时间线", *game["timeline"]])
    return "\n".join(lines)


def _record() -> dict:
    return {"games": 0, "wins": 0, "losses": 0, "win_rate": None}


def _score(record, won):
    record["games"] += 1
    record["wins"] += int(won)
    record["losses"] += int(not won)
    record["win_rate"] = round(record["wins"] * 100 / record["games"], 1)


def _member() -> dict:
    return {
        **_record(), "judged": 0, "titles": [], "roles": {},
        "sides": {"好人": _record(), "狼人": _record()},
    }


def statistics(reports: list[dict], *, gatherings=None, ids=None) -> dict:
    """Count completed games once. Judge assignments never affect win rates.

    Each participant's sample count and wins are tracked overall, by side and
    by role. Rates are percentages rounded to one decimal, or None when absent.

    All tied leaders share a title. Awards use recorded counts, so an unlogged
    action or an inferred interpretation of the timeline cannot influence them.
    V2 accepts only the server's fixed-login projection and its ID map. Never
    resolve old display names against a current membership directory.
    """
    if type(reports) is not list:
        raise ValueError("请选择一组终局战报。")
    if ids is not None and (type(ids) is not dict or
                            not all(type(mid) is str and re.fullmatch("m_[0-9a-f]{32}", mid)
                                    for mid in ids.values()) or len(set(ids.values())) != len(ids)):
        raise ValueError("成员编号无效或重复。")

    def identity(login):
        if ids is None:
            return login
        if login not in ids:
            raise ValueError("战报成员没有对应的固定编号。")
        return ids[login]

    seen = set()
    players = defaultdict(_member)
    activity = {gid: eid for eid, g in (gatherings or {}).items() for gid in g["games"]}
    attended = defaultdict(set)
    wins = {"好人": 0, "狼人": 0}
    for raw in reports:
        game = validate_report(raw)
        if game["event_id"] in seen:
            raise ValueError("活动编号重复，请先核对归档。")
        seen.add(game["event_id"])
        eid = activity.get(game["event_id"], game["event_id"])
        winner = game["winner"]
        wins[winner] += 1
        if game["judge"] is not None:
            judge = identity(game["judge"])
            players[judge]["judged"] += 1
            attended[judge].add(eid)
        for player in game["players"]:
            account = identity(player["name"])
            attended[account].add(eid)
            member = players[account]
            role = player["role"]
            side = "狼人" if role in WOLF_ROLES else "好人"
            won = side == winner
            _score(member, won)
            _score(member["sides"][side], won)
            _score(member["roles"].setdefault(role, _record()), won)

    if gatherings is not None:
        for name in players:
            players[name]["activities"] = len(attended[name])
    titles = {}
    for title, count in (
        ("幕后功臣", lambda p: p["judged"]),
        ("常驻村民", lambda p: p["games"]),
        ("狼队劳模", lambda p: p["sides"]["狼人"]["games"]),
    ):
        best = max(map(count, players.values()), default=0)
        if best:
            leaders = sorted(name for name, p in players.items() if count(p) == best)
            titles[title] = leaders
            for name in leaders:
                players[name]["titles"].append(title)
    return {"games": len(seen), "wins": wins, "players": dict(players), "titles": titles}

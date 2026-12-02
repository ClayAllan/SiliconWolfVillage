"""Validation and safe import for private v6 progress saves.

Progress saves contain hidden roles and AI private memory. They are not public replay files.
The v6 envelope remains stable while optional fields are migrated conservatively.
"""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
import time
import uuid
from pathlib import Path

from engine.roles import ROLE_CLASSES
from storage.path_validation import validate_archive_basename, validate_game_id

# Increment when the validated public API or its trust boundary changes.
SAVE_PACKAGE_API_VERSION = 1
MAX_SAVE_PACKAGE_BYTES = 16 * 1024 * 1024
MAX_JSON_DEPTH = 64
MAX_JSON_NODES = 300_000
MAX_STRING_CHARS = 2_000_000
_FORBIDDEN_KEYS = {
    "api_key", "apikey", "deepseek_api_key", "openai_api_key", "api_secret",
    "secret", "secret_key", "client_secret", "private_key", "password",
    "authorization", "access_token", "refresh_token", "credential",
    "credentials", "session_cookie",
}
_SEAT_KEY = re.compile(r"^(?:[1-9]|1[0-2])$")
_SAFE_SAVE_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.json$")


def _invalid(message: str):
    raise ValueError("存档结构无效：" + message)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _invalid(f"检测到重复 JSON 字段：{key}")
        result[key] = value
    return result


def _reject_constant(value):
    _invalid(f"不接受非有限数值：{value}")


def _validate_json_tree(value):
    """Bound nesting/complexity and reject credentials before schema traversal."""
    stack = [(value, "$", 0)]
    visited = 0
    while stack:
        current, path, depth = stack.pop()
        visited += 1
        if visited > MAX_JSON_NODES:
            _invalid("字段数量超过安全上限")
        if depth > MAX_JSON_DEPTH:
            _invalid("JSON 嵌套层级超过安全上限")
        if isinstance(current, dict):
            for key, child in current.items():
                if not isinstance(key, str) or len(key) > 256:
                    _invalid(f"{path} 存在无效字段名")
                normalized = key.strip().lower().replace("-", "_").replace(" ", "_")
                if normalized in _FORBIDDEN_KEYS:
                    _invalid("存档中检测到不应导入的凭证字段")
                stack.append((child, f"{path}.{key}", depth + 1))
        elif isinstance(current, list):
            for index, child in enumerate(current):
                stack.append((child, f"{path}[{index}]", depth + 1))
        elif isinstance(current, str):
            if len(current) > MAX_STRING_CHARS:
                _invalid(f"{path} 单个文本字段过长")
        elif type(current) is int:
            if abs(current) > (2**63 - 1):
                _invalid(f"{path} 整数超出支持范围")
        elif type(current) is float:
            if not math.isfinite(current):
                _invalid(f"{path} 包含非有限数值")
        elif current is None or type(current) is bool:
            continue
        else:
            _invalid(f"{path} 包含不支持的数据类型")


def _require_dict(value, path):
    if not isinstance(value, dict):
        _invalid(f"{path} 必须是对象")
    return value


def _require_list(value, path):
    if not isinstance(value, list):
        _invalid(f"{path} 必须是数组")
    return value


def _require_string(value, path, *, optional=False):
    if optional and value is None:
        return
    if not isinstance(value, str):
        _invalid(f"{path} 必须是文本")


def _require_bool(value, path):
    if type(value) is not bool:
        _invalid(f"{path} 必须是布尔值")


def _require_int(value, path, *, minimum=0, maximum=2**63 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        _invalid(f"{path} 必须是 {minimum} 至 {maximum} 之间的整数")


def _require_seat(value, path, *, optional=False):
    if optional and value is None:
        return
    if type(value) is not int or not 1 <= value <= 12:
        _invalid(f"{path} 必须是 1 至 12 号座位或空值")


def _validate_seat_keys(mapping, path):
    _require_dict(mapping, path)
    for key in mapping:
        if not isinstance(key, str) or not _SEAT_KEY.fullmatch(key):
            _invalid(f"{path} 含有无效座位键：{key}")


def _validate_seat_list(value, path, *, allowed=None):
    rows = _require_list(value, path)
    seen = set()
    for index, seat in enumerate(rows):
        _require_seat(seat, f"{path}[{index}]")
        if seat in seen:
            _invalid(f"{path} 不允许重复座位")
        if allowed is not None and seat not in allowed:
            _invalid(f"{path} 含有不属于该阵营的座位")
        seen.add(seat)


def _validate_event_id_list(value, path):
    rows = _require_list(value, path)
    seen = set()
    for index, event_id in enumerate(rows):
        _require_int(event_id, f"{path}[{index}]")
        if event_id in seen:
            _invalid(f"{path} 不允许重复事件编号")
        seen.add(event_id)


def _validate_record_list(value, path):
    for index, row in enumerate(_require_list(value, path)):
        _require_dict(row, f"{path}[{index}]")


def _validate_history_rows(value, path, shape):
    for index, row in enumerate(_require_list(value, path)):
        row_path = f"{path}[{index}]"
        row = _require_list(row, row_path)
        if len(row) != len(shape):
            _invalid(f"{row_path} 历史记录字段数量不正确")
        for cell, kind in zip(row, shape):
            if kind == "day":
                _require_int(cell, row_path, maximum=100_000)
            elif kind == "seat":
                _require_seat(cell, row_path)
            elif kind == "seat_optional":
                _require_seat(cell, row_path, optional=True)
            elif kind == "camp":
                if cell not in ("好人", "狼人"):
                    _invalid(f"{row_path} 阵营字段无效")
            elif kind == "medicine":
                if cell not in ("解药", "毒药"):
                    _invalid(f"{row_path} 药剂类型无效")
            elif kind == "result":
                if cell not in ("好人", "狼人"):
                    _invalid(f"{row_path} 查验结果无效")


def _validate_skill_state(role, state, path):
    state = _require_dict(state, path)
    bool_fields = {
        "女巫": ("antidote", "poison"),
        "猎人": ("can_shoot",),
        "骑士": ("has_dueled",),
        "恶灵骑士": ("has_reflected",),
    }
    seat_fields = {
        "猎人": ("shot",),
        "守卫": ("last",),
        "守墓人": ("last_seen",),
        "狼美人": ("charm_target",),
        "摄梦人": ("dream_target",),
    }
    list_fields = {
        "预言家": ("checks",),
        "女巫": ("history",),
        "守卫": ("history",),
        "守墓人": ("results",),
        "摄梦人": ("history",),
        "魔术师": ("swapped_history",),
    }
    for field in bool_fields.get(role, ()):
        if field in state:
            _require_bool(state[field], f"{path}.{field}")
    for field in seat_fields.get(role, ()):
        if field in state:
            _require_seat(state[field], f"{path}.{field}", optional=True)
    for field in list_fields.get(role, ()):
        if field not in state:
            continue
        field_path = f"{path}.{field}"
        if role == "预言家" and field == "checks":
            _validate_history_rows(state[field], field_path, ("seat", "result"))
        elif role == "女巫" and field == "history":
            _validate_history_rows(state[field], field_path, ("day", "medicine", "seat"))
        elif role == "守卫" and field == "history":
            _validate_history_rows(state[field], field_path, ("day", "seat_optional"))
        elif role == "守墓人" and field == "results":
            _validate_history_rows(state[field], field_path, ("day", "seat", "camp"))
        elif role == "摄梦人" and field == "history":
            for index, target in enumerate(_require_list(state[field], field_path)):
                _require_seat(target, f"{field_path}[{index}]", optional=True)
        elif role == "魔术师" and field == "swapped_history":
            _validate_history_rows(state[field], field_path, ("day", "seat", "seat"))
            for index, row in enumerate(state[field]):
                if row[1] == row[2]:
                    _invalid(f"{field_path}[{index}] 不能交换同一座位")
    if role == "魔术师" and state.get("current_swap") is not None:
        swap = _require_list(state["current_swap"], f"{path}.current_swap")
        if len(swap) != 2:
            _invalid(f"{path}.current_swap 必须包含两个座位")
        _validate_seat_list(swap, f"{path}.current_swap")


def _validate_memory(manager, players):
    memory = manager.get("agent_memory")
    if memory is None:
        memory = {}
        manager["agent_memory"] = memory
    _validate_seat_keys(memory, "manager.agent_memory")
    if set(memory) != {str(seat) for seat in range(1, 13)}:
        _invalid("manager.agent_memory 必须完整包含 1 至 12 号玩家的私有记忆")
    for key, value in memory.items():
        path = f"manager.agent_memory.{key}"
        row = _require_dict(value, path)
        seat = int(key)
        if row.get("role") != players[str(seat)]["role"]:
            _invalid(f"{path}.role 与引擎中的真实身份不一致")
        if row.get("system") is None:
            _invalid(f"{path}.system 缺失，无法安全恢复该玩家的身份提示")
        if row.get("system") is not None:
            system = row["system"]
            if isinstance(system, str):
                pass
            else:
                system = _require_dict(system, f"{path}.system")
                if system.get("role") != "system" or "content" not in system:
                    _invalid(f"{path}.system 必须包含 system role 与 content")
                _require_string(system["content"], f"{path}.system.content")
        for field in ("hard_facts", "summary"):
            if row.get(field) is None:
                row[field] = ""
            if field in row:
                _require_string(row[field], f"{path}.{field}")
        if row.get("recent") is None:
            row["recent"] = []
        if "recent" in row:
            for index, message in enumerate(_require_list(row["recent"], f"{path}.recent")):
                message_path = f"{path}.recent[{index}]"
                message = _require_dict(message, message_path)
                if "role" not in message or "content" not in message:
                    _invalid(f"{message_path} 必须包含 role 与 content")
                _require_string(message["role"], f"{message_path}.role")
                _require_string(message["content"], f"{message_path}.content")
        if row.get("public_evidence") is None:
            row["public_evidence"] = []
        if "public_evidence" in row:
            entries = _require_list(row["public_evidence"], f"{path}.public_evidence")
            for index, entry in enumerate(entries):
                entry_path = f"{path}.public_evidence[{index}]"
                entry = _require_dict(entry, entry_path)
                for field in ("id",):
                    if field not in entry:
                        _invalid(f"{entry_path}.{field} 缺失")
                    _require_int(entry[field], f"{entry_path}.{field}")
                if "seat" not in entry:
                    _invalid(f"{entry_path}.seat 缺失")
                _require_seat(entry["seat"], f"{entry_path}.seat")
                for field in ("phase", "text"):
                    if field not in entry:
                        _invalid(f"{entry_path}.{field} 缺失")
                    _require_string(entry[field], f"{entry_path}.{field}")
        if row.get("public_cursor") is None:
            row["public_cursor"] = 0
        if "public_cursor" in row:
            _require_int(row["public_cursor"], f"{path}.public_cursor")
        if row.get("public_seen") is None:
            row["public_seen"] = []
        if "public_seen" in row:
            _validate_event_id_list(row["public_seen"], f"{path}.public_seen")
        if row.get("decisions") is None:
            row["decisions"] = []
        if "decisions" in row:
            decisions = _require_list(row["decisions"], f"{path}.decisions")
            for index, decision in enumerate(decisions):
                decision_path = f"{path}.decisions[{index}]"
                decision = _require_dict(decision, decision_path)
                if "kind" in decision:
                    _require_string(decision["kind"], f"{decision_path}.kind")
                if "action" in decision:
                    _require_dict(decision["action"], f"{decision_path}.action")
                if "basis" in decision:
                    _require_string(decision["basis"], f"{decision_path}.basis")
        if "_action_context" in row:
            _require_dict(row["_action_context"], f"{path}._action_context")


def _validate_manager(manager, players):
    _require_dict(manager, "manager")
    _validate_memory(manager, players)
    if manager.get("truth") is None:
        manager["truth"] = ""
    if "truth" in manager:
        _require_string(manager["truth"], "manager.truth")
    if manager.get("api_stats") is None:
        manager["api_stats"] = {}
    if "api_stats" in manager:
        stats = _require_dict(manager["api_stats"], "manager.api_stats")
        for key, value in list(stats.items()):
            _require_string(key, "manager.api_stats key")
            if value is None:
                stats[key] = 0
            _require_int(stats[key], f"manager.api_stats.{key}")
    if manager.get("token_usage") is None:
        manager["token_usage"] = {}
    if "token_usage" in manager:
        usage = _require_dict(manager["token_usage"], "manager.token_usage")
        if usage.get("by_response_kind") is None:
            usage["by_response_kind"] = {}
        for key, value in usage.items():
            if key == "by_response_kind":
                buckets = _require_dict(value, "manager.token_usage.by_response_kind")
                for kind, bucket in buckets.items():
                    _require_string(kind, "manager.token_usage.by_response_kind key")
                    bucket = _require_dict(bucket, f"manager.token_usage.by_response_kind.{kind}")
                    for metric, amount in list(bucket.items()):
                        _require_string(metric, "token usage metric")
                        if amount is None:
                            bucket[metric] = 0
                        _require_int(bucket[metric], f"token_usage.{kind}.{metric}")
            else:
                _require_string(key, "token usage metric")
                if value is None:
                    usage[key] = 0
                _require_int(usage[key], f"manager.token_usage.{key}")
    if manager.get("consecutive_failures") is None:
        manager["consecutive_failures"] = 0
    if "consecutive_failures" in manager:
        _require_int(manager["consecutive_failures"], "manager.consecutive_failures")
    if manager.get("circuit_open") is None:
        manager["circuit_open"] = False
    if "circuit_open" in manager:
        _require_bool(manager["circuit_open"], "manager.circuit_open")
    if manager.get("last_diagnostic") is not None:
        _require_dict(manager["last_diagnostic"], "manager.last_diagnostic")
    if manager.get("diagnostics") is None:
        manager["diagnostics"] = []
    if "diagnostics" in manager:
        _validate_record_list(manager["diagnostics"], "manager.diagnostics")


def _validate_engine(engine):
    _require_dict(engine, "engine")
    players = _require_dict(engine.get("players"), "engine.players")
    _validate_seat_keys(players, "engine.players")
    if set(players) != {str(seat) for seat in range(1, 13)}:
        _invalid("engine.players 必须完整包含 1 至 12 号座位")

    role_by_seat = {}
    for key, player in players.items():
        path = f"engine.players.{key}"
        player = _require_dict(player, path)
        role = player.get("role")
        if not isinstance(role, str) or role not in ROLE_CLASSES:
            _invalid(f"{path}.role 不是已注册角色")
        role_by_seat[int(key)] = role
        if "alive" not in player:
            _invalid(f"{path}.alive 缺失")
        _require_bool(player["alive"], f"{path}.alive")
        for field in ("style", "memory"):
            if field in player:
                _require_string(player[field], f"{path}.{field}")

    expected_wolves = [
        seat for seat in range(1, 13)
        if ROLE_CLASSES[role_by_seat[seat]].camp == "狼人"
    ]
    expected_role_seats = {}
    for seat in range(1, 13):
        role = role_by_seat[seat]
        if ROLE_CLASSES[role].camp != "狼人":
            expected_role_seats[role] = seat

    if engine.get("wolves") is not None:
        _validate_seat_list(engine["wolves"], "engine.wolves")
        if set(engine["wolves"]) != set(expected_wolves):
            _invalid("engine.wolves 与 12 名玩家的真实角色不一致")
    engine["wolves"] = expected_wolves

    role_seats = engine.get("role_seats")
    if role_seats is not None:
        role_seats = _require_dict(role_seats, "engine.role_seats")
        for role, seat in role_seats.items():
            if role not in ROLE_CLASSES:
                _invalid(f"engine.role_seats 含未知角色：{role}")
            _require_seat(seat, f"engine.role_seats.{role}")
            if expected_role_seats.get(role) != seat:
                _invalid(f"engine.role_seats.{role} 与真实身份分布不一致")
    engine["role_seats"] = expected_role_seats

    for field in ("game_id",):
        if engine.get(field) not in (None, ""):
            validate_game_id(engine[field])
    if engine.get("archive_basename") not in (None, ""):
        validate_archive_basename(engine["archive_basename"])
    board_name = engine.get("board_name")
    if board_name:
        from collections import Counter
        from engine import config
        if board_name in config.GAME_BOARDS and Counter(role_by_seat.values()) != Counter(config.GAME_BOARDS[board_name]):
            _invalid("engine.players 与 board_name 对应的板子角色分布不一致")
    for field in ("started_at", "board_name", "phase"):
        if field in engine:
            _require_string(engine[field], f"engine.{field}")
    for field in ("day", "election_state"):
        if field in engine:
            _require_int(engine[field], f"engine.{field}", maximum=100_000 if field == "day" else 4)
    if "random_seed" in engine:
        _require_int(engine["random_seed"], "engine.random_seed")
    if "winner" in engine:
        _require_string(engine["winner"], "engine.winner", optional=True)
        if engine["winner"] not in (None, "好人", "狼人", "情侣"):
            _invalid("engine.winner 不是已定义的胜利阵营")
    for field in ("sheriff", "human_seat", "last_exiled_seat", "charm_target"):
        if field in engine:
            _require_seat(engine[field], f"engine.{field}", optional=True)
    if "last_exiled_camp" in engine:
        camp = engine["last_exiled_camp"]
        if camp not in (None, "好人", "狼人"):
            _invalid("engine.last_exiled_camp 不是有效阵营")
    for field in ("archive_complete", "charm_sprung"):
        if field in engine:
            _require_bool(engine[field], f"engine.{field}")
    if "human_private_messages" in engine:
        if not all(isinstance(item, str) for item in _require_list(engine["human_private_messages"], "engine.human_private_messages")):
            _invalid("engine.human_private_messages 必须全部为文本")
    if engine.get("public_log") is not None:
        _validate_record_list(engine["public_log"], "engine.public_log")
    else:
        engine["public_log"] = []
    if engine.get("reasoning_log") is not None:
        logs = _require_dict(engine["reasoning_log"], "engine.reasoning_log")
        _validate_seat_keys(logs, "engine.reasoning_log")
        for key, rows in logs.items():
            _validate_record_list(rows, f"engine.reasoning_log.{key}")
    else:
        engine["reasoning_log"] = {}
    if engine.get("published_alive") is not None:
        published = _require_dict(engine["published_alive"], "engine.published_alive")
        _validate_seat_keys(published, "engine.published_alive")
        for key, alive in published.items():
            _require_bool(alive, f"engine.published_alive.{key}")
        for seat in range(1, 13):
            published.setdefault(str(seat), players[str(seat)]["alive"])
    else:
        engine["published_alive"] = {
            str(seat): players[str(seat)]["alive"] for seat in range(1, 13)
        }
    if engine.get("war_board_recipients") is not None:
        _validate_seat_list(engine["war_board_recipients"], "engine.war_board_recipients",
                            allowed=set(expected_wolves))
    else:
        engine["war_board_recipients"] = []
    if engine.get("role_skills") is not None:
        skill_map = _require_dict(engine["role_skills"], "engine.role_skills")
        _validate_seat_keys(skill_map, "engine.role_skills")
        for key, state in skill_map.items():
            if state is None:
                skill_map[key] = {}
            _validate_skill_state(role_by_seat[int(key)], skill_map[key], f"engine.role_skills.{key}")
    if engine.get("skills") is None:
        engine["skills"] = {}
    if "skills" in engine:
        skills = _require_dict(engine["skills"], "engine.skills")
        for role_key in ("witch", "guard", "seer", "hunter"):
            if role_key in skills:
                state = _require_dict(skills[role_key], f"engine.skills.{role_key}")
                for key in ("antidote", "poison", "can_shoot"):
                    if key in state:
                        _require_bool(state[key], f"engine.skills.{role_key}.{key}")
                for key in ("last", "shot"):
                    if key in state:
                        _require_seat(state[key], f"engine.skills.{role_key}.{key}", optional=True)
                for key in ("checks",):
                    if key in state:
                        _require_list(state[key], f"engine.skills.{role_key}.{key}")
    if "guard_last" in engine:
        _require_seat(engine["guard_last"], "engine.guard_last", optional=True)
    if "war_board" in engine and engine["war_board"] is not None:
        _require_dict(engine["war_board"], "engine.war_board")
    for field in ("election_speeches", "replay_logs", "objective_events", "public_claims",
                  "confirmed_roles", "badge_history", "explosion_events"):
        if engine.get(field) is None:
            engine[field] = {} if field == "confirmed_roles" else []
        if field in {"objective_events", "public_claims", "badge_history", "explosion_events"}:
            _validate_record_list(engine[field], f"engine.{field}")
        elif field == "confirmed_roles":
            mapping = _require_dict(engine[field], "engine.confirmed_roles")
            _validate_seat_keys(mapping, "engine.confirmed_roles")
            for key, value in mapping.items():
                _require_dict(value, f"engine.confirmed_roles.{key}")
        else:
            _require_list(engine[field], f"engine.{field}")
            if field == "replay_logs" and not all(isinstance(item, str) for item in engine[field]):
                _invalid("engine.replay_logs 必须全部为文本")
    if engine.get("pending_night_deaths") is not None:
        pending = _require_dict(engine["pending_night_deaths"], "engine.pending_night_deaths")
        _validate_seat_keys(pending, "engine.pending_night_deaths")
        for key, cause in pending.items():
            _require_string(cause, f"engine.pending_night_deaths.{key}")
    else:
        engine["pending_night_deaths"] = {}
    if engine.get("pending_wolf_night_seats") is not None:
        _validate_seat_list(engine["pending_wolf_night_seats"], "engine.pending_wolf_night_seats",
                            allowed=set(expected_wolves))
    else:
        engine["pending_wolf_night_seats"] = []
    if engine.get("pending_wolf_night_day") is not None:
        _require_int(engine["pending_wolf_night_day"], "engine.pending_wolf_night_day", maximum=100_000)
    if engine.get("lovers") is not None:
        lovers = _require_list(engine["lovers"], "engine.lovers")
        if len(lovers) != 2:
            _invalid("engine.lovers 必须包含两名情侣")
        _validate_seat_list(lovers, "engine.lovers")
        if "丘比特" not in role_by_seat.values():
            _invalid("非丘比特板子不能携带情侣状态")
    if engine.get("charm_target") is not None and "狼美人" not in role_by_seat.values():
        _invalid("非狼美人板子不能携带魅惑目标")


def validate_save_payload(raw: bytes) -> dict:
    """Validate and normalize an untrusted v6 save before it is stored or restored."""
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError("存档必须是 JSON 文件")
    if not raw:
        raise ValueError("存档为空")
    if len(raw) > MAX_SAVE_PACKAGE_BYTES:
        raise ValueError("存档超过 16 MiB 上限")
    try:
        payload = json.loads(
            bytes(raw).decode("utf-8-sig"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("无法解析 JSON 存档") from error

    _validate_json_tree(payload)
    payload = _require_dict(payload, "根节点")
    if payload.get("version") != "v6":
        raise ValueError("不支持的存档版本；仅接受本应用 v6 进度存档")
    engine = _require_dict(payload.get("engine"), "engine")
    manager = _require_dict(payload.get("manager"), "manager")
    _validate_engine(engine)
    _validate_manager(manager, engine["players"])

    if "saved_at" in payload:
        _require_string(payload["saved_at"], "saved_at")
    if payload.get("meta") is None:
        payload["meta"] = {}
    if "meta" in payload:
        meta = _require_dict(payload["meta"], "meta")
        if "day" in meta:
            _require_int(meta["day"], "meta.day", maximum=100_000)
        if "phase" in meta:
            _require_string(meta["phase"], "meta.phase")
        if "winner" in meta:
            _require_string(meta["winner"], "meta.winner", optional=True)
        if "alive" in meta:
            _require_int(meta["alive"], "meta.alive", maximum=12)
    return payload


def load_save_file(filename: str, directory: str | Path) -> dict:
    """Read a selected save without following symlinks or leaving its session directory."""
    if (not isinstance(filename, str) or not _SAFE_SAVE_FILENAME.fullmatch(filename)
            or "/" in filename or "\\" in filename):
        raise ValueError("存档文件名无效")
    root = Path(directory).resolve()
    candidate = root / filename
    if candidate.is_symlink():
        raise ValueError("不允许通过符号链接读取存档")
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise ValueError("存档文件不存在或无法访问") from error
    if resolved.parent != root or not resolved.is_file():
        raise ValueError("存档文件必须位于当前会话的存档目录内")
    with resolved.open("rb") as handle:
        raw = handle.read(MAX_SAVE_PACKAGE_BYTES + 1)
    return validate_save_payload(raw)


def store_uploaded_save(raw: bytes, directory: str | Path) -> str:
    """Atomically store a validated save under a server-generated filename."""
    payload = validate_save_payload(raw)
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    root = root.resolve()
    day = payload.get("meta", {}).get("day", 0) if isinstance(payload.get("meta"), dict) else 0
    try:
        day = max(0, min(9999, int(day)))
    except (TypeError, ValueError):
        day = 0
    name = f"portable_D{day}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
    target = root / name
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_SAVE_PACKAGE_BYTES:
        raise ValueError("规范化后的存档超过 16 MiB 上限，未导入")
    descriptor, temporary_name = tempfile.mkstemp(prefix=".portable-save-", suffix=".tmp", dir=root)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, target)
    finally:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
    return name

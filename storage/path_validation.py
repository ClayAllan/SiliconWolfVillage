"""Shared path and identifier validation independent of recorder module state.

Keep these validators in a small leaf module so runtime save loading does not
depend on a potentially stale cached storage.replay_recorder module.
"""
import re


_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_SAFE_GAME_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def validate_game_id(value: str) -> str:
    """Validate the opaque game identifier before it is persisted or used in paths."""
    if not isinstance(value, str) or not _SAFE_GAME_ID.fullmatch(value):
        raise ValueError("存档中的对局编号无效，已拒绝恢复")
    return value


def validate_archive_basename(value: str) -> str:
    """Accept one plain path component only; separators and traversal are never valid."""
    if (not isinstance(value, str) or value in {".", ".."}
            or not _SAFE_COMPONENT.fullmatch(value)):
        raise ValueError("存档中的归档目录名无效，已拒绝写入")
    return value

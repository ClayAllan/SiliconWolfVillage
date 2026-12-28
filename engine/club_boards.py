"""In-person presets. Keep online boards and their save formats separate."""

SIZES = (8, 9, 10, 11, 12)
MECHANICAL = "机械狼通灵师"
_WOLVES = {8: 2, 9: 3, 10: 3, 11: 3, 12: 4}


def valid_size(size):
    return type(size) is int and size in SIZES


def board_name(size, board=None):
    """Resolve an omitted legacy preset or check an explicit report/selection."""
    if not valid_size(size):
        raise ValueError("线下对局请选择 8 至 12 人。")
    default = "预女猎守" if size >= 11 else "预女猎"
    if board is None:
        return default
    if type(board) is not str or board not in (default, MECHANICAL):
        raise ValueError("所选板子与人数不符。")
    if board == MECHANICAL and size != 12:
        raise ValueError("机械狼通灵师需要 12 名玩家。")
    return board


def roles_for(size, board=None):
    if board_name(size, board) == MECHANICAL:
        return ["狼人"] * 3 + ["机械狼"] + ["平民"] * 4 + ["通灵师", "女巫", "猎人", "守卫"]
    wolves = _WOLVES[size]
    gods = ["预言家", "女巫", "猎人"] + (["守卫"] if size >= 11 else [])
    return ["狼人"] * wolves + ["平民"] * (size - wolves - len(gods)) + gods

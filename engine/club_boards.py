"""In-person presets. Keep online boards and their save formats separate."""

SIZES = (8, 9, 10, 11, 12)
_WOLVES = {8: 2, 9: 3, 10: 3, 11: 3, 12: 4}


def valid_size(size):
    return type(size) is int and size in SIZES


def roles_for(size):
    if not valid_size(size):
        raise ValueError("线下对局请选择 8 至 12 人。")
    wolves = _WOLVES[size]
    gods = ["预言家", "女巫", "猎人"] + (["守卫"] if size >= 11 else [])
    return ["狼人"] * wolves + ["平民"] * (size - wolves - len(gods)) + gods


def board_name(size):
    return "预女猎守" if "守卫" in roles_for(size) else "预女猎"

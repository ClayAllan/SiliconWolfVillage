"""In-person presets. Keep online boards and their save formats separate."""

from dataclasses import dataclass

SIZES = (8, 9, 10, 11, 12)
MECHANICAL = "机械狼通灵师"
_WOLVES = {8: 2, 9: 3, 10: 3, 11: 3, 12: 4}
_PACK = {9: 2, 10: 2, 11: 3, 12: 3}  # ordinary wolves, excluding the mechanical wolf
MECHANICAL_SIZES = tuple(_PACK)
PRESETS = tuple((n, None) for n in SIZES) + tuple((n, MECHANICAL) for n in MECHANICAL_SIZES)


@dataclass(frozen=True)
class ClubRules:
    roles: tuple[str, ...]
    badge_explosions: int
    dual_guard: bool
    night_order: tuple[str, ...]

    @property
    def wolves(self):
        return self.roles.count("狼人") + self.roles.count("机械狼")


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
    if board == MECHANICAL and size not in MECHANICAL_SIZES:
        raise ValueError("机械狼通灵师需要 9 至 12 名玩家。")
    return board


def rules_for(size, board=None):
    """One validated composition for the deal, public guide and judge tools."""
    mechanical = board_name(size, board) == MECHANICAL
    pack = ("狼人",) * _PACK[size] + ("机械狼",) if mechanical else ("狼人",) * _WOLVES[size]
    guard = ("守卫",) if size >= 11 else ()
    gods = ("通灵师" if mechanical else "预言家", "女巫", "猎人") + guard
    order = (("普狼", "机械狼", "女巫", "通灵师", "猎人验枪", "机械狼验枪") if mechanical
             else ("狼人", "女巫", "预言家", "猎人验枪"))
    return ClubRules(
        roles=pack + ("平民",) * (size - len(pack) - len(gods)) + gods,
        badge_explosions=2 if len(pack) == 4 else 1,
        dual_guard=mechanical and size == 11,
        night_order=guard + order,
    )


def roles_for(size, board=None):
    return list(rules_for(size, board).roles)

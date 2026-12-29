"""In-person presets. Keep online boards and their save formats separate."""

from dataclasses import dataclass

SIZES = (8, 9, 10, 11, 12)
MECHANICAL = "机械狼通灵师"
GUARD_ONLY = "预女守"
WHITE_GUARD = "白狼王守卫"
WHITE_GRAVE = "白狼王守墓人"
TRIAL_BOARDS = (GUARD_ONLY, WHITE_GUARD, WHITE_GRAVE)
PACK_ROLES = ("狼人", "白狼王")
WOLF_ROLES = frozenset((*PACK_ROLES, "机械狼"))
_WOLVES = {8: 2, 9: 3, 10: 3, 11: 3, 12: 4}
_PACK = {9: 2, 10: 2, 11: 3, 12: 3}  # ordinary wolves, excluding the mechanical wolf
MECHANICAL_SIZES = tuple(_PACK)
_SIZES_BY_BOARD = {
    MECHANICAL: MECHANICAL_SIZES,
    GUARD_ONLY: (8, 9, 10),
    WHITE_GUARD: (11, 12),
    WHITE_GRAVE: (12,),
}
# Existing picker indices never move. Reading and starting a preset are
# intentionally separate so a rollback can disable new games but keep history.
READ_PRESETS = tuple((n, None) for n in SIZES) + tuple(
    (n, board) for board, sizes in _SIZES_BY_BOARD.items() for n in sizes
)
_ENABLED_TRIALS = (GUARD_ONLY, WHITE_GUARD)
PRESETS = tuple((n, b) for n, b in READ_PRESETS
                if (b not in TRIAL_BOARDS or b in _ENABLED_TRIALS) and (b != WHITE_GUARD or n == 12))


@dataclass(frozen=True)
class ClubRules:
    roles: tuple[str, ...]
    badge_explosions: int
    dual_guard: bool
    night_order: tuple[str, ...]

    @property
    def wolves(self):
        return sum(role in WOLF_ROLES for role in self.roles)


def valid_size(size):
    return type(size) is int and size in SIZES


def board_name(size, board=None):
    """Resolve an omitted legacy preset or check an explicit report/selection."""
    if not valid_size(size):
        raise ValueError("线下对局请选择 8 至 12 人。")
    default = "预女猎守" if size >= 11 else "预女猎"
    if board is None:
        return default
    if type(board) is not str or (board != default and size not in _SIZES_BY_BOARD.get(board, ())):
        raise ValueError("所选板子与人数不符。")
    return board


def boards_for(size):
    """Explicit, currently selectable names in display order, default first."""
    default = board_name(size)
    return tuple(board or default for n, board in PRESETS if n == size)


def require_playable(size, board=None):
    """Validate a write or deal independently of the browser's choices."""
    name = board_name(size, board)
    if name not in boards_for(size):
        raise ValueError("当前版本尚未开放这个板子，请重新选择。")
    return name


def rules_for(size, board=None):
    """One validated composition for the deal, public guide and judge tools."""
    name = board_name(size, board)
    mechanical = name == MECHANICAL
    if mechanical:
        pack = ("狼人",) * _PACK[size] + ("机械狼",)
    elif name in (WHITE_GUARD, WHITE_GRAVE):
        pack = ("狼人",) * (_WOLVES[size] - 1) + ("白狼王",)
    else:
        pack = ("狼人",) * _WOLVES[size]
    guard = ("守卫",) if name in ("预女猎守", GUARD_ONLY, WHITE_GUARD) or (mechanical and size >= 11) else ()
    hunter = () if name == GUARD_ONLY else ("猎人",)
    grave = ("守墓人",) if name == WHITE_GRAVE else ()
    gods = ("通灵师" if mechanical else "预言家", "女巫") + hunter + guard + grave
    order = (("普狼", "机械狼", "女巫", "通灵师", "猎人验枪", "机械狼验枪") if mechanical
             else ("狼人", "女巫", "预言家") + grave + (("猎人验枪",) if hunter else ()))
    return ClubRules(
        roles=pack + ("平民",) * (size - len(pack) - len(gods)) + gods,
        badge_explosions=2 if len(pack) == 4 else 1,
        dual_guard=mechanical and size == 11,
        night_order=guard + order,
    )


def roles_for(size, board=None):
    return list(rules_for(size, board).roles)

"""In-person presets. Keep online boards and their save formats separate."""

from dataclasses import dataclass

SIZES = (8, 9, 10, 11, 12)
MECHANICAL = "机械狼通灵师"
GUARD_ONLY = "预女守"
WHITE_GUARD = "白狼王守卫"
WHITE_GRAVE = "白狼王守墓人"
IDIOT_BOARD = "预女猎白"
BEAUTY_KNIGHT = "狼美骑士"
GARGOYLE_GRAVE = "石像鬼守墓人"
WHITE_DREAM = "白狼王摄梦人"
MAGICIAN_WHITE = "魔术师白狼王"
DREAM_GHOST = "摄梦人恶灵骑士"
NIGHTMARE_BOARD = "噩梦之影"
MERCHANT_BOARD = "奇迹商人"
TRIAL_BOARDS = (
    GUARD_ONLY, WHITE_GUARD, WHITE_GRAVE,
    IDIOT_BOARD, BEAUTY_KNIGHT, GARGOYLE_GRAVE, WHITE_DREAM, MAGICIAN_WHITE,
    DREAM_GHOST, NIGHTMARE_BOARD, MERCHANT_BOARD,
)
PACK_ROLES = ("狼人", "白狼王", "狼美人", "恶灵骑士", "噩梦之影")
WOLF_ROLES = frozenset((*PACK_ROLES, "机械狼", "石像鬼"))
_WOLVES = {8: 2, 9: 3, 10: 3, 11: 3, 12: 4}
_PACK = {9: 2, 10: 2, 11: 3, 12: 3}  # ordinary wolves, excluding the mechanical wolf
MECHANICAL_SIZES = tuple(_PACK)
_SIZES_BY_BOARD = {
    MECHANICAL: MECHANICAL_SIZES,
    GUARD_ONLY: (8, 9, 10),
    WHITE_GUARD: (12, 11),
    WHITE_GRAVE: (12,),
    IDIOT_BOARD: (12, 11),
    BEAUTY_KNIGHT: (12,),
    GARGOYLE_GRAVE: (12,),
    WHITE_DREAM: (12,),
    MAGICIAN_WHITE: (12,),
    DREAM_GHOST: (12,),
    NIGHTMARE_BOARD: (12,),
    MERCHANT_BOARD: (12,),
}
# Existing picker indices never move. Reading and starting a preset are
# intentionally separate so a rollback can disable new games but keep history.
READ_PRESETS = tuple((n, None) for n in SIZES) + tuple(
    (n, board) for board, sizes in _SIZES_BY_BOARD.items() for n in sizes
)
_ENABLED_TRIALS = TRIAL_BOARDS
PRESETS = tuple((n, b) for n, b in READ_PRESETS if b not in TRIAL_BOARDS or b in _ENABLED_TRIALS)


@dataclass(frozen=True)
class ClubRules:
    roles: tuple[str, ...]
    badge_explosions: int
    dual_guard: bool
    night_order: tuple[str, ...]
    dual_role: str | None = None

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
    elif name == GARGOYLE_GRAVE:
        pack = ("狼人",) * 3 + ("石像鬼",)
    elif name == BEAUTY_KNIGHT:
        pack = ("狼人",) * 3 + ("狼美人",)
    elif name == DREAM_GHOST:
        pack = ("狼人",) * 3 + ("恶灵骑士",)
    elif name == NIGHTMARE_BOARD:
        pack = ("狼人",) * 3 + ("噩梦之影",)
    elif name in (WHITE_GUARD, WHITE_GRAVE, WHITE_DREAM, MAGICIAN_WHITE):
        pack = ("狼人",) * (_WOLVES[size] - 1) + ("白狼王",)
    elif name in (IDIOT_BOARD, MERCHANT_BOARD):
        pack = ("狼人",) * 4
    else:
        pack = ("狼人",) * _WOLVES[size]
    guard = ("守卫",) if name in ("预女猎守", GUARD_ONLY, WHITE_GUARD, BEAUTY_KNIGHT, NIGHTMARE_BOARD) or (mechanical and size >= 11) else ()
    hunter = () if name in (GUARD_ONLY, BEAUTY_KNIGHT) else ("猎人",)
    grave = ("守墓人",) if name in (WHITE_GRAVE, GARGOYLE_GRAVE) else ()
    extra_god = (
        ("白痴",) if name == IDIOT_BOARD else
        ("骑士",) if name == BEAUTY_KNIGHT else
        ("摄梦人",) if name in (WHITE_DREAM, DREAM_GHOST) else
        ("魔术师",) if name == MAGICIAN_WHITE else
        ("奇迹商人",) if name == MERCHANT_BOARD else ()
    )
    gods = ("通灵师" if mechanical else "预言家", "女巫") + hunter + guard + grave + extra_god
    if mechanical:
        order = guard + ("普狼", "机械狼", "女巫", "通灵师", "猎人验枪", "机械狼验枪")
    elif name == BEAUTY_KNIGHT:
        order = ("守卫", "狼人", "狼美人", "女巫", "预言家")
    elif name == GARGOYLE_GRAVE:
        order = ("普狼", "石像鬼", "女巫", "预言家", "守墓人", "猎人验枪")
    elif name in (WHITE_DREAM, DREAM_GHOST):
        order = ("摄梦人", "狼人", "女巫", "预言家", "猎人验枪")
    elif name == MAGICIAN_WHITE:
        order = ("魔术师", "狼人", "女巫", "预言家", "猎人验枪")
    elif name == NIGHTMARE_BOARD:
        order = ("噩梦之影", "守卫", "狼人", "女巫", "预言家", "猎人验枪")
    elif name == MERCHANT_BOARD:
        order = ("奇迹商人", "幸运儿", "狼人", "女巫", "预言家", "猎人验枪")
    else:
        order = guard + ("狼人", "女巫", "预言家") + grave + (("猎人验枪",) if hunter else ())
    dual_guard = mechanical and size == 11
    dual_role = "守卫" if dual_guard else "白痴" if (name == IDIOT_BOARD and size == 11) else None
    return ClubRules(
        roles=pack + ("平民",) * (size - len(pack) - len(gods)) + gods,
        badge_explosions=2 if len(pack) == 4 else 1,
        dual_guard=dual_guard,
        night_order=order,
        dual_role=dual_role,
    )


def roles_for(size, board=None):
    return list(rules_for(size, board).roles)

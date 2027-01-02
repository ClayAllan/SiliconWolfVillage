"""Select an allowed size and board as a single Streamlit form field."""

from collections.abc import Mapping
import json

import streamlit as st
import streamlit.components.v2 as components

from engine.club_boards import MECHANICAL, PRESETS, SIZES, TRIAL_BOARDS, board_name, rules_for
from ui.club_rules import widget_source
from ui.role_assets import PORTRAITS, atlas_url, fallback_url, image_script


def _picker():
    # A shadow DOM click inside st.popover is misclassified as an outside
    # click. Keep the widget in the same tree and scope styles with cp-*.
    return components.component(
        "club_v2_list", isolate_styles=False,
        html='<section class="cp-picker"></section>',
        css=widget_source("picker.css"), js=image_script() + widget_source("picker.js"),
    )


# Negative sizes carry a pending re-selection, never a playable preset.
PENDING = ""
DIFFERENCE = {
    "预女猎": "预言家查阵营，猎人出局时可能开枪。",
    "预女猎守": "猎人有枪，守卫每晚可保护一人。",
    MECHANICAL: "机械狼学技能，通灵师验身份。",
    "预女守": "守卫替代猎人，守护与解药要错开。",
    "白狼王守卫": "白狼王可在讨论时自爆带人。",
    "白狼王守墓人": "守墓人查昨天被放逐者的阵营。",
    "预女猎白": "白痴被放逐可翻牌免死并失去投票权。",
    "狼美骑士": "狼美人出局带殉情，骑士白天可决斗。",
    "石像鬼守墓人": "石像鬼独狼验身份，守墓人查放逐阵营。",
    "白狼王摄梦人": "摄梦人保人或连梦击杀，白狼王自爆带人。",
    "魔术师白狼王": "魔术师每夜可互换两人号码牌。",
    "摄梦人恶灵骑士": "恶灵骑士免疫夜刀且验毒反伤一次，摄梦人保人或连梦。",
    "噩梦之影": "噩梦之影每夜先醒恐惧一人沉默技能，首夜独醒。",
    "奇迹商人": "奇迹商人全局一次赋予幸运儿查验、毒药或守护，赠狼反噬。",
}
_ICON_ROLE = {
    "预女猎": "预言家",
    "预女猎守": "预言家",
    MECHANICAL: "机械狼",
    "预女守": "守卫",
    "白狼王守卫": "白狼王",
    "白狼王守墓人": "守墓人",
    "预女猎白": "白痴",
    "狼美骑士": "狼美人",
    "石像鬼守墓人": "石像鬼",
    "白狼王摄梦人": "摄梦人",
    "魔术师白狼王": "魔术师",
    "摄梦人恶灵骑士": "恶灵骑士",
    "噩梦之影": "噩梦之影",
    "奇迹商人": "奇迹商人",
}


def _choice(index, size, board):
    rules = rules_for(size, board)
    villagers = rules.roles.count("平民")
    title = board_name(size, board)
    return dict(index=index, size=size, mechanical=board == MECHANICAL, title=title,
                counts=f"{rules.wolves}狼 · {size - villagers - rules.wolves}神 · {villagers}民",
                dual=rules.dual_guard, dualRole=rules.dual_role, board=board,
                trial=board in TRIAL_BOARDS, icon=PORTRAITS.index(_ICON_ROLE[title]),
                difference=DIFFERENCE[title],
                deck="、".join(f"{r} × {rules.roles.count(r)}" if rules.roles.count(r) > 1 else r
                              for r in dict.fromkeys(rules.roles)))


def _valid(index):
    # JSON booleans, negative offsets and undeclared combinations are invalid.
    return type(index) is int and 0 <= index < len(PRESETS)


def _pending(index):
    return type(index) is int and -index in SIZES


def pick_board(key, title, current):
    """Keep in-form edits on the client until submit. The server owns the deck."""
    widget_key = key + "_size"
    # A disabled historical preset may be read, never silently substituted.
    default = PRESETS.index(current) if current in PRESETS else -current[0]
    # An already-open page can still have the former selectbox's tuple.
    stored = st.session_state.get(widget_key)
    previous = stored.get("selection") if isinstance(stored, Mapping) else None
    data = dict(
        picker=key if key in ("sample_auto", "sample_digital", "sample_paper", "club_publish") else "event",
        title=title, sizes=SIZES, atlas=atlas_url(), fallback=fallback_url(),
        extraAtlas=atlas_url(1), extraFallback=fallback_url(1),
        svgAtlas=atlas_url(2), svgFallback=fallback_url(2),
        selected=previous if _valid(previous) or _pending(previous) else default,
        choices=[_choice(i, *preset) for i, preset in enumerate(PRESETS)],
    )
    result = _picker()(key=widget_key, data=json.dumps(data, ensure_ascii=False).encode(),
                       default={"selection": default}, on_selection_change=lambda: None)
    if _pending(result.selection):
        return -result.selection, PENDING
    if not _valid(result.selection):
        st.error("板子选择无效，请刷新后重试。")
        st.stop()
    return PRESETS[result.selection]

"""Select an allowed size and board as a single Streamlit form field."""

from collections.abc import Mapping
from functools import lru_cache
import json
from pathlib import Path

import streamlit as st
import streamlit.components.v2 as components

from engine.club_boards import MECHANICAL, PRESETS, SIZES, board_name, rules_for
from ui.club_rules import atlas_url


@lru_cache(maxsize=1)
def _picker():
    assets = Path(__file__).with_name("club_table_widgets")
    # A shadow DOM click inside st.popover is misclassified as an outside
    # click. Keep the widget in the same tree and scope styles with cp-*.
    return components.component(
        "club_board_picker", isolate_styles=False,
        html='<section class="cp-picker"></section>',
        css=(assets / "picker.css").read_text(encoding="utf-8"),
        js=(assets / "picker.js").read_text(encoding="utf-8"),
    )


def _choice(index, size, board):
    rules = rules_for(size, board)
    villagers = rules.roles.count("平民")
    return dict(index=index, size=size, mechanical=board == MECHANICAL, title=board_name(size, board),
                counts=f"{rules.wolves}狼 · {size - villagers - rules.wolves}神 · {villagers}民",
                dual=rules.dual_guard)


def _valid(index):
    # JSON booleans, negative offsets and undeclared combinations are invalid.
    return type(index) is int and 0 <= index < len(PRESETS)


def pick_board(key, title, current):
    """Keep in-form edits on the client until submit. The server owns the deck."""
    widget_key = key + "_size"
    default = PRESETS.index(current)
    # An already-open page can still have the former selectbox's tuple.
    stored = st.session_state.get(widget_key)
    previous = stored.get("selection") if isinstance(stored, Mapping) else None
    data = dict(
        picker=key if key in ("sample_auto", "sample_digital", "sample_paper", "club_publish") else "event",
        title=title, sizes=SIZES, atlas=atlas_url(), selected=previous if _valid(previous) else default,
        choices=[_choice(i, *preset) for i, preset in enumerate(PRESETS)],
    )
    result = _picker()(key=widget_key, data=json.dumps(data, ensure_ascii=False).encode(),
                       default={"selection": default}, on_selection_change=lambda: None)
    if not _valid(result.selection):
        st.error("板子选择无效，请刷新后重试。")
        st.stop()
    return PRESETS[result.selection]

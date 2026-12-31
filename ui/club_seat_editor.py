"""Editable seat draft. Keep its original event and profile scope while the form is open."""

import secrets

import streamlit as st

from ui import club_personal as personal, club_sync
from ui.club_seating import rows


def _remember_plan(gid, key):
    st.session_state.club_saved_plan = (gid, key)


def seating_editor(club, who, gid, event, data, layout, key):
    submitted = st.session_state.pop("club_saved_plan", None)
    if submitted and submitted != (gid, key):
        st.warning("名单或成员资料有更新，本次排座未保存。请按最新名单重新核对。")
    seats = layout.places
    pool = event["queue"] + event["maybe"]
    with st.expander("安排座次", key=club_sync.edit_key("seats", gid), on_change="rerun"):
        if not pool:
            st.caption("还没有玩家报名。")
            return
        st.caption("左列从上往下，右列从下往上。保存后更新座次，空位按报名顺序补齐。电子牌每局都需本人重新准备。")
        with st.form(key + "_seating"):
            edited = [None] * len(seats)
            by_label = {personal.label(data, n): n for n in pool}
            options = [None, *by_label]
            with st.container(key="club_seat_grid"):
                for row in rows(len(seats)):
                    columns = st.columns(2)
                    for column, index in zip(columns, row):
                        with column:
                            default = personal.label(data, seats[index]) if seats[index] else None
                            display = st.selectbox(
                                f"{index+1:02} 号", options, index=options.index(default),
                                format_func=lambda item: item or "空位", key=f"{key}_{index+1}",
                            )
                            edited[index] = by_label.get(display)
            if st.form_submit_button("保存座次", width="stretch", on_click=_remember_plan, args=(gid, key)):
                club.arrange(who, gid, edited, previous=event)
                return "已保存本局建议座次。"
        if st.button("随机排座", key=key + "_shuffle", width="stretch"):
            shuffled = list(seats)
            secrets.SystemRandom().shuffle(shuffled)
            club.arrange(who, gid, shuffled, previous=event)
            return "已随机排列本局座位。"

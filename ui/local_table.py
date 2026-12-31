"""Loopback-only Streamlit UI. All credentials and room operations stay server-side."""
import secrets

import streamlit as st

from engine import config
from ui.table_views import manage, play, replay
from ui import moonlight, ui_design
from service.local_game import local_tables


st.set_page_config(page_title="本机多人桌 · 硅基狼村", page_icon="🐺", layout="centered")
try:
    tables = local_tables(st.get_option("server.address"))
except PermissionError as error:
    st.error(str(error))
    st.stop()

ss = st.session_state
if "browser" not in ss:
    ss.browser = secrets.token_urlsafe(24)

st.html(ui_design.stylesheet(st.context.theme.type))
if "connection" not in ss:
    moonlight.room_banner(st, "仅本机 · 离线模拟")
st.title("本机多人桌")


def reset(message=""):
    ss.clear()
    ss.notice = message
    st.rerun()


def enter(mode, room_id, token, display=None):
    ss.connection = (mode, room_id, token)
    if display:
        ss.display_once = display
    st.rerun()


def lobby():
    st.write("同一台电脑，每位玩家使用独立标签页。空席由离线模拟玩家参与。")
    st.caption("服务重启后原房间不可用，请重新创建。请勿在共享屏幕上展示密钥或私密信息。")
    if notice := ss.pop("notice", ""):
        st.warning(notice)
    create, join = st.tabs(["创建房间", "凭邀请加入"])
    with create, st.form("create"):
        board = st.selectbox("选择板子", list(config.GAME_BOARDS))
        seats = st.multiselect("真人席位", range(1, 13), default=[1, 2], format_func=lambda s: f"{s} 号")
        minutes = st.number_input("每次行动等待上限（分钟）", 1, 60, 5)
        st.caption("超时暂停，房主可继续。房主另开标签页并领取玩家邀请后才能入座。")
        if st.form_submit_button("创建本机房间", type="primary"):
            room_id, owner = tables.create(board, seats, minutes)
            enter("房主", room_id, owner, ("房主管理密钥 · 请单独保存，切勿发送给玩家", owner))
    with join, st.form("join", clear_on_submit=True):
        mode = st.radio("进入方式", ["玩家", "公开观战", "房主"], horizontal=True)
        room_id = st.text_input("房间编号", max_chars=64).strip()
        secret = st.text_input("邀请或管理密钥", type="password", max_chars=128).strip()
        replace = st.checkbox("替换我的旧玩家会话（刷新或断线后重连）")
        if st.form_submit_button("进入房间", type="primary"):
            room = tables.room(room_id)
            if mode == "玩家":
                token = room.join(secret, ss.browser, replace=replace)
            elif mode == "房主":
                room.status(secret)
                token = secret
            else:
                token = room.watch(secret, ss.browser)
            enter(mode, room_id, token)


def show_invite(label, secret):
    ss.display_once = (label, secret)


@st.fragment(run_every=1.5)
def connected():
    mode, room_id, token = ss.connection
    try:
        room = tables.room(room_id)
        if mode == "房主":
            def close(rev):
                tables.close(room_id, token, rev)
                reset("房间已关闭。")

            manage(room, token, show_invite, close)
        elif mode == "玩家":
            play(room, token, ss.browser)
        else:
            replay(room, token, ss.browser, True)
        if st.button("离开席位" if mode == "玩家" else "退出页面"):
            if mode == "玩家":
                room.leave(token, ss.browser)
            reset()
    except PermissionError as error:
        reset(str(error))
    except (ValueError, RuntimeError) as error:
        st.warning(str(error))


if "connection" in ss:
    mode, room_id, _ = ss.connection
    st.caption(f"{mode}　 /　 房间编号")
    st.code(room_id, language=None)
    if display := ss.pop("display_once", None):
        st.warning(display[0])
        st.code(display[1], language=None)
        if st.button("已保存，隐藏密钥"):
            st.rerun()
    connected()
else:
    try:
        lobby()
    except (ValueError, RuntimeError, PermissionError) as error:
        st.warning(str(error))

"""Hosted Streamlit entry. No local archive, model or diagnostic UI."""
import secrets

import streamlit as st

from engine import config
from service.remote_game import RemoteTables, valid_locator
from ui.table_views import manage, play, replay
from ui import moonlight, ui_design


REMOTE_URL = "https://siliconwolfvillage.streamlit.app/?play=remote"


def room_link(locator):
    if not valid_locator(locator):
        raise ValueError("房间链接无效。")
    return f"{REMOTE_URL}&table={locator}"


def _read_key():
    try:
        return st.secrets.get("SWV_REMOTE_HOST_KEY")
    except Exception:
        # Missing or unreadable Secrets must never enable creation or surface parser details.
        return None


# Module singleton shared by sessions in this process, independent of the local launcher.
_tables = RemoteTables(_read_key)


def _reset(message):
    for key in list(st.session_state):
        if key.startswith("swv_remote_"):
            del st.session_state[key]
    st.session_state.swv_form_generation = st.session_state.get("swv_form_generation", 0) + 1
    st.session_state.swv_remote_notice = message
    st.rerun()


def _display(label, value):
    st.session_state.swv_remote_display = (label, value)


def _enter(mode, locator, token):
    st.session_state.swv_remote_connection = (mode, locator, token)
    st.rerun()


def _create():
    if not _tables.configured():
        st.warning("远程开房暂未启用。请网站负责人检查 Streamlit Secrets 中的 SWV_REMOTE_HOST_KEY 配置和强度。")
        return
    with st.form(f"remote_create_{st.session_state.get('swv_form_generation', 0)}", clear_on_submit=True):
        supplied = st.text_input("开房密钥", type="password", max_chars=128, autocomplete="off")
        board = st.selectbox("选择板子", list(config.GAME_BOARDS))
        seats = st.multiselect("真人席位", range(1, 13), default=[1, 2], format_func=lambda s: f"{s} 号")
        minutes = st.number_input("每次行动等待上限（分钟）", 1, 60, 5)
        if st.form_submit_button("创建远程房间", type="primary", width="stretch"):
            locator, owner = _tables.create(supplied, board, seats, minutes)
            _display("房主管理密钥 · 请单独保存，切勿发送给玩家", owner)
            _enter("房主", locator, owner)


def _join(locator):
    if not locator:
        st.info("请打开房主发来的完整房间链接，再输入你的专属邀请。房主重连也使用原链接。")
        return
    st.caption("玩家用自己的席位邀请，观众用独立观战邀请。房主重连请使用房主管理密钥。")
    with st.form(f"remote_join_{st.session_state.get('swv_form_generation', 0)}", clear_on_submit=True):
        mode = st.radio("进入方式", ["玩家", "公开观战", "房主"], horizontal=True)
        secret = st.text_input("邀请或管理密钥", type="password", max_chars=128, autocomplete="off")
        replace = st.checkbox("替换我的旧玩家会话（刷新或断线后重连）")
        if st.form_submit_button("进入房间", type="primary", width="stretch"):
            room = _tables.room(locator)
            if mode == "玩家":
                token = room.join(secret, st.session_state.swv_remote_browser, replace=replace)
            elif mode == "房主":
                room.status(secret)
                token = secret
            elif mode == "公开观战":
                token = room.watch(secret, st.session_state.swv_remote_browser)
            else:
                raise PermissionError("请选择进入方式。")
            _enter(mode, locator, token)


def _lobby(locator):
    moonlight.room_banner(st, "好友联机")
    st.title("远程联机")
    st.write("2–12 人 · 手机和电脑均可加入 · 空席由离线模拟玩家补足")
    if notice := st.session_state.pop("swv_remote_notice", ""):
        st.warning(notice)
    if locator:
        st.subheader("凭邀请加入")
        _join(locator)
        st.link_button("前往开房页", REMOTE_URL)
    else:
        st.subheader("创建房间")
        _create()
        _join(None)
    st.caption("房主和玩家全部离线 30 分钟、开房满 6 小时或服务重启，房间失效。关房立即清理。请勿在发言中发送密钥或个人信息，已发到别人设备的内容无法撤回。")


@st.fragment(run_every=2)
def _connected():
    ss = st.session_state
    mode, locator, token = ss.swv_remote_connection
    browser = ss.swv_remote_browser
    try:
        room = _tables.room(locator)
        if mode == "房主":
            def close(revision):
                _tables.close(locator, token, revision)
                _reset("房间已关闭。")

            manage(room, token, _display, close)
        elif mode == "玩家":
            play(room, token, browser)
        elif mode == "公开观战":
            replay(room, token, browser, True)
        else:
            _reset("请重新加入。")
        if st.button("离开席位" if mode == "玩家" else "退出页面"):
            if mode == "玩家":
                room.leave(token, browser)
            elif mode == "公开观战":
                room.unwatch(token, browser)
            _reset("你已退出。请使用原房间链接和对应密钥重新加入。")
    except PermissionError:
        _reset("会话已失效。请用原链接和有效邀请重连，或联系房主。")
    except (ValueError, RuntimeError):
        st.warning("当前操作未完成，请检查最新状态后重试。")
    except Exception:
        _reset("房间读取异常，请重新加入。")


def render_remote():
    st.html(ui_design.stylesheet(st.context.theme.type))
    params = st.query_params
    locators = params.get_all("table")
    if (params.get_all("play") != ["remote"] or set(params) - {"play", "table"}
            or len(locators) > 1 or (locators and not valid_locator(locators[0]))):
        st.error("房间链接无效。请使用房主提供的完整链接。")
        return
    locator = locators[0] if locators else None
    ss = st.session_state
    if "swv_remote_browser" not in ss:
        ss.swv_remote_browser = secrets.token_urlsafe(24)
    if "swv_remote_connection" not in ss:
        try:
            _lobby(locator)
        except PermissionError:
            _reset("邀请无效、席位已占用或房间已失效。重连时请勾选替换旧会话。" if locator else "开房密钥无效或远程开房暂未启用。")
        except (ValueError, RuntimeError):
            _reset("请检查席位与输入，或稍后重试。房间数量与请求频率均有限制。")
        except Exception:
            st.error("当前无法进入，请稍后再试。")
        return
    mode, current, _ = ss.swv_remote_connection
    if locator and locator != current:
        _reset("房间链接已切换，请重新加入。")
    st.caption(f"远程联机　 /　 {mode}　 ·　 临时房间")
    if mode == "房主":
        st.markdown("**房间链接** · 复制给朋友，另行私发各自的邀请。请同时保存链接和管理密钥。")
        st.code(room_link(current), language=None, wrap_lines=True)
        if display := ss.pop("swv_remote_display", None):
            st.warning(display[0])
            st.code(display[1], language=None, wrap_lines=True)
            if st.button("已保存，隐藏密钥"):
                st.rerun()
    _connected()

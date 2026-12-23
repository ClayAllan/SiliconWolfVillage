"""Loopback-only Streamlit UI. All credentials and room operations stay server-side."""
import secrets

import streamlit as st

from engine import config
from engine.vote_labels import zero_votes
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

st.caption("硅基狼村　 /　 仅本机　 ·　 离线模拟")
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


def manage(room, room_id, owner):
    state = room.status(owner)
    rev = state["revision"]
    if state["archive_error"]:
        st.error("归档或审计写入异常，请检查本机磁盘。")
    if state["failed"]:
        st.error("服务异常，已停止推进。请关闭房间并重新开局。")
    elif state["done"]:
        st.success("对局已结束。关闭房间前仍可只读回放。")
    elif not state["started"]:
        st.info("按席位分别发出邀请。所有真人入座后再开局。")
    elif state["paused"]:
        st.warning(f'已暂停 · {state["reason"]}。确认玩家在线后再继续。')
    elif state["waiting"]:
        label = "等待离线玩家重连" if state["disconnected"] else "等待真人行动"
        st.info(f'{label} · 已等待 {state["elapsed"]} 秒')
    else:
        st.success("对局进行中")
    if not state["done"] and not state["failed"]:
        command = "start" if not state["started"] else "resume" if state["paused"] else "pause"
        ready = all(value == "已入座" for value in state["seats"].values())
        if st.button({"start": "开始对局", "resume": "继续对局", "pause": "暂停对局"}[command],
                     key=f"control_{command}_{rev}", disabled=command == "start" and not ready, type="primary"):
            room.control(owner, rev, command)
            st.rerun()
    st.subheader("真人席位")
    for seat, status in state["seats"].items():
        label, control = st.columns([3, 2])
        label.write(f"**{seat:02} 号**　{status}")
        if status in {"未邀请", "已过期"}:
            if control.button(f"邀请 {seat} 号", key=f"invite_{seat}_{rev}", disabled=state["done"]):
                ss.display_once = (f"{seat} 号玩家邀请 · 仅显示一次，请单独交给本人", room.invite(owner, rev, seat))
                st.rerun()
        elif control.button(f"撤销 {seat} 号", key=f"revoke_{seat}_{rev}"):
            room.revoke(owner, rev, seat)
            st.rerun()
    if st.button("更换观战邀请" if state["watching"] else "邀请公开观战", key=f"public_{rev}"):
        ss.display_once = ("公开观战邀请 · 更换后旧观战会话失效", room.public_invite(owner, rev))
        st.rerun()
    if state["watching"] and st.button("撤销公开观战", key=f"stop_public_{rev}"):
        room.public_revoke(owner, rev)
        st.rerun()
    st.caption("刷新房主页后可用管理密钥重新进入。关闭房间会结束服务并使所有凭证失效。")
    if st.checkbox("确认结束并关闭本房间") and st.button("关闭房间", key=f"close_{rev}"):
        tables.close(room_id, owner, rev)
        reset("房间已关闭。")


def seat_name(seat):
    return f"{seat} 号" if seat else "放弃 / 不使用"


def action_form(room, token, form):
    key = form["action_id"]
    kind = form["kind"]
    targets = form.get("allowed_targets") or []
    payload = {}
    st.subheader("轮到你行动")
    st.text(form["label"])
    with st.form("action_" + key):
        if kind in {"speech", "consolidation"}:
            payload["speech"] = st.text_area("你的发言", max_chars=1600, key="speech_" + key)
        if kind in {"link", "swap"}:
            st.caption("请选择两名不同的玩家。")
            payload["targets"] = [st.selectbox(label, targets, index=i, format_func=seat_name,
                                                key=f"pair_{i}_{key}")
                                  for i, label in enumerate(("第一位玩家", "第二位玩家"))]
        elif kind == "ack":
            seat, camp = form["grave"]
            st.text(f"验墓结果 · {seat} 号是{camp}")
            payload["speech"] = "已确认"
        elif kind == "order":
            payload["speech"] = st.radio("发言顺序", ["警左", "警右", "死左", "死右"], horizontal=True)
        elif kind in {"join_police", "withdraw", "antidote"}:
            if kind == "antidote":
                st.text(f'今晚 {form["victim"]} 号被刀。')
            field = "use_antidote" if kind == "antidote" else kind
            payload[field] = st.checkbox({"join_police": "上警", "withdraw": "退水", "antidote": "使用解药"}[kind])
            st.caption("不勾选并提交表示放弃。")
        elif kind == "react_duel":
            choice = st.selectbox("决斗目标", [0, *targets], format_func=seat_name)
            payload["is_duel"] = bool(choice)
            if choice:
                payload["duel_target"] = choice
        elif kind == "react_explode":
            st.caption("在上方单独自爆，或提交本次不自爆。")
            payload["is_explode"] = False
        elif kind != "speech":
            label = {"guard": "守护目标", "check": "查验目标", "vote": "投票目标", "hunt": "开枪目标",
                     "poison": "毒药目标", "consolidation": "归票目标", "charm": "魅惑目标",
                     "dream": "摄梦目标", "badge_target": "警徽移交目标"}[kind]
            field = "badge_target" if kind == "badge_target" else "vote_target"
            payload[field] = st.selectbox(label, targets, format_func=seat_name, key="target_" + key)
        if st.form_submit_button("提交行动", type="primary", key="send_" + key):
            room.submit(token, ss.browser, key, form["revision"], payload)
            st.rerun()


def public_log(view):
    st.subheader("公开事件")
    with st.container(height=320):
        for row in reversed(view["public_log"]):
            if row["kind"] == "votechart":
                st.text(row.get("title", "投票"))
                st.json({"票型": row["votes"], "票重合计": row["totals"], "零票原因": zero_votes(row)})
            else:
                prefix = f'{row["seat"]} 号 · ' if row.get("seat") else ""
                st.text(prefix + str(row.get("text") or row.get("winner", "")))


def replay(room, token, observer):
    packet = room.replay(token, ss.browser, observer=observer)
    timeline = packet["timeline"]
    st.subheader("公开回放")
    if not timeline:
        st.caption("等待第一个公开事件。")
        return
    view = packet["view"]
    if st.checkbox("定位到历史事件"):
        position = st.number_input("公开事件序号", 1, len(timeline), 1)
        view = room.replay(token, ss.browser, timeline[position - 1]["cursor"], observer=observer)["view"]
    st.caption(f'{view["phase"]} · 共 {len(timeline)} 个公开位置')
    public_log(view)


def play(room, token):
    view = room.read(token, ss.browser)
    seat = view["viewer_seat"]
    if not view["started"]:
        st.success(f"已入座 · {seat} 号，等待房主开局")
        return
    st.subheader(f'{seat} 号 · {view["players"][str(seat)]["role"]}　 /　{view["phase"]}')
    if view["failed"]:
        st.error("服务异常，无法继续。请联系房主。")
    elif view["done"]:
        st.success(f'对局结束 · {view["winner"] or "已停止"}')
    elif view["paused"]:
        st.warning(f'已暂停 · {view["reason"]}')
    elif not view["action"]:
        st.caption("等待其他玩家行动，页面会自动更新。")
    if action := view.get("explode"):
        with st.form("explode_" + action["id"]):
            target = st.selectbox("带走目标", action["targets"], format_func=seat_name) if len(action["targets"]) > 1 else 0
            if st.form_submit_button("确认自爆", key="explode_send_" + action["id"]):
                room.explode(token, ss.browser, action["id"], target)
                st.rerun()
    if view["action"]:
        action_form(room, token, view["action"])
    if view["wolf_talk"] or view["war_board"]:
        with st.expander("狼队私密频道", expanded=True):
            for speaker, message in view["wolf_talk"]:
                st.text(f"{speaker} 号 · {message}")
            if view["war_board"]:
                st.text(view["war_board"]["note"])
    with st.expander("我的私密记录", expanded=bool(view["messages"] or view["lovers"])):
        if view["lovers"]:
            st.text("情侣 · " + " 与 ".join(seat_name(n) for n in view["lovers"]))
        for message in view["messages"]:
            st.text(message)
        if skills := view["skill_states"].get(str(seat)):
            st.json(skills)
    with st.expander("席位与公开状态", expanded=True):
        for number, player in view["players"].items():
            badge = "　警长" if view["sheriff"] == int(number) else ""
            st.text(f'{int(number):02}　{player["role"]}　{player["status"]}{badge}')
    if view["done"]:
        replay(room, token, False)
    else:
        public_log(view)


@st.fragment(run_every=1.5)
def connected():
    mode, room_id, token = ss.connection
    try:
        room = tables.room(room_id)
        if mode == "房主":
            manage(room, room_id, token)
        elif mode == "玩家":
            play(room, token)
        else:
            replay(room, token, True)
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

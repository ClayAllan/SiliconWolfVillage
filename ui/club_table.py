"""Mobile views of a single projected, in-person electronic table."""

from collections.abc import Mapping
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

import streamlit as st
import streamlit.components.v2 as components
from streamlit import runtime

from engine.club_boards import (
    DREAM_GHOST, MAGICIAN_WHITE, MECHANICAL, WHITE_DREAM, WHITE_GRAVE, WHITE_GUARD,
    board_name, rules_for,
)
from ui.club_rules import highlights as board_highlights
from service.club_preflight import TableLoginRequired, table_view
from service.club_table import demo_focus, table_action
from storage.club_store import ClubStoreError, MemoryStore
from ui.club_portraits import portrait_css
from ui.club_voice import public_cue, sound_bank
from ui.moon_cards import face_html, stylesheet


NEUTRAL_AVATAR_READER = 1
TRIAL_HAND_READER = 1
ASSETS = Path(__file__).with_name("club_table_widgets")


def _scope(*values):
    # Widget keys become DOM classes. Never expose a seat's authorization token.
    return sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def _widget(name):
    # Component registration belongs to the current Streamlit runtime.
    return _registered_widget(name, runtime.get_instance() if runtime.exists() else None)


@lru_cache(maxsize=2)
def _registered_widget(name, _runtime):
    script = (ASSETS / (name + ".js")).read_text(encoding="utf-8")
    if name == "hand":
        script += "\n" + (ASSETS / "avatars.js").read_text(encoding="utf-8")
    component = components.component(
        # A previous worker may still have the old widget definitions registered.
        {"hand": "club_v2_hand", "voice": "club_variant_voice"}[name],
        html='<div class="table-widget"></div>',
        css=(ASSETS / "widgets.css").read_text(encoding="utf-8")
        + (stylesheet() + _seats_css() if name == "hand" else (ASSETS / "voice.css").read_text(encoding="utf-8")),
        js=script,
    )
    # Both payloads are plain JSON. Bypass Streamlit's per-field dataframe
    # detection on every timer update, as in the offline judge bridge.
    def render(*, data, **kwargs):
        return component(data=json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(), **kwargs)

    return render


def render_preferences():
    """Store device settings exclusively in browser storage."""
    _widget("voice")(key="club_device_preferences", data={"preferences": True})


@lru_cache(maxsize=1)
def _seats_css():
    return portrait_css() + (ASSETS / "seats.css").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def table_style():
    return "<style>" + (ASSETS / "table.css").read_text(encoding="utf-8") + "</style>"


def _seat_rows(view, *, demo=False):
    """Public table markers only, identical for observers and players."""
    game = view["game"] or {}
    seats = []
    for n, name in enumerate(view["seats"], 1):
        status, cls = "", ""
        if not name:
            cls = "empty"
        elif view["stage"] == "seating":
            status = "已就绪" if n in view["ready"] else "待确认"
        elif view["stage"] == "cards":
            status = "已阅" if n in view["read"] else "待看牌"
        elif game:
            if n not in game["alive"]:
                status, cls = "已出局", "out"
            if n == game.get("speaker"):
                status, cls = "发言中", (cls + " speaking").strip()
            if n == game.get("sheriff"):
                status = "警长 " + status
        if n == view.get("seat"):
            cls += " mine"
        label = "发起人" if demo and name == "我" and n != view.get("seat") else name
        row = dict(n=n, name=label or "空位", status=status.strip(), style=cls.strip())
        avatar = view.get("avatars", {}).get(name)
        if name and avatar:
            row["avatar"] = avatar
        seats.append(row)
    return seats


def _stage(view, public):
    """Build the shared centre of the board exclusively from public state."""
    game = view.get("game") or {}
    auto = view["mode"] == "auto"
    stage = "paused" if view.get("paused") else view["stage"]
    badge = "公共主持屏" if public else "自动法官" if auto else "真人法官"
    size = len(view["seats"])
    if stage == "seating":
        title = f'{len(view["ready"])} / {size} 人就绪'
        prompt = "全员就绪后自动发牌"
    elif stage == "cards":
        title = f'{len(view["read"])} / {size} 人已看牌'
        prompt = "全员确认后自动入夜" if auto else "确认后请听法官口令"
    elif stage == "judge":
        title, prompt = "已发牌", "请听现场法官口令"
    elif stage == "playing":
        title, prompt = game["title"], game["prompt"]
        if game["phase"] == "closing":
            prompt = "请保持闭眼，等待下一条口令"
    elif stage == "paused":
        rest = view.get("break_state", {})
        title = "已暂停"
        prompt = {"closing": "请保持闭眼，放下手机", "resuming": "请全员闭眼，等待口令"}.get(
            rest.get("phase"), "时间已到，请等主持人确认" if rest.get("overdue") else "中场休息 · 等待继续")
    else:
        title = game["winner"] + "获胜" if game.get("winner") else "本局结束"
        badge = f"{size} 人 · {board_name(size, view.get('board'))}" + (f" · 第 {game['round']} 天" if game.get("round") else "")
        prompt = "战报已保存" if view.get("archived") else "等待保存战报"
    return dict(
        stage=stage, title=title, prompt=prompt, badge=badge,
        night=stage in ("cards", "judge", "paused") or bool(game.get("night")),
        phase=game.get("phase", stage) if stage == "playing" else stage,
        remaining=game.get("remaining") if stage == "playing" else None,
        records=game.get("public", []) if stage in ("playing", "ended") else [],
        speaker=game.get("speaker") if stage == "playing" else None,
        nextSpeaker=game.get("next_speaker") if stage == "playing" else None,
        progress=game.get("progress") if stage == "playing" else None,
        tally=game.get("tally") if stage in ("playing", "ended") else None,
    )


def _club_face(role, seat, board):
    """Keep the shared artwork and adapt only the local variants' hints."""
    card = face_html(role, seat)
    if role == "白狼王":
        return card.replace("白天自爆时可以带走一名玩家。", "竞选只能普通自爆。公布死讯后，可在讨论时自爆带走一人。")
    if role == "猎人" and board in (WHITE_GUARD, WHITE_GRAVE, WHITE_DREAM, MAGICIAN_WHITE, DREAM_GHOST):
        return card.replace("被刀或放逐可开枪，被毒时不能开枪。", "被刀、放逐或白狼王带走时，未终局可开枪。被毒或摄梦连带不能开枪。" if board in (WHITE_DREAM, DREAM_GHOST) else "被刀、放逐或白狼王带走时，未终局可开枪。被毒不能开枪。")
    return card


def _board_guide(view):
    """Public board overview for the in-table quick reference sheet."""
    size = len(view["seats"])
    board = view.get("board")
    rules = rules_for(size, board)
    counts = []
    for name in dict.fromkeys(rules.roles):
        n = rules.roles.count(name)
        counts.append(f"{name}×{n}" if n > 1 else name)
    return {
        "title": f"{size} 人 · {board_name(size, board)}",
        "roles": counts,
        "order": list(rules.night_order),
        "tags": board_highlights(size, board, view.get("election", size >= 10)),
    }


def _hand(view, key, submit, public, can_sit, demo):
    """One widget for the board. No private card or action on a public display."""
    stage = _stage(view, public)
    seat = None if public else view["seat"]
    role = view.get("role") if seat and stage["stage"] in ("playing", "cards", "judge") else None
    confirm = bool(role and stage["stage"] == "cards" and seat not in view["read"])
    game = view["game"] if role and stage["stage"] == "playing" else {}
    actions = game.get("actions", [])
    sitting = not public and can_sit and stage["stage"] == "seating"
    ready = sitting and seat in view["ready"]
    controller = not public and view["controller"] and stage["stage"] in ("playing", "paused", "judge")
    rest = view.get("break_state", {})
    sheets = {}
    if view.get("avatars") and not view.get("archived"):
        from ui.club_avatars import sheets as avatar_sheets
        sheets = avatar_sheets()
    preflight = not public and view["controller"] and stage["stage"] in ("seating", "cards")
    result = _widget("hand")(
        key=key + "_hand",
        data={
            **stage, "seat": seat, "scope": key, "demo": demo and not public,
            "face": _club_face(role, seat, view.get("board")) if role else "",
            "back": face_html("未知", seat) if role else "", "confirm": confirm,
            "playing": bool(game), "controller": controller, "public": public,
            "private": game.get("private", []), "actions": actions,
            "notes": game.get("notes", []), "marks": game.get("marks", {}),
            "result": game.get("result"), "roleInfo": game.get("role_info"),
            "rest": rest,
            **({"preflight": view["preflight"]} if preflight and "preflight" in view else {}),
            "seats": [] if view.get("archived") else _seat_rows(view, demo=demo),
            "sheets": sheets,
            "submitted": bool(game.get("submitted")), "canSit": sitting, "ready": ready,
            "swap": view.get("swap"), "confirmed": view["ready"],
            "automatic": view["mode"] == "auto", "board": view.get("board"),
            "boardGuide": _board_guide(view),
        },
        on_move_change=lambda: None, on_wake_change=_sync_hand,
    )
    move = result.move
    if public or move is None:
        return
    # Browser input is not an authorization boundary. Revalidate the latest
    # projection here and recheck permissions and the table token under lock.
    if isinstance(move, Mapping) and set(move) == {"action", "value"}:
        action, value = move["action"], move["value"]
        if controller and action in ("pause", "extend") and (
                value is None or type(value) is int and value in (1, 3, 5, 10)):
            submit(action, value)
            return
        if (sitting and not ready and view.get("swap") and action == "swap" and
                type(value) is int and 1 <= value <= len(view["seats"])):
            submit("swap", value)
            return
        if sitting and not ready and action == "seat" and type(value) is int and 1 <= value <= len(view["seats"]):
            if not view["seats"][value - 1]:
                submit("seat", value)
                return
        if value is None:
            if confirm and action == "read":
                submit("read")
                return
            if sitting and seat and action == ("unready" if ready else "ready"):
                submit(action)
                return
            if (controller and action in ("resume", "dismiss_pause")) or (
                    action == "request_pause" and rest.get("can_request")):
                submit(action)
                return
        for spec in actions:
            if spec["action"] != action:
                continue
            valid = value is None
            if spec["choices"]:
                valid = type(value) is int and any(value == c["value"] for c in spec["choices"])
            if valid:
                submit("game:" + action, value)
                return
    st.warning("操作已变化，请重新核对本轮提示。")


def _sync_hand():
    # Invalidate this tab's stale component key without storing any move.
    st.session_state.club_hand_sync = st.session_state.get("club_hand_sync", 0) + 1


def _sync_voice():
    st.session_state.club_voice_sync = st.session_state.get("club_voice_sync", 0) + 1


def _voice(view, eid, round_id, public, sample):
    # A simulated seat change must not remount the speaker. Real hands and
    # their actions still use the per-player, per-turn key below.
    key = "club_voice_" + _scope(eid, round_id, public, sample)
    if public or sample or view["controller"]:
        st.session_state.club_voice_display = key
    elif view["stage"] != "ended" or st.session_state.get("club_voice_display") != key:
        return
    # After another phone archives the round only the public winner remains.
    # Keep the previously mounted speaker through this last announcement.
    mechanical = view.get("board") == MECHANICAL
    _widget("voice")(
        key=key, on_sync_change=_sync_voice,
        data={**public_cue(view), **sound_bank(include_mechanical=mechanical), "mechanical": mechanical,
              "sync": st.session_state.get("club_voice_sync", 0)},
    )


def _pin_seat():
    ss = st.session_state
    if ss.get("club_pick_seat"):
        ss.club_trial_seat = ss.club_pick_seat
        ss.club_follow = False


def _demo_actor(club, eid, rid, players, practice=None):
    """Only the disposable example may move the viewer to another hand."""
    ss = st.session_state
    if practice:
        from service.club_practice import practice_step
        with st.container(horizontal=True, vertical_alignment="center", key="club_practice_bar"):
            st.caption(f"练习 · {practice}　01 号 · 其余自动")
            fast = st.toggle("快速体验", key="club_fast")
        practice_step(club, eid, rid, fast=fast)
        return players[0]
    labels = [f"{i:02} 号 · {p.name}" for i, p in enumerate(players, 1)]
    ss.setdefault("club_follow", True)
    with st.container(horizontal=True, vertical_alignment="center", key="club_follow_bar"):
        follow = st.toggle("自动跟随", key="club_follow")
        fast = st.toggle("快速体验", key="club_fast")
        actor = demo_focus(club, eid, rid, fast=fast)
        last = ss.get("club_demo_actor")
        current = players.index(last) if last in players else 0
        if follow:
            # A changing placeholder never sends a synthetic selection to
            # Streamlit. Only a real choice in this menu should pin the seat.
            selected = labels[actor - 1 if actor else current]
            st.selectbox("切换模拟视角", labels, index=None, key="club_pick_seat",
                         placeholder=selected, on_change=_pin_seat, label_visibility="collapsed")
        else:
            ss.setdefault("club_trial_seat", labels[current])
            selected = st.selectbox("切换模拟视角", labels, key="club_trial_seat",
                                    label_visibility="collapsed")
    # Keep the subsequent audio widget at the same position when pinning a seat.
    shortcut = st.empty()
    if not follow:
        def jump():
            if actor:
                ss.club_trial_seat = labels[actor - 1]
        shortcut.button("切到待操作座位", width="stretch", disabled=actor is None, on_click=jump)
    ss.club_demo_actor = players[labels.index(selected)]
    return ss.club_demo_actor


def render_table(club, who, eid, event, demo, public=False, *, archived=False):
    if archived:
        # Match the live fragment's container so the audio widget survives.
        # Result navigation belongs to the full page, with no table timer.
        with st.container():
            _table_contents(club, who, eid, event, demo, public, archived=True)
    else:
        _table_fragment(club, who, eid, event, demo, public)


@st.fragment(run_every=1.5)
def _table_fragment(club, who, eid, event, demo, public):
    """Poll the table in memory; the outer event page owns navigation and enrollment."""
    _table_contents(club, who, eid, event, demo, public, archived=False)


def _open_recap(eid, menu):
    ss = st.session_state
    ss.pop("club_result", None)
    ss.pop("club_hosting", None)
    ss.club_last_recap = eid
    ss[menu] = "复盘"


def _table_contents(club, who, eid, event, demo, public, archived):
    round_id = event["round_id"]
    sample = demo and type(club.store) is MemoryStore
    auto = event["mode"] == "auto"
    try:
        if sample and auto and not public:
            example = next((ex for ex in st.session_state.get("club_examples", {}).values()
                            if ex[0] is club and ex[2] == eid), None)
            # Keep the audio component in its existing slot for the victory cue.
            controls = st.empty()
            if not archived and example and example[0] is club and example[2] == eid:
                with controls.container():
                    who = _demo_actor(club, eid, round_id, example[1]["席位"], example[1].get("练习"))
        view = table_view(club, who, eid, round_id, public=public)
    except TableLoginRequired:
        st.warning("登录已失效。请退出并用原账号重新登录，再从约局进入本桌。")
        return
    except PermissionError:
        st.warning("当前账号无法查看本场，请返回约局并刷新。")
        return
    except (ValueError, ClubStoreError):
        st.warning("等待同步牌局。请保持页面打开，恢复后先核对座位和进度，再决定是否重试。")
        return
    stage, game = view["stage"], view.get("game")
    if stage == "ended" and view.get("archived") and not public:
        if not archived and st.session_state.get("club_hosting") == eid:
            # The archive reader only has a winner summary. Carry the last
            # public announcement and tally over the full navigation, never a hand.
            final = {k: game.get(k) for k in ("winner", "round", "prompt", "tally")}
            st.session_state.club_result = (eid, round_id, final)
            st.rerun()
        result = st.session_state.get("club_result")
        if archived and result and result[:2] == (eid, round_id) and result[2].get("winner") == game["winner"]:
            game.update(result[2])
    if stage in ("closed", "lost"):
        if stage == "lost":
            st.warning("云端已丢失本局，无法恢复底牌或行动。请返回约局，由主持人核对并确认作废重开。")
        else:
            st.info("本场已关闭或名单已变化，请返回约局刷新。")
        return

    room = "club_table_" + _scope(eid, round_id, who.name, public)
    key = room + "_" + _scope(stage, view.get("token"), (game or {}).get("turn"),
                            (game or {}).get("phase"), st.session_state.get("club_hand_sync", 0))
    status = st.empty()

    def submit(action, value=None):
        if public:
            return
        try:
            table_action(club, who, eid, round_id, view["token"], action, value)
            if action == "request_pause":
                st.toast("已匿名申请，请等主持人确认再休息。")
            if not sample and action.startswith("game:"):
                st.toast("已提交", icon="✅", duration="short")
            # This callback runs on a component interaction. Immediately
            # project the new phase instead of waiting for the next poll.
            st.rerun(scope="fragment")
        except (ValueError, PermissionError) as exc:
            status.warning("战报未保存，请稍后重试。" if action == "archive" else str(exc))
        except ClubStoreError:
            status.warning("操作结果未确认，请先核对最新进度，勿重复提交。")

    st.html(table_style())
    if stage == "judge" and not public and who.name == event["judge"]:
        st.info("全部玩家已确认身份。点击顶部的「刷新」进入法官台。")
        return
    _hand(view, key, submit, public, who.name in event["roster"], sample)
    if auto:
        _voice(view, eid, round_id, public, sample)
    if stage in ("seating", "cards") and not public:
        from ui.club_rules import opening_summary
        opening_summary(len(event["roster"]), event.get("board"), event.get("election", True))
    if stage == "ended" and not public:
        if view.get("archived"):
            menu = "club_menu" if who.name else "club_owner_menu"
            st.button("揭晓身份与战报", key=room + "_recap", type="primary", width="stretch",
                      on_click=_open_recap, args=(eid, menu))
        elif view.get("error"):
            st.warning("战报尚未归档，请核对网络后重试。")
            if st.button("重试保存战报", key=key + "_archive", width="stretch"):
                submit("archive")

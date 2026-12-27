"""Mobile views of a single projected, in-person electronic table."""

from collections.abc import Mapping
from functools import lru_cache
from hashlib import sha256
from html import escape
import json
from pathlib import Path

import streamlit as st
import streamlit.components.v2 as components

from service.club_table import table_action, table_view
from storage.club_store import ClubStoreError, MemoryStore
from ui.club_portraits import portrait_css
from ui.club_voice import public_cue, sound_bank
from ui.moon_cards import face_html, stylesheet


ASSETS = Path(__file__).with_name("club_table_widgets")


def _scope(*values):
    # Widget keys become DOM classes. Never expose a seat's authorization token.
    return sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


@lru_cache(maxsize=2)
def _widget(name):
    return components.component(
        "club_" + name,
        html='<div class="table-widget"></div>',
        css=(stylesheet() + _seats_css() if name == "hand" else "")
        + (ASSETS / "widgets.css").read_text(encoding="utf-8"),
        js=(ASSETS / (name + ".js")).read_text(encoding="utf-8"),
    )


@lru_cache(maxsize=1)
def _seats_css():
    return portrait_css() + (ASSETS / "seats.css").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _style():
    return "<style>" + _seats_css() + (ASSETS / "table.css").read_text(encoding="utf-8") + "</style>"


def _banner(title, prompt, *, night=False, remaining=None, badge="", minimum=False):
    clock = ""
    if remaining is not None:
        minutes, seconds = divmod(max(0, int(remaining)), 60)
        if not remaining:
            clock = '<small>等待操作</small>'
        else:
            label = '<small>最短等待 </small>' if minimum else ""
            clock = f'<time>{label}{minutes:02d}:{seconds:02d}</time>'
    st.html(
        f'<section class="ct-phase {"night" if night else ""}">'
        f'<div><small>{escape(badge)}</small>{clock}</div>'
        f'<b>{escape(title)}</b><p>{escape(prompt)}</p></section>'
    )


def _seat_rows(view):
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
            elif n == game.get("speaker"):
                status, cls = "发言中", "speaking"
            if n == game.get("sheriff"):
                status = "警长 " + status
        if n == view.get("seat"):
            cls += " mine"
        seats.append(dict(n=n, name=name or "空位", status=status.strip(), style=cls.strip()))
    return seats


def _seat_grid(view):
    seats = [
        f'<div class="ct-seat {s["style"]}"><div class="ct-avatar" data-n="{s["n"]}">'
        f'<small>{s["n"]}</small></div><b>{escape(s["name"])}</b>'
        f'<span>{escape(s["status"])}</span></div>'
        for s in _seat_rows(view)
    ]
    st.html('<div class="ct-seats">' + "".join(seats) + "</div>")


def _seating(view, key, submit, can_sit):
    seat = view["seat"]
    ready = seat in view["ready"]
    if not can_sit or ready:
        _seat_grid(view)
        if can_sit:
            st.caption(f"你在 {seat:02d} 号。发牌前可取消就绪，再选择其他空位。")
            if st.button("取消就绪", key=key + "_unready", width="stretch"):
                submit("unready")
        return

    with st.container(horizontal=True, gap="small", key="club_table_grid"):
        for number, name in enumerate(view["seats"], 1):
            label = f"{number:02d} 号"
            if name:
                label += " · " + ("我" if number == seat else name)
            if st.button(
                label, key=f"{key}_seat_{number}", width="stretch", disabled=bool(name),
                type="primary" if number == seat else "secondary",
            ):
                submit("seat", number)
    if seat:
        st.caption(f"已选 {seat:02d} 号。可直接点其他空位换座，确认前请核对桌上的号码。")
        if st.button("确认座位", key=key + "_ready", type="primary", width="stretch"):
            submit("ready")


def _hand(view, key, submit):
    """Public seats plus the current player's face, history and legal moves."""
    seat, game = view["seat"], view["game"] or {}
    if not seat or not view.get("role"):
        return
    confirm = view["stage"] == "cards" and seat not in view["read"]
    actions = game.get("actions", [])
    result = _widget("hand")(
        key=key + "_hand",
        data={
            "seat": seat, "scope": key, "face": face_html(view["role"], seat),
            "back": face_html("未知", seat), "confirm": confirm,
            "playing": view["stage"] == "playing", "night": bool(game.get("night")),
            "private": game.get("private", []), "actions": actions,
            "seats": _seat_rows(view) if view["stage"] == "playing" else [],
            "submitted": bool(game.get("submitted")),
        },
        on_move_change=lambda: None,
    )
    # Recheck the current projection before forwarding any untrusted component value.
    move = result.move
    if move is None:
        return
    if confirm and move == {"action": "read", "value": None}:
        submit("read")
        return
    # Streamlit wraps JSON objects in an AttributeDictionary.
    if isinstance(move, Mapping) and set(move) == {"action", "value"}:
        for spec in actions:
            if spec["action"] != move["action"]:
                continue
            value = move["value"]
            valid = value is None
            if spec["choices"]:
                valid = type(value) is int and any(value == c["value"] for c in spec["choices"])
            if valid:
                submit("game:" + spec["action"], value)
                return
    st.warning("操作已变化，请重新核对本轮提示。")


def _public_record(game):
    records = game.get("public", [])
    if records:
        with st.expander("公开记录"):
            st.html('<div class="c-steps">' + "".join(f"<div>{escape(t)}</div>" for t in records) + "</div>")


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
    _widget("voice")(
        key=key, on_sync_change=_sync_voice,
        data={**public_cue(view), **sound_bank(), "sync": st.session_state.get("club_voice_sync", 0)},
    )


@st.fragment(run_every=1.5)
def render_table(club, who, eid, event, demo, public=False):
    """Poll the table in memory; the outer event page owns navigation and enrollment."""
    round_id = event["round_id"]
    room = "club_table_" + _scope(eid, round_id, who.name, public)
    try:
        view = table_view(club, who, eid, round_id, public=public)
    except PermissionError:
        st.warning("当前账号无法查看本场，请返回约局并刷新。")
        return
    except (ValueError, ClubStoreError):
        st.warning("牌局暂时无法读取。请保持页面打开，或返回约局刷新。")
        return
    stage, game = view["stage"], view.get("game")
    if stage in ("closed", "lost"):
        if stage == "lost":
            st.warning("当前牌局已中断。请返回约局刷新，与组织者核对后再处理。")
        else:
            st.info("本场已关闭或名单已变化，请返回约局刷新。")
        return

    key = room + "_" + _scope(stage, view.get("token"), (game or {}).get("turn"))
    auto = event["mode"] == "auto"
    status = st.empty()

    def submit(action, value=None):
        if public:
            return
        try:
            table_action(club, who, eid, round_id, view["token"], action, value)
        except (ValueError, PermissionError) as exc:
            status.warning("战报未保存，请稍后重试。" if action == "archive" else str(exc))
        except ClubStoreError:
            status.warning("操作未确认，请先核对最新进度。")
        else:
            status.success("已提交")

    st.html(_style())
    badge = "公共主持屏" if public else ("自动法官" if auto else "真人法官")
    if auto:
        _voice(view, eid, round_id, public, demo and isinstance(club.store, MemoryStore))
    if view.get("paused"):
        _banner("已暂停", "请等待组织者恢复对局。", night=True, badge=badge)
    elif stage == "seating":
        _banner(
            f'{len(view["ready"])} / 12 人就绪',
            "请按现场座次入座，全部确认后自动发牌。", badge=badge,
        )
        _seating(view, key, submit, not public and who.name in event["roster"])
    elif stage == "cards":
        _banner(
            f'{len(view["read"])} / 12 人已看牌',
            "全员确认后自动入夜。" if auto else "确认后请听法官口令。",
            night=True, badge=badge,
        )
        if not public:
            _hand(view, key, submit)
        _seat_grid(view)
    elif stage == "judge":
        if not public and who.name == event["judge"]:
            st.info("全部玩家已确认身份。点击页面顶部的「刷新」进入法官台。")
        else:
            _banner("已发牌", "请听现场法官口令。", night=True, badge=badge)
            if not public:
                _hand(view, key, submit)
            _seat_grid(view)
    elif stage == "playing" and game:
        _banner(
            game["title"], game["prompt"], night=game["night"], remaining=game.get("remaining"),
            minimum=game["night"] or game["phase"] == "death",
            badge=badge if public or game.get("remaining") is None else "",
        )
        if not public:
            _hand(view, key, submit)
        if public or not (view["seat"] and view.get("role")):
            _seat_grid(view)
    elif stage == "ended":
        winner = (game or {}).get("winner")
        _banner(
            winner + "获胜" if winner else "本局结束",
            "已归档，回到「复盘」查看完整记录。" if view.get("archived") else "正在等待保存战报。",
            badge=badge + "　·　终局",
        )
        if not view.get("archived") and not public and view.get("error"):
            st.warning("战报尚未归档，请核对网络后重试。")
            if st.button("重试保存战报", key=key + "_archive", width="stretch"):
                submit("archive")

    if not public and auto and view["controller"] and stage == "playing":
        paused = view["paused"]
        if st.button("继续对局" if paused else "暂停对局", key=key + "_pause", width="stretch"):
            submit("resume" if paused else "pause")
    if game and stage in ("playing", "ended") and not view["paused"]:
        if stage == "ended" and not view.get("archived"):
            _seat_grid(view)
        _public_record(game)

"""Mobile gathering views. All decisions are rechecked in the club service."""

from hashlib import sha256
from html import escape
import json
import secrets

import streamlit as st

from service.club_reports import statistics
from service.club_series import reseat
from ui import club_personal as personal


def gathering(data, gid):
    return next((g for g in data.get("gatherings", {}).values() if gid in g["games"]), None)


def number(data, gid):
    series = gathering(data, gid)
    return series["games"].index(gid) + 1 if series else 1


def breaks(data):
    """Game picker should include one entry for each open gathering between games."""
    if not data.get("multi"):
        return set()
    return {
        g["games"][-1] for g in data["gatherings"].values()
        if not g["closed"] and g["games"][-1] in data["reports"]
    }


def _key(gid, snapshot):
    return gid + "_" + sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def _line(label, text):
    return f'<div class="c-line"><b>{escape(label)}</b>{escape(text)}</div>'


def _notice(text):
    st.session_state.club_notice = text
    st.rerun()


def _switch_game(gid, old):
    ss = st.session_state
    for key in ("club_hosting", "club_result", "club_demo_actor", "club_follow", "club_fast",
                "club_trial_seat", "club_pick_seat"):
        ss.pop(key, None)
    ss.club_last_meet = gid
    ss.club_last_recap = old
    if mode := ss.get("club_active_example"):
        club, people, _ = ss.club_examples[mode]
        people.pop("练习", None)
        people["续局"] = True
        ss.club_examples[mode] = (club, people, gid)


def intentions(club, who, data, gid, *, playing=False):
    series = gathering(data, gid)
    if not (data.get("multi") and series and who.name and not series["closed"]
            and series["games"][-1] == gid):
        return
    e = data["events"][gid]
    continuing = (who.name in e["roster"] or who.name in e["queue"] or
                  who.name == e["judge"] or who.name in series.get("bench", []))
    current = ("提前离场" if who.name in series["away"] else
               "本局休息" if who.name in series["resting"] else
               "申请加入" if who.name in series["waiting"] else
               "继续参加" if continuing else None)
    key = "club_intent_" + _key(gid, [series, who.name])
    with st.expander("下一局安排", expanded=not playing):
        st.caption("只影响下一局的名单，不改变本局座次或战绩。")
        choices = ["继续参加" if continuing else "申请加入", "本局休息", "提前离场"]
        current_label = "休息一局" if current == "本局休息" else current
        if current_label:
            st.html(_line("我的选择", current_label))
        with st.container(horizontal=True):
            for choice in choices:
                label = "休息一局" if choice == "本局休息" else choice
                if st.button(label, key=key + choice, disabled=choice == current, width="stretch"):
                    club.participate(who, gid, choice, previous=series)
                    _notice("已更新下一局安排。")


def _open_recap(gid, who):
    ss = st.session_state
    ss.pop("club_result", None)
    ss.pop("club_hosting", None)
    ss.club_last_recap = gid
    ss.pop("club_mine_only", None)
    ss["club_menu" if who.name else "club_owner_menu"] = "复盘"


def break_panel(club, who, data, gid, *, result=False):
    series = gathering(data, gid)
    if not series or gid not in breaks(data):
        return
    event = data["events"][gid]
    key = "club_break_" + _key(gid, series)
    games = len(series["games"])
    if not result:
        st.html(
            f'<div class="c-meet"><div><small>局间休息 · 第 {games} 局已归档</small>'
            f'<small>{escape(event["when"])}</small></div>'
            f'<b>{escape(data["reports"][gid]["winner"])}获胜</b>'
            f'<span>{escape(event["place"])} · {escape(data["reports"][gid]["board"])}</span></div>'
        )
        st.button("查看本局战报", on_click=_open_recap, args=(gid, who), key=key + "_recap", width="stretch")
    summary(data, series)
    intentions(club, who, data, gid)
    if data["can_organize"] or gid in data["created_events"]:
        changes = [("休息", "resting"), ("离场", "away"), ("申请加入", "waiting")]
        lines = "".join(personal.member_line(data, label, series[field]) for label, field in changes)
        if lines:
            st.html(lines)
        if st.button("再来一局", key=key + "_next", type="primary", width="stretch"):
            new = club.next_game(who, gid, previous=series)
            _switch_game(new, gid)
            _notice(f"正在筹备第 {games + 1} 局，锁定前可调整人员、座次和板子。")
        end_button(club, who, gid, series, event)
    else:
        st.caption("等待组织者筹备下一局，刷新可查看进度。")


def end_button(club, who, gid, series, event):
    key = "club_end_" + _key(gid, [series, event])
    with st.expander("结束本次活动"):
        if event["status"] == "报名中":
            st.caption("将取消正在筹备的这一局。")
        st.caption("保留本晚全部已归档战报和战绩。结束后不能继续加局。")
        if st.button("确认结束活动", key=key, width="stretch"):
            club.end_gathering(who, gid, previous=series, event_snapshot=event)
            st.session_state.pop("club_result", None)
            st.session_state.pop("club_hosting", None)
            _notice("活动已结束，可在「复盘」回看本晚全部对局。")


def seats_for(event, size):
    """Keep in-range seats first, then fill from displaced and available players."""
    seats = reseat(event.get("proposed", []), size, event["queue"] + event["maybe"])
    extras = iter(name for name in event["queue"] if name not in seats)
    return [name or next(extras, None) for name in seats]


def seating_editor(club, who, gid, event, data):
    size = event.get("size", 12)
    seats = seats_for(event, size)
    pool = event["queue"] + event["maybe"]
    key = "club_plan_" + _key(gid, [event, personal.scope(data, pool)])
    with st.expander("安排座次"):
        st.caption("空位按报名顺序补齐。电子牌每局都需本人重新准备。")
        if not pool:
            st.caption("还没有玩家报名。")
            return
        with st.form(key + "_seating"):
            edited = []
            by_label = {personal.label(data, n): n for n in pool}
            options = [None, *by_label]
            # Row-major DOM order also keeps narrow screens and keyboard navigation in seat order.
            with st.container(key="club_seat_grid"):
                for start in range(0, size, 2):
                    columns = st.columns(2)
                    for index in range(start, min(start + 2, size)):
                        seat = index + 1
                        with columns[index - start]:
                            default = personal.label(data, seats[index]) if seats[index] else None
                            display = st.selectbox(
                                f"{seat:02} 号", options, index=options.index(default),
                                format_func=lambda item: item or "空位", key=f"{key}_{seat}",
                            )
                            edited.append(by_label.get(display))
            if st.form_submit_button("保存座次", width="stretch"):
                club.arrange(who, gid, edited, previous=event)
                _notice("已保存本局建议座次。")
        if st.button("随机排座", key=key + "_shuffle", width="stretch"):
            secrets.SystemRandom().shuffle(seats)
            club.arrange(who, gid, seats, previous=event)
            _notice("已随机排列本局座位。")


def summary(data, series):
    reports = [data["reports"][gid] for gid in series["games"] if gid in data["reports"]]
    if not reports:
        return
    ids = data.get("ids")
    logins = {mid: login for login, mid in (ids or {}).items()}
    score = statistics(reports, ids=ids)
    wins, players = score["wins"], score["players"]
    st.html(f'<div class="c-meta"><b>本晚 {len(reports)} 局 · {len(players)} 人</b>'
            f'<span>好人 {wins["好人"]} 胜 · 狼人 {wins["狼人"]} 胜</span></div>')
    with st.expander("本晚战绩"):
        rows = ""
        named = [(logins[key] if ids else key, p) for key, p in players.items()]
        for name, p in sorted(named, key=lambda item: (-item[1]["games"], personal.label(data, item[0]))):
            photo = personal.face(data.get("cards", {}).get(name), 24)
            rows += (f'<tr><td>{photo}{escape(personal.label(data, name))}</td>'
                     f'<td>{p["games"]}</td><td>{p["wins"]}</td>'
                     f'<td>{p["losses"]}</td><td>{p["judged"]}</td></tr>')
        st.html('<table class="c-table"><thead><tr><th>成员</th><th>参局</th><th>胜</th><th>负</th>'
                f'<th>法官</th></tr></thead><tbody>{rows}</tbody></table>')


def select_game(data, mine=None):
    """Choose an evening first. Entering via a result always focuses that exact game."""
    ss = st.session_state
    groups = {
        key: [gid for gid in series["games"] if gid in data["reports"] and (mine is None or gid in mine)]
        for key, series in data["gatherings"].items()
    }
    roots = sorted((k for k, games in groups.items() if games),
                   key=lambda key: data["events"][key]["when"], reverse=True)
    if not roots:
        return None
    last = ss.get("club_last_recap")
    selected = next((key for key in roots if last in groups[key]), roots[0])
    if len(roots) > 1:
        labels = {key: "{when} · {place}".format(**data["events"][key]) + f" · {len(groups[key])} 局"
                  for key in roots}
        selected = st.selectbox("选择活动", roots, index=roots.index(selected), format_func=labels.__getitem__,
                                key=_key("club_evening", list(labels.items())))
    summary(data, data["gatherings"][selected])
    games = groups[selected]
    gid = last if last in games else games[-1]
    if len(games) > 1:
        labels = {g: f'第 {number(data, g)} 局 · {len(data["reports"][g]["players"])} 人'
                     f' · {data["reports"][g]["board"]} · {data["reports"][g]["winner"]}胜'
                  for g in games}
        gid = st.selectbox("选择对局", games, index=games.index(gid), format_func=labels.__getitem__,
                           key=_key("club_games", games))
    ss.club_last_recap = gid
    return gid

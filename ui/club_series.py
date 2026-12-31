"""Mobile gathering views. All decisions are rechecked in the club service."""

from hashlib import sha256
from html import escape
import json
import re

import streamlit as st

from service.club_reports import statistics
from ui import club_personal as personal

_DAY_PREFIX = re.compile(r"^第\s*(\d+)\s*(夜|天)\s*[·・]\s*(.+)$")
_VOTE_LINE = re.compile(r"投票|计票|票型|弃票|放逐|平票|复投|改票|归票|建议放逐")
_PK_LINE = re.compile(r"\bPK\b|平票|复投", re.IGNORECASE)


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


def parse_timeline(timeline: list[str] | None) -> dict:
    """Group recorded timeline lines by day and index recorded votes/PK without inventing data."""
    entries = list(timeline or [])
    by_day: dict[int, dict] = {}
    day_order: list[int] = []
    unscoped: list[str] = []
    votes: list[str] = []
    pks: list[str] = []
    for item in entries:
        is_vote = bool(_VOTE_LINE.search(item))
        is_pk = bool(_PK_LINE.search(item))
        if is_vote:
            votes.append(item)
        if is_pk:
            pks.append(item)
        match = _DAY_PREFIX.match(item)
        if match:
            day = int(match.group(1))
            bucket = by_day.get(day)
            if bucket is None:
                bucket = {"day": day, "entries": [], "votes": [], "pks": []}
                by_day[day] = bucket
                day_order.append(day)
            bucket["entries"].append(item)
            if is_vote:
                bucket["votes"].append(item)
            if is_pk:
                bucket["pks"].append(item)
        else:
            unscoped.append(item)
    return {
        "days": [by_day[day] for day in day_order],
        "unscoped": unscoped,
        "votes": votes,
        "pks": pks,
    }


def evening_overview(data: dict, series: dict, *, mine=None, loaded_reports=None) -> list[dict]:
    """Build per-game overview rows for an evening strictly from archived reports.

    V2 compact projections (``service/club_codec.py::_project``) intentionally omit
    timelines (``[]``) to avoid extra storage reads. Distinguish unloaded projections
    from genuinely empty loaded reports instead of mislabeling them as result-only.
    """
    loaded = loaded_reports or {}
    v2 = "gatherings" in data
    rows = []
    for index, gid in enumerate(series["games"], 1):
        if gid not in data["reports"] or (mine is not None and gid not in mine):
            continue
        has_full = gid in loaded
        report = loaded[gid] if has_full else data["reports"][gid]
        timeline = report.get("timeline") or []
        timeline_loaded = has_full or (not v2) or bool(timeline)
        if not timeline_loaded:
            rows.append({
                "gid": gid,
                "number": index,
                "size": len(report["players"]),
                "board": report["board"],
                "winner": report["winner"],
                "judge": report.get("judge") or "自动法官",
                "timeline_loaded": False,
                "entry_count": None,
                "day_count": None,
                "vote_count": None,
                "pk_count": None,
                "note": "选中本局后读取详情",
            })
            continue
        parsed = parse_timeline(timeline)
        parts = []
        if parsed["days"]:
            parts.append(f"{len(parsed['days'])} 天")
        if parsed["votes"]:
            parts.append(f"{len(parsed['votes'])} 条投票")
        if parsed["pks"]:
            parts.append(f"{len(parsed['pks'])} 条 PK")
        if parts:
            note = " · ".join(parts)
        elif timeline:
            note = f"{len(timeline)} 条简记，无票型/PK"
        else:
            note = "仅记录终局结果"
        rows.append({
            "gid": gid,
            "number": index,
            "size": len(report["players"]),
            "board": report["board"],
            "winner": report["winner"],
            "judge": report.get("judge") or "自动法官",
            "timeline_loaded": True,
            "entry_count": len(timeline),
            "day_count": len(parsed["days"]),
            "vote_count": len(parsed["votes"]),
            "pk_count": len(parsed["pks"]),
            "note": note,
        })
    return rows


def _steps_html(items: list[str]) -> str:
    return '<div class="c-steps">' + "".join(f"<div>{escape(item)}</div>" for item in items) + "</div>"


def render_timeline(timeline: list[str] | None, *, scope: str = "report") -> None:
    """Render recorded game timeline with collapsible days and vote/PK quick filters."""
    entries = list(timeline or [])
    if not entries:
        st.caption("本局战报仅记录终局结果，未记录过程、投票或 PK。")
        return
    parsed = parse_timeline(entries)
    days = parsed["days"]
    votes = parsed["votes"]
    pks = parsed["pks"]
    default_mode = "按天折叠" if days else "全部记录"
    modes = [default_mode]
    if votes:
        modes.append(f"仅看投票（{len(votes)}）")
    if pks:
        modes.append(f"仅看 PK（{len(pks)}）")
    if len(modes) > 1:
        mode = st.radio(
            "复盘定位",
            modes,
            horizontal=True,
            key="club_recap_jump_" + _key(scope, [len(entries), len(votes), len(pks)]),
        )
    else:
        mode = default_mode
        st.caption("本局战报未记录投票或 PK 细节，以下仅展示已保存记录。")
    if mode.startswith("仅看投票"):
        st.html(_steps_html(votes))
        return
    if mode.startswith("仅看 PK"):
        st.html(_steps_html(pks))
        return
    if days:
        for index, bucket in enumerate(days):
            tags = [f"第 {bucket['day']} 天", f"{len(bucket['entries'])} 条"]
            if bucket["votes"]:
                tags.append(f"投票 {len(bucket['votes'])}")
            if bucket["pks"]:
                tags.append(f"PK {len(bucket['pks'])}")
            with st.expander(" · ".join(tags), expanded=index == len(days) - 1):
                st.html(_steps_html(bucket["entries"]))
    if parsed["unscoped"]:
        st.html(_steps_html(parsed["unscoped"]))


def summary(data, series, *, mine=None):
    reports = [data["reports"][gid] for gid in series["games"]
               if gid in data["reports"] and (mine is None or gid in mine)]
    if not reports:
        return
    ids = data.get("ids")
    logins = {mid: login for login, mid in (ids or {}).items()}
    score = statistics(reports, ids=ids)
    wins, players = score["wins"], score["players"]
    st.html(f'<div class="c-meta"><b>本晚 {len(reports)} 局 · {len(players)} 人</b>'
            f'<span>好人 {wins["好人"]} 胜 · 狼人 {wins["狼人"]} 胜</span></div>')
    overview = evening_overview(data, series, mine=mine)
    if overview:
        with st.expander("整晚对局概览"):
            overview_rows = "".join(
                f'<tr><td>第 {row["number"]} 局</td>'
                f'<td>{row["size"]} 人 · {escape(row["board"])}</td>'
                f'<td>{escape(row["winner"])}胜</td>'
                f'<td>{escape(row["note"])}</td></tr>'
                for row in overview
            )
            st.html('<table class="c-table"><thead><tr><th>局次</th><th>板子</th><th>胜方</th>'
                    f'<th>记录</th></tr></thead><tbody>{overview_rows}</tbody></table>')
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
    summary(data, data["gatherings"][selected], mine=mine)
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

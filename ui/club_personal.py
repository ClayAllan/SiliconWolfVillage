"""Personal club views. Keep authentication names and member IDs server-side."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import secrets
import time

import streamlit as st
import streamlit.components.v2 as components

from engine.club_boards import WOLF_ROLES
from service.club_reports import statistics
from ui.club_avatars import CATALOG, _url as _asset_url, avatar_html, sheets

NEUTRAL_AVATAR_WRITER = 1
_WIDGETS = Path(__file__).with_name("club_profile_widgets")


def label(data, login):
    # Only genuine pre-profile views may fall back to an account spelling.
    if "cards" not in data:
        return login
    return data["cards"][login]["nickname"]


def face(card, size=32):
    return avatar_html(card["avatar_id"], size=size) if card and card.get("avatar_id") else ""


def recent_badge(card):
    return '<em>近期改名</em>' if card and card.get("recent") else ""


def member_line(data, title, logins):
    if not logins:
        return ""
    cards = data.get("cards", {})
    tags = "".join(f'<span>{face(cards.get(n), 24)}{escape(label(data, n))}{recent_badge(cards.get(n))}</span>'
                   for n in logins)
    return f'<div class="c-line c-people"><b>{escape(title)}</b>{tags}</div>'


def scope(data, names):
    """Invalidate stale selections on renames, including name reuse by a new member."""
    salt = st.session_state.setdefault("club_selection_salt", secrets.token_hex(16))
    rows = [(data.get("ids", {}).get(n, n), data.get("profile_revisions", {}).get(n, 0),
             label(data, n)) for n in names if n]
    return sha256(json.dumps([salt, rows]).encode()).hexdigest()


def choose_member(data, prompt, options, key, placeholder, initial=None):
    # Streamlit selectboxes receive only display values. A stale option cannot
    # acquire a new target by reusing an old nickname.
    by_label = {label(data, n): n for n in options}
    if len(by_label) != len(options):
        raise ValueError("名单有重复昵称，请联系群主核对。")
    names = sorted(by_label)
    key = key + "_" + scope(data, options) if data.get("ids") else key
    selected = st.selectbox(prompt, names,
                            index=names.index(label(data, initial)) if initial in options else None,
                            placeholder=placeholder, key=key)
    return by_label.get(selected)


def personal_games(data, login):
    """Return newest archived games as a player or a judge, without loading timelines."""
    by_game = {gid: i for group in data.get("gatherings", {}).values()
               for i, gid in enumerate(group["games"], 1)}
    rows = []
    for gid, report in data["reports"].items():
        role = next((p["role"] for p in report["players"] if p["name"] == login), None)
        if role is None and report["judge"] != login:
            continue
        side = "狼人" if role in WOLF_ROLES else "好人"
        outcome = ("胜" if side == report["winner"] else "负") if role else "主持"
        rows.append((data["events"][gid]["when"], by_game.get(gid, 1), gid,
                     report["board"], role or "法官", outcome))
    return sorted(rows, reverse=True)


def _jump(page, gid=None):
    ss = st.session_state
    ss.club_menu = page
    if page == "复盘":
        ss.club_mine_only = True
        ss.club_last_recap = gid
    elif page == "战绩":
        ss.club_focus_self = True
        ss.pop("club_year", None)
        ss.pop("club_preset", None)
    elif page == "约局" and gid:
        ss.club_last_meet = gid


def _score(data, who):
    ids = data.get("ids")
    stats = statistics(list(data["reports"].values()), gatherings=data.get("gatherings"), ids=ids)
    return stats["players"].get(ids[who.name] if ids else who.name)


def _metrics(player):
    def rate(row):
        if not row["games"]:
            return "—", "暂无对局"
        return f'{row["win_rate"]:.1f}%', f'{row["wins"]} 胜 / {row["games"]} 局'

    values = [
        ("参加活动", str(player.get("activities", player["games"] + player["judged"])), "次"),
        ("参赛局数", str(player["games"]), "局"),
        ("总胜率", *rate(player)),
        ("好人胜率", *rate(player["sides"]["好人"])),
        ("狼人胜率", *rate(player["sides"]["狼人"])),
        ("主持次数", str(player["judged"]), "次"),
    ]
    return '<div class="c-metrics">' + "".join(
        f'<div><span>{title}</span><b>{value}</b><small>{note}</small></div>'
        for title, value, note in values
    ) + "</div>"


def _portrait_url(avatar_id):
    """Use the same public media registration path as the staged reader."""
    path = "large/" + avatar_id + ".webp" if avatar_id in CATALOG else "club_neutral.svg"
    return _asset_url(path)


def overview(data, who):
    card = data.get("cards", {}).get(who.name)
    role = "活动代管员" if data["can_organize"] else "普通成员"
    features = data.get("features", ())
    if "avatars" in features and card:
        # Use a native button for both the image and its label. No fragment
        # navigation, URL parameter or login identifier is needed.
        hero = components.component(
            "club_profile_portrait", isolate_styles=False,
            html=('<section class="c-profile"><button type="button" aria-label="换头像">'
                  '<span class="c-avatar" role="img"></span><span>换头像</span></button>'
                  '<div><small>我的账号</small><h2></h2><span></span></div></section>'),
            js=(_WIDGETS / "portrait.js").read_text(encoding="utf-8"),
        )
        image = card["avatar_id"]
        hero(key="club_change_photo", on_open_change=lambda: open_panel("avatar"),
             data=dict(nickname=card["nickname"], role=role, image=_portrait_url(image),
                       label=CATALOG.get(image, "默认头像")))
    else:
        st.html(f'<section class="c-profile">{face(card, 80)}<div><small>我的账号</small>'
                f'<h2>{escape(label(data, who.name))}</h2><span>{role}</span></div></section>')
    if "profiles" in features and not st.session_state.get("club_active_example"):
        st.button("编辑资料", key="club_open_edit", width="stretch", on_click=open_panel, args=("edit",))
    player = _score(data, who)
    if not player:
        st.info("欢迎来到硅基狼村。参加或主持一场对局，归档后就能在这里看到战绩。")
        st.button("去看看约局", on_click=_jump, args=("约局",), width="stretch")
        return
    st.html('<div class="c-meta"><b>我的战绩</b><span>全部年份</span></div>' + _metrics(player))
    if player["titles"]:
        st.html('<div class="c-note">' + "　·　".join(escape(t) for t in player["titles"]) + '</div>')
    if not player["games"]:
        st.caption("暂时只有主持记录。法官不计入参赛局数和胜率。")
    st.button("我的详细战绩", on_click=_jump, args=("战绩",), width="stretch")
    st.html('<div class="c-meta"><b>最近对局</b><span>含主持记录</span></div>')
    for when, number, gid, board, role, result in personal_games(data, who.name)[:3]:
        st.button(f'{when[5:10]} · 第 {number} 局 · {board} · {role} · {result}',
                  on_click=_jump, args=("复盘", gid), key="club_recent_" + gid, width="stretch")
    st.button("我的历史对局", on_click=_jump, args=("复盘",), width="stretch")


def open_panel(name=None):
    st.session_state.club_personal_panel = name


def _date(epoch):
    return datetime.fromtimestamp(epoch, timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def _cooldown(profile):
    ready = profile["next_change_at"]
    wait = ready - int(time.time())
    if wait > 0:
        minutes = (wait + 59) // 60
        st.caption(f"下次可修改昵称　{_date(ready)}（北京时间）\n\n"
                   f"还需 {minutes // 1440} 天 {minutes // 60 % 24} 小时 {minutes % 60} 分钟")
    else:
        st.caption("每 7 天可修改一次昵称。当前没有改名冷却。")
    return wait > 0


def _history(profile):
    with st.expander("近 90 天昵称管理记录"):
        if not profile["history"]:
            st.caption("暂时没有记录。")
        for row in sorted(profile["history"], key=lambda r: r["at"], reverse=True):
            action = {"reset": "群主重置冷却", "rename": "本人改名", "moderate": "群主调整昵称"}[row["action"]]
            st.text(f'{_date(row["at"])} · {action}')
            if row.get("old") != row.get("new"):
                st.text(f'{row["old"]} → {row["new"]}')
            if row.get("reason"):
                st.text("原因　" + row["reason"])


def _notice(message):
    open_panel()
    st.session_state.club_notice = message
    st.rerun()


def _avatars(club, who, profile, member_scope):
    picker = components.component(
        "club_neutral_picker", html='<section class="ca-picker"></section>',
        css=(_WIDGETS / "avatar.css").read_text(encoding="utf-8"),
        js=(_WIDGETS / "avatar.js").read_text(encoding="utf-8"),
    )
    revision = profile["profile_revision"]
    current = profile["avatar_id"] if profile["avatar_id"] in CATALOG else ""
    payload = dict(current=current, catalog=CATALOG, sheets=sheets(), defaultId=profile["default_avatar_id"])
    with st.form(f"club_avatar_form_{member_scope}_{revision}", border=False, enter_to_submit=False):
        value = picker(key=f"club_avatar_{member_scope}_{revision}", data=json.dumps(payload, ensure_ascii=False).encode(),
                       default={"selection": current}, on_selection_change=lambda: None)
        if st.form_submit_button("保存头像", type="primary", disabled=profile["locked"], width="stretch"):
            if type(value.selection) is not str or (value.selection and value.selection not in CATALOG):
                raise ValueError("头像选择无效，请重新选择。")
            club.edit_profile(who, revision=revision, avatar_id=value.selection,
                              operation_id=secrets.token_hex(16))
            _notice("头像已保存。")


def edit(club, who, data, demo):
    avatar = st.session_state.get("club_personal_panel") == "avatar" and "avatars" in data["features"]
    with st.container(horizontal=True, vertical_alignment="center", key="club_profile_heading"):
        st.subheader("换头像" if avatar else "修改昵称")
        st.button("返回个人中心", key="club_back_to_me", on_click=open_panel, type="tertiary")
    profile = club.profile(who)
    member_scope = scope(data, [who.name])
    if profile["locked"]:
        st.info("你是进行中对局的玩家或法官。所有相关对局归档或重新开放报名后可以修改资料。")
        for gid, event in data["events"].items():
            if event["status"] == "进行中" and (who.name == event["judge"] or who.name in event["roster"]):
                st.text(event["place"])
                st.button(f'返回约局 · {event["when"]}', key="club_locked_" + gid,
                          on_click=_jump, args=("约局", gid), width="stretch")
    if avatar:
        _avatars(club, who, profile, member_scope)
        if demo:
            st.caption("仅更改当前示例中的头像，退出体验后清除。")
        return
    if not demo and "profiles" in data["features"]:
        cooling = _cooldown(profile)
        st.caption("昵称对群友可见，修改后 7 天内显示「近期改名」。登录账号保持不变。")
        st.caption("请避免使用容易混淆的字符，如字母 O 和数字 0、大写 I 和小写 l。")
        revision = profile["profile_revision"]
        with st.form(f"club_rename_{member_scope}_{revision}", clear_on_submit=True):
            name = st.text_input("展示昵称", value=profile["nickname"], max_chars=16,
                                 help="1–16 个汉字、英文字母、数字、下划线或短横线，不能全是分隔符。")
            password = st.text_input("当前密码或原个人凭证", type="password", max_chars=160,
                                     autocomplete="current-password")
            if st.form_submit_button("保存昵称", width="stretch", disabled=cooling or profile["locked"]):
                club.edit_profile(who, revision=revision, nickname=name, password=password,
                                  operation_id=secrets.token_hex(16))
                _notice("昵称已确认。下次仍使用原登录账号和密码。")


def account(club, who, data, change_password):
    with st.expander("账号与安全"):
        if st.toggle("查看固定登录账号", key="club_show_login"):
            st.code(who.name, language=None)
        st.caption("改名后仍使用原登录账号。忘记账号或密码时，请联系群主核实身份。")
        if data.get("ids") and ("profiles" in data.get("features", ()) or
                                data.get("profile_revisions", {}).get(who.name)):
            if st.toggle("查看改名时间和记录", key="club_show_history"):
                profile = club.profile(who)
                _cooldown(profile)
                _history(profile)
        change_password(club, who)


def moderation(club, who, data):
    if "admin" not in data.get("features", ()):
        return
    with st.expander("昵称管理"):
        name = choose_member(data, "选择需要处理的成员", data["members"], "club_moderate", "按展示昵称查找")
        if not name:
            return
        profile = club.profile(who, name)
        revision = profile["profile_revision"]
        title = profile["nickname"]
        st.html(member_line(data, "当前成员", [name]))
        _cooldown(profile)
        _history(profile)
        if profile["locked"]:
            st.info("该成员在未归档的对局中，请完成本局后处理。")
            return
        op = st.radio("管理操作", ["处理违规昵称", "重置改名冷却"], horizontal=True,
                      key="club_moderate_op_" + scope(data, [name]))
        reset = op == "重置改名冷却"
        with st.form(f"club_manage_nick_{scope(data, [name])}_{revision}_{reset}", clear_on_submit=True):
            nickname = None if reset else st.text_input("替换为", max_chars=16)
            reason = st.text_input("处理原因", max_chars=80, help="成员本人可查看，勿填写私人信息。")
            confirm = st.checkbox(f"已核对成员「{title}」，确认{op}")
            if st.form_submit_button("确认处理", width="stretch"):
                if not confirm:
                    raise ValueError("请勾选确认并核对当前成员。")
                club.moderate_profile(who, name, revision=revision, reason=reason, nickname=nickname, reset=reset,
                                      operation_id=secrets.token_hex(16))
                _notice("昵称管理操作已完成。")

"""Group-only club entry, isolated from AI play, remote rooms and online saves."""

from datetime import datetime, timedelta, timezone, time
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import secrets

import streamlit as st

from service.club import BOARD, SIGNUPS, Club, Identity, empty_club, rotation, signup_status
from service.club_reports import battle_text, parse_report, statistics, validate_report
from storage.club_store import ClubStoreError, GitHubStore, MemoryStore
from ui import moonlight, ui_design
from ui.club_component import judge_html, judge_widget

CLUB_URL = "https://siliconwolfvillage.streamlit.app/?play=club"
CST = timezone(timedelta(hours=8))


def _next_day():
    today = datetime.now(CST).date()
    return today + timedelta(days=(5 - today.weekday()) % 7 or 7)


def _demo():
    """One disposable club per Streamlit session, isolated even from other demos."""
    owner = Identity("", secrets.token_urlsafe(32))
    names = "青禾 南风 栗子 小满 墨墨 年糕 松子 阿七 橘子 初九 小舟 阿白 阿岚 我".split()
    people = [Identity(n, secrets.token_urlsafe(32)) for n in names]
    seed = empty_club()
    seed["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in people}
    club = Club(MemoryStore(seed), secrets.token_urlsafe(32), owner.key)
    eid = club.create(owner, f"{_next_day()} 18:30", "青松桌游社 · 二号厅")
    for p in people[:12]:
        club.signup(p, eid, "确定参加")
    club.signup(people[12], eid, "担任法官")
    earlier = club.create(owner, f"{_next_day()-timedelta(days=7)} 18:30", "青松桌游社")
    for p in people[1:13]:
        club.signup(p, earlier, "确定参加")
    club.signup(people[0], earlier, "担任法官")
    club.start(people[0], earlier, names[1:13])
    roles = "狼人 女巫 预言家 平民 守卫 狼人 平民 猎人 狼人 平民 狼人 平民".split()
    club.finish(
        people[0],
        earlier,
        dict(
            schema=1,
            event_id=earlier,
            judge=names[0],
            board=BOARD,
            players=[dict(name=n, role=r) for n, r in zip(names[1:13], roles)],
            winner="好人",
            timeline=[
                "首夜 · 守卫守护 03 号，预言家查验 09 号为狼人。",
                "第 1 天 · 放逐 09 号。",
                "第 2 天 · 猎人带走 06 号，放逐 11 号。",
                "第 3 天 · 放逐 01 号，好人获胜。",
            ],
        ),
    )
    return club, {"玩家": people[-1], "法官": people[12], "群主": owner, "青禾": people[0]}


def _configured():
    try:
        values = [st.secrets.get("SWV_CLUB_" + k) for k in ("REPO", "TOKEN", "GROUP", "ADMIN")]
    except Exception:
        return None
    if not all(values):
        return None
    repo, token, group, admin = values
    return Club(GitHubStore(repo, token), group, admin)


def _reset():
    for key in list(st.session_state):
        if key.startswith("club_"):
            del st.session_state[key]


def _notice(text):
    st.session_state.club_notice = text
    st.rerun()


def _banner(title, detail, tag="硅基狼村　/　实体牌"):
    st.html(
        f'<div class="c-banner"><small>{escape(tag)}</small><b>{escape(title)}</b>'
        f"<span>{escape(detail)}</span></div>"
    )


def _offline(seed=None):
    eid = seed["event_id"] if seed else "空白"
    st.download_button(
        "下载离线法官助手",
        judge_html(seed).encode("utf-8"),
        file_name=f"狼村法官-{eid}.html",
        mime="text/html",
        width="stretch",
        on_click="ignore",
    )
    st.caption(
        "先保存到手机或电脑并用浏览器试开。断网时使用下载版，结束后导出 JSON 战报。有名单的文件仅交给当局法官。"
    )


def _new_password_fields():
    password = st.text_input("新密码", type="password", placeholder="8–16 位", autocomplete="new-password")
    confirm = st.text_input("确认新密码", type="password", autocomplete="new-password")
    return password, confirm


def _confirmed(password, confirm):
    if password != confirm:
        raise ValueError("两次输入的密码不一致，请重新填写。")
    return password


def _entry(club):
    ss = st.session_state
    _banner("周末，来村里坐坐。", "实体卡牌 · 12 位玩家 · 1 位轮值法官")
    with st.container(key="club_entry"):
        if st.button("体验一场组局", width="stretch", type="primary" if club is None else "secondary"):
            ss.club_demo = _demo()
            st.rerun()
    if club is None:
        st.info("正式报名尚未启用。体验使用虚构名单，仅在当前会话内有效。")
    else:
        tab = st.radio(
            "身份", ("成员登录", "首次加入", "群主管理"), horizontal=True, label_visibility="collapsed"
        )
        with st.form("club_login_" + tab, clear_on_submit=True):
            if tab == "群主管理":
                key = st.text_input("管理密钥", type="password", max_chars=160, autocomplete="off")
            else:
                name = st.text_input(
                    "固定昵称", max_chars=16, help="汉字、字母、数字、下划线或短横线", autocomplete="username"
                )
                if tab == "成员登录":
                    key = st.text_input("密码", type="password", max_chars=160, autocomplete="current-password")
                    st.caption("旧账号可用原个人凭证作密码。忘记密码或没保存凭证？请联系群主重置。")
                else:
                    group = st.text_input("入群码", type="password", max_chars=160, autocomplete="off")
                    st.caption("入群码仅首次加入时使用。请设置自己的密码，下次用昵称和密码登录。")
                    new = _new_password_fields()
                    consent = st.checkbox(
                        "同意在群内展示昵称、报名和终局战绩，并保留在私有仓库及其版本历史中。"
                    )
                    st.caption("请使用游戏昵称，不填写真实姓名或联系方式。")
            enter = st.form_submit_button(tab, width="stretch", type="primary")
            init = tab == "群主管理" and st.form_submit_button("仅首次使用 · 初始化空仓库", width="stretch")
        if init:
            club.initialize(key)
            st.success("空数据文件已创建，请重新登录。")
        elif enter:
            if tab == "首次加入":
                if not consent:
                    raise ValueError("请先确认昵称与战绩的保存范围。")
                who = club.register(group, name, _confirmed(*new))
                ss.club_notice = "注册成功，已自动登录。下次只需填写昵称和密码。"
            elif tab == "群主管理":
                club._owner(key)
                who = Identity("", key)
                club.view(who)
            else:
                who = club.login(name, key)
            ss.club_identity = who
            st.rerun()
    with st.expander("不登录 · 使用纸牌法官助手"):
        _offline()
        if st.toggle("在当前页面打开空白法官台", key="club_solo"):
            judge_widget({}, "club_free_judge")


def _roster(names, current="", roles=None):
    body = []
    for i in range(12):
        if i >= len(names):
            body.append('<div class="free">待加入</div>')
        else:
            cls = "self" if names[i] == current else ""
            note = f"{i+1:02} {roles[i]}" if roles else f"{i+1:02}"
            body.append(f'<div class="{cls}"><small>{escape(note)}</small>{escape(names[i])}</div>')
    st.html('<div class="c-roster">' + "".join(body) + "</div>")


def _line(label, text):
    return f'<div class="c-line"><b>{escape(label)}</b>{escape(text)}</div>'


def _choose(data, statuses, key):
    ids = sorted(
        (eid for eid, e in data["events"].items() if e["status"] in statuses),
        key=lambda eid: data["events"][eid]["when"],
        reverse="已归档" in statuses,
    )
    if not ids:
        return None

    def label(eid):
        e = data["events"][eid]
        return f'{e["when"]} · {e["place"]} · {e["status"]}'

    return (
        st.selectbox("选择场次", ids, format_func=label, key="club_pick_" + key) if len(ids) > 1 else ids[0]
    )


def _delegation(club, who, data):
    with st.expander("活动代管 · 授权与撤销"):
        st.caption(
            "代管员可发布活动、调整报名中的时间地点、解除法官、取消活动，也可重新开放未归档的锁定名单。不能转授权、重置成员密码或代传战报。"
        )
        organizers = data["organizers"]
        if organizers:
            st.html(_line("代管员", "、".join(organizers)))
        candidates = [n for n in data["members"] if n not in organizers]
        if candidates:
            name = st.selectbox(
                "指定已注册成员",
                candidates,
                index=None,
                placeholder="先核对成员昵称",
                key="club_delegate_name",
            )
            if name and st.button(f"授权 {name} 代管活动", key="club_grant_" + name):
                club.set_organizer(who, name, True)
                _notice(f"已授权 {name}。请对方使用成员登录并刷新组局页。")
        elif not organizers:
            st.caption("请先让群友通过「首次加入」注册自己的昵称。")
        if organizers:
            target = st.selectbox("撤销已有授权", organizers, key="club_revoke_name")
            if st.button(f"撤销 {target} 的代管权限", key="club_revoke_" + target):
                club.set_organizer(who, target, False)
                _notice(f"已撤销 {target} 的代管权限，成员身份和既有活动保留。")


def _admin(club, who, data):
    if who.name:
        st.html(_line("活动代管员", who.name))
    with st.expander(
        "发布新活动", expanded=not any(e["status"] in ("报名中", "进行中") for e in data["events"].values())
    ):
        with st.form("club_create", clear_on_submit=True):
            day = st.date_input("日期（北京时间）", _next_day())
            hour = st.time_input("开场时间", time(18, 30))
            place = st.text_input("集合地点", placeholder="桌游社或群内约定地点", max_chars=48)
            if st.form_submit_button("发布活动", type="primary", width="stretch"):
                club.create(who, f"{day} {hour:%H:%M}", place.strip())
                _notice("活动已发布，群友可从固定入口报名。")
    if who.name:
        return
    _delegation(club, who, data)
    if data["members"]:
        with st.expander("成员管理 · 重置密码"):
            name = st.selectbox(
                "核对本人后选择昵称", data["members"], index=None,
                placeholder="选择要重置的成员", key="club_rotate",
            )
            if name:
                with st.form("club_reset_" + name, clear_on_submit=True):
                    st.caption("替他人重置时，请私下告知临时密码，提醒对方登录后立即修改。")
                    new = _new_password_fields()
                    confirmed = st.checkbox(f"确认使 {name} 的原密码、个人凭证及已有登录失效，并撤销其代管权限")
                    if st.form_submit_button(f"重置 {name} 的密码", width="stretch"):
                        if not confirmed:
                            raise ValueError("请核对昵称并勾选确认。")
                        club.reset_password(who, name, _confirmed(*new))
                        _notice(f"已重置 {name} 的密码。请退出后用「成员登录」登录，报名和战绩已保留。")


def _change_password(club, who):
    with st.expander("修改密码"):
        with st.form("club_password", clear_on_submit=True):
            current = st.text_input(
                "当前密码或原个人凭证", type="password", max_chars=160, autocomplete="current-password"
            )
            new = _new_password_fields()
            if st.form_submit_button("保存新密码", width="stretch"):
                st.session_state.club_identity = club.change_password(who, current, _confirmed(*new))
                _notice("密码已修改，其他设备需重新登录。")


def _meet(club, who, data, demo):
    if data["can_organize"]:
        _admin(club, who, data)
    eid = _choose(data, ["报名中", "进行中"], "meet")
    if not eid:
        st.info("目前没有开放的场次。群主发布活动后，在这里报名。")
        return
    e = data["events"][eid]
    q, active = e["queue"], e["status"] == "进行中"
    players = e["roster"] if active else q[:12]
    judge = e["judge"] or "待定"
    _banner(e["when"].replace("-", "."), e["place"], f'{e["status"]}　/　12 人预女猎守')
    st.html(
        f'<div class="c-meta"><b>{"已到场" if active else "正选名单"}</b><strong>{len(players)} / 12 人</strong>'
        f"<span>法官　{escape(judge)}</span></div>"
    )
    _roster(players, who.name)
    if not active:
        st.html(_line("候补", "、".join(q[12:]) or "暂无") + _line("暂定", "、".join(e["maybe"]) or "暂无"))
        if who.name:
            st.html(_line("我的状态", signup_status(e, who.name)))
            with st.container(key="club_actions", horizontal=True):
                for i, choice in enumerate(SIGNUPS):
                    label = ("加入候补" if len(q) >= 12 else "确定参加") if not i else choice
                    disabled = (
                        i == 0
                        and who.name in q
                        or i == 1
                        and who.name in e["maybe"]
                        or i == 2
                        and bool(e["judge"])
                        or i == 3
                        and signup_status(e, who.name) == "未报名"
                    )
                    if st.button(
                        label,
                        key=f"club_join_{eid}_{i}",
                        disabled=disabled,
                        width="stretch",
                        type="primary" if i == 0 else "secondary",
                    ):
                        result = club.signup(who, eid, choice)
                        _notice("已更新 · " + result)
            st.caption("法官另计。正选退出时，队首候补自动递补。切换身份会释放原名额。")
        if not e["judge"] and (options := rotation(data, e)):
            st.html(
                _line("轮值建议", "、".join(options[:3]) + " · 主持次数少、距离上次较久者优先，自愿报名。")
            )
        if demo and who.name == "我" and who.name in q[12:] and "青禾" in q:
            if st.button("模拟青禾临时退出", key="club_drop"):
                club.signup(st.session_state.club_demo[1]["青禾"], eid, "取消报名")
                _notice("青禾已退出，候补已按顺序递补。")
        with st.expander("一键复制群招募文案"):
            vacancy = f"缺 {12-len(players)} 人" if len(players) < 12 else "满员，可候补"
            st.code(
                f"🐺 {e['when']} · 预女猎守\n{e['place']}\n已报 {len(players)}/12，{vacancy}，法官{judge}\n"
                f"报名、候补和取消都在同一个入口\n{CLUB_URL if not demo else '【体验场 · 不对外招募】'}",
                language=None,
                wrap_lines=True,
            )
    else:
        st.info("本局名单已锁定，结算并确认归档后可查看复盘。")
    if active and data["can_organize"]:
        with st.expander("临时换人 · 重新开放"):
            st.caption(
                "保留法官、报名顺序、候补和暂定名单。请先和法官核对，重新开放后需再次锁定 12 人。"
                "换人后请重新下载本场助手，停用旧文件。"
            )
            # A new roster must never inherit the last confirmation on an old tab.
            snapshot = sha256(json.dumps(e, sort_keys=True).encode()).hexdigest()
            key = f"club_reopen_{eid}_{snapshot}"
            confirmed = st.checkbox("确认解除本次到场名单锁定", key=key + "_confirm")
            if st.button("重新开放报名", key=key, disabled=not confirmed, width="stretch"):
                club.manage(who, eid, "重新开放", previous=e)
                _notice("已重新开放报名。请法官刷新「法官台」，选好实际到场的 12 人后重新锁定。")
    elif data["can_organize"]:
        with st.expander("调整本次活动"):
            previous = (e["when"], e["place"])
            moment = datetime.strptime(e["when"], "%Y-%m-%d %H:%M")
            with st.form(f"club_schedule_{eid}_{moment.isoformat()}_{e['place']}"):
                day = st.date_input("新日期（北京时间）", moment.date())
                hour = st.time_input("新开场时间", moment.time())
                place = st.text_input("新集合地点", value=e["place"], max_chars=48)
                if st.form_submit_button("保存时间和地点", width="stretch"):
                    club.reschedule(who, eid, f"{day} {hour:%H:%M}", place.strip(), previous=previous)
                    _notice("已更新，原名单和报名顺序保留。请将变更告知群友。")
            operation = st.selectbox("操作", ["解除法官", "取消活动"], key="club_op_" + eid)
            if st.checkbox(f"确认{operation}", key="club_yes_" + eid + operation):
                if st.button("确认调整", key="club_apply_" + eid):
                    club.manage(who, eid, operation)
                    _notice("活动已更新。")


def _show_report(report):
    st.html(
        f'<div class="c-meta"><b>{report["winner"]}获胜</b><span>法官　{escape(report["judge"])}</span></div>'
    )
    _roster([p["name"] for p in report["players"]], roles=[p["role"] for p in report["players"]])
    if report["timeline"]:
        st.html(
            '<div class="c-steps">'
            + "".join(f"<div>{escape(item)}</div>" for item in report["timeline"])
            + "</div>"
        )


def _judge(club, who, data):
    allowed = {eid: e for eid, e in data["events"].items() if e["judge"] == who.name or not who.name}
    eid = _choose({"events": allowed}, ["报名中", "进行中"] if who.name else ["进行中"], "judge")
    if not eid:
        st.info("先在活动页报名担任法官。群主可以协助已锁定的场次导入战报。")
        _offline()
        return
    e = allowed[eid]
    st.html(_line("本场", e["when"] + "  ·  " + e["place"]) + _line("活动编号", eid))
    if e["status"] == "报名中":
        st.subheader("确认实际到场")
        st.caption("从已报名、候补和暂定的人里选 12 位。法官单独计算，开局后可在法官台调整座位顺序。")
        roster = st.multiselect(
            "本局玩家",
            e["queue"] + e["maybe"],
            default=e["queue"][:12],
            max_selections=12,
            key="club_roster_" + eid,
        )
        if st.button(
            f"锁定名单并开局 · {len(roster)}/12",
            type="primary",
            disabled=len(roster) != 12,
            width="stretch",
        ):
            club.start(who, eid, roster)
            _notice("名单已锁定。发实体牌后，按夜间口令逐个登记身份。")
        return
    report = None
    if who.name:
        seed = dict(event_id=eid, judge=who.name, players=e["roster"], board=BOARD)
        _offline(seed)
        st.caption("夜间行动只存在法官设备。核对名单后可调换座位，请勿改动昵称。结算后在下方确认归档。")
        report = judge_widget(seed, "club_judge_" + eid)
    with st.expander("补传离线战报", expanded=not who.name):
        st.caption("选择本场下载的助手所导出的 JSON。群主可代传，归档后成员可查看终局身份和时间线。")
        uploaded = st.file_uploader("终局 JSON", type=["json"], key="club_upload_" + eid, max_upload_size=1)
        if uploaded:
            report = parse_report(uploaded.getvalue())
    if report is not None:
        report = validate_report(report)
        st.subheader("确认本局战报")
        _show_report(report)
        st.caption("归档后全体成员可见，不能覆盖。请确认本局已经结束，已获参与者同意。")
        if st.button("确认归档到俱乐部", type="primary", width="stretch", key="club_finish_" + eid):
            club.finish(who, eid, report)
            _notice("已归档。打开「复盘」查看本局，战绩已更新。")


def _recap(data):
    eid = _choose(data, ["已归档"], "recap")
    if not eid:
        st.info("第一场结算后，终局战报会在这里出现。")
        return
    report = data["reports"][eid]
    st.html(_line("本场", data["events"][eid]["when"] + " · " + report["board"]))
    _show_report(report)
    with st.expander("复制本局文字战报"):
        st.code(battle_text(report), language=None, wrap_lines=True)
    st.download_button(
        "保存战报 JSON",
        json.dumps(report, ensure_ascii=False).encode("utf-8"),
        f"战报-{eid}.json",
        "application/json",
        on_click="ignore",
    )


def _stats(data, who):
    years = sorted({data["events"][k]["when"][:4] for k in data["reports"]}, reverse=True)
    if not years:
        st.info("暂时没有已归档的场次。")
        return
    year = st.selectbox("赛季", ["全部年份"] + years, key="club_year")
    selected = [
        r
        for k, r in data["reports"].items()
        if year == "全部年份" or data["events"][k]["when"].startswith(year)
    ]
    stats = statistics(selected)
    _banner(
        f'{year} · {stats["games"]} 局',
        f'好人 {stats["wins"]["好人"]} 胜　狼人 {stats["wins"]["狼人"]} 胜',
        "年 度 战 报　/　预女猎守",
    )
    names = sorted(stats["players"])
    name = st.selectbox(
        "查看成员战绩", names, index=names.index(who.name) if who.name in names else 0, key="club_stat_name"
    )
    p = stats["players"][name]
    st.html(
        _line("参与", f'{p["games"]} 局 · {p["wins"]} 胜 · {p["losses"]} 负　｜　主持 {p["judged"]} 次')
    )
    if p["games"]:
        detail = {"好人合计": p["sides"]["好人"], **p["roles"]}
        rows = "".join(
            f"<tr><td>{escape(n)}</td><td>{v['games']}</td><td>{v['wins']}</td>"
            f"<td>{v['win_rate']}%</td></tr>"
            for n, v in detail.items()
            if v["games"]
        )
        st.html(
            '<table class="c-table"><thead><tr><th>身份</th><th>局数</th><th>胜场</th><th>胜率</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>"
        )
    st.subheader("本季称号")
    st.html("".join(_line(title, "、".join(winners)) for title, winners in stats["titles"].items()))
    st.caption("仅统计已归档的场次。主持、参局、拿狼次数分别计数，同次数并列。")


def _inside(club, who, demo):
    ss = st.session_state
    if msg := ss.pop("club_notice", None):
        st.success(msg)
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption("体验场 · 不会写入正式数据" if demo else f"当前身份 · {who.name or '群主'}")
        st.button("刷新", key="club_refresh")
        st.button("退出体验" if demo else "退出", on_click=_reset, key="club_exit")
    data = club.view(who)
    if who.name and not demo:
        _change_password(club, who)
    page = (
        st.segmented_control(
            "页面",
            ["组局", "法官台", "复盘", "战绩"],
            default="组局",
            label_visibility="collapsed",
            key="club_menu",
            width="stretch",
        )
        or "组局"
    )
    if page == "组局":
        _meet(club, who, data, demo)
    elif page == "法官台":
        _judge(club, who, data)
    elif page == "复盘":
        _recap(data)
    else:
        _stats(data, who)


def render_club():
    ss = st.session_state
    st.html(ui_design.stylesheet(st.context.theme.type))
    st.html(
        "<style>" + (Path(__file__).parent / "assets" / "club.css").read_text(encoding="utf-8") + "</style>"
    )
    st.markdown(
        f'<div class="c-head"><div class="v-logo">{moonlight.CREST}线下俱乐部</div>'
        '<a href="?" target="_self">返回大厅 ↗</a></div>',
        unsafe_allow_html=True,
    )
    if st.query_params.get_all("play") != ["club"] or set(st.query_params) != {"play"}:
        st.error("入口参数无效，请从大厅重新进入。")
        return
    try:
        if "club_demo" in ss:
            club, people = ss.club_demo
            perspective = st.radio(
                "模拟身份",
                ["玩家", "法官", "群主"],
                horizontal=True,
                key="club_perspective",
                label_visibility="collapsed",
            )
            _inside(club, people[perspective], True)
        else:
            club = _configured()
            if club is None or "club_identity" not in ss:
                _entry(club)
            else:
                _inside(club, ss.club_identity, False)
    except (ValueError, PermissionError, ClubStoreError) as exc:
        st.warning(str(exc))
    except Exception:
        st.error("本次操作未确认。请保留离线草稿，刷新核对后再试。")

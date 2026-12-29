"""Group-only club entry, isolated from AI play, remote rooms and online saves."""

from datetime import datetime, timedelta, timezone, time
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import secrets

import streamlit as st

from engine.club_boards import MECHANICAL, PRESETS, board_name, roles_for
from ui.club_rules import board_label as _board_label, field_guide, opening_summary, practice_request, rules_button
from ui.club_links import event_locator, latest_game, parse_entry
from ui.club_picker import PENDING, pick_board
from service import club_signup
from service.club import BOARD, MODES, Identity, empty_v2, rotation, signup_status
from service.club_meetings import MeetingClub, feed_for, read_feed
from service.club_rollout import RolloutStore, STAGES, read_stage, stage_for
from service.club_table import judge_draft, judge_seed, table_action, table_view
from service.club_reports import battle_text, parse_report, statistics, validate_report
from storage.club_store import MAX_CLUB_BYTES, ClubStoreError, GitHubStore, MemoryStore
from ui import club_personal as personal, club_meeting, club_seating, club_series as series_ui, club_sync, moonlight, ui_design
from ui.club_seat_editor import seating_editor
from ui.club_component import judge_html, judge_widget

MEETING_LAYOUT = 9
CLUB_URL = "https://siliconwolfvillage.streamlit.app/?play=club"
CST = timezone(timedelta(hours=8))


def _next_day():
    today = datetime.now(CST).date()
    return today + timedelta(days=(5 - today.weekday()) % 7 or 7)


def _demo(mode, size=12, election=True, practice=None, board=None):
    """One disposable club per mode and session. Never access configured storage."""
    owner = Identity("", secrets.token_urlsafe(32))
    names = "青禾 南风 栗子 小满 墨墨 年糕 松子 阿七 橘子 初九 小舟 阿白 阿岚 我".split()
    seed = empty_v2()
    seed["ids"] = {name: "m_" + sha256(("swv-demo-v1:" + name).encode()).hexdigest()[:32] for name in names}
    people = [Identity(n, secrets.token_urlsafe(32), seed["ids"][n]) for n in names]
    seed["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in people}
    club = MeetingClub(MemoryStore(seed), secrets.token_urlsafe(32), owner.key,
                features={"snapshots", "avatars", "profiles", "admin"})
    # A handful of demo members have chosen artwork. Leave the viewer,
    # judge and other unedited accounts on the same neutral default as live.
    for person, image in zip(people[1:4], ("forest_01", "traveler_04", "fantasy_02"), strict=True):
        club.edit_profile(person, revision=0, operation_id=secrets.token_hex(16), avatar_id=image)
    if mode == "paper":
        eid = club.create(owner, f"{_next_day()} 18:30", "青松桌游社 · 二号厅",
                          size=size, election=election, board=board)
        for p in people[:size]:
            club.signup(p, eid, "确定参加")
        club.signup(people[12], eid, "担任法官")
    earlier = club.create(owner, f"{_next_day()-timedelta(days=7)} 18:30", "青松桌游社")
    for p in people[1:13]:
        club.signup(p, earlier, "确定参加")
    club.signup(people[0], earlier, "担任法官")
    earlier_attempt = club.start(people[0], earlier, names[1:13])
    roles = "狼人 女巫 预言家 平民 守卫 狼人 平民 猎人 狼人 平民 狼人 平民".split()
    club.finish(
        people[0],
        earlier,
        dict(
            schema=1,
            event_id=earlier,
            attempt_id=earlier_attempt,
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
    prior = club.view(owner)
    club.end_gathering(owner, earlier, previous=prior["gatherings"][earlier], event_snapshot=prior["events"][earlier])
    actors = {"玩家": people[-1], "法官": people[12], "群主": owner, "全员": {p.name: p for p in people},
              "青禾": people[0], "席位": [people[-1], *people[:size - 1]]}
    if mode != "paper":
        eid = _deal_example(club, actors, mode, election, board)
        if practice and mode == "auto":
            from service.club_practice import choose_role
            rid = club.store.read()["events"][eid]["round_id"]
            choose_role(club, eid, rid, practice)
            actors["练习"] = practice
    return club, actors, eid


def _deal_example(club, people, mode, election=True, board=None):
    """Leave only the first viewer to acknowledge the deal."""
    seats = people["席位"]
    eid = club.create(seats[0], f"{_next_day()} 19:00", "电子牌体验桌", mode=mode,
                      size=len(seats), election=election, board=board)
    for person in seats:
        club.signup(person, eid, "确定参加")
    host = seats[0]
    if mode == "digital":
        host = people["法官"]
        club.signup(host, eid, "担任法官")
    rid = club.start(host, eid, [p.name for p in seats])

    def act(person, action, value=None):
        token = table_view(club, person, eid, rid)["token"]
        table_action(club, person, eid, rid, token, action, value)

    for i, person in enumerate(seats, 1):
        act(person, "seat", i)
        act(person, "ready")
    for person in seats[1:]:
        act(person, "read")
    return eid


def open_example(mode, *, from_preview=False):
    """Entry from the club login page or the zero-API lobby preview."""
    ss = st.session_state
    ss.club_examples = {}
    ss.club_example_start = mode
    if from_preview:
        ss.club_return_chapter = ss.get("v_chapter") or "白天讨论"
        st.query_params.from_dict({"play": "club"})
    st.rerun()


def _settings(key, event=None, *, title="玩家人数"):
    event = event or {}
    # Keep size and preset atomic even inside forms (no rerun on selection).
    current = (event.get("size", 12), event.get("board"))
    size, board = pick_board(key, title, current)
    # Keep the preset and explicit on/off choices usable inside a Streamlit form.
    options = ["随人数（10 人起开启）", "开启", "关闭"]
    policy = event.get("policy") or (options[1 if event.get("election", True) else 2] if event else options[0])
    choice = st.selectbox("警长竞选", options, index=options.index(policy), key=key + "_election")
    return size, (size >= 10 if choice.startswith("随人数") else choice == "开启"), board


def _reset_example(mode, size, election, practice=None, board=None):
    ss = st.session_state
    ss.club_examples[mode] = _demo(mode, size, election, practice, board)
    ss.setdefault("club_sample_settings", {})[mode] = dict(size=size, election=election, board=board)
    ss.pop("club_active_example", None)
    ss.pop("club_public_screen", None)
    st.rerun()


def _example():
    ss = st.session_state
    labels = {"paper": "实体牌·真人", "digital": "电子牌·真人", "auto": "电子牌·自动"}
    with st.container(horizontal=True, vertical_alignment="center", key="club_demo_bar"):
        mode = st.segmented_control(
            "主持示例", list(labels), format_func=labels.get, default=ss.club_example_start,
            key="club_sample_mode", required=True, width="stretch", label_visibility="collapsed",
        )
        sample = ss.club_examples.get(mode)
        issue = None
        with st.popover("板子", key="club_board_" + (sample[2] if sample else mode)):
            st.caption("重开仅替换当前模式的示例，不影响正式对局。")
            with st.form("sample_config_" + mode):
                size, election, board = _settings("sample_" + mode, ss.get("club_sample_settings", {}).get(mode))
                role = None
                if mode == "auto":
                    options = ["全流程体验", *dict.fromkeys(r for preset in PRESETS for r in roles_for(*preset))]
                    current = sample[1].get("练习") if sample else None
                    choice = st.selectbox("指定身份体验", options, index=options.index(current) if current else 0,
                                          key="club_practice_role")
                    role = None if choice == options[0] else choice
                    st.caption("指定身份固定在 01 号，其余座位由系统模拟。请选择本局阵容中的身份。")
                if st.form_submit_button("按此配置重开示例"):
                    if board == PENDING:
                        issue = "请打开「板子」，选择适合新人数的玩法。"
                    elif role and role not in roles_for(size, board):
                        issue = f"这套板子没有{role}，请打开「板子」更换身份或玩法。"
                    else:
                        _reset_example(mode, size, election, role, board)
    if issue:
        st.warning(issue)
    if mode not in ss.club_examples:
        ss.club_examples[mode] = _demo(mode)
    club, people, eid = ss.club_examples[mode]
    if ss.get("club_active_example") != mode:
        # Do not carry a judge perspective, menu tab or pending confirmation
        # into a different example. Its underlying table stays in memory.
        for key in ("club_menu", "club_owner_menu", "club_trial_seat", "club_perspective",
                    "club_hosting", "club_notice", "club_last_recap", "club_demo_actor",
                    "club_composing", "club_create_draft", "club_follow", "club_fast", "club_result", "club_personal_panel", "club_mine_only"):
            ss.pop(key, None)
        ss.club_active_example = mode
        ss.club_last_meet = eid
        if mode != "paper" and not people.get("续局"):
            ss.club_hosting = eid

    if people.get("续局"):
        _series_example(club, people, eid)
        return
    if mode == "paper":
        perspective = st.radio(
            "模拟身份", ["玩家", "法官", "群主"], horizontal=True, key="club_perspective",
            on_change=lambda: ss.pop("club_hosting", None), label_visibility="collapsed",
        )
        who = people[perspective]
    elif mode == "auto" and people.get("练习"):
        who = people["席位"][0]
    elif mode == "auto" and ss.get("club_hosting") == eid:
        # The fragment owns the selector while playing. Navigation outside it
        # still uses the selected participant, even after a manual seat change.
        who = ss.get("club_demo_actor", people["席位"][0])
        if who not in people["席位"] or club.store.read()["events"][eid]["status"] == "已归档":
            # Only this disposable example may return to the creator at the break.
            who = people["席位"][0]
    else:
        options = {f"{i:02} 号 · {p.name}": p for i, p in enumerate(people["席位"], 1)}
        views = list(options)
        if mode == "digital":
            options["真人法官"] = people["法官"]
            views.insert(1, "真人法官")
        with st.container(horizontal=True, vertical_alignment="center", key="club_switcher"):
            if mode == "digital":
                st.caption("看牌后切到真人法官")
            role = st.selectbox("切换模拟视角", views, key="club_trial_seat", label_visibility="collapsed")
        who = options[role]
        if mode == "auto":
            ss.club_demo_actor = who
    _inside(club, who, True)


def _series_example(club, people, gid):
    """The disposable example can change its hosting mode between games."""
    ss = st.session_state
    e = club.store.read()["events"][gid]
    seats = people["席位"]
    identities = people["全员"]
    if e.get("mode") == "auto" and ss.get("club_hosting") == gid and e["status"] in ("进行中", "已归档"):
        who = ss.get("club_demo_actor", seats[0])
        if who not in seats:
            who = seats[0]
        if e["status"] == "已归档":
            # Keep the result in the same slot as the table and use the same
            # management menu as the archived example after leaving this screen.
            who = people["群主"]
    else:
        labels = {p.name: f"{i:02} 号 · {p.name}" for i, p in enumerate(seats, 1)} if e["roster"] else {}
        labels.update({name: name for name in identities if name not in labels})
        if e["judge"]:
            labels[e["judge"]] = "真人法官 · " + e["judge"]
        labels[""] = "群主"
        initial = seats[0].name if e["status"] == "进行中" and "mode" in e else ""
        if e["status"] == "进行中" and "mode" not in e:
            initial = e["judge"]
        selected = st.selectbox(
            "切换模拟视角", list(labels), index=list(labels).index(initial), format_func=labels.__getitem__,
            key="club_demo_next_" + gid + "_" + e.get("attempt_id", "draft") + e["status"],
        )
        who = identities[selected] if selected else people["群主"]
        if e.get("mode") == "auto" and who in seats:
            ss.club_demo_actor = who
    _inside(club, who, True)


def _seat_example(club, gid):
    """Seat generated players after a subsequent demo lock. Never touch a hosted club."""
    ss = st.session_state
    if type(club.store) is not MemoryStore or not ss.get("club_active_example"):
        return
    sample = ss.club_examples[ss.club_active_example]
    if sample[0] is not club or sample[2] != gid or not sample[1].get("续局"):
        return
    actors = sample[1]
    e = club.store.read()["events"][gid]
    actors["席位"] = [actors["全员"][name] for name in e["roster"]]
    if "mode" not in e:
        return
    rid = e["round_id"]
    for person in actors["席位"]:
        view = table_view(club, person, gid, rid)
        if not view["seat"]:
            table_action(club, person, gid, rid, view["token"], "seat", view["seats"].index(None) + 1)
            view = table_view(club, person, gid, rid)
        table_action(club, person, gid, rid, view["token"], "ready")
    order = table_view(club, actors["席位"][0], gid, rid)["seats"]
    actors["席位"] = [actors["全员"][name] for name in order]
    for person in actors["席位"][1:]:
        token = table_view(club, person, gid, rid)["token"]
        table_action(club, person, gid, rid, token, "read")


@st.cache_data(ttl=20, max_entries=16, show_spinner=False)
def _preview_stage(scope, credential_fingerprint, _store):
    # Only the stage label is cached. Writes independently check the current commit.
    return read_stage(_store)


def _configured():
    missing = object()
    try:
        values = [st.secrets.get("SWV_CLUB_" + k) for k in ("REPO", "TOKEN", "GROUP", "ADMIN")]
        features = st.secrets.get("SWV_CLUB_PROFILE_FEATURES", missing)
    except Exception:
        return None
    if not all(values):
        return None
    repo, token, group, admin = values
    if features is not missing:  # An explicit empty setting is an emergency override.
        return MeetingClub(GitHubStore(repo, token), group, admin, features=features)
    store = RolloutStore(repo, token)
    who = st.session_state.get("club_identity")
    if who is not None and not who.name:
        store.stage = read_stage(store)
    else:
        store.stage = _preview_stage(store.login_scope, sha256(token.encode()).digest(), store)
    return MeetingClub(store, group, admin, features=STAGES.get(store.stage, ""))


def _reset():
    chapter = st.session_state.get("club_return_chapter")
    for key in list(st.session_state):
        if key.startswith("club_"):
            del st.session_state[key]
    if chapter and st.session_state.get("preview_mode"):
        st.session_state["_v_return_chapter"] = chapter
        st.query_params.clear()


def _notice(text):
    st.session_state.club_notice = text
    st.rerun()


def _banner(title, detail, tag="硅基狼村　/　线下约局"):
    st.html(
        f'<div class="c-banner"><small>{escape(tag)}</small><b>{escape(title)}</b>'
        f"<span>{escape(detail)}</span></div>"
    )


def _offline(seed=None):
    eid = seed["event_id"] if seed else "空白"
    suffix = "-" + seed["attempt_id"] if seed and seed.get("attempt_id") else ""
    st.download_button(
        "下载离线法官助手",
        judge_html(seed).encode("utf-8"),
        file_name=f"狼村法官-{eid}{suffix}.html",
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


def _blank_judge():
    with st.expander("空白法官助手"):
        st.caption("临时开局可直接使用。想把战绩计入约局，请从对应活动进入法官台。")
        _offline()
        if st.toggle("在这里打开空白法官台", key="club_solo"):
            judge_widget({}, "club_free_judge")


def _entry(club):
    from engine import club_boards
    from service import club as club_service, club_codec, club_profiles, club_reports
    ss = st.session_state
    release = ' data-club-release="series-v2-1"' if club is not None else ""
    if club is not None:
        remote = isinstance(club.store, RolloutStore)
        stage = club.store.stage if remote else stage_for(club.features)
        source = "store" if remote else "override"
        release += f' data-profile-source="{source}" data-profile-stage="{stage}"'
    # Report the real registry and write fence, independent of the lobby marker.
    board_reader = (len(getattr(club_boards, "READ_PRESETS", ())) == 15
                    and hasattr(club_service, "require_playable") and hasattr(club_reports, "WOLF_ROLES"))
    release += f' data-board-reader="{int(board_reader)}" data-boards="{len(club_boards.PRESETS)}"'
    # Probe the loaded modules, since a rolling worker can retain an older reader.
    from ui import club_avatars, club_component, club_desk
    readers = (club_codec, club_avatars, club_component, club_desk.club_table)
    reader = all(getattr(module, "NEUTRAL_AVATAR_READER", 0) == 1 for module in readers)
    writer = reader and all(getattr(module, "NEUTRAL_AVATAR_WRITER", 0) == 1
                            for module in (club_profiles, personal))
    release += f' data-avatar-reader="{int(reader)}" data-avatar-writer="{int(writer)}"'
    st.html(f'<div class="c-welcome" data-club-links="1"{release} data-profile-reader="1" data-profile-rollout="1" data-signup-review="1" data-meeting-sync="1">'
            '<b>周末，一起玩狼人杀</b><span>约局报名 · 查看战绩</span></div>')
    if "event" in st.query_params:
        st.caption("登录或注册后查看分享的活动。")
    if club is None:
        st.info("正式报名尚未启用。可查看示例或下载空白法官助手。")
    else:
        tab = st.radio(
            "账号入口", ("成员登录", "注册账号", "群主管理"), horizontal=True,
            label_visibility="collapsed", key="club_auth",
        )
        can_name = club.registration_profiles_enabled
        account_login = can_name or isinstance(club.store, GitHubStore)
        separate = tab == "注册账号" and can_name and st.toggle(
            "另设展示昵称", key="club_separate_nickname",
            help="默认使用登录账号作为初始昵称。若想保留独立账号，请开启。")
        with st.form("club_login_" + tab + ("_separate" if separate else ""), clear_on_submit=True):
            if tab == "群主管理":
                key = st.text_input("群主管理密钥", type="password", max_chars=160, autocomplete="off")
                st.caption("代管活动或自己报名，请用「成员登录」。")
            else:
                name = st.text_input(
                    "登录账号" if account_login else "游戏昵称", max_chars=16,
                    placeholder="老成员请填最初注册的昵称" if tab == "成员登录" else "注册后不可更改",
                    help="1–16 个汉字、字母、数字、下划线或短横线", autocomplete="username",
                )
                if tab == "成员登录":
                    key = st.text_input("密码", type="password", max_chars=160, autocomplete="current-password")
                else:
                    nickname = st.text_input("初始展示昵称", max_chars=16, autocomplete="off") if separate else None
                    st.caption("取名时请留意容易混淆的字符，如字母 O 和数字 0、大写 I 和小写 l。")
                    if not separate:
                        st.caption("登录账号也会作为初始昵称向群友展示。")
                    group = st.text_input("注册邀请码", type="password", max_chars=160, autocomplete="off")
                    st.caption("仅注册时需要，请向群主索取。")
                    new = _new_password_fields()
                    consent = st.checkbox(
                        "同意在群内展示昵称、头像、报名和终局战绩，并将账号、资料变更及对局记录保留在私有仓库及其版本历史中。"
                    )
                    st.caption("请勿填写真实姓名或联系方式。")
            enter = st.form_submit_button(tab, width="stretch", type="primary")
        if enter:
            if tab == "注册账号":
                if not consent:
                    raise ValueError("请先确认昵称与战绩的保存范围。")
                who = club.register(group, name, _confirmed(*new), nickname=nickname)
                ss.club_notice = "注册成功，已自动登录。请记住登录账号，改名后它仍保持不变。"
                if who.name != name:
                    ss.club_notice = f"注册成功。已规范字符或去除首尾空格，下次请用登录账号「{who.name}」。"
            elif tab == "群主管理":
                club._owner(key)
                who = Identity("", key)
                club.view(who)
            else:
                who = club.login(name, key)
            ss.club_identity = who
            st.rerun()
        if tab == "成员登录":
            with st.expander("忘记账号、密码或用过旧版？"):
                st.write("改名后仍使用原登录账号。老成员请填写首次注册的昵称。")
                st.write("旧账号可用原个人凭证登录，再到「我的」修改密码。")
                st.caption("忘记密码或凭证，请联系群主核实身份后重置。")
        elif tab == "群主管理":
            with st.expander("首次部署 · 初始化空仓库"):
                st.caption("仅限尚未创建数据文件的群。已有成员或活动时请直接登录。")
                with st.form("club_initialize", clear_on_submit=True):
                    admin = st.text_input("再次核对群主管理密钥", type="password", max_chars=160, autocomplete="off")
                    if st.form_submit_button("初始化空仓库"):
                        club.initialize(admin)
                        st.success("空数据文件已创建，请登录群主管理。")
    with st.container(key="club_entry"):
        if st.button("查看示例", width="stretch", type="primary" if club is None else "secondary"):
            open_example("paper")
        st.caption("免登录试玩 · 实体牌、电子牌真人法官和自动法官")
    with st.expander("体验电子牌桌"):
        st.caption("可试 8–12 人局，自动跟随待操作座位，不影响正式活动。")
        if st.button("体验自动法官", width="stretch"):
            open_example("auto")
        if st.button("体验电子牌真人法官", width="stretch"):
            open_example("digital")
    rules_button("entry")
    _blank_judge()


def _report_roster(players, cards):
    body = []
    for seat, player in enumerate(players, 1):
        name = player["name"]
        card = cards.get(name, {"nickname": name})
        body.append(
            f'<div role="listitem"><small>{seat:02} {escape(player["role"])}</small>'
            f'{personal.face(card)}<span>{escape(card["nickname"])}</span></div>'
        )
    st.html('<div class="c-roster" role="list">' + "".join(body) + "</div>")


def _line(label, text):
    return f'<div class="c-line"><b>{escape(label)}</b>{escape(text)}</div>'


def _when(event):
    dt = datetime.strptime(event["when"], "%Y-%m-%d %H:%M")
    weekday = "一二三四五六日"[dt.weekday()]
    year = f"{dt.year} 年 " if dt.year != datetime.now(CST).year else ""
    return f"{year}{dt.month} 月 {dt.day} 日　周{weekday} {dt:%H:%M}"


def _snapshot(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _remember_picker(saved, widget):
    # A fast switch and a click on the previous card can share a rerun.
    # Record navigation before _inside consumes any of the old controls.
    st.session_state[saved] = st.session_state[widget]


def _choose(data, statuses, key):
    breaks = series_ui.breaks(data) if key == "meet" else set()
    ids = sorted(
        (eid for eid, e in data["events"].items() if e["status"] in statuses or eid in breaks),
        key=lambda eid: data["events"][eid]["when"],
        reverse="已归档" in statuses,
    )
    if not ids:
        return None

    def label(eid):
        e = data["events"][eid]
        mine = "我发起的 · " if eid in data["created_events"] else ""
        stage = "局间休息" if eid in breaks else e["status"]
        game = f"第 {series_ui.number(data, eid)} 局 · " if data.get("multi") else ""
        return f'{mine}{e["when"]} · {e["place"]} · {game}{stage}'

    # Streamlit can keep the previous display string when a keyed selectbox's
    # options change. Rebuild only for a new list of labels, keeping the event ID.
    ss = st.session_state
    saved = "club_last_" + key
    selected = ss.get(saved)
    if selected not in ids:
        group = series_ui.gathering(data, selected)
        if group and group["games"][-1] in ids:
            selected = group["games"][-1]
        elif key == "meet" and ss.get("club_link"):
            # Never turn a stale link or a cancelled selection into another signup.
            return None
        else:
            selected = ids[0]
    if len(ids) > 1 and not (key == "meet" and ss.get("club_hosting") == selected):
        labels = {eid: label(eid) for eid in ids}
        widget = f"club_pick_{key}_" + _snapshot(list(labels.items()))
        selected = st.selectbox(
            "选择场次", ids, index=ids.index(selected), format_func=labels.__getitem__, key=widget,
            label_visibility="collapsed" if key == "meet" else "visible",
            on_change=_remember_picker, args=(saved, widget),
        )
    ss[saved] = selected
    return selected


def _delegation(club, who, data):
    with st.expander("活动代管 · 授权与撤销"):
        st.caption(
            "成员都能发起活动。代管员可调整所有报名中的活动，也能重新开放未归档的锁定名单。"
            "撤销代管后，成员仍可管理自己发起且仍在报名的活动。"
        )
        organizers = data["organizers"]
        if organizers:
            st.html(personal.member_line(data, "代管员", organizers))
        candidates = [n for n in data["members"] if n not in organizers]
        if candidates:
            name = personal.choose_member(data, "指定已注册成员", candidates, "club_delegate_name", "先核对成员昵称")
            if name:
                nickname = personal.label(data, name)
                st.html(personal.member_line(data, "待授权", [name]))
                if st.button(f"授权 {nickname} 代管活动", key="club_grant_" + personal.scope(data, [name])):
                    club.set_organizer(who, name, True)
                    _notice(f"已授权 {nickname}。请对方使用成员登录并刷新「约局」页。")
        elif not organizers:
            st.caption("请先让群友通过「注册账号」注册自己的昵称。")
        if organizers:
            target = personal.choose_member(data, "撤销已有授权", organizers, "club_revoke_name",
                                            "选择代管员", initial=organizers[0])
            nickname = personal.label(data, target)
            if st.button(f"撤销 {nickname} 的代管权限", key="club_revoke_" + personal.scope(data, [target])):
                club.set_organizer(who, target, False)
                _notice(f"已撤销 {nickname} 的代管权限，成员身份和既有活动保留。")


def _publish(club, who, *, first=False):
    ss = st.session_state
    draft = ss.get("club_create_draft", {})
    if draft.get("author") != who.name:
        draft = {}
    st.subheader("发布新活动")
    # Returning submits only to the local draft. Never send an incomplete
    # gathering to the store or carry it across a logout or example change.
    with st.form("club_create", border=False, enter_to_submit=False):
        day = st.date_input("日期（北京时间）", draft.get("day", _next_day()))
        hour = st.time_input("开场时间", draft.get("hour", time(18, 30)))
        place = st.text_input("集合地点", value=draft.get("place", ""), placeholder="桌游社或群内约定地点", max_chars=48)
        st.caption("时间和地点全群可见，请勿填写私人住址或联系方式。")
        mode = st.selectbox("主持模式", list(MODES), format_func=MODES.get, key="club_new_mode",
                            index=list(MODES).index(draft.get("mode", "paper")))
        size, election, board = _settings("club_publish", draft, title="预计玩家人数")
        st.caption("真人法官另计 1 人。" + ("发起活动不占名额，发布后可报名。" if who.name else ""))
        publish = st.form_submit_button("发布活动", type="primary", width="stretch")
        back = not first and st.form_submit_button("返回约局，保留草稿", width="stretch", type="tertiary")
    if publish or back:
        ss.club_create_draft = dict(author=who.name, day=day, hour=hour, place=place, mode=mode, size=size,
                                    election=election, board=board, policy=ss.get("club_publish_election"))
        if publish and board == PENDING:
            st.warning("请重新选择玩法后发布。")
            return
        if publish:
            eid = club.create(who, f"{day} {hour:%H:%M}", place.strip(), mode=mode, size=size,
                              election=election, board=board)
            ss.club_last_meet = eid
            ss.pop("club_create_draft", None)
        ss.pop("club_composing", None)
        if publish:
            _notice("活动已发布，群友可从固定入口报名。")
        st.rerun()
    rules_button("publish")


def _capacity_notice(used):
    if type(used) is not int or used * 100 < MAX_CLUB_BYTES * 70:
        return
    ratio = used / MAX_CLUB_BYTES
    size = f"约局清单已用 {ratio:.1%}，剩余 {max(MAX_CLUB_BYTES - used, 0) // 1024} KiB。"
    if ratio >= .95:
        st.error(size + "即将无法保存，请优先处理未归档对局，暂停新活动并尽快联系维护者。")
    elif ratio >= .85:
        st.warning(size + "请尽快联系维护者检查容量，为进行中的对局预留归档空间。")
    else:
        st.info(size + "建议联系维护者规划后续存储。")


def _members(club, who, data, *, demo=False):
    st.subheader("成员与权限")
    st.caption(f"已注册 {len(data['members'])} 人　·　活动代管员 {len(data['organizers'])} 人")
    _capacity_notice(data.get("manifest_bytes"))
    _delegation(club, who, data)
    if data["members"]:
        if not demo:
            personal.moderation(club, who, data)
        with st.expander("重置登录密码"):
            name = personal.choose_member(data, "核对本人后选择昵称", data["members"],
                                          "club_rotate", "选择要重置的成员")
            if name:
                nickname = personal.label(data, name)
                st.html(personal.member_line(data, "待重置", [name]))
                with st.form("club_reset_" + personal.scope(data, [name]), clear_on_submit=True):
                    st.caption("替他人重置时，请私下告知临时密码，提醒对方登录后立即修改。")
                    new = _new_password_fields()
                    confirmed = st.checkbox(f"确认使 {nickname} 的原密码、个人凭证及已有登录失效，并撤销其代管权限")
                    if st.form_submit_button(f"重置 {nickname} 的密码", width="stretch"):
                        if not confirmed:
                            raise ValueError("请核对昵称并勾选确认。")
                        club.reset_password(who, name, _confirmed(*new))
                        _notice(f"已重置 {nickname} 的密码。请退出后用「成员登录」登录，报名和战绩已保留。")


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


def _remember_signup(control, seen, selector, selected):
    # Callbacks run before Streamlit reruns the script. Only remember what
    # the clicked button actually showed, never a fresh view from the rerun.
    st.session_state.club_clicked_signup = (control, seen, selector, selected)


def _submit_signup(club, who, seen):
    ss = st.session_state
    if not seen.matches(who, ss.get("club_last_meet"), seen.intent):
        st.warning("账号或场次已切换，本次未提交。")
        return
    try:
        result = club_signup.submit(club, who, seen.game, seen.intent, seen=seen)
    except club_signup.Changed:
        ss.club_review_signup = seen
    except ValueError as exc:
        st.warning(f"本次未提交。{exc}")
    else:
        ss.club_notice = {
            "未报名": "已取消报名。",
            "本局法官": "你是本局法官。到场后，请从本局进入法官台。",
            "暂定": "已标记待定，暂不占名额。",
        }.get(result, "报名成功 · 正选" if result.startswith("正选") else "报名成功 · " + result)


def _changes(old, new):
    def race(value):
        return "有警长竞选" if value else "无警长竞选"

    def seat(waitlist):
        return "候补" if waitlist else "正选"

    fields = [
        ("时间", old.when, new.when), ("地点", old.place, new.place),
        ("人数", f"{old.size} 人", f"{new.size} 人"), ("板子", old.board, new.board),
        ("竞选", race(old.election), race(new.election)),
        ("主持", MODES[old.mode], MODES[new.mode]),
        ("报名结果", seat(old.waitlist), seat(new.waitlist)),
    ]
    return [f"{label}从 {a} 改为 {b}" for label, a, b in fields if a != b]


def _signup(club, who, eid, event, *, subsequent=False, primary=True):
    name = who.name
    status = signup_status(event, name)
    q = event["queue"]
    full = len(q) >= event.get("size", 12)
    joining = "加入候补" if full else "我要参加"
    actions = {joining: "确定参加", "先待定": "暂定"}
    if not event["judge"] and event.get("mode") != "auto":
        actions["我来当法官"] = "担任法官"
    key = "club_signup_" + _snapshot([eid, name, status, full, event["judge"]])

    def offer(label, intent, *, suffix=None, selected=None, **kwargs):
        seen = club_signup.choice(who, eid, event, intent)
        # Retire the prior widget when terms change so a delayed duplicate
        # cannot target the new confirmation, even if the label is identical.
        control = key + (suffix or label) + _snapshot(vars(seen))
        st.button(label, key=control, on_click=_remember_signup, args=(control, seen, key, selected), **kwargs)

    old = st.session_state.pop("club_review_signup", None)
    if old and old.matches(who, eid, old.intent):
        current = club_signup.choice(who, eid, event, old.intent)
        changes = _changes(old, current)
        # A place is free text. Escape Markdown links and media in the alert.
        detail = "。".join(changes).replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
        st.warning("本次未提交。" + (detail + "。" if detail else "安排已再次更新。"))
        if old.status == current.status and old.intent in actions.values():
            label = {"确定参加": "确认加入候补" if full else "按新安排报名",
                     "暂定": "按新安排待定", "担任法官": "确认担任法官"}[old.intent]
            if status != "未报名":
                st.caption(f"确认后将让出原来的名额或身份（{status}）。")
            offer(label, old.intent, suffix="_review", width="stretch", type="primary")
            st.button("暂不更改", key=key + "_dismiss", width="stretch")
            return
        st.caption("原来的选择已不可用，请核对当前状态。")

    if status == "未报名":
        emphasis = "primary" if primary else "secondary"
        with st.container(horizontal=True, key="club_actions"):
            for label in (joining, "先待定"):
                offer(label, actions[label], width="stretch", type=emphasis if label == joining else "tertiary")
        st.caption("有空位按顺序递补，待定不占名额。" if full else "待定不占名额，确定能来后再报名。")
        if "我来当法官" in actions:
            offer("我来当法官", "担任法官", type="tertiary")
        return

    if subsequent and status == "本局法官":
        offer("让出法官席，加入候补" if full else "让出法官席，改当玩家", "确定参加", width="stretch")
    elif subsequent and "我来当法官" in actions:
        offer("本局我来当法官", "担任法官", width="stretch")
    if name in q:
        actions.pop(joining)
    if status == "暂定":
        actions.pop("先待定")
        offer("确认加入候补" if full else "确认参加", "确定参加", width="stretch",
              type="primary" if primary else "secondary", suffix="_attend")
        actions.pop(joining)
    actions["取消报名"] = "取消报名"
    with st.expander("更改报名", key=club_sync.edit_key("signup", eid), on_change="rerun"):
        if name in q:
            st.caption("更改后会让出当前名额。重新报名时需要重新排队。")
        elif status == "本局法官":
            st.caption("更改后会让出法官席位，请先通知组织者。")
        choice = st.selectbox("改为", list(actions), index=None, placeholder="选择新的报名状态", key=key)
        if choice:
            confirm = {"先待定": "改为待定", "我要参加": "参加", "我来当法官": "担任法官"}.get(choice, choice)
            offer("确认" + confirm, actions[choice], selected=choice, width="stretch")


def _personal_status(who, eid, event):
    if event["judge"] == who.name:
        return "本局法官"
    if event["status"] == "进行中":
        return "已确认到场" if who.name in event["roster"] else "未在本局到场名单中"
    status = signup_status(event, who.name)
    history = st.session_state.setdefault("club_positions", {})
    key = (eid, who.name)
    last = history.get(key, "")
    if status.startswith("正选") and last.startswith(("候补", "已递补")):
        status = "已递补 · " + status
    history[key] = status
    return "已报名 · " + status if status.startswith("正选") else status.replace("暂定", "待定")


def _share(event, demo, data, *, eid, number=1, updated=False, primary=False):
    capacity = event.get("size", 12)
    size = min(len(event["queue"]), capacity)
    vacancy = f"还差 {capacity-size} 人" if size < capacity else "已满员，可候补"
    race = "有警长竞选" if event.get("election", True) else "无警长竞选"
    mode = event.get("mode", "paper")
    host = "法官 · " + personal.label(data, event["judge"]) if event["judge"] else "还缺一位法官"
    if mode == "auto":
        host = "无需另找法官"
    game = f"第 {number} 局 · " if number > 1 else ""
    share = (st.expander("复制活动变更通知", expanded=True) if updated else
             st.popover("分享本局到群里", icon=":material/share:", width="stretch",
                        type="primary" if primary else "tertiary", key="club_share_" + eid))
    with share:
        st.caption("复制到微信群，最新人数以报名页为准。")
        st.code(
            ("【活动安排已更新】请以本条时间和地点为准。\n" if updated else "")
            + f"🐺 {_when(event)} · {game}{board_name(capacity, event.get('board'))} · {race} · {MODES[mode]}\n"
            f"{event['place']}\n已报 {size}/{capacity}，{vacancy}，{host}\n"
            "报名、候补和取消都用这个链接。首次注册请用群里分享的邀请码。\n"
            + ("【示例 · 不对外招募】" if demo else CLUB_URL + "&event=" + event_locator(eid)),
            language=None, wrap_lines=True,
        )


def _unavailable(data, eid):
    # Several games may have elapsed while the old page was asleep.
    if group := series_ui.gathering(data, eid):
        eid = group["games"][-1]
    event = data["events"].get(eid)
    if event:
        number = series_ui.number(data, eid)
        if event["status"] == "已取消" and number == 1:
            st.info("本次活动已取消 · 第 1 局")
        else:
            status = "已取消" if event["status"] == "已取消" else "已归档"
            st.info(f"本次活动已结束 · 第 {number} 局{status}")
        st.text(f"{_when(event)} · {event['place']}")
    else:
        st.warning("分享的活动不可用，请向发起人核对链接。")
    if st.button("查看其他活动", key="club_browse"):
        st.session_state.pop("club_sync_ended", None)
        st.query_params.from_dict({"play": "club"})
        st.rerun()


def _meet(club, who, data, demo, *, revision=None):
    ss = st.session_state
    owner = not who.name
    # An archived game is no longer in the open-event picker. Keep the result
    # pinned to this exact table after a refresh, even if another event is open.
    if result := ss.get("club_result"):
        eid, rid, _ = result
        event = data["events"].get(eid, {})
        if (ss.get("club_hosting") == eid and event.get("mode") == "auto"
                and event.get("attempt_id", rid) == rid and event["status"] == "已归档"
                and data["reports"].get(eid, {}).get("schema") == 2):
            from ui.club_desk import render_table

            with st.container(key="club_play"):
                render_table(club, who, eid, {**event, "round_id": rid}, demo, archived=True)
            series_ui.break_panel(club, who, data, eid, result=True)
            return
        ss.pop("club_result", None)
    # A remote cancellation must not silently move an open signup form to a
    # different gathering. Require an explicit choice before browsing again.
    if ended := ss.get("club_sync_ended"):
        _unavailable(data, ended)
        return
    if ss.get("club_composing") == who.name:
        _publish(club, who)
        return
    if ss.get("club_hosting"):
        eid = _choose(data, ["报名中", "进行中"], "meet")
    else:
        with st.container(horizontal=True, vertical_alignment="center", key="club_event_bar"):
            eid = _choose(data, ["报名中", "进行中"], "meet")
            if eid and st.button("发布新活动", icon=":material/add:", type="tertiary", key="club_compose"):
                ss.club_composing = who.name
                st.rerun()
    if not eid:
        ss.pop("club_hosting", None)
        if not demo and ss.get("club_link"):
            _unavailable(data, ss.get("club_last_meet"))
            return
        st.info("还没有活动，来约一局吧。")
        _publish(club, who, first=True)
        return
    e = data["events"][eid]
    if eid in series_ui.breaks(data):
        ss.pop("club_hosting", None)
        series_ui.break_panel(club, who, data, eid)
        return
    group = series_ui.gathering(data, eid)
    number = series_ui.number(data, eid)
    q, active = e["queue"], e["status"] == "进行中"
    judge = e["judge"] == who.name
    size = e.get("size", 12)
    layout = club_meeting.Seating.from_event(e)
    mine = eid in data["created_events"]
    mode = e.get("mode", "paper")
    auto = mode == "auto"
    automatic_host = auto and (mine or data["can_organize"])
    can_start = automatic_host or judge
    can_upload = owner and active and mode == "paper"
    at_table = active and mode != "paper" and (
        can_start or data["can_organize"] or who.name in e["roster"]
    )
    if ss.get("club_hosting") == eid and (can_start or can_upload or at_table):
        if at_table:
            _digital_table(club, who, eid, e, demo, data)
        else:
            _judge(club, who, eid, e, data)
        return
    ss.pop("club_hosting", None)
    tag = "名单已锁定" if active else "报名中"
    if data.get("multi"):
        tag = f"第 {number} 局 · " + tag
    if mine:
        tag = "我发起的 · " + tag
    confirming = "club_review_signup" in ss
    if revision is not None:
        club_sync.observe(club, who, data, eid, revision, confirming=confirming)
        tag += " · 自动同步"
    count = layout.count
    vacancy = "已到场" if active else ("已满员" if count == size else f"还差 {size-count} 人")
    race = "有警" if e.get("election", True) else "无警"
    profiles = data.get("snapshot_cards", {}).get(eid) or data.get("cards")
    referee = profiles[e["judge"]] if e["judge"] and profiles else None
    host = "自动法官" if auto else "法官 · " + (referee["nickname"] if referee else e["judge"] or "招募中")
    cards = "实体牌" if mode == "paper" else "电子牌"
    # A proposed substitute does not change the number of confirmed signups.
    updated = ss.pop("club_updated_event", None) == eid
    lead = club_meeting.next_step(active, can_start, mine or data["can_organize"], count, size, confirming)

    def share():
        _share(e, demo, data, eid=group["games"][0] if group else eid, number=number,
               updated=updated, primary=lead == "share")

    st.html(
        f'<div class="c-meet"><div><small>{tag}</small><small>{cards} · {board_name(size, e.get("board"))} · {race}</small></div>'
        f'<b>{escape(_when(e))}</b><span>{escape(e["place"])}</span></div>'
    )
    with st.container(key="club_signup_card"):
        st.html(
            f'<div class="c-capacity"><div><b>{vacancy}</b><small>共 {size} 人</small>'
            f'<span class="c-judge">{personal.face(referee, 24)}{escape(host)}{personal.recent_badge(referee)}</span></div></div>'
        )
        if who.name:
            status = layout.personal_status(who.name, _personal_status(who, eid, e))
            if status != "未报名":
                st.html(f'<div class="c-personal">{escape(status)}</div>')
            if status.startswith("候补"):
                st.caption("有空位自动递补，无微信通知。")
            elif status == "待定":
                st.caption("待定不占名额。确定能来后，请报名。")
        if not active:
            if mode == "paper":
                st.caption("请自备实体牌。")
            else:
                st.caption("每人需一部联网手机。终局身份、票型和行动随战报向成员公开。")
            if lead == "share" or updated:
                share()
        if at_table or can_start or can_upload:
            if at_table:
                action = "进入电子牌桌"
            elif automatic_host:
                action = "核对到场" if lead == "desk" else "准备开局"
            else:
                action = "代传对局记录" if owner else ("继续主持" if active else "进入法官台")
            if st.button(action, key="club_desk_" + eid, type="primary" if lead == "desk" else "tertiary", width="stretch"):
                ss.club_hosting = eid
                st.rerun()
        if active and automatic_host:
            if st.button("开启公共主持屏", key="club_public_" + e["round_id"], width="stretch"):
                ss.club_public_screen = (eid, e["round_id"], who, demo)
                st.rerun()
            st.caption("本机播报可在牌桌开启。投屏请用公屏，退出公屏会登出该设备。")
        if not active and who.name:
            _signup(club, who, eid, e, subsequent=number > 1, primary=lead == "signup")
        if active:
            st.caption("战报保存后可在「复盘」查看。")
        elif owner:
            st.caption("群主管理中。自己参加请用成员账号登录。")
    if active and mode != "paper":
        st.caption("全员就绪发牌，请勿共享屏幕。断线可重登，云端重启需作废重开。终局身份、票型和行动随战报向成员公开。")
    if not active and (data["can_organize"] or mine):
        _manage_event(club, who, eid, e, ongoing=number > 1)
        if number > 1 and data.get("multi"):
            series_ui.end_button(club, who, eid, group, e)
    if not active and data.get("multi") and (data["can_organize"] or mine or judge):
        scope = personal.scope(data, q + e["maybe"])
        key = "club_plan_" + _snapshot([eid, e, scope])
        if message := seating_editor(club, who, eid, e, data, layout, key):
            _notice(message)
    with st.container(key="club_meeting_roster"):
        if active:
            series_ui.intentions(club, who, data, eid, playing=True)
        st.html(layout.html(who.name, profiles))
        if not active:
            others = layout.overflow(data)
            if group and group.get("bench"):
                others += personal.member_line(data, "本局休息", group["bench"])
            if others:
                st.html(others)
            if layout.kind == "plan" and len(layout.confirmed) > 1:
                with st.expander("查看正选报名顺序"):
                    st.caption("仅用于报名和递补，座号见建议座次。")
                    st.text(" → ".join(personal.label(data, n) for n in layout.confirmed))
            if not auto and not e["judge"] and (options := rotation(data, e)):
                st.html(personal.member_line(data, "自愿轮值建议", options[:3]))
            if demo and who.name == "我" and who.name in q[size:] and "青禾" in q:
                if st.button("模拟青禾临时退出", key="club_drop"):
                    club.signup(ss.club_examples[ss.club_active_example][1]["青禾"], eid, "取消报名")
                    _notice("已模拟退出，候补按顺序递补。")
            if lead != "share" and not updated:
                share()
        rules_button("meet_" + eid, size, e.get("board"), e.get("election", True))
    if active and (data["can_organize"] or (mode != "paper" and can_start)):
        if mode == "paper":
            _manage_event(club, who, eid, e)
        else:
            _reopen_digital(club, who, eid, e)


def _digital_table(club, who, eid, e, demo, data):
    from ui.club_desk import render_table

    if e["mode"] == "auto":
        # Another phone can archive between the last poll and a manual refresh.
        st.session_state.club_result = (eid, e["round_id"], {})
    if e["mode"] == "digital" and e["judge"] == who.name:
        if table_view(club, who, eid, e["round_id"])["stage"] == "judge":
            _judge(club, who, eid, e, data)
            return
    with st.container(key="club_play"):
        render_table(club, who, eid, e, demo)
        rules_button("table_" + eid, len(e["roster"]), e.get("board"), e.get("election", True))


def _reopen_digital(club, who, eid, e):
    stage = table_view(club, who, eid, e["round_id"])["stage"]
    if stage in ("ended", "closed"):
        return
    void = stage != "seating"
    key = "club_restart_" + e["round_id"] + str(void)
    if stage == "lost":
        st.warning("云端未保留这局的底牌和行动。核对后请作废重开，不能从原名单恢复底牌。")
    with st.expander("作废本局并重新开放" if void else "发牌前临时换人"):
        if void:
            st.warning("此操作会放弃本轮所有底牌和未归档行动。原报名顺序保留，重新开局将重新发牌。")
        else:
            st.caption("清空已选座位并重新开放报名。全员就绪发牌后不能再直接换人。")
        confirmed = st.checkbox("确认作废本局" if void else "确认清空座位", key=key + "_confirm")
        if st.button("作废并重新开放" if void else "重新开放报名", key=key, disabled=not confirmed):
            club.reopen_table(who, eid, previous=e, void=void)
            _notice("本轮已结束，报名重新开放。请重新核对到场玩家。")


def _public_table(club, who, eid, rid, demo):
    from ui.club_desk import render_table

    # A display device has no route back to a private hand without logging in again.
    st.button("退出公屏并登出", key="club_screen_exit", on_click=_reset)
    if not club:
        st.warning("暂时无法连接牌桌。")
        return
    e = club.view(who)["events"].get(eid)
    if not e or e.get("round_id") != rid:
        st.info("本轮已结束或已重新开放。")
        return
    with st.container(key="club_play"):
        render_table(club, who, eid, e, demo, public=True)


def _manage_event(club, who, eid, e, *, ongoing=False):
    if e["status"] == "进行中":
        with st.expander("临时换人 · 重新开放"):
            st.caption(
                "保留法官、报名顺序、候补和待定名单。请先和法官核对，重新开放后需再次锁定名单。"
                "换人后请重新下载本场助手，停用旧文件。"
            )
            # A new roster must never inherit the last confirmation on an old tab.
            snapshot = _snapshot(e)
            key = f"club_reopen_{eid}_{snapshot}"
            confirmed = st.checkbox("确认解除本次到场名单锁定", key=key + "_confirm")
            if st.button("重新开放报名", key=key, disabled=not confirmed, width="stretch"):
                club.manage(who, eid, "重新开放", previous=e)
                _notice("已重新开放报名。请法官从本场进入法官台，重新确认到场玩家。")
    else:
        with st.expander("调整本局配置" if ongoing else "调整本次活动", key=club_sync.edit_key("event", eid), on_change="rerun"):
            if not ongoing:
                previous = (e["when"], e["place"])
                moment = datetime.strptime(e["when"], "%Y-%m-%d %H:%M")
                with st.form(f"club_schedule_{eid}_{moment.isoformat()}_{e['place']}"):
                    day = st.date_input("新日期（北京时间）", moment.date())
                    hour = st.time_input("新开场时间", moment.time())
                    place = st.text_input("新集合地点", value=e["place"], max_chars=48)
                    if st.form_submit_button("保存时间和地点", width="stretch"):
                        club.reschedule(who, eid, f"{day} {hour:%H:%M}", place.strip(), previous=previous)
                        st.session_state.club_updated_event = eid
                        _notice("已更新，原名单和报名顺序保留。请将变更告知群友。")
            current = e.get("mode", "paper")
            mode_key = f"club_mode_{eid}_" + _snapshot(e)
            with st.form(mode_key + "_rules"):
                size, election, board = _settings(mode_key, e, title="预计玩家人数")
                st.caption("按原报名顺序重新划分正选和候补。")
                if st.form_submit_button("保存人数、板子和警长设置", width="stretch"):
                    if board == PENDING:
                        st.warning("请重新选择玩法后再保存。")
                        return
                    club.configure(who, eid, size, election, previous=e, board=board)
                    _notice("已更新人数、板子和警长竞选设置。")
            mode = st.selectbox("切换主持模式", list(MODES), index=list(MODES).index(current),
                                format_func=MODES.get, key=mode_key)
            if mode != current:
                if mode == "auto" and e["judge"]:
                    st.warning("原法官将回到玩家候选名单，请核对人数。" if ongoing
                               else "切换后会释放原法官席位。原法官想上桌时请另行报名。")
                if st.button("确认切换模式", key=mode_key + "_switch", width="stretch"):
                    club.change_mode(who, eid, mode, previous=e)
                    _notice("已切换主持模式，原报名顺序保留。请通知群友。")
            options = (["更换法官"] if e["judge"] else []) + ([] if ongoing else ["取消活动"])
            if not options:
                return
            op_key = "club_op_" + eid + _snapshot(e)
            operation = st.selectbox("其他操作", options, index=None, placeholder="选择操作", key=op_key)
            if operation:
                if operation == "更换法官":
                    st.caption("将解除当前法官，请新法官回到本场点击「我来当法官」。")
                if st.checkbox(f"确认{operation}", key=op_key + operation):
                    if st.button("确认调整", key=op_key + "_apply_" + operation):
                        club.manage(who, eid, "解除法官" if operation == "更换法官" else operation, previous=e)
                        _notice("法官席位已开放，请新法官报名。" if operation == "更换法官" else "活动已取消。")


def _show_report(report, avatars=None):
    cards = {n: dict(nickname=n, avatar_id=a) for n, a in (avatars or {}).items()}
    judge_face = personal.face(cards.get(report["judge"]), 24)
    st.html(
        f'<div class="c-meta"><b>{report["winner"]}获胜</b>'
        f'<span>法官　{judge_face}{escape(report["judge"] or "自动法官")}</span></div>'
    )
    _report_roster(report["players"], cards)
    if report["timeline"]:
        st.html(
            '<div class="c-steps">'
            + "".join(f"<div>{escape(item)}</div>" for item in report["timeline"])
            + "</div>"
        )


def _judge(club, who, eid, e, data):
    if e["status"] == "进行中" and who.name:
        from ui.club_desk import table_style
        st.html(table_style())
        with st.container(key="club_play"):
            _judge_panel(club, who, eid, e, data)
        return
    _judge_panel(club, who, eid, e, data)


@st.fragment(run_every=1.5)
def _judge_break(club, who, eid, rid, phase, requested, overdue):
    """Keep the iframe and draft mounted between changes to the shared pause state."""
    try:
        view = table_view(club, who, eid, rid)
        paused = view["paused"]
        if (view["stage"] != "judge" or view["break_state"]["phase"] != phase
                or view["break_state"]["requested"] != requested
                or view["break_state"]["overdue"] != overdue):
            st.rerun()
        rest = view["break_state"]
        if rest["requested"]:
            st.info("有玩家匿名申请暂停。")
        if paused:
            left = rest["remaining"]
            text = "等待继续" if left is None else f"{left // 60:02d}:{left % 60:02d}"
            if phase in ("closing", "resuming"):
                st.info("请全员闭眼，等待口令 · " + text)
                return
            st.info("休息时间已到，请确认人员到齐。" if rest["overdue"] else "中场休息 · " + text)
        def act(action, minutes=None):
            table_action(club, who, eid, rid, view["token"], action, minutes)
            st.rerun()
        scope = "judge_break_" + _snapshot([rid, view["token"]])
        with st.container(horizontal=True, vertical_alignment="center", key=scope):
            if not paused or rest["remaining"] is not None:
                with st.popover("延长休息" if paused else "暂停对局"):
                    for minutes in (1, 3, 5, 10, None):
                        if st.button(f"{minutes} 分钟" if minutes else "手动恢复",
                                     key=scope + str(minutes), width="stretch"):
                            act("extend" if paused else "pause", minutes)
            if paused and st.button("继续对局", key=scope + "_resume"):
                act("resume")
            if rest["requested"] and st.button("忽略", key=scope + "_ignore"):
                act("dismiss_pause")
    except (PermissionError, ValueError, ClubStoreError):
        st.warning("牌桌状态已变化，请刷新后核对。")


def _paper_seed(eid, event, cards):
    # Legacy locked games predate profile changes and retain their original
    # exact roster. Never infer an old binding using the current card directory.
    def name(login):
        return cards[login]["nickname"] if cards else login
    seed = dict(event_id=eid, judge=name(event["judge"]), players=[name(n) for n in event["roster"]],
                board=board_name(len(event["roster"]), event.get("board")), election=event.get("election", True))
    if "attempt_id" in event:
        seed["attempt_id"] = event["attempt_id"]
    if cards:
        seed["avatars"] = {name(n): cards[n]["avatar_id"] for n in [*event["roster"], event["judge"]]}
    return seed


def _judge_panel(club, who, eid, e, data):
    # Scope every confirmation, upload and component to this exact event and roster.
    context = eid + "_" + _snapshot(e)
    if e["status"] == "报名中" or not who.name:
        st.html(_line("本场", _when(e) + " · " + e["place"]))
    if e["status"] == "报名中":
        pool = e["queue"] + e["maybe"]
        context += "_" + personal.scope(data, [*pool, e["judge"]])
        st.subheader("核对到场玩家")
        size, election, board = _settings("club_final_" + context, e, title="实际玩家人数")
        if board == PENDING:
            return
        opening_summary(size, board, election)
        if "mode" in e:
            st.info("电子牌需每人一部联网手机。断线可重登，云端重启需作废重开。发牌后不能直接换人。")
        by_label = {personal.label(data, n): n for n in pool}
        selected = st.multiselect(
            "本局玩家",
            list(by_label),
            default=[personal.label(data, n) for n in club_seating.seats_for(e, size) if n],
            max_selections=size,
            key=f"club_roster_{context}_{size}",
        )
        roster = [by_label[n] for n in selected]
        if st.button(
            f"确认到场并锁定名单 · {len(roster)}/{size}",
            key=f"club_lock_{context}_{size}_{election}_{board_name(size, board)}",
            type="primary",
            disabled=len(roster) != size,
            width="stretch",
        ):
            club.start(who, eid, roster, previous=e, size=size, election=election, board=board,
                       profile_revisions=data.get("profile_revisions"))
            _seat_example(club, eid)
            if "mode" in e:
                _notice("名单已锁定。请大家在「约局」点击「进入电子牌桌」选座。")
            if board == MECHANICAL or "白狼王" in roles_for(size, board):
                _notice("名单已锁定。请法官按座号私下登记全部身份，发好实体牌再开始首夜。")
            _notice("名单已锁定。发实体牌后，按夜间口令逐个登记身份。")
        return
    report = None
    frozen = data.get("snapshot_cards", {}).get(eid, {})
    if who.name:
        if e.get("mode") == "digital":
            seed = judge_seed(club, who, eid, e["round_id"])
            st.caption("仅本局法官能看全桌身份，请勿投屏。")
            rid = e["round_id"]
            live = table_view(club, who, eid, rid)
            rest = live["break_state"]
            _judge_break(club, who, eid, rid, rest["phase"], rest["requested"], rest["overdue"])
            report = judge_widget(
                seed, "club_judge_" + context, draft=judge_draft(club, who, eid, rid),
                resuming=rest["phase"] == "resuming", paused=live["paused"],
                requested=rest["requested"], overdue=rest["overdue"],
                on_draft=lambda draft: judge_draft(club, who, eid, rid, draft),
            )
            if live["paused"]:
                return
        else:
            seed = _paper_seed(eid, e, frozen)
            st.caption("夜间行动只存在法官设备，结算后请核对。")
            report = judge_widget(seed, "club_judge_" + context)
            with st.expander("离线主持 · 下载本局助手"):
                _offline(seed)
    with st.expander("上传对局记录", expanded=not who.name):
        st.html(_line("活动编号", eid))
        st.caption("请选择本场助手导出的终局 JSON。归档后成员可查看终局身份和时间线。")
        uploaded = st.file_uploader("终局 JSON", type=["json"], key="club_upload_" + context, max_upload_size=1)
        if uploaded:
            report = parse_report(uploaded.getvalue())
    if report is not None:
        report = validate_report(report)
        st.subheader("确认本局战报")
        _show_report(report, {v["nickname"]: v["avatar_id"] for v in frozen.values()})
        st.caption("归档后全体成员可见，不能覆盖。请确认本局已经结束，已获参与者同意。")
        if st.button("确认保存本局", type="primary", width="stretch", key="club_finish_" + context + _snapshot(report)):
            club.finish(who, eid, report, round_id=e.get("round_id"), attempt_id=e.get("attempt_id"))
            st.session_state.pop("club_hosting", None)
            st.session_state.club_last_recap = eid
            _notice("已保存本局，战绩已更新。可在「复盘」查看战报。")


def _recap(club, who, data):
    st.subheader("往期对局")
    v2 = "gatherings" in data
    mine = None
    if who.name and st.toggle("只看我的对局", key="club_mine_only"):
        mine = {row[2] for row in personal.personal_games(data, who.name)}
        if not mine:
            st.info("暂时没有你参与或主持的已归档对局。")
            return
    if v2:
        eid = series_ui.select_game(data, mine)
    else:
        visible = data if mine is None else {**data, "events": {k: data["events"][k] for k in mine}}
        eid = _choose(visible, ["已归档"], "recap")
    if not eid:
        st.info("第一场结算后，终局战报会在这里出现。")
        return
    report, avatars = club.replay(who, eid) if v2 else (data["reports"][eid], {})
    event = data["events"][eid]
    number = series_ui.number(data, eid)
    game_title = f"第 {number} 局" if v2 else "本场"
    header = event["when"] + " · " + report["board"]
    if v2:
        header += " · " + MODES[event.get("mode", "paper")]
    st.html(_line(game_title, header))
    rules_button("recap_" + eid, len(report["players"]), report["board"], report.get("election", True))
    _show_report(report, avatars)
    with st.expander("复制本局文字战报"):
        text = battle_text(report)
        if v2:
            text = f"{game_title} · {header}\n" + text
        st.code(text, language=None, wrap_lines=True)
    st.download_button(
        "保存战报 JSON",
        json.dumps(report, ensure_ascii=False).encode("utf-8"),
        f"战报-{event['when'][:10]}-第{number:02}局-{eid}.json" if v2 else f"战报-{eid}.json",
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
    presets = sorted({(len(r["players"]), r["board"]) for r in selected})
    preset = presets[0]
    if len(presets) > 1:
        preset = st.selectbox("按板子筛选", [None, *presets], key="club_preset",
                              format_func=lambda c: _board_label(*c) if c else "全部板子")
        if preset:
            selected = [r for r in selected if (len(r["players"]), r["board"]) == preset]
    ids = data.get("ids")
    stats = statistics(selected, gatherings=data.get("gatherings"), ids=ids)
    logins = {mid: login for login, mid in (ids or {}).items()}
    def login_for(person):
        return logins[person] if ids else person
    _banner(
        f'{year} · {stats["games"]} 局',
        f'好人 {stats["wins"]["好人"]} 胜　狼人 {stats["wins"]["狼人"]} 胜',
        "全群战绩　/　" + (_board_label(*preset) if preset else "全部板子"),
    )
    names = [login_for(person) for person in stats["players"]]
    if who.name and who.name not in names:
        st.caption("这一时段还没有你的对局记录，可以查看其他成员的战绩。")
    if st.session_state.pop("club_focus_self", False):
        for key in list(st.session_state):
            if key.startswith("club_stat_name"):
                del st.session_state[key]
    first = who.name if who.name in names else min(names, key=lambda n: personal.label(data, n))
    name = personal.choose_member(data, "查看成员战绩", names, "club_stat_name", "选择成员", first)
    if not name:
        return
    p = stats["players"][ids[name] if ids else name]
    title = "我的战绩" if name == who.name else escape(personal.label(data, name)) + " 的战绩"
    st.html('<div class="c-meta">' + personal.face(data.get("cards", {}).get(name)) + '<b>' + title + "</b></div>")
    st.html(
        (_line("活动", f'{p["activities"]} 次') if "activities" in p else "")
        + _line("参与", f'{p["games"]} 局 · {p["wins"]} 胜 · {p["losses"]} 负　｜　主持 {p["judged"]} 次')
    )
    if p["games"]:
        detail = {"好人合计": p["sides"]["好人"], "狼人合计": p["sides"]["狼人"], **p["roles"]}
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
    st.html("".join(_line(title, "、".join(personal.label(data, login_for(n)) for n in winners))
                    for title, winners in stats["titles"].items()))
    st.caption("仅统计已归档的场次。主持、参局、拿狼次数分别计数，同次数并列。")


def _leave_table():
    # Clear the hosting view before the example selector and polling fragment
    # are rebuilt, including when a turn update coincides with the back tap.
    st.session_state.pop("club_hosting", None)
    st.session_state.pop("club_result", None)


def _inside(club, who, demo, *, locator=None):
    ss = st.session_state
    # Consume a link once, after authentication. Later reruns follow the member's
    # own navigation, even if the original URL still appears in the address bar.
    arrived = locator and locator != ss.get("club_link")
    if arrived:
        _leave_table()
        for key in ("club_composing", "club_menu", "club_owner_menu", "club_notice", "club_updated_event", "club_sync_ended"):
            ss.pop(key, None)
        for key in list(ss):
            if key.startswith("club_pick_meet_"):
                ss.pop(key, None)
    # Consume once before any read can fail. Refresh never retries a write.
    ss.pop("club_review_signup", None)
    clicked = ss.pop("club_clicked_signup", None)
    if not arrived and clicked and ss.get(clicked[0]):
        try:
            _, seen, selector, selected = clicked
            if selected is not None and ss.get(selector) != selected:
                st.warning("报名选择已切换，本次未提交。请核对后重新确认。")
            else:
                _submit_signup(club, who, seen)
        except PermissionError:
            if not demo:
                st.button("退出", on_click=_reset, key="club_expired")
            raise
    # Keep subsequent widget paths stable when a one-shot notice disappears.
    notice = st.empty()
    hosting = bool(ss.get("club_hosting"))
    if msg := ss.pop("club_notice", None):
        # Submitted forms should not keep a finished edit blocking future updates.
        ss.club_edit_epoch = ss.get("club_edit_epoch", 0) + 1
        if hosting:
            st.toast(msg)
        else:
            notice.success(msg)
    with st.container(horizontal=True, vertical_alignment="center", key="club_session"):
        if hosting:
            st.button("返回约局" if who.name else "返回活动", icon=":material/arrow_back:",
                      key="club_return_to_meet", on_click=_leave_table)
        elif demo:
            st.caption("示例 · 不影响正式报名")
        else:
            header = st.empty()
        st.button("刷新", key="club_refresh", type="tertiary")
        if demo or not who.name:
            st.button("退出体验" if demo else "退出", on_click=_reset, key="club_exit")
    # Read the counter before the document. A racing commit must remain visible
    # to the next tick even when the current network response is older.
    feed = feed_for(club)
    revision = feed.version
    pending = ss.pop("club_sync_pending", None)
    try:
        if (not demo and not hosting and not arrived and not clicked and
                pending == (feed.identity, who, ss.get("club_last_meet"))):
            revision, data = read_feed(feed, club, who)
            current = ss.get("club_last_meet")
            if data["events"].get(current, {}).get("status") == "已取消":
                ss.club_sync_ended = current
        else:
            data = club.view(who)
    except (ValueError, PermissionError, ClubStoreError):
        if who.name and not demo:
            st.button("退出", on_click=_reset, key="club_expired")
        raise
    if arrived:
        ss.club_last_meet = latest_game(data, locator)
        ss.club_link = locator
    if not hosting and not demo:
        title = personal.label(data, who.name) if who.name else "群主管理"
        header.html('<div class="c-name">' + escape(title) + "</div>")
    if hosting:
        _meet(club, who, data, demo)
        if not ss.get("club_hosting"):
            st.rerun()
        return
    pages = ["约局", "复盘", "战绩", "我的"] if who.name else ["活动", "成员与权限", "复盘", "战绩"]
    menu_key = "club_menu" if who.name else "club_owner_menu"
    ss.setdefault(menu_key, pages[0])
    page = st.segmented_control(
        "页面", pages, required=True, label_visibility="collapsed", key=menu_key, width="stretch",
    )
    if page != pages[0]:
        ss.pop("club_composing", None)
        ss.pop("club_hosting", None)
    if page != "我的":
        ss.pop("club_personal_panel", None)
    if page == "成员与权限" and not who.name:
        _members(club, who, data, demo=demo)
    elif page == "复盘":
        _recap(club, who, data)
    elif page == "战绩":
        _stats(data, who)
    elif page == "我的" and who.name:
        if ss.get("club_personal_panel") == "preferences":
            from ui.club_desk import render_preferences
            st.button("返回个人中心", icon=":material/arrow_back:", on_click=personal.open_panel)
            st.subheader("游戏偏好")
            st.caption("仅在本机生效。每次开局请在实际播报设备上手动开启语音。")
            render_preferences()
            return
        if ss.get("club_personal_panel") in ("edit", "avatar") and data.get("ids"):
            personal.edit(club, who, data, demo)
            return
        personal.overview(data, who)
        if not demo:
            rules_button("members")
        _blank_judge()
        st.button("游戏偏好", on_click=personal.open_panel, args=("preferences",), width="stretch")
        if not demo:
            personal.account(club, who, data, _change_password)
            st.button("退出登录", on_click=_reset, key="club_exit", width="stretch")
    else:
        _meet(club, who, data, demo, revision=None if demo else revision)


def render_club():
    ss = st.session_state
    st.html(ui_design.stylesheet(st.context.theme.type))
    st.html(
        "<style>" + (Path(__file__).parent / "assets" / "club.css").read_text(encoding="utf-8") + "</style>"
    )
    st.markdown(
        f'<div class="c-head"><div class="v-logo">{moonlight.CREST}线下约局</div>'
        '<a href="?" target="_self">返回大厅 ↗</a></div>',
        unsafe_allow_html=True,
    )
    try:
        locator = parse_entry(st.query_params)
    except ValueError:
        ss.pop("club_clicked_signup", None)
        st.error("入口参数无效，请从大厅重新进入。")
        return
    try:
        if "club_public_screen" in ss:
            eid, rid, who, demo = ss.club_public_screen
            club = ss.club_examples[ss.club_active_example][0] if demo else _configured()
            _public_table(club, who, eid, rid, demo)
            return
        if locator is None:
            ss.pop("club_link", None)
        elif "club_identity" in ss and locator != ss.get("club_link"):
            ss.pop("club_library", None)
        if ss.get("club_library") and "club_examples" not in ss:
            signed_in = "club_identity" in ss
            if st.button("返回我的" if signed_in else "返回约局", icon=":material/arrow_back:", key="club_book_back"):
                ss.pop("club_library")
                if signed_in:
                    ss.club_menu = "我的"
                st.rerun()
            request = field_guide(allow_practice=not signed_in)
            if request is not None and not signed_in:
                args = practice_request(request)
                ss.pop("club_library")
                ss.club_examples = {}
                ss.club_example_start = "auto"
                _reset_example("auto", *args)
            return
        if "club_examples" in ss:
            _example()
        else:
            club = _configured()
            if club is None or "club_identity" not in ss:
                _entry(club)
            else:
                _inside(club, ss.club_identity, False, locator=locator)
    except (ValueError, PermissionError, ClubStoreError) as exc:
        st.warning(str(exc))
    except Exception:
        st.error("本次操作未确认。请保留离线草稿，刷新核对后再试。")

"""Read-only spectator UI; no imports of model clients or game constructors."""
import hashlib
import json
from heapq import nlargest
from pathlib import Path
import time
import uuid

from engine.vote_labels import zero_votes
from service.room_registry import get_registry
from storage.replay_frames import DisplayReplay
from storage.replay_reader import legacy_public_rows, MAX_LEGACY_ARCHIVE_BYTES
from storage.archive_review import load_archive_review
from service.live_feed import schedule_page_refresh
from ui.feed_ui import scroll_script
from ui import ui_design as design, moon_recap, moonlight


def feed_command(state, key, action):
    if action == "top":
        state[key + "_follow"] = False
    state[key + "_scroll"] = action
    state[key + "_scroll_token"] = uuid.uuid4().hex


def render_board(st, view):
    st.text(f"{view['phase']} · {view['winner'] + '获胜' if view['winner'] else '对局观战'}")
    st.caption({"public": "公开观众", "omniscient": "全知观众", "seat": f"{view.get('viewer_seat')} 号视角"}[view["view"]]
               + " · 只读观战；播放、回看不控制真实对局")
    cards = []
    for seat, p in view["players"].items():
        dead = " dead" if p["alive"] is False else ""
        badge = " · 警长" if int(seat) == view.get("sheriff") else ""
        current = " · 当前发言" if int(seat) == view.get("current_speaker") else ""
        cards.append(f'<div class="wv-player{dead}"><b>{design.text(seat)} 号 · {design.text(p["role"])}</b>'
                     f'<p>{design.text(p["status"] + badge + current)}</p></div>')
    st.markdown('<div class="wv-matrix">' + "".join(cards) + '</div>', unsafe_allow_html=True)


PHASE_PAGE_SIZE = 40


def _phase_label(day, phase):
    # Never copy arbitrary archive text, action names or outcomes into the picker.
    if day == 0 or phase == "准备中":
        return "准备阶段"
    if day is None:
        return "其他阶段"
    if phase in (f"第{day}夜", "夜晚"):
        return f"第{day}夜"
    if phase in (f"第{day}天", "白天"):
        return f"第{day}天"
    return f"第{day}日 · 其他阶段"


class _ReplayIndex:
    """One session's authorized metadata. No views, engine or global frame numbers."""

    def __init__(self, key):
        self.key = key
        self.generation = uuid.uuid4().hex
        self.cursors = []
        self.positions = {}
        self.starts = []
        self.labels = {}
        self.last_phase = None

    def extend(self, rows):
        for row in rows:
            cursor = row["cursor"]
            if not isinstance(cursor, str) or cursor in self.positions:
                raise ValueError("展示游标无效")
            day, phase = row.get("day"), row.get("phase")
            if type(day) is not int or not 0 <= day <= 9999:
                day = None
            if not isinstance(phase, str):
                phase = ""
            position = len(self.cursors)
            if (day, phase) != self.last_phase:
                self.starts.append(position)
                self.labels[position] = f"{_phase_label(day, phase)} · 事件 {position + 1}"
                self.last_phase = day, phase
            self.positions[cursor] = position
            self.cursors.append(cursor)

    def refresh(self, read):
        # One overlapping cursor detects replacement even at the same length.
        size = len(self.cursors)
        offset = max(0, size - 1)
        packet = read(None, timeline_from=offset, include_view=False)
        rows = packet["timeline"]
        if size and (not rows or packet["timeline_revision"] < size
                     or rows[0]["cursor"] != self.cursors[-1]):
            return False
        if offset + len(rows) != packet["timeline_revision"]:
            raise ValueError("展示时间线不连续")
        self.extend(rows[1:] if size else rows)
        return True


def _player_index(ss, key, read):
    index = ss.get("_replay_index")
    if index is not None and index.key == key and index.refresh(read):
        return index
    index = _ReplayIndex(key)
    index.refresh(read)
    ss["_replay_index"] = index
    ss[key + "_cursor"] = None
    ss[key + "_playing"] = False
    return index


def _phase_picker(st, replay):
    pages = (len(replay.starts) + PHASE_PAGE_SIZE - 1) // PHASE_PAGE_SIZE
    key = "phase_" + replay.generation
    page = 1
    if pages > 1:
        page = st.number_input(f"阶段页码（共 {pages} 页）", min_value=1, max_value=pages,
                               value=1, step=1, key=key + "_page")
    offset = (page - 1) * PHASE_PAGE_SIZE
    options = replay.starts[offset:offset + PHASE_PAGE_SIZE]
    choice = st.selectbox("按天 / 阶段定位", options, format_func=replay.labels.__getitem__,
                          key=f"{key}_{page}", help="跳到该阶段的首个可见事件。")
    if st.button("跳到阶段起点", key=key + "_go") and choice in options:
        return choice
    return None


def render_player(st, read, key):
    """Every refresh, seek and export passes through an authorized reader."""
    slot = st.empty()
    try:
        with slot.container():
            return _render_player(st, read, key)
    except (PermissionError, ValueError, RuntimeError):
        slot.empty()
        st.session_state.pop("_replay_index", None)
        st.session_state.pop(key + "_cursor", None)
        st.session_state.pop(key + "_playing", None)
        raise


def _render_player(st, read, key):
    ss = st.session_state
    replay = _player_index(ss, key, read)
    timeline, positions = replay.cursors, replay.positions

    def read_view(cursor):
        packet = read(cursor, timeline_from=len(timeline), include_view=True)
        if packet["timeline_revision"] != len(timeline) + len(packet["timeline"]):
            ss.pop("_replay_index", None)
            st.rerun()
        replay.extend(packet["timeline"])
        return packet

    if not timeline:
        st.info("尚无展示记录")
        return False
    cursor_key, playing_key, tick_key = key + "_cursor", key + "_playing", key + "_tick"
    cursor = ss.get(cursor_key)
    if cursor is not None and cursor not in positions:
        cursor = ss[cursor_key] = None
        ss[playing_key] = False
    index = positions.get(cursor, len(timeline) - 1)
    buttons = st.columns(4)
    if buttons[0].button("上一事件", key=key + "_prev", disabled=index == 0):
        ss[cursor_key], ss[playing_key] = timeline[max(0, index - 1)], False
        st.rerun()
    if buttons[1].button("下一事件", key=key + "_next", disabled=index == len(timeline) - 1):
        ss[cursor_key], ss[playing_key] = timeline[index + 1], False
        st.rerun()
    if buttons[2].button("暂停回放" if ss.get(playing_key) else "播放回放", key=key + "_play"):
        ss[playing_key] = not ss.get(playing_key, False)
        if ss[playing_key] and (cursor is None or index == len(timeline) - 1):
            ss[cursor_key] = timeline[0]
        ss[tick_key] = time.monotonic()
        st.rerun()
    if buttons[3].button("返回直播", key=key + "_live"):
        ss[cursor_key], ss[playing_key] = None, False
        st.rerun()
    speed = st.select_slider("回放速度", options=[0.5, 1.0, 2.0], value=1.0, key=key + "_speed")
    phase_col, number_col = st.columns(2)
    with phase_col:
        target = _phase_picker(st, replay)
    with number_col:
        choice = st.number_input("跳转到事件序号", min_value=1, max_value=len(timeline),
                                 value=index + 1, step=1, key=key + "_jump_position")
        if st.button("跳到选定事件", key=key + "_jump_button") and 1 <= choice <= len(timeline):
            target = int(choice) - 1
    if target is not None:
        ss[cursor_key], ss[playing_key] = timeline[target], False
        st.rerun()
    if ss.get(playing_key) and time.monotonic() - ss.get(tick_key, 0) >= 1.5 / speed:
        index = min(index + 1, len(timeline) - 1)
        ss[cursor_key] = cursor = timeline[index]
        ss[tick_key] = time.monotonic()
        if index == len(timeline) - 1:
            ss[playing_key] = False
    packet = read_view(cursor)
    if cursor is not None:
        index = positions.get(cursor, index)
    view = packet["view"]
    st.caption("直播 · 最新可见画面" if cursor is None else f"正在回看 · {index + 1}/{len(timeline)} · 后方还有 {len(timeline) - index - 1} 个可见更新")
    if packet["issue"]:
        st.warning(packet["issue"])
    st.html(moonlight.room_phase(view["phase"]))
    render_board(st, view)
    if view.get("winner"):
        with st.expander("终局复盘 · 发言与投票时间线"):
            st.html(moon_recap.recap_html(view["public_log"], view["winner"], players=view["players"]))
    scope = hashlib.sha256(f"{key}:{cursor or 'live'}".encode()).hexdigest()[:16]
    if ss.get(key + "_feed_scope") != scope:
        ss[key + "_feed_scope"] = scope
        ss[key + "_seen"] = len(view["public_log"])
    controls = st.columns([2, 1, 1])
    following = controls[0].toggle("跟随当前画面最新动态", value=True, key=key + "_follow")
    controls[1].button("沉底一次", key=key + "_bottom", on_click=feed_command, args=(ss, key, "bottom"))
    controls[2].button("顶部", key=key + "_top", on_click=feed_command, args=(ss, key, "top"))
    action = ss.pop(key + "_scroll", None)
    if following or action == "bottom":
        ss[key + "_seen"] = len(view["public_log"])
    unseen = max(0, len(view["public_log"]) - ss.get(key + "_seen", 0))
    st.caption("跟随当前画面 · 最近 90 条" if following else f"暂停跟随 · {unseen} 条新动态 · 最近 90 条")
    with st.container(height=420, key="spectator_feed_" + scope, autoscroll=following):
        rows = view["public_log"][-90:]
        for row in rows:
            if row["kind"] == "votechart":
                st.html(moon_recap.vote_chart(row))
                st.json({"票型": row.get("votes", {}), "票重合计": row.get("totals", {}), "零票原因": zero_votes(row)})
            else:
                st.markdown(design.event(row), unsafe_allow_html=True)
    scroll_slot = st.empty()
    if following or action:
        with scroll_slot:
            st.html(scroll_script("spectator_feed_" + scope, "bottom" if following else action,
                                  f"{len(view['public_log'])}:{ss.get(key + '_scroll_token', '')}"),
                    unsafe_allow_javascript=True)
    with st.expander("获准的私密信息"):
        if view["skill_states"]:
            st.json(view["skill_states"])
        if view.get("lovers"):
            st.write("已知情侣关系：", view["lovers"])
        if view["war_board"]:
            st.json(view["war_board"])
        for seat, entries in view["reasoning_log"].items():
            if entries:
                st.markdown(f"**{seat} 号**")
                st.markdown(design.reasoning(entries[-1]), unsafe_allow_html=True)
    if st.button("准备当前画面导出", key=key + "_export"):
        safe_view = read_view(cursor)["view"]
        st.download_button("下载已授权画面 JSON", json.dumps(safe_view, ensure_ascii=False, indent=2),
                           file_name="观战画面.json", mime="application/json", key=key + "_download")
    speeches = [r for r in view["public_log"] if r["kind"] == "player"]
    if speeches and st.button("逐字播放最近发言", key=key + "_animate"):
        # Completed and validated speech only; no model streaming or API calls.
        fresh = read_view(cursor)["view"]
        speech = next(r["text"] for r in reversed(fresh["public_log"]) if r["kind"] == "player")
        st.caption("已完成发言的播放效果；可关闭此区，不影响对局。")
        st.write_stream((speech[i:i + 8] for i in range(0, len(speech), 8)))
    return bool(ss.get(playing_key))

def spectator_entry(st, room_id):
    registry = get_registry()
    st.title("硅基狼村 · 观战与回放")
    ss = st.session_state
    ss.setdefault("spectator_browser", uuid.uuid4().hex)
    if ss.get("spectator_room") != room_id:
        ss.pop("_replay_index", None)
        ss.pop("spectator_token", None)
        ss["spectator_room"] = room_id
    if not ss.get("spectator_token"):
        with st.form("spectator_join"):
            owner_mode = st.checkbox("使用房主管理凭证")
            secret = st.text_input("邀请码或管理凭证", type="password")
            submitted = st.form_submit_button("加入观战")
        if submitted:
            try:
                if owner_mode:
                    registry.owner_read(room_id, secret)
                    ss["spectator_token"] = secret
                else:
                    ss["spectator_token"] = registry.join(room_id, secret, ss.spectator_browser)
                ss["spectator_is_owner"] = owner_mode
                st.rerun()
            except (PermissionError, ValueError) as error:
                st.error(str(error))
        st.caption("邀请码由房主提供；房间编号本身不授予权限。")
        return
    token = ss.spectator_token
    playing = False
    if st.button("退出观战"):
        try:
            registry.leave(room_id, token, ss.spectator_browser)
        except PermissionError:
            pass
        ss.pop("_replay_index", None)
        ss.pop("spectator_token", None)
        st.rerun()
    try:
        if ss.get("spectator_is_owner"):
            current = registry.owner_status(room_id, token)
            if current["issue"] and current["revision"] is not None and st.button("重试展示记录写入"):
                registry.control(room_id, token, uuid.uuid4().hex, current["revision"], "retry_display_recording")
                st.rerun()
            st.caption("真实对局控制 · 与回放位置独立")
            cols = st.columns(4)
            for col, command, label in zip(cols, ("pause", "play", "step", "request_skip_current"),
                                            ("暂停真实对局", "继续真实对局", "单步真实对局", "跳过当前玩家")):
                if col.button(label, disabled=current["done"], key="owner_control_" + command):
                    registry.control(room_id, token, uuid.uuid4().hex, current["revision"], command)
                    st.rerun()
            read = lambda cursor, **options: registry.owner_read(room_id, token, cursor=cursor, **options)
        else:
            read = lambda cursor, **options: registry.read(room_id, token, ss.spectator_browser, cursor, **options)
        playing = render_player(st, read,
                                "viewer_" + hashlib.sha256(token.encode()).hexdigest()[:12])
    except (PermissionError, ValueError, RuntimeError):
        ss.pop("_replay_index", None)
        # Complete the render to remove old nodes; never leave old private panels mounted.
        st.error("房间或权限已失效，请退出后重新加入。")
    schedule_page_refresh(st, True, 0.75 if playing else 1.5)


_EVENT_NAMES = {"player": "玩家发言", "judge": "法官播报", "votechart": "投票", "win": "胜负公布"}


def _matching_positions(events, kind, seat, keyword):
    """Return offsets in the loaded public window, never raw archive offsets."""
    query = keyword.strip().casefold()
    positions = []
    for i, row in enumerate(events):
        if row["kind"] not in _EVENT_NAMES or (kind and row["kind"] != kind):
            continue
        if seat and (row["kind"] != "player" or row.get("seat") != seat):
            continue
        content = row.get("title" if row["kind"] == "votechart" else "text", "")
        if query and query not in content.casefold() and query not in row.get("phase", "").casefold():
            continue
        positions.append(i)
    return positions


def _review_event(st, position, row):
    seq = f" · #{row['seq']}" if row.get("seq") else ""
    phase = row.get("phase") or "阶段未记录"
    prefix = f"位置 {position + 1}{seq} · {phase}"
    if row["kind"] == "votechart":
        st.text(f"{prefix} · 投票 · {row['title']}")
        st.html(moon_recap.vote_chart(row))
        st.json({"票型": row["votes"], "票重合计": row["totals"],
                 "零票原因": row.get("zero_votes", {}), "出局座位": row["winner"], "警长": row["sheriff"]})
    else:
        source = f"{row['seat']} 号" if row["kind"] == "player" and row.get("seat") else _EVENT_NAMES[row["kind"]]
        st.text(f"{prefix} · {source}：{row['text']}")


def _review_timeline(st, events, key):
    st.markdown("**公开事件时间线**")
    st.caption(f"已载入 {len(events)} 条公开事件。仅在此窗口内查找，位置按筛选前的顺序标注。")
    ss = st.session_state
    match_key = key + "_match"

    def clear():
        ss[key + "_kind"] = ""
        ss[key + "_seat"] = 0
        ss[key + "_query"] = ""
        ss[match_key] = 1

    def move(number=1):
        ss[match_key] = number

    columns = st.columns([1, 1, 2])
    kind = columns[0].selectbox("事件类型", ["", *_EVENT_NAMES],
                                format_func=lambda k: _EVENT_NAMES.get(k, "全部事件"),
                                key=key + "_kind", on_change=move)
    seats = sorted({r["seat"] for r in events if r["kind"] == "player" and r.get("seat")})
    seat = columns[1].selectbox("发言席位", [0, *seats],
                                format_func=lambda n: f"{n} 号" if n else "全部席位",
                                key=key + "_seat", on_change=move,
                                help="指定席位时仅匹配该玩家的公开发言。")
    keyword = columns[2].text_input("关键词", max_chars=100, key=key + "_query",
                                    placeholder="发言、播报、阶段或投票标题", on_change=move)
    filtered = bool(kind or seat or keyword.strip())
    st.button("清空筛选", key=key + "_clear", on_click=clear, disabled=not filtered)
    if not filtered:
        end = st.number_input("定位到事件序号", min_value=1, max_value=len(events),
                              value=len(events), step=1, key=key + "_position")
        with st.container(height=300):
            for index in range(max(0, end - 10), end):
                _review_event(st, index, events[index])
        return

    matches = _matching_positions(events, kind, seat, keyword)
    if not matches:
        hint = "指定席位只查玩家发言，请改选「全部席位」。" if seat and kind not in ("", "player") else "可调整条件或清空筛选。"
        st.info("没有匹配的公开事件。" + hint)
        return
    count = len(matches)
    st.caption(f"匹配 {count} 条 · 可按匹配顺序定位")
    nav = st.columns(3, vertical_alignment="bottom")
    number = nav[0].number_input("匹配序号", min_value=1, max_value=count, step=1, key=match_key)
    nav[1].button("上一条匹配", key=key + "_prev", disabled=number <= 1,
                  on_click=move, args=(number - 1,))
    nav[2].button("下一条匹配", key=key + "_next", disabled=number >= count,
                  on_click=move, args=(number + 1,))
    if not 1 <= number <= count:
        st.info("请重新选择匹配序号。")
        return
    index = matches[number - 1]
    _review_event(st, index, events[index])
    with st.expander("查看相邻公开事件（前后各两条）"):
        for pos in range(max(0, index - 2), min(len(events), index + 3)):
            if pos != index:
                _review_event(st, pos, events[pos])


def owner_panel(st, replay_root):
    registry = get_registry()
    ss = st.session_state
    playing = False
    try:
        recent_dirs = nlargest(
            100, (p for p in Path(replay_root).iterdir() if p.is_dir()),
            key=lambda p: p.name,
        )
    except OSError:
        recent_dirs = []
    replay_dirs = [p for p in recent_dirs if (p / "replay_frames.jsonl").is_file()]
    archive_dirs = [p for p in recent_dirs if (p / "manifest.json").is_file()]
    with st.expander("共享房间与独立回放"):
        st.caption("本机多浏览器可用。现有服务仅监听 127.0.0.1，尚未开放远程访问。实时对局与这里的回放相互独立。")
        receipts = ss.setdefault("owned_room_receipts", {})
        active_receipt = ss.get("room_receipt")
        if active_receipt and active_receipt[0] not in receipts:
            receipts[active_receipt[0]] = active_receipt
            ss["managed_room_id"] = active_receipt[0]
        receipt = None
        if receipts:
            selected = st.selectbox("管理的房间", list(receipts), key="managed_room_id")
            receipt = receipts[selected]
        if receipt:
            room_id, owner = receipt
            st.code(f"http://127.0.0.1:8503/?room={room_id}", language=None)
            st.download_button("保存房主管理凭证（勿分享）", owner, file_name="房主管理凭证.txt",
                               key="owner_secret_" + room_id, on_click="ignore")
            mode = st.selectbox("邀请权限", ["public", "seat", "omniscient"],
                                format_func=lambda m: {"public": "公开观众", "seat": "指定席位", "omniscient": "全知观众"}[m])
            seat = st.selectbox("邀请席位", list(range(1, 13)), disabled=mode != "seat")
            hours = st.number_input("邀请有效期（小时）", min_value=1, max_value=168, value=24)
            try:
                current = registry.owner_status(room_id, owner)
                if current["issue"] and current["revision"] is not None and st.button("重试展示记录写入"):
                    registry.control(room_id, owner, uuid.uuid4().hex, current["revision"], "retry_display_recording")
                    st.rerun()
                if st.button("生成邀请码"):
                    grant, secret = registry.issue(room_id, owner, mode, seat if mode == "seat" else None, hours)
                    st.code(secret, language=None)
                    st.caption("请单独保存邀请码；下次刷新不再显示。")
                for grant in registry.invitations(room_id, owner):
                    if not grant["revoked"] and st.button(f"撤销 {grant['audience']} 邀请 {grant['id']}", key="revoke_" + grant["id"]):
                        registry.revoke(room_id, owner, grant["id"])
                        st.rerun()
                if st.checkbox("打开独立回放画面", key="owner_replay_open"):
                    playing = render_player(st, lambda cursor, **options: registry.owner_read(room_id, owner, cursor=cursor, **options), "owner_" + room_id)
                if st.button("释放已结束的观战房间"):
                    registry.release(room_id, owner)
                    receipts.pop(room_id, None)
                    if ss.get("room_receipt") == receipt:
                        ss.pop("room_receipt", None)
                    ss.pop("managed_room_id", None)
                    st.rerun()
            except (ValueError, PermissionError) as error:
                ss.pop("_replay_index", None)
                st.error(str(error))
        else:
            st.caption("创建新局前开启“共享观战与回放记录”即可生成房间。旧运行对象不自动接入。")
        dirs = replay_dirs
        if dirs:
            choice = st.selectbox("本会话最近 100 个目录中的已记录回放", dirs, format_func=lambda p: p.name)
            if st.button("打开归档回放房间"):
                try:
                    replay = DisplayReplay.load(choice)
                    ss.room_receipt = registry.register(replay=replay)
                    st.rerun()
                except (OSError, ValueError):
                    st.error("无法读取该展示档案，请检查记录是否完整。")
        upload = st.file_uploader("只读浏览旧归档（final_state.json 或 events.jsonl）", type=["json", "jsonl"])
        if upload is not None:
            size = getattr(upload, "size", None)
            if isinstance(size, int) and size > MAX_LEGACY_ARCHIVE_BYTES:
                st.error("旧归档超过 32 MiB 上限，请先在本地压缩或拆分文件。")
            else:
                try:
                    data = legacy_public_rows(upload.getvalue())
                    st.caption(data["issue"])
                    if data["rows"]:
                        pos = st.slider("旧档事件位置", 1, len(data["rows"]), 1) if len(data["rows"]) > 1 else 1
                        for row in data["rows"][max(0, pos - 90):pos]:
                            st.text(f"{row['phase']} · {row['seat'] or '法官'}：{row['text']}")
                except (ValueError, UnicodeError):
                    st.error("文件不是可读取的旧归档。")
 
    with st.expander("📚 历史对局结构化复盘"):
        if not archive_dirs:
            st.caption("本会话还没有可读取的结构化档案。")
        else:
            selected_archive = st.selectbox(
                "选择历史对局", archive_dirs,
                format_func=lambda p: p.name,
                key="structured_review_archive",
            )
            if st.button("读取结构化复盘", key="load_structured_review"):
                try:
                    ss["structured_review_path"] = str(selected_archive)
                    ss["structured_review_data"] = load_archive_review(replay_root, selected_archive)
                    ss["structured_review_scope"] = uuid.uuid4().hex
                    st.success("已读取只读复盘；未发起模型请求，也未修改档案。")
                except (OSError, ValueError, UnicodeError) as error:
                    ss.pop("structured_review_path", None)
                    ss.pop("structured_review_data", None)
                    st.error(f"无法读取档案：{error}")
            review = ss.get("structured_review_data")
            if review and ss.get("structured_review_path") == str(selected_archive):
                meta = review["metadata"]
                st.text(f"{meta.get('board_name') or '未知板子'} · {meta.get('winner') or '未决胜负'}")
                st.text(
                    f"对局 {meta.get('game_id') or '未知'} · {meta.get('status') or '未知状态'} · "
                    f"第 {meta.get('day') if meta.get('day') is not None else '未知'} 天 · "
                    f"开始 {meta.get('started_at') or '未知时间'}"
                )
                metric_cols = st.columns(4)
                metric_cols[0].metric("模型请求", review["api_quality"]["requests"])
                metric_cols[1].metric("兜底请求", review["api_quality"]["fallback"])
                metric_cols[2].metric("总 Token", f"{review['api_quality']['total_tokens']:,}")
                rate = review["api_quality"]["fallback_rate"]
                metric_cols[3].metric("兜底率", "N/A" if rate is None else f"{rate:.1%}")
                if review["observed_metrics"]:
                    st.markdown("**可核验统计**")
                    for metric_key, metric in review["observed_metrics"].items():
                        value = metric["value"]
                        shown = "N/A" if value is None else f"{value:.1%}"
                        denominator = metric["denominator"]
                        count = (
                            f"（{metric['numerator'] if metric['numerator'] is not None else '—'} / "
                            f"{denominator if denominator is not None else '—'}）"
                        )
                        st.text(f"{metric['label']}：{shown} {count}。{metric['definition']}")
                if review["prompt_tuning_flags"]:
                    st.markdown("**复盘线索**")
                    for flag in review["prompt_tuning_flags"]:
                        st.text(f"• {flag}")
                events = review["events"]
                if review["issue"]:
                    st.caption(review["issue"])
                if events:
                    scope = ss.setdefault("structured_review_scope", uuid.uuid4().hex)
                    _review_timeline(st, events, "review_" + scope)
                else:
                    st.caption("没有可展示的公开事件；可继续查看下方复盘摘要。")
                st.markdown("**完整复盘摘要（按纯文本展示）**")
                with st.container(height=450):
                    # Archive text can contain model-generated Markdown; render it literally
                    # so an archived speech cannot trigger remote image loads or HTML rendering.
                    st.text(review["summary"])

    return playing

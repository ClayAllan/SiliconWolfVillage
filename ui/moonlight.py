"""Moonlit Village shell. No engine, storage, network or model imports."""
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")
REMOTE_URL = "https://siliconwolfvillage.streamlit.app/?play=remote"
CREST = '<svg viewBox="0 0 40 44" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" fill="none" aria-hidden="true"><path d="M3 4 15 12 20 10 25 12 37 4 34 20 37 26 20 41 3 26 6 20Z M3 4 10 21 17 28 20 37 23 28 30 21 37 4 M10 21 16 22 17 25 13 24Z M30 21 24 22 23 25 27 24Z M16 32H24 M20 4V9"/></svg>'
SEALS = (
    '<path d="M6 36Q36 5 66 36 36 67 6 36Z M36 4v9M23 9l3 7M49 9l-3 7M10 18l7 6M62 18l-7 6M36 59v9M23 62l3-6M49 62l-3-6"/><circle cx="36" cy="36" r="14"/><path d="m36 25 3 8 7 3-7 3-3 8-3-8-7-3 7-3Z" fill="currentColor"/>',
    '<path d="M13 17Q22 19 36 10 50 19 59 17L55 43Q52 54 36 64 20 54 17 43Z M17 21 23 29 33 44 36 53 39 44 49 29 55 21 M21 32 30 34 32 40 25 38Z M51 32 42 34 40 40 47 38Z M31 54l5 4 5-4 M36 17v15 M30 24l6-5 6 5 M4 24l5 4 M68 24l-5 4 M6 39h5M66 39h-5"/>',
    '<path d="M6 53h60M21 59h30M24 53V36l12-12 12 12v17 M19 39l17-18 17 18 M32 53V42h8v11M5 46l8-15h-4l7-14 5 12M16 46v7M5 46h14 M67 46l-8-15h4l-7-14-5 12M56 46v7m-3-7h14M40 5a8 8 0 1 0 7 10q-9 0-7-10Z"/><circle cx="36" cy="34" r="2.5"/>',
)


@lru_cache(maxsize=1)
def scene_css():
    """Use the same immutable stylesheet across reruns and independent rooms."""
    try:
        css = (ASSETS / "village.css").read_text(encoding="utf-8")
        for name, mime in (("moonrise.jpg", "jpeg"), ("dawn.svg", "svg+xml")):
            data = b64encode((ASSETS / name).read_bytes()).decode("ascii")
            css = css.replace(f"url({name})", f'url("data:image/{mime};base64,{data}")')
        return css
    except FileNotFoundError:
        # A partially deployed theme should never block access to the game.
        return ""


def is_night(phase):
    return "夜" in str(phase) or phase in ("准备中", "准备阶段", "")


def phase_strip(phase, *, alive=None, sheriff=None, label=""):
    night = is_night(phase)
    icon = "☾" if night else "☀"
    count = "" if alive is None else f"<span>{alive} / 12 存活</span>"
    badge = f"<span>{int(sheriff):02} 号警长</span>" if sheriff else ""
    return (f'<div class="v-phase {"night" if night else "day"}"><b>{icon}　{escape(str(phase))}</b>'
            f'{count}{badge}<small>{escape(label)}</small></div>')


def choose_mode(state, human):
    state["_v_to_top"] = True
    state["next_human"] = human
    state["setup_open"] = True


def preview(state, enabled):
    state["_v_to_top"] = True
    state["preview_mode"] = enabled
    state["setup_open"] = False
    if enabled:
        state["sel_seat"] = 7


def navigation(st, *, demo=False, setup=False):
    # Only intentional navigation resets scroll. Keep the reader's position on widget reruns.
    slot = st.empty()
    if st.session_state.pop("_v_to_top", False):
        destination = "demo" if demo else "setup" if setup else "lobby"
        slot.html(
            f"""<script>/* {destination} */
            requestAnimationFrame(() => requestAnimationFrame(() =>
              document.querySelector('[data-testid="stMain"]')?.scrollTo({{top:0,behavior:'instant'}})
            ));</script>""",
            unsafe_allow_javascript=True,
        )
    with st.container(horizontal=True, vertical_alignment="center", key="v_nav"):
        st.markdown(f'<div class="v-logo">{CREST}硅基狼村</div>', unsafe_allow_html=True)
        if demo:
            st.button("退出示例", on_click=preview, args=(st.session_state, False), key="v_exit")
        elif setup:
            st.button("返回大厅", on_click=preview, args=(st.session_state, False), key="v_exit")
        else:
            st.html('<a class="v-archive" href="#v-archives" target="_self">房间与复盘</a>', width="content")
        with st.popover("玩法指南", icon=":material/menu_book:"):
            st.markdown("**十二人标准局**")
            st.write("四名狼人、四名平民和四位神职同桌。白天听取发言、投票放逐，夜间各身份依次行动。")
            st.markdown("**初次进村**")
            st.write("先看零 API 示例。点击圆桌席位可查看公开发言。观战时切换视角只改变看到的内容。想发言和投票，请选「亲自入座」。")
            st.write("AI 对局使用自己的模型密钥，可能产生费用。联机由房主开房，朋友通过专属邀请入座。")
            st.caption("右上角 ⋮ → Theme 可切换浅色、深色或跟随系统。存档与模型设置在左上角侧栏。")


def lobby(st):
    with st.container(key="v_hero"):
        st.html('<div class="v-kicker">SILICON WOLF VILLAGE</div><h1 class="v-title">天黑，请闭眼。</h1>'
                '<div class="v-copy">十二个席位，四匹狼。你能听出谁在说谎吗？</div>')
        with st.container(horizontal=True, vertical_alignment="center", key="v_try"):
            st.button("查看示例 · 零 API", type="primary", icon=":material/play_arrow:",
                      on_click=preview, args=(st.session_state, True), key="v_demo")
            st.html('<span class="v-hint">第 2 天快照 · 无需密钥</span>', width="content")
    st.html('<div class="v-heading">选择玩法</div>')
    modes = (("AI 观战", "看 12 位 AI 同桌推理，随时切换视角", "自备 API Key"),
             ("亲自入座", "选择座位，与 11 位 AI 同桌较量", "自备 API Key"),
             ("好友联机", "邀请 2–12 人，空席由模拟玩家补齐", "凭邀请加入 · 无需模型密钥"))
    with st.container(key="v_modes"):
        for i, (title, description, tip) in enumerate(modes):
            with st.container(key=f"v_mode_{i}"):
                st.markdown(f'<div class="v-tile"><svg viewBox="0 0 72 72" aria-hidden="true">{SEALS[i]}</svg>'
                        f'<small>0{i+1}</small><strong>{title}</strong><span>{description}</span></div>', unsafe_allow_html=True)
                if i == 2:
                    st.link_button("远程联机", REMOTE_URL, width="stretch",
                                   icon=":material/north_east:", icon_position="right", help=tip)
                else:
                    st.button("配置观战" if not i else "选择座位", on_click=choose_mode,
                              args=(st.session_state, bool(i)), width="stretch",
                              icon=":material/arrow_forward:", icon_position="right", help=tip)

    st.html('<a class="v-club-door" href="?play=club" target="_self">'
            '<span>☾　<b>线下俱乐部</b></span><span>实体牌组局 · 法官助手 · 战绩　→</span></a>')


def room_banner(st, title):
    st.markdown(f'<div class="v-room">{CREST}<b>硅基狼村</b><span>{escape(title)}</span></div>', unsafe_allow_html=True)


def room_phase(phase):
    scene = "v-midnight" if is_night(phase) else "v-daylight"
    return f'<div class="{scene}">{escape(str(phase))}</div>'

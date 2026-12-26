"""观战工作台的视觉与纯 HTML 视图，不推进引擎、不调用模型。"""
import math
from html import escape

from engine import config
from ui.ui_theme import theme_variables


def text(value):
    return escape(str(value), quote=True)


def icon(name="moon", size=22):
    paths = {
        "moon": '<path d="M20.8 13A9 9 0 0 1 11 3.2 9 9 0 1 0 20.8 13Z"/>',
        "wolf": '<path d="m4 3 6 4h4l6-4-1 12-7 6-7-6Z"/><path d="m8 12 2 1m6-1-2 1m-4 3 2 2 2-2"/>',
        "shield": '<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6Z"/><path d="m8 12 3 3 5-6"/>',
        "star": '<path d="m12 3 2.7 5.5 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1L3.2 9.4l6.1-.9Z"/>',
        "person": '<circle cx="12" cy="8" r="4"/><path d="M5 21v-3a7 7 0 0 1 14 0v3"/>',
        "eye": '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    }
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            f'stroke="currentColor" stroke-width="1.45" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{paths.get(name, paths["moon"])}</svg>')


STYLE = """
<style>
/* 原生组件的颜色交给 Streamlit ThemeProvider。这里只控制布局。 */
[data-testid="stMainBlockContainer"]{max-width:1550px;padding:2.7rem 2.2rem 2rem}
[data-testid="stVerticalBlock"]{gap:1rem}
[data-testid="stSidebarUserContent"]{padding-top:1.5rem}
[data-testid="stSidebar"] h2{font-size:20px!important;letter-spacing:.05em}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.8rem}
[data-testid="stWidgetLabel"] p{font-size:14px}
[data-testid="stCaptionContainer"]{font-size:14px;opacity:1}
.stButton button,.stDownloadButton button{border-radius:8px;min-height:38px;font-size:14px}
.stButton button p,.stDownloadButton button p{font-size:14px;white-space:nowrap}
/* 原生主按钮默认白字；深色主题的浅金底需要深字。只覆盖主按钮前景。 */
.stButton button[kind="primary"]{color:var(--on-accent)}
.stButton button[kind="primary"] p{color:inherit}
.stButton button[kind="primary"]:hover{background:var(--accent-fill);color:var(--on-accent)}
[data-testid="stMetric"]{border:1px solid var(--line);padding:12px;border-radius:8px}
[data-testid="stMetricValue"]{font-size:25px}
[data-testid="stTabs"] [data-baseweb="tab-list"]{gap:24px}
[class^="wv-"],[class*=" wv-"]{font-family:Inter,"Segoe UI","Microsoft YaHei",sans-serif}
.wv-brand{display:flex;gap:12px;align-items:center}
.wv-emblem{display:grid;place-items:center;width:42px;height:46px;border:1px solid var(--line);border-radius:12px;color:var(--gold);background:var(--surface2)}
.wv-brand-name{font-size:25px;font-weight:650;letter-spacing:.12em;line-height:1.4}
.wv-eyebrow{color:var(--muted);font-size:11px;letter-spacing:.2em;text-transform:uppercase;margin-top:2px}
.wv-header{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:3px 0 20px;border-bottom:1px solid var(--line)}
.wv-header-right{text-align:right;color:var(--muted);font-size:13px;line-height:2}
.wv-badge{display:inline-flex;gap:7px;align-items:center;border:1px solid var(--line);border-radius:20px;padding:3px 11px;color:var(--body);font-size:13px;white-space:nowrap}
.wv-badge:before{content:"";height:5px;width:5px;background:var(--muted);border-radius:50%}
.wv-badge.live{color:var(--positive);border-color:var(--line)}.wv-badge.live:before{background:var(--positive)}
.wv-badge.demo{color:var(--gold);border-color:var(--line)}.wv-badge.demo:before{background:var(--gold)}
.wv-intro{display:flex;justify-content:space-between;align-items:end;margin:5px 0 14px}
.wv-intro h1{font-size:24px;font-weight:500;letter-spacing:.03em;margin:0;padding:0}
.wv-intro p{color:var(--muted);font-size:14px;margin:7px 0 0;line-height:1.7}
.wv-overview{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);border-radius:12px;overflow:hidden;background:var(--surface)}
.wv-stat{padding:16px 20px;border-right:1px solid var(--line)}.wv-stat:last-child{border:0}
.wv-stat-label{font-size:12px;letter-spacing:.08em;color:var(--muted);margin-bottom:7px}
.wv-stat-value{font-family:"Segoe UI",sans-serif;font-size:23px;line-height:1.3;color:var(--ink);font-weight:500}
.wv-stat-value small{font-size:14px;color:var(--muted);margin-left:5px}.wv-stat-sub{color:var(--muted);font-size:12px;margin-top:5px;overflow-wrap:anywhere}
.wv-section{display:flex;justify-content:space-between;align-items:center;margin:7px 0 8px;font-size:14px;font-weight:600;letter-spacing:.04em}
.wv-section small{color:var(--muted);font-size:12px;font-weight:400;letter-spacing:.02em}
.wv-factions{display:flex;gap:18px;padding:14px 4px;flex-wrap:wrap}.wv-faction{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--body)}.wv-dot{height:6px;width:6px;border-radius:50%;background:var(--muted)}.wv-faction b{color:var(--ink);font-weight:500;margin-left:5px}
.wv-event{padding:13px 0;border-bottom:1px solid var(--line);line-height:1.8;overflow-wrap:anywhere}
.wv-event:last-child{border:0}.wv-event-head{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--muted);margin-bottom:6px}
.wv-event-head b{color:var(--ink);font-size:14px;font-weight:550}.wv-event-head small{font-size:11px;color:var(--muted);margin-left:auto}
.wv-event-icon{display:grid;place-items:center;width:24px;height:24px;border-radius:7px;background:var(--surface2);color:var(--body);font-size:11px;flex-shrink:0}
.wv-event p{font-size:14px;color:var(--body);margin:0;line-height:1.85;white-space:pre-wrap}
.wv-event.judge{background:#b5a07707;padding:12px;border-radius:7px;margin:7px 0}.wv-event.judge p{color:var(--body);font-size:13px}.wv-event.god p{color:var(--body);font-size:13px}.wv-event.win p{color:var(--gold);font-size:16px}
.wv-empty{padding:45px 25px;text-align:center;border:1px dashed var(--line);border-radius:10px;color:var(--muted);font-size:14px;line-height:2}
.wv-empty strong{display:block;color:var(--ink);font-weight:500;font-size:15px;margin:10px 0}
.wv-reasoning{padding:16px;border:1px solid var(--line);border-radius:10px;background:var(--surface2);margin:10px 0}
.wv-reasoning .wv-label{font-size:12px;color:var(--body);letter-spacing:.05em}.wv-reasoning p{font-size:14px;line-height:1.9;color:var(--body);white-space:pre-wrap;margin:8px 0}
.wv-reasoning .wv-action{border-top:1px solid var(--line);padding-top:10px;color:var(--positive)}
.wv-player{border:1px solid var(--line);border-radius:10px;padding:14px 17px;margin:10px 0;background:var(--surface2);position:relative}
.wv-player b{color:var(--gold);font-size:16px;font-weight:500}
.wv-player p{font-size:13px;color:var(--muted);margin:7px 0 0}
.wv-player.dead{opacity:.58;border-color:rgba(255,69,58,0.25)}
.wv-player.dead:after{content:"OUT";position:absolute;top:12px;right:14px;font-size:11px;font-weight:700;color:#ff453a;border:1px solid rgba(255,69,58,0.4);border-radius:4px;padding:0 5px;background:rgba(255,69,58,0.08)}
.wv-matrix{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.wv-matrix .wv-player{margin:0}.wv-matrix p{line-height:1.8}
.wv-footer{margin-top:22px;padding-top:16px;border-top:1px solid var(--line);display:flex;justify-content:space-between;font-size:11px;color:var(--muted);letter-spacing:.06em}
.st-key-playback [data-testid="stHorizontalBlock"]{gap:.5rem;flex-wrap:wrap}.st-key-playback [data-testid="stColumn"]{min-width:116px!important;flex:1 1 116px!important}
.st-key-workspace [data-testid="stHorizontalBlock"]{align-items:start}
@media(max-width:1100px){[data-testid="stMainBlockContainer"]{padding:2.5rem 1rem 1.5rem}.st-key-workspace>[data-testid="stLayoutWrapper"]>[data-testid="stHorizontalBlock"]{flex-wrap:wrap}.st-key-workspace>[data-testid="stLayoutWrapper"]>[data-testid="stHorizontalBlock"]>[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;min-width:100%!important}.wv-stat{padding:13px}.wv-matrix{grid-template-columns:repeat(3,1fr)}}
@media(max-width:600px){.wv-header-right .wv-session{display:none}.wv-brand-name{font-size:21px}.wv-header{padding-bottom:14px}.wv-overview{grid-template-columns:repeat(2,1fr)}.wv-stat:nth-child(2){border-right:0}.wv-stat:nth-child(-n+2){border-bottom:1px solid var(--line)}.wv-matrix{grid-template-columns:repeat(2,1fr)}.wv-intro h1{font-size:21px}.wv-footer span:last-child{display:none}}
@media(max-width:760px){.st-key-playback [data-testid="stColumn"]{flex:1 1 calc(33.333% - .5rem)!important;min-width:0!important}}
@media(max-width:430px){.st-key-playback [data-testid="stColumn"]{flex:1 1 calc(50% - .5rem)!important}}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}

.wv-progress{display:flex;width:100%;height:31px;border-radius:8px;overflow:hidden;background:var(--surface2);margin:13px 0;border:1px solid var(--line)}
.wv-segment{display:flex;align-items:center;justify-content:center;color:#fff;font-size:13px;font-weight:650;white-space:nowrap;overflow:hidden}
.wv-counts{display:grid;grid-template-columns:repeat(4,1fr);gap:9px;margin-bottom:8px}
.wv-count{padding:10px 11px;border:1px solid var(--line);border-radius:8px;background:var(--surface);font-size:12px;color:var(--body)}
.wv-count strong{display:block;color:var(--ink);font-size:22px;line-height:1.4;margin-top:3px}.wv-count small{font-size:11px;color:var(--muted)}
.wv-count-label{display:flex;align-items:center;gap:6px}.wv-count-note{font-size:12px;color:var(--muted);line-height:1.7;margin-bottom:12px}
.st-key-view_controls [data-testid="stHorizontalBlock"]{flex-wrap:wrap;gap:1rem}.st-key-view_controls [data-testid="stColumn"]{min-width:175px!important;flex:1 1 175px!important}

</style>
"""


def stylesheet(theme="light"):
    from ui import moon_cards, moon_recap, moonlight
    return (STYLE + "<style>" + theme_variables(theme) + moonlight.scene_css()
            + moon_cards.stylesheet() + moon_recap.stylesheet() + "</style>")


def header(engine, *, demo=False, running=False):
    badge, cls = ("示例预览 · 零 API", "demo") if demo else (
        ("对局进行中", "live") if running else ("对局结束", "") if engine and engine.winner
        else ("等待操作", "") if engine else ("本地工作台", ""))
    session = f"SESSION / {engine.game_id[:8].upper()}" if engine and not demo else "12 SEATS · ONE VILLAGE"
    return (f'<div class="wv-header"><div class="wv-brand"><div class="wv-emblem">{icon("wolf",28)}</div>'
            '<div><div class="wv-brand-name">硅基狼村</div><div class="wv-eyebrow">Silicon Wolf Village / AI Arena</div></div></div>'
            f'<div class="wv-header-right"><span class="wv-badge {cls}">{badge}</span>'
            f'<div class="wv-session">{text(session)}</div></div></div>')


def overview(engine, usage, *, demo=False):
    alive = len(engine.alive_seats()) if engine else 12
    phase = engine.phase if engine else "等待入席"
    day = f"第 {engine.day} 天" if engine and engine.day else "准备阶段"
    values = [
        ("ROUND / 当前阶段", day, phase),
        ("PLAYERS / 场上席位", f'{alive}<small>/ 12 存活</small>', "四狼 · 四神 · 四民" if not engine else engine.board_name),
        ("SHERIFF / 当前警长", f"{engine.sheriff:02d} 号" if engine and engine.sheriff else "尚未当选", "警长投票权重 × 1.5"),
        ("USAGE / 已结算用量", "0<small>Token</small>" if demo else f'{int(usage.get("total_tokens",0)):,}<small>Token</small>', "示例数据，不调用模型" if demo else "模型响应返回后计入"),
    ]
    return '<div class="wv-overview">' + ''.join(
        f'<div class="wv-stat"><div class="wv-stat-label">{label}</div><div class="wv-stat-value">{value}</div>'
        f'<div class="wv-stat-sub">{text(sub)}</div></div>' for label, value, sub in values) + '</div>'


def life_badge(alive):
    if alive is None:
        return '<span class="wv-pill">状态未公布</span>'
    if alive:
        return '<span class="wv-pill alive">存活</span>'
    return '<span class="wv-pill dead">已出局</span>'


def _snippet(value, limit=210):
    # Keep user-controlled speeches in one HTML block in Markdown as well as st.html.
    value = " ".join(str(value or "").split())
    return text(value[:limit] + ("…" if len(value) > limit else "")).replace("[", "&#91;").replace("]", "&#93;")


def stage(players, current=None, selected=1, sheriff=None, engine=None, *, hide_roles=False):
    """Only consume the authorized view. Hidden seats have no faction-specific styling."""
    from ui.moonlight import is_night

    phase = engine.phase if engine else "准备中"
    night = is_night(phase)
    latest = {}
    for row in reversed(engine.public_log if engine else ()):
        seat_id = row.get("seat")
        if row.get("kind") == "player" and type(seat_id) is int and seat_id in players:
            latest.setdefault(seat_id, row)
            if len(latest) == len(players):
                break
    seats = []
    for seat in range(1, 13):
        player = players[seat]
        role = "未知" if hide_roles else player.get("role", "未知")
        role_class = config.ROLE_CLASSES.get(role)
        camp = ("unknown" if not role_class else "wolf" if role_class.camp == "狼人"
                else "god" if role in config.GOD_ROLES else "villager")
        dead = player["alive"] is False
        classes = " ".join(["wv-seat", camp, "selected" if seat == selected else "",
                            "speaking" if seat == current else "", "dead" if dead else ""])
        angle = math.radians(-90 + (seat - 1) * 30)
        x, y = 50 + 39 * math.cos(angle), 50 + 36 * math.sin(angle)
        state = ("已出局" if dead else "正在思考 / 发言" if seat == current else
                 "等待入席" if engine is None else "存活" if player["alive"] else "未公布")
        badge = '<span class="wv-sheriff">警长</span>' if sheriff == seat else ""
        shown = "出局" if dead else "行动中" if current == seat else ""
        caption = "" if role == "未知" else text(role)
        last = latest.get(seat, {})
        speech = _snippet(last.get("text")) or "暂无公开发言。"
        where = _snippet(last.get("phase", ""), 50)
        seats.append(
            f'<details name="wv-round" class="{classes}"><summary style="--x:{x:.2f}%;--y:{y:.2f}%" '
            f'aria-label="{seat}号 {text(role)} {state}"><span class="wv-avatar">{seat:02d}{badge}</span>'
            f'<span class="wv-seat-role">{caption}</span><span class="wv-seat-state">{shown}</span></summary>'
            f'<div class="wv-detail"><b>{seat:02d} 号 · {text(role)} · {state}</b>'
            f'<p>{speech}</p><small>{where}　再点席位收起</small></div></details>')
    mode = f"{engine.viewer_seat} 号视角" if engine and getattr(engine, "limited", False) else "全知观战"
    if engine and engine.winner:
        title, cue, detail = f"{engine.winner}获胜", "终局", "可在终局复盘中回看发言与投票。"
    elif current:
        title = f"{current:02d} 号的回合"
        cue, detail = "正在行动", "行动完成后，公开记录会出现在对局动态中。"
        if not night and current in latest:
            cue, detail = "最近一次公开发言", latest[current].get("text", "")
    elif night:
        title, cue, detail = "夜幕降临", "夜间行动", "天亮后，法官将公布昨夜的结果。"
    else:
        title, cue = "白天阶段", "等待下一步行动"
        detail = next((row.get("text", "") for row in reversed(engine.public_log)
                       if row.get("kind") == "judge"), "留意场上的发言与投票。")
    return (f'<div class="wv-stage {"night" if night else "day"}"><div class="wv-ring"></div>'
            f'<div class="wv-stage-top">{icon("eye",16)} {text(mode)}</div>'
            f'<div class="wv-stage-mode">{_snippet(phase, 32)}</div>'
            f'<div class="wv-stage-center"><div class="wv-eyebrow">{cue}</div>'
            f'<h2>{text(title)}</h2><p>{_snippet(detail, 130)}</p></div>' + "".join(seats)
            + '<div class="wv-prompt">点击席位查看公开发言</div></div>')


def factions(engine, *, reveal_counts=None):
    counts = reveal_counts if reveal_counts is not None else getattr(engine, "counts", None)
    if counts is None and not getattr(engine, "limited", False):
        from service.view_projection import faction_counts
        counts = faction_counts(engine)
    total = len(engine.players)
    dead = total-len(engine.alive_seats())
    colors = {"狼人":"#a24158","神职":"#246f73","平民":"#375f91","出局":"#505c6e","身份未公开":"#375f91"}
    parts = counts if counts is not None else {"身份未公开":total-dead,"出局":dead}
    segments=[]
    for label,count in parts.items():
        if count <= 0:
            continue
        width=100*count/total
        segments.append(f'<div class="wv-segment" role="progressbar" aria-label="{label}" aria-valuenow="{count}" '
                        f'aria-valuemin="0" aria-valuemax="{total}" style="width:{width:.4f}%;background:{colors[label]}">'
                        f'{label + " " if width >= 20 else ""}{count}</div>')
    cards=[]
    for label in ("狼人","神职","平民","出局"):
        value = counts[label] if counts is not None else dead if label == "出局" else "?"
        detail = "已出局" if label == "出局" else "当前存活" if counts is not None else f'开局 {engine.initial_counts.get(label,0)} 人 · 存活未知'
        cards.append(f'<div class="wv-count"><div class="wv-count-label"><i class="wv-dot" style="background:{colors[label]}"></i>{label}</div>'
                     f'<strong>{value}</strong><small>{detail}</small></div>')
    note = "按十二席位展示当前阵营存活与出局人数。" if counts is not None else "单一视角：条形只展示存活与出局；不从后台真实身份推断剩余阵营。"
    return ('<div class="wv-progress" aria-label="席位人数分布">'+"".join(segments)+'</div><div class="wv-counts">'
            +"".join(cards)+'</div><div class="wv-count-note">'+note+'</div>')


def event(row):
    kind = row.get("kind", "judge")
    label = f'{row.get("seat", "?"):02d} 号玩家' if kind == "player" and isinstance(row.get("seat"), int) else {"judge":"法官播报","god":"秘密行动 · 全知可见","win":"终局播报"}.get(kind,"对局事件")
    mark = str(row.get("seat", "•")).zfill(2) if kind == "player" else "◇"
    return (f'<article class="wv-event {text(kind)}"><div class="wv-event-head"><span class="wv-event-icon">{text(mark)}</span>'
            f'<b>{text(label)}</b><small>{text(row.get("phase", ""))}</small></div><p>{text(row.get("text", ""))}</p></article>')


def reasoning(row):
    source_label = {"human": "真人提交", "ai": "模型自述"}.get(row.get("actor_source"), "模型自述")
    return (f'<article class="wv-reasoning"><div class="wv-label">{text(row.get("label", "推理记录"))} / {text(source_label)}</div>'
            f'<p>{text(row.get("reasoning", "暂无推理记录"))}</p>'
            f'<p class="wv-action">公开行动 · {text(row.get("speech", ""))}</p></article>')


def empty(title, detail):
    return f'<div class="wv-empty">{icon("moon",30)}<strong>{text(title)}</strong>{text(detail)}</div>'

"""Vote flows and end-of-game highlights from an already authorized projection."""
import re
from collections import defaultdict
from html import escape
from itertools import groupby
from math import isfinite

from engine.roles import ROLE_CLASSES
from engine.vote_labels import zero_reason


def _text(value, limit=4000):
    # The same renderer is used in st.html and in unsafe_allow_html Markdown.
    if not isinstance(value, str):
        return ""
    plain = value[:limit].replace("\r", " ").replace("\n", " ").replace("\x00", "")
    return escape(plain).replace("[", "&#91;").replace("]", "&#93;") + ("…" if len(value) > limit else "")


def _seat(value, *, allow_zero=False):
    if isinstance(value, str) and 1 <= len(value) <= 2 and value.isascii() and value.isdigit():
        value = int(value)
    if type(value) is int and (0 if allow_zero else 1) <= value <= 12:
        return value
    return None


def _seated(mapping):
    if not isinstance(mapping, dict):
        return {}
    return {number: value for key, value in mapping.items() if (number := _seat(key)) is not None}


def _weight(value):
    # A saved aggregate can have numeric strings or a corrupt non-finite value.
    if type(value) not in (str, int, float) or (isinstance(value, str) and len(value) > 32):
        return None
    try:
        amount = float(value)
    except (ValueError, OverflowError):
        return None
    return amount if isfinite(amount) and 0 <= amount <= 1000 else None


def _zero_labels(row):
    # Review archives contain allowlisted labels, while live logs contain source codes.
    sources = _seated(row.get("decision_sources"))
    stored = _seated(row.get("zero_votes"))
    reasons = {zero_reason(code) for code in ("model", "human", "technical_fallback",
                                              "manual_skip", "invalid_target")}
    abstain, missing, unknown = [], [], []
    for voter, target in sorted(_seated(row.get("votes")).items()):
        if _seat(target, allow_zero=True) != 0:
            continue
        label = zero_reason(sources.get(voter))
        if voter not in sources and isinstance(stored.get(voter), str) and stored[voter] in reasons:
            label = stored[voter]
        if label in {"真人玩家主动弃票", "主动弃票"}:
            abstain.append(f"{voter}号")
        elif label == "来源未标注":
            unknown.append(f"{voter}号")
        else:
            reason = "技术失票" if label == "技术性未提交" else label
            missing.append(f"{voter}号（{reason}）")
    notes = []
    if abstain:
        notes.append("主动弃票：" + "、".join(abstain))
    if unknown:
        notes.append("未投票（来源未标注）：" + "、".join(unknown))
    if missing:
        notes.append("、".join(missing) + "；不代表主动弃票")
    return "".join(f'<div>{note}</div>' for note in notes)


def vote_chart(row) -> str:
    """Render the engine's weighted totals without deciding an outcome from plurality."""
    if not isinstance(row, dict):
        row = {}
    title = _text(row.get("title"), 200).lstrip("🎖️⚔🗳 ") or "票型"
    sheriff = _seat(row.get("sheriff"))
    winner = _seat(row.get("winner"))
    totals = {seat: weight for seat, raw in _seated(row.get("totals")).items()
              if (weight := _weight(raw)) is not None}
    by_target = defaultdict(list)
    for voter, target in sorted(_seated(row.get("votes")).items()):
        if seat := _seat(target):
            by_target[seat].append(f"{voter}号" + ("（警长）" if voter == sheriff else ""))

    highest = max(totals.values(), default=0)
    if winner:
        result = "被放逐" if "放逐" in title else "当选警长" if "警长" in title else "胜出"
        outcome = f"{winner}号{result}"
    elif highest and sum(w == highest for w in totals.values()) > 1:
        outcome = "最高票平票"
    elif not highest and not by_target:
        outcome = "本轮无有效票，请查看提交状态。"
    else:
        outcome = "本轮未公布胜出席位"
    parts = [f'<div class="wv-vote"><div class="wv-vote-head"><b>{title}</b><strong>{outcome}</strong></div>']
    # Never recompute a missing aggregate from voter count. The sheriff's vote can be weighted.
    for target in sorted(totals.keys() | by_target.keys(), key=lambda seat: (-totals.get(seat, 0), seat)):
        weight = totals.get(target)
        voted = "、".join(by_target.get(target, [])) or "—"
        number = f"{weight:g} 票" if weight is not None else "票重未记录"
        highlight = " wv-winner" if target == winner else ""
        parts.append(f'<div class="wv-flow{highlight}"><div class="wv-vote-head">'
                     f'<b>{target}号</b><strong>{number}</strong></div>')
        if weight is not None and highest:
            parts.append(f'<div class="wv-bar"><span style="width:{weight / highest * 100:.1f}%"></span></div>')
        parts.append(f'<div class="wv-from">投给此座位的玩家：{voted}</div></div>')
    parts.append(f'<div class="wv-zero">{_zero_labels(row)}</div></div>')
    return "".join(parts)


def _final_seats(players):
    """Count original role groups only where every seat and final status is authorized."""
    seats = _seated(players)
    badges = []
    groups = defaultdict(list)
    for seat, player in sorted(seats.items()):
        if not isinstance(player, dict):
            continue
        role, alive = player.get("role"), player.get("alive")
        known = ROLE_CLASSES.get(role) if isinstance(role, str) else None
        name = role if known else "未知"
        status = "存活" if alive is True else "出局" if alive is False else "状态未知"
        if known and type(alive) is bool:
            group = "狼人" if known.camp == "狼人" else "神职" if known.is_god else "平民"
            groups[group].append(alive)
        badges.append(f'<div><b>{seat:02} 号</b> {name}<small>{status}</small></div>')
    if not badges:
        return ""
    counts = ""
    if sum(map(len, groups.values())) == 12:
        movement = "".join(f"<span>{label} {len(groups[label])} → {sum(groups[label])}</span>"
                           for label in ("狼人", "神职", "平民"))
        counts = f'<div class="wv-balance"><span>开局 → 终局存活</span>{movement}</div>'
    return counts + '<div class="wv-final-seats">' + "".join(badges) + '</div>'


# Only a judge announcement in the format emitted by GameEngine._apply_consolidation
# can set a recommendation. A player's claim never decides the comparison.
_RECOMMENDATION = re.compile(r"(?:📌 )?(?:警长|末位发言者) ([0-9]{1,2})号 归票：建议大家投 ([0-9]{1,2})号。")


def _phase_events(entries):
    parts = []
    recommendation = None
    for kind, group in groupby(entries, key=lambda row: row["kind"]):
        if kind == "player":
            speeches = []
            for row in group:
                seat = _seat(row.get("seat"))
                speaker = f"{seat:02} 号" if seat else "玩家"
                speeches.append(f'<div class="wv-speech"><b>{speaker}</b>{_text(row.get("text"))}</div>')
            parts.append(f'<details class="wv-words"><summary>公开发言 · {len(speeches)} 次</summary>'
                         + "".join(speeches) + '</details>')
        elif kind == "votechart":
            for row in group:
                if recommendation and "放逐" in _text(row.get("title"), 200):
                    voter, target = recommendation
                    votes = [_seat(value, allow_zero=True) for value in _seated(row.get("votes")).values()]
                    votes = [value for value in votes if value is not None]
                    count = votes.count(target)
                    if votes:
                        parts.append(f'<div class="wv-suggestion">{voter}号建议投 {target}号'
                                     f'　·　{len(votes)} 份投票记录中，{count} 人投给 {target}号</div>')
                parts.append(vote_chart(row))
                recommendation = None
        else:
            for row in group:
                message = _text(row.get("text"))
                if kind == "judge" and (match := _RECOMMENDATION.fullmatch(message)):
                    voter, target = map(_seat, match.groups())
                    if voter and target and voter != target:
                        recommendation = voter, target
                if message:
                    parts.append(f'<div class="wv-ruling">{message}</div>')
    return "".join(parts)


def recap_html(rows, winner, *, players=None) -> str:
    """Use only projected public events and the optional matching projected final seats.

    A human or public spectator must never receive the engine, a later replay frame,
    or the identity/reasoning fields inside a public speech row.
    """
    if not isinstance(winner, str) or not winner:
        return ""
    visible = [row for row in (rows if isinstance(rows, (list, tuple)) else ())
               if isinstance(row, dict) and row.get("kind") in ("judge", "player", "votechart", "win")]
    speeches = sum(row["kind"] == "player" for row in visible)
    rounds = sum(row["kind"] == "votechart" for row in visible)
    result = "情侣第三方" if winner == "情侣" else _text(winner, 60) + "阵营"
    parts = ['<div class="wv-recap"><div class="wv-verdict">',
             f'<strong>{result}获胜</strong>',
             f'<span>{rounds} 轮投票 · {speeches} 次发言</span></div>', _final_seats(players)]
    for phase, group in groupby(visible, key=lambda row: _text(row.get("phase"), 100) or "对局记录"):
        events = _phase_events(group)
        if events:
            parts.append(f'<details open class="wv-phase"><summary>{phase}</summary>'
                         f'<div class="wv-sequence">{events}</div></details>')
    parts.append("</div>")
    return "".join(parts)


def stylesheet() -> str:
    """Return CSS for inclusion inside the application's shared style block."""
    return """
.wv-vote,.wv-recap{color:var(--body);font-size:14px;line-height:1.7;overflow-wrap:anywhere}
.wv-vote{padding:14px;border:1px solid var(--line);background:var(--surface);border-radius:10px;margin:10px 0}
.wv-vote-head,.wv-verdict{display:flex;justify-content:space-between;flex-wrap:wrap;gap:4px 12px;align-items:baseline}
.wv-vote-head b,.wv-recap .wv-speech b{color:var(--ink);font-weight:600}
.wv-vote-head strong,.wv-recap .wv-verdict strong,.wv-vote .wv-winner b{color:var(--gold)}
.wv-vote .wv-flow{margin-top:11px;font-variant-numeric:tabular-nums}
.wv-flow .wv-bar{height:7px;border-radius:6px;background:var(--surface2);margin:4px 0;overflow:hidden}
.wv-flow .wv-bar span{display:block;height:100%;border-radius:6px;background:var(--god)}
.wv-winner .wv-bar span{background:var(--gold)}
.wv-vote .wv-from,.wv-vote .wv-zero,.wv-verdict span{font-size:13px;color:var(--muted)}
.wv-zero:not(:empty){border-top:1px solid var(--line);padding-top:9px;margin-top:10px}
.wv-recap .wv-verdict strong{font:700 24px/1.5 "Noto Serif SC","SimSun",serif}
.wv-recap{container-type:inline-size}
.wv-recap .wv-balance{display:flex;flex-wrap:wrap;gap:4px 18px;padding:10px 0;color:var(--ink)}
.wv-final-seats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:10px 0 18px}
@container (min-width:440px){.wv-final-seats{grid-template-columns:repeat(3,minmax(0,1fr))}}
@container (min-width:600px){.wv-final-seats{grid-template-columns:repeat(4,minmax(0,1fr))}}
@container (min-width:890px){.wv-final-seats{grid-template-columns:repeat(6,minmax(0,1fr))}}
@container (max-width:300px){.wv-final-seats>div{font-size:13px;--wv-seat-side:6px}.wv-final-seats>div b{margin-right:4px}}
.wv-final-seats>div{background:var(--surface2);padding:8px var(--wv-seat-side,12px);border-radius:7px}
.wv-final-seats b,.wv-speech b{margin-right:8px;color:var(--gold)}
.wv-final-seats small{display:block;color:var(--muted);font-size:12px}
.wv-recap summary{cursor:pointer;min-height:44px;line-height:1.6;padding:10px 0;color:var(--gold)}
.wv-recap summary:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.wv-recap .wv-phase>summary{font:600 18px/1.6 "Noto Serif SC","SimSun",serif}
.wv-sequence{border-left:1px solid var(--line);margin:0 0 4px 6px;padding:0 0 0 16px}
.wv-ruling{position:relative;padding:5px 0}
.wv-ruling:before{content:"";position:absolute;left:-20px;top:14px;width:7px;height:7px;
background:var(--gold);transform:rotate(45deg)}
.wv-suggestion{color:var(--gold);padding:6px 0;font-weight:600}
.wv-speech{margin:0 0 8px;line-height:1.85;white-space:pre-wrap}
.wv-words summary{color:var(--god)}
"""

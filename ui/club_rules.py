"""Public in-person rules. The dialog never receives a seat, deal or live turn."""

import json
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

import streamlit as st
import streamlit.components.v2 as components

from engine.club_boards import MECHANICAL, PRESETS, TRIAL_BOARDS, board_name, require_playable, rules_for
from ui.role_assets import PORTRAITS, atlas_url, fallback_url, image_script


def board_label(size, board=None):
    rules = rules_for(size, board)
    return f"{size} 人 · {rules.wolves} 狼 {rules.roles.count('平民')} 民 · {board_name(size, board)}"


_SKILLS = {
    "白狼王": "夜里与普狼相认、共同落刀。竞选只能普通自爆。公布昨夜死讯后，可在允许自爆的讨论阶段选一名其他存活玩家，确认后自爆带走。",
    "守墓人": "首夜无结果。此后每晚确认上一白天被投票放逐者的座号和阵营。无人被放逐时没有结果。",
    "平民": "无主动技能。听取发言，参与放逐投票。",
    "狼人": "普狼夜间协商，由一人确认刀口或空刀。首个有效选择生效。白天可在允许的发言阶段自爆。",
    "预言家": "每晚查验一名其他玩家的阵营。可以复验，确认查验结果后结束行动。",
    "通灵师": "每晚查验一名其他玩家的具体身份。可以复验，历史记录保留当夜看到的身份。",
    "女巫": "解药、毒药各一瓶，每晚至多用一瓶。仅首夜可以自救。解药用完后不再得知刀口。",
    "猎人": "夜间确认枪态。符合条件出局时可开枪带走一人，也可以放弃。中毒不能开枪。",
    "守卫": "可自守或空守，不能连续两晚守同一人。挡普通狼刀，不挡毒。同一刀口同守同救仍出局。",
    "机械狼": "独自行动，和普狼互不相认，可能被误刀。不能自爆。任意一夜可学习一名其他存活玩家，全局一次。",
}
_LEARN = {
    "平民": "获得平民的查验伪装，无主动技能。",
    "通灵师": "每晚查验一人的具体身份。",
    "女巫": "独立获得一瓶毒药，没有解药。",
    "猎人": "学习当晚即有枪，出局时按猎人规则处理，中毒不能开枪。",
    "守卫": "每晚可守一人。可自守、不可连守。能挡狼刀和毒，毒药照常消耗，女巫不会被反弹。",
    "狼人": "接刀后可任选一晚额外用一次破盾刀，必须与普通刀选择不同目标。穿守护，不穿解药。",
}
_QUESTIONS = (
    ("同夜学习、查验，先算哪个？",
     "先学后验。3 号机械狼当晚学了女巫，通灵师当晚验 3 号得到女巫。没学时直接验出机械狼。"),
    ("查验记录为什么会变？",
     "新查验反映当夜的伪装，旧结果原样保留。学到神或民仍属狼队，原玩家保留能力。"),
    ("最后一只普狼出局后谁刀人？",
     "机械狼在没有普狼参与落刀的夜晚接刀。末只普狼自爆仍参与最后一夜，机械狼再下一夜接刀。夜里毒死最后普狼也不补刀。"),
    ("接刀后还能用技能吗？",
     "能。先选普通刀，再按提示学习或使用技能。学习猎人当晚生效，其他主动技能从下一夜起使用。"),
    ("双刀怎么救？",
     "女巫有解药时能看到可救的刀口，只能救一人。破盾刀用完后只剩普通刀。空刀时不能单独发动破盾刀。"),
    ("为什么机械狼每晚都要单独验枪？",
     "固定口令保护学习结果。只在本人有对应提示时确认，不要根据口令判断是否有枪。"),
)


_ART = tuple(r for r in PORTRAITS if r in _SKILLS)


def role_skill(role):
    return _SKILLS[role]


def highlights(size, board, election):
    rules = rules_for(size, board)
    badge = "双爆吞警徽" if rules.badge_explosions == 2 else "单爆吞警徽"
    items = [badge if election else "不竞选警长"]
    if rules.dual_guard:
        items.append("守卫双边")
    if "白狼王" in rules.roles:
        items.append("竞选自爆不能带人")
        if "守墓人" in rules.roles:
            items.append("守墓人只查放逐")
    elif "机械狼" in rules.roles:
        items += ["机械狼不能自爆", "先学后验", "破盾刀不穿解药"]
    else:
        items += ["预言家查阵营", "仅首夜可自救"]
        if "猎人" in rules.roles:
            items.append("中毒不能开枪")
    if "守卫" in rules.roles:
        items.append("普通刀同守同救出局")
    return items


def opening_summary(size, board, election):
    # Public configuration only. Never personalize a shared screen or delay a turn.
    tags = "".join(f"<span>{s}</span>" for s in highlights(size, board, election))
    st.html(f'<div class="club-brief"><b>开局速览　{size} 人 · {board_name(size, board)}</b>'
            f'<div>{tags}</div></div>')


def _preset(size, board, election=None):
    rules = rules_for(size, board)
    deck = rules.roles
    mech = "机械狼" in deck
    vote = size >= 10 if election is None else election
    win = ("守卫同时算神和民。狼队获胜须满足两点，真守卫出局，且其余神职或平民全部出局。先后顺序不限。"
           if rules.dual_guard else "有狼存活且神职或平民有一边全部出局，狼队获胜。")
    qa = list(_QUESTIONS if mech else ())
    if rules.dual_guard:
        qa.insert(0, ("只剩守卫一个好人，游戏结束吗？",
                      "继续。守卫在场，两边都还有人。机械狼学守卫后仍只算狼，不能替代真守卫。"))
    if "白狼王" in deck:
        qa.extend([
            ("白狼王能在什么时候带人？", "竞选只能普通自爆。死讯公布后的讨论或放逐 PK 发言时可选择带人，需再次确认。投票、遗言、死亡技能期间不能发动。"),
            ("白狼王出局后一定能带人吗？", "只有主动选择自爆带人才结算。最后一狼先判好人胜。其余情况依次处理被带者、合法猎人开枪和警徽移交，胜负已分就停止。"),
        ])
    if "守墓人" in deck:
        qa.append(("守墓人能查哪些出局者？", "只查上一白天实际被投票放逐的人。平票无人出局、全弃票或自爆中断时无结果。带人、枪击、夜死都不计。"))
    if mech and "守卫" in deck:
        qa.append(("机械狼守的人被女巫毒了呢？",
                   "假设机械狼守 5 号，女巫毒 5 号。盾挡住这瓶毒，毒药消耗，女巫不会被反弹。"))
    if "守卫" in deck:
        qa.append(("守卫和女巫同时救了刀口呢？", "同一人被普通刀命中，又被守护和解救，仍会出局。普通守卫不能挡毒。"))
    if not mech and "猎人" in deck:
        qa.append(("预言家能查到猎人吗？", "查验猎人只会看到好人阵营。可以再次查验，结果保留在自己的记录里。"))
    qa.extend([
        ("女巫可以自救吗？", "仅首夜可以。用过解药后不再获知刀口，每晚最多使用一瓶药。"),
        ("猎人中毒能开枪吗？", "不能。夜里按提示确认枪态，有开枪资格时也可选择不开枪。"),
        ("好人可以弃票吗？", "可以。自动场每轮各投一次，交票后不能修改，票齐才公开票型。真人法官可在确认前更正误记。"),
        ("夜里如何暂停？", "主持人可以直接暂停。电子牌玩家可匿名申请。恢复时请等闭眼和当前角色口令。"),
    ])
    if "猎人" not in deck:
        qa = [(q, a) for q, a in qa if "猎人" not in q]
    return dict(size=size, name=board_name(size, board), board=board, trial=board in TRIAL_BOARDS,
                mech=mech, election=vote,
                roles={r: deck.count(r) for r in dict.fromkeys(deck)}, dual=rules.dual_guard,
                wolves=rules.wolves, order=rules.night_order, tags=highlights(size, board, vote),
                win="狼队全部出局，好人获胜。" + win, qa=qa,
                badge=("首次竞选自爆后次日复选，复选再爆吞警徽。" if rules.badge_explosions == 2
                       else "一次竞选自爆就吞警徽。"))


@lru_cache(maxsize=4)
def widget_source(filename):
    # A component registration belongs to the current Streamlit runtime.
    # Cache only immutable source, never its runtime-bound presenter.
    return (Path(__file__).with_name("club_table_widgets") / filename).read_text(encoding="utf-8")


def _component():
    return components.component(
        "club_trial_guide", isolate_styles=False, html='<section class="cg" aria-label="板子图鉴"></section>',
        css=widget_source("guide.css"), js=image_script() + widget_source("guide.js"),
    )


def _render(key, size=None, board=None, election=None, *, practice=False):
    presets = ([_preset(n, b) for n, b in PRESETS] if size is None else [_preset(size, board, election)])
    available = {r for p in presets for r in p["roles"]}
    payload = dict(presets=presets, practice=practice, atlas=atlas_url(), fallback=fallback_url(),
                   skills={r: dict(index=i, text=_SKILLS[r]) for i, r in enumerate(PORTRAITS) if r in available},
                   learn={r: v for r, v in _LEARN.items() if r in available and "机械狼" in available})
    if "白狼王" in available:
        payload.update(extraAtlas=atlas_url(1), extraFallback=fallback_url(1))
    result = _component()(data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                          key="club_book_" + key, on_practice_change=lambda: None)
    return result.practice if practice else None


def practice_request(value):
    """Guide may launch an isolated demo only, using an existing public preset."""
    if not isinstance(value, Mapping):
        raise ValueError("请重新选择体验板子。")
    if set(value) == {"size", "board", "role"}:
        board = value["board"]
    elif set(value) == {"size", "mechanical", "role"} and type(value["mechanical"]) is bool:
        board = MECHANICAL if value["mechanical"] else None
    else:
        raise ValueError("请选择有效的板子。")
    size, role = value["size"], value["role"]
    require_playable(size, board)
    if board == board_name(size):
        board = None
    roles = rules_for(size, board).roles
    if role is not None and (type(role) is not str or role not in roles):
        raise ValueError("这套板子没有该身份。")
    return size, size >= 10, role, board


def field_guide(*, allow_practice):
    return _render("library" if allow_practice else "members", practice=allow_practice)


@st.dialog("规则速查")
def _quick(key, size, board, election):
    _render(key, size, board, election)


def rules_button(key, size=None, board=None, election=None):
    label = "板子图鉴与常见问题" if size is None else "本局规则与常见问题"
    if st.button(label, icon=":material/menu_book:", key="club_rules_" + key, type="tertiary"):
        if key in ("entry", "members"):
            st.session_state.club_library = True
            st.rerun()
        else:
            _quick(key, size, board, election)

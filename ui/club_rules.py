"""Public in-person rules. The dialog never receives a seat, deal or live turn."""

import streamlit as st

from engine.club_boards import MECHANICAL, SIZES, board_name, roles_for


PRESETS = tuple((n, None) for n in SIZES) + ((12, MECHANICAL),)


def board_label(size, board=None):
    roles = roles_for(size, board)
    wolves = roles.count("狼人") + roles.count("机械狼")
    return f"{size} 人 · {wolves} 狼 {roles.count('平民')} 民 · {board_name(size, board)}"


_SKILLS = {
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


@st.dialog("板子规则与常见问题")
def _guide(size, board, election):
    if size is None:
        size, board = st.selectbox("查看板子", PRESETS, index=len(SIZES) - 1,
                                   format_func=lambda c: board_label(*c), key="club_guide_preset")
    name = board_name(size, board)
    mechanical = name == MECHANICAL
    roles = roles_for(size, board)
    st.subheader(name)
    st.caption(f"{size} 人 · 屠边局 · " + ("警长可选" if election is None else "有警长竞选" if election else "无警长竞选"))
    st.write(" · ".join(f"{r} ×{roles.count(r)}" if roles.count(r) > 1 else r for r in dict.fromkeys(roles)))
    if mechanical:
        st.info("机械狼单独睁眼。通灵师能验具体身份，但机械狼学习后会伪装成学到的身份。")
    else:
        st.write("预言家查阵营，女巫掌握解药和毒药，猎人出局时可能开枪。" +
                 ("守卫每晚可以保护一人。" if "守卫" in roles else "本局没有守卫。"))
    st.markdown("**胜负**　狼队全部出局，好人获胜。神职或平民全部出局，仍有狼存活则狼队获胜。达到胜负条件先结算。")
    with st.expander("身份与技能"):
        for role in dict.fromkeys(roles):
            st.markdown(f"**{role}**　{_SKILLS[role]}")
        if mechanical:
            st.markdown("**机械狼学到什么？**")
            for role, effect in _LEARN.items():
                st.markdown(f"学{role}　{effect}")
    with st.expander("夜晚顺序与死讯"):
        sequence = (["守卫"] if "守卫" in roles else []) + ["普狼"]
        sequence += (["机械狼", "女巫", "通灵师", "猎人验枪", "机械狼验枪"] if mechanical
                     else ["女巫", "预言家", "猎人验枪"])
        st.write(" → ".join(sequence))
        st.write("请在闭眼口令后放下手机，等下一条口令。角色已出局仍保留口令。首夜出局者有遗言。")
        st.write("有竞选时先竞选，再公布昨夜死讯。无竞选时天亮直接公布。")
    with st.expander("警长、自爆与平票"):
        st.write("全员或无人上警，警徽流失。一人上警直接当选。警长放逐票计 1.5 票。")
        st.write("竞选中自爆先留遗言，再公布死讯，处理猎人技能和首夜遗言。" +
                 ("四狼局首次自爆后次日复选，再爆才吞警徽。" if size == 12 else "本局一次自爆就吞警徽。"))
        st.write("普狼可打断他人发言，包括放逐 PK。投票、遗言和处理死亡技能时不能自爆。")
        st.write("放逐平票者依次发言，其余存活玩家复投。再平或全体弃票，无人出局。")
    st.markdown("**常见问题**")
    for question, answer in (_QUESTIONS if mechanical else ()) + (
        ("好人可以弃票吗？", "可以。每轮各投一次，交票后不能修改，票齐才公开票型。"),
        ("可以在夜里暂停吗？", "可以。主持人可直接暂停，自动场玩家可匿名申请。恢复时请等闭眼及当前角色口令。"),
    ):
        with st.expander(question):
            st.write(answer)


def rules_button(key, size=None, board=None, election=None):
    label = "板子图鉴与常见问题" if size is None else "本局规则与常见问题"
    if st.button(label, icon=":material/menu_book:", key="club_rules_" + key, type="tertiary"):
        _guide(size, board, election)

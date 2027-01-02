"""Moonlit identity cards for a single server-authorized seat or a public guide.

The game grants visibility before rendering. The switch is a privacy curtain for
nearby people. Never pass the player collection or a credential to this module.
"""

from base64 import b64encode
from hashlib import sha256


# Hand-drawn in the same coordinate space. No IDs, external resources or
# references between SVGs, so the guide can display multiple copies at once.
_BACK = """
    <circle cx="60" cy="60" r="34" stroke-dasharray="1 4"/>
    <path d="M60 12 96 60 60 108 24 60Z M60 21 87 60 60 99 33 60Z"/>
    <path d="M60 37 63 53 78 60 63 67 60 83 57 67 42 60 57 53Z" fill="#d9b97d"/>
    <path d="M60 49 64 60 60 71 56 60Z" fill="#102637" stroke="none"/>
    <path d="M24 41Q14 60 24 79Q19 60 24 41 M96 41Q106 60 96 79Q101 60 96 41Z"
          fill="#98cecc" stroke="#98cecc"/>
"""

# Skill cues deliberately omit faction counts and team assignments. Cupid's
# links and public claims can change what a player knows during a game.
_CARDS = {
    "机械狼": (
        "独自学习一次。普狼全部离场后接刀。",
        """
        <circle cx="60" cy="60" r="34" stroke="#749ba9" stroke-width="6" stroke-dasharray="5 6"/>
        <path d="M60 39 45 36 28 22 33 56 29 68 43 74 51 91 60 97 69 91 77 74 91 68 87 56 92 22 75 36Z"
              fill="#152d41"/>
        <path d="M28 22 46 51 60 39 74 51 92 22 M60 39V75 M33 56l15 12 3 23m36-35L72 68l-3 23"/>
        <path d="m40 53 14 6-3 5-8-3z m40 0-14 6 3 5 8-3z" fill="#fc895c"/>
        <circle cx="60" cy="80" r="7" fill="#101f2f"/><circle cx="60" cy="80" r="2" fill="#fc895c"/>
        """,
    ),
    "通灵师": (
        "每夜查验具体身份，留意机械狼的伪装。",
        """
        <path d="M24 86Q42 14 60 19Q78 14 96 86L76 78 60 99 44 78Z" fill="#224556"/>
        <path d="M36 76Q60 7 84 76L70 70 60 84 50 70Z" fill="#0a1b30"/>
        <path d="M42 53Q60 36 78 53 60 70 42 53Z" stroke="#adcfc4"/>
        <circle cx="60" cy="53" r="6" fill="#83d9d5"/>
        <path d="m26 36 3 6 5 2-5 2-3 6-3-6-5-2 5-2Z M94 33v16m-6-8h12 M60 20V9" fill="#f2ce92"/>
        <path d="M29 88Q40 81 60 97 80 81 91 88M40 92Q45 91 57 99M80 92Q75 91 63 99"/>
        """,
    ),
    "平民": (
        "听取发言，用选票放逐狼人。",
        """
        <path d="M49 37V28a11 11 0 0 1 22 0v9 M53 34v-6a7 7 0 0 1 14 0v6"/>
        <path d="M33 49 53 33h14l20 16-8 5-4 32 6 9H39l6-9-4-32Z" fill="#193b48"/>
        <path d="M33 49h54M41 54h38M45 86h30M51 33h18M49 54l3 32M71 54l-3 32"/>
        <path d="M60 60q0 6-5 11a6 6 0 1 0 11 0Z" fill="#fad394"/>
        <path d="m23 51 5 2m-7 13 11-2m-8 16 9-6m64-23-5 2m7 13-11-2m8 16-9-6"/>
        """,
    ),
    "狼人": (
        "入夜后与狼队商议袭击目标。",
        """
        <circle cx="67" cy="47" r="29" fill="#a25e4a" stroke="none"/>
        <path d="M16 83 27 68l6 5 11-12 8 14 12-12 10 8 9-6 20 17"
              stroke="#a6d4d2" stroke-width="1.2"/>
        <path d="m25 93 10-21 8-22 4-7 2-21 11 14 11 4 14-11 9 4-12 21-15 7
                 -6 9 15 15-12-3 9 15-21-8-8 6 1-9Z" fill="#0b1928"/>
        <path d="m51 31 6 9-7 5z M58 46l8-1-6 5z M85 29l2 6 7-2
                 M83 39l-8 4-4 6-10 4 M52 58l-6 13 8-3-7 13m10-7 5 9"/>
        """,
    ),
    "白狼王": (
        "白天自爆时可以带走一名玩家。",
        """
        <path d="m35 40-5-18 15 9 3-13 12 9 12-9 3 13 15-9-5 18Z" fill="#745133"/>
        <path d="m60 17 4 6-4 5-4-5Z M37 35h46" fill="#ffdca1"/>
        <path d="m35 46-6-11 4 26-7 15 13-5-5 13 13-3 13 19 13-19 13 3-5-13
                 13 5-7-15 4-26-6 11-8-6H43Z" fill="#b9d4d4" stroke="#ffe3ac"/>
        <path d="m35 46 14 16 6 16 5 11 5-11 6-16 14-16 M60 44v21 M39 67l8 8
                 M81 67l-8 8 M46 57l8 2-2 5-5-2Z M74 57l-8 2 2 5 5-2Z M55 78h10l-5 5Z"
              fill="#0c2537" stroke="#16394c" stroke-width="2.1"/>
        """,
    ),
    "狼美人": (
        "每夜魅惑一人，自己出局时对方殉情。",
        """
        <path d="M46 85Q23 72 24 41l-6-18 22 12q20-13 40 0l22-12-6 18q-1 29-22 43
                 M30 41l8 13 11 7 11 29 11-29 11-7 8-13 M36 47l12 2 2 7-10-2Z
                 M84 47l-12 2-2 7 10-2Z M54 79h12L60 84Z"/>
        <path d="M60 26q-1-8-9-9l-7 7 3 11 13 8 13-8 3-11-7-7Q61 18 60 26Z"
              fill="#86495b"/>
        <path d="M47 24q13 4 16 14m10-13q-9 1-14 7m-2-6q3-6 6-1 M24 66q-7 18 15 20-2-17-15-20Z
                 M96 66q7 18-15 20 2-17 15-20Z M43 92l6-5 2 9m26-4-6-5-2 9"/>
        """,
    ),
    "预言家": (
        "每夜查验一名玩家的阵营。",
        """
        <circle cx="60" cy="51" r="32" fill="#184253"/>
        <path d="M33 50Q60 22 87 50 60 78 33 50Z" fill="#0d2034"/>
        <circle cx="60" cy="50" r="11" stroke="#a9ded7"/>
        <path d="m60 41 2 7 7 2-7 2-2 7-2-7-7-2 7-2Z" fill="#fbdfa0"/>
        <path d="M37 41q6-12 16-14M83 59q-6 12-16 14 M34 76q26 15 52 0l-6 11H40Z
                 M47 87l-8 9h42l-8-9 M20 38l3-5 3 5-3 5Z M94 67l3-5 3 5-3 5Z"/>
        """,
    ),
    "女巫": (
        "解药与毒药各一瓶，分别使用。",
        """
        <path d="M31 33h14v18a20 20 0 1 1-14 0Z" fill="#153b46"/>
        <path d="M26 33h24v6H26Z M32 26h12v7H32Z M37 45v7 M23 62q3-6 8-6"/>
        <path d="M21 68q8-4 15 0t19 0a17 17 0 0 1-34 0Z" fill="#6ebbbb" stroke="#93dbd2"/>
        <path d="M75 43h14v19l14 25-3 6H64l-3-6 14-25Z" fill="#34253e"/>
        <path d="M71 42h22v6H71Z M76 35h12v7H76Z M71 75q7-4 14-1l6-1 8 16H65Z" fill="#a36182"/>
        <path d="M82 12v15m-6-8h12M53 15v8m-4-4h8"/>
        <circle cx="64" cy="30" r="3"/><circle cx="84" cy="66" r="2"/>
        """,
    ),
    "猎人": (
        "被刀或放逐可开枪，被毒时不能开枪。",
        """
        <path d="M25 23q2 7 12 11l22 10q25 11 25 30t13 21L25 23Z" fill="#1a4052"/>
        <path d="M25 23Q21 52 38 68t36 16q15 2 23 11M30 50l4 9m-3-16 2 6
                 M66 46l5 7m0-3 4 9M22 26l6-6m66 78 6-6"/>
        <path d="M25 95 90 30 M76 31l20-7-7 20-2-11Z M28 92l-10-2 13-13 11-2-2 11-13 13Z"
              fill="#acdad8" stroke="#acdad8"/>
        <path d="M24 97 47 74 M37 81h-8m4 4v9 M15 66l5-5m-4 10 6-6 M54 16l5 7"/>
        """,
    ),
    "守卫": (
        "每夜可守护一人，不能连续守同一人。",
        """
        <path d="M60 15Q42 28 22 29q2 46 38 71 36-25 38-71Q78 28 60 15Z" fill="#1e4752"/>
        <path d="M60 23Q45 33 29 35q3 36 31 56 28-20 31-56Q75 33 60 23Z" stroke="#91c9c5"/>
        <path d="M60 25v64M31 42l28 17 30-17 M46 63l14 14 14-14 M46 39l14-6 14 6v12l-14 9-14-9Z"
              fill="#0c2134"/>
        <path d="m60 37 2 7 7 2-7 2-2 7-2-7-7-2 7-2Z" fill="#f9dfae"/>
        <path d="M18 51q3 26 24 41m-17-14 10 7m67-34q-3 26-24 41m17-14-10 7"/>
        """,
    ),
    "守墓人": (
        "查明前一天被放逐玩家的阵营。",
        """
        <path d="M19 84h82M25 90h70M35 84V47a25 25 0 1 1 50 0v37Z" fill="#203947"/>
        <path d="M41 79V47a19 19 0 1 1 38 0v32Z M60 34v23m-9-15h18
                 M52 66h16m-13 5h10 M28 84q0-21-12-32 16 6 16 24
                 M92 84q0-21 12-32-16 6-16 24"/>
        <path d="M72 83V68l9-7 10 7v15Z M69 68h25M75 83h14M78 62q-2-9 3-9t4 9" fill="#0e2331"/>
        <path d="m81 71 3 7-3 2-3-2Z" fill="#ffcd87"/>
        """,
    ),
    "骑士": (
        "白天可决斗一次，选中好人则自己出局。",
        """
        <path d="M22 89Q32 60 55 50L45 40l12 1-5-14 18 3 7-10 2 14 7 12-1 10
                 13 22-10 9-11-11-14-7q-2 13 15 22H30Z" fill="#1b3c48"/>
        <path d="M65 33Q38 11 19 50q13-10 24-7L23 60q13-6 19-6l-7 11
                 M70 37l-2 15 18 18 5 1M70 54l7-2-2 4Z M58 65q-7 11-4 19 M87 79l3 2
                 M29 92h56m-50 5h43 M34 32 27 16l19 9m-9-8 2 4"/>
        """,
    ),
    "丘比特": (
        "开局指定两名玩家结为情侣。",
        """
        <path d="M38 53Q29 35 12 31q-2 11 5 17l10 6-10-2q4 10 19 13l-10 1q6 7 19 6
                 M82 53q9-18 26-22 2 11-5 17l-10 6 10-2q-4 10-19 13l10 1q-6 7-19 6"
              fill="#204550" stroke="#a9d7cf"/>
        <path d="M60 86Q27 60 38 46q11-14 22 1 11-15 22-1 11 14-22 40Z" fill="#8b4755"/>
        <path d="M30 95 89 22 86 35 80 29l9-7Z M43 78l-11 2-9 12 10-1v8l10-11Z
                 M47 47q6-2 9 6M60 16v9M44 21l5 6M75 21l-5 6"/>
        """,
    ),
    "摄梦人": (
        "连续两夜摄梦同一人会使其出局。",
        """
        <circle cx="60" cy="45" r="28" fill="#1e3648"/>
        <path d="M60 19 85 51 41 61 60 19 79 61 35 51Z M45 24 76 24 86 53 60 71
                 34 53Z" stroke="#90bbb8" stroke-width="1"/>
        <path d="M65 30a16 16 0 1 0 8 23q-18 1-8-23Z" fill="#f6d496"/>
        <path d="M36 63v11l-6 6v12l10-7 1-9-5-2-4 13M84 63v11l6 6v12l-10-7-1-9 5-2 4 13
                 M60 74v8l-6 7 6 13 6-13-6-7v15"/>
        """,
    ),
    "恶灵骑士": (
        "查验或毒药可触发一次反伤。",
        """
        <path d="M37 76Q13 58 25 34q1 12 8 13-8-28 18-34-7 15 4 18 8-5 7-17
                 16 7 12 24 14-5 12-14 21 25-2 52" fill="#75404b" stroke="#ef967b"/>
        <path d="M32 53Q60 4 88 53l-8 30-20 15-20-15Z" fill="#122333"/>
        <path d="m34 52 26 10 26-10-7 31-19 15-19-15Z" fill="#3e3841"/>
        <path d="M60 29v32M38 51l14-7m30 7-14-7 M41 60l12 6-2 6-7-2Z
                 M79 60l-12 6 2 6 7-2Z M60 69l4 8h-8Z M48 80l8 7v-5m16-2-8 7v-5M60 81v11"
              fill="#d5806a"/>
        """,
    ),
    "魔术师": (
        "夜间调换两张号码牌，转移当夜行动目标。",
        """
        <path d="M34 54h52l-7 36H41Z" fill="#18253b"/>
        <ellipse cx="60" cy="54" rx="38" ry="9" fill="#162834"/>
        <path d="M36 67q24 6 48 0l-2 7q-22 6-44 0Z" fill="#ac685b"/>
        <ellipse cx="60" cy="90" rx="19" ry="5"/>
        <path d="m31 32 21-10 12 27-21 10Z" fill="#23515a"/>
        <path d="m47 32 6 6-4 10-6-6Z" fill="#a7d9d6"/>
        <path d="m60 28 23 9-11 25-23-9Z" fill="#283449"/>
        <path d="m64 42 7-2-1 8-8 1Z" fill="#fedca3"/>
        <path d="M68 10v11m-5-6h10M23 29v10m-5-5h10 M95 29v13m-6-6h12"/>
        """,
    ),
    "白痴": (
        "白天被放逐时翻牌免死，保留发言但失去投票权。",
        """
        <path d="M31 61q-6-23 11-36 9 11 18 22 9-11 18-22 17 13 11 36Z" fill="#214656"/>
        <path d="M43 56Q60 23 77 56Z" fill="#8b4d5a"/>
        <path d="M30 61h60l-6 12H36Z" fill="#152f40"/>
        <path d="M38 73h44q-2 17-22 21-20-4-22-21Z" fill="#183848"/>
        <circle cx="39" cy="24" r="4" fill="#f7d89a"/><circle cx="60" cy="18" r="4.5" fill="#f7d89a"/>
        <circle cx="81" cy="24" r="4" fill="#f7d89a"/>
        <path d="M47 80q4-4 8 0m10 0q4-4 8 0M52 87q8 5 16 0" stroke="#9cd6d0"/>
        """,
    ),
    "石像鬼": (
        "独狼不进狼窝，每夜查验具体身份，普狼全灭后接刀。",
        """
        <path d="M18 46q16-24 34-12l-6 26-22-3Z M102 46Q86 22 68 34l6 26 22-3Z" fill="#253a4a"/>
        <path d="M44 37l-8-14 14 7h20l14-7-8 14 7 20-11 26-12 10-12-10-11-26Z" fill="#162838"/>
        <path d="M47 52l9 4-2 5-8-3Z M73 52l-9 4 2 5 8-3Z" fill="#f0956a"/>
        <path d="M54 68h12l-6 7Z M34 86h52l-5 10H39Z" fill="#2b4554"/>
        <path d="M60 37v22 M43 60l17 8 17-8 M25 46l18 7 M95 46l-18 7"/>
        """,
    ),
    "噩梦之影": (
        "每夜最先睁眼恐惧一人，使其当夜技能失效。",
        """
        <path d="M24 88q4-42 36-62 32 20 36 62-18-9-36-4-18-5-36 4Z" fill="#1c273d"/>
        <path d="M35 82q5-33 25-47 20 14 25 47-12-7-25-3-13-4-25 3Z" fill="#3a2846"/>
        <path d="M44 55q8-7 16 0q-8 7-16 0Z M60 55q8-7 16 0q-8 7-16 0Z" fill="#f4a87d"/>
        <circle cx="52" cy="55" r="2.2" fill="#101a28"/><circle cx="68" cy="55" r="2.2" fill="#101a28"/>
        <path d="M30 34q15 8 30 0q15 8 30 0 M22 72q19-9 38 0q19-9 38 0" stroke="#9ea8d6"/>
        """,
    ),
    "奇迹商人": (
        "全局一次，夜间赋予一名幸运儿查验、毒药或守护技能。",
        """
        <path d="M28 84l10-38h44l10 38Z" fill="#1a3b48"/>
        <path d="M42 46q18-24 36 0Z" fill="#7c4e3e"/>
        <circle cx="60" cy="52" r="14" fill="#112634" stroke="#f7d996"/>
        <path d="M60 41l3 8 8 3-8 3-3 8-3-8-8-3 8-3Z" fill="#ffe19e" stroke="none"/>
        <path d="M33 73h54 M44 84l4 10h24l4-10 M38 35l5-9m39 9-5-9 M60 22v7"/>
        """,
    ),
}


def role_cue(role):
    """Short public cue, with no private deal or player data."""
    return _CARDS[role][0]


def role_art(role):
    """Return the drawing for a projected label, using a common back if unknown."""
    drawing = _CARDS[role][1] if type(role) is str and role in _CARDS else _BACK
    return (
        '<svg class="wv-role-art" viewBox="0 0 120 120" width="120" height="120" '
        'xmlns="http://www.w3.org/2000/svg" aria-hidden="true" fill="none" '
        'stroke="#f2ce92" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="60" cy="60" r="50" fill="#102737" stroke="#b89560" stroke-width=".85"/>'
        '<circle cx="60" cy="60" r="47" stroke="#729caa" stroke-dasharray="1 5" stroke-width="1"/>'
        '<path d="M60 2l4 8-4 7-4-7Z M60 103l4 7-4 8-4-8Z M2 60l8-4 7 4-7 4Z '
        'M103 60l7-4 8 4-8 4Z" fill="#f6d39c" stroke="none"/>'
        f'{drawing}</svg>'
    )


def _seat_number(seat):
    if type(seat) is not int or not 1 <= seat <= 12:
        raise ValueError("无效席位")
    return seat


def face_html(role, seat=None):
    """A public guide entry when seat is omitted, a private card otherwise."""
    if type(role) is not str or role not in _CARDS:
        role = "未知"
    label = f"{_seat_number(seat)} 号 · " if seat is not None else ""
    if role == "未知":
        title, cue, side = "身份牌", "身份未公开", "back"
    else:
        title, cue, side = role, _CARDS[role][0], "face"
    # Streamlit HTML sanitization strips nested SVG documents. The art is
    # built only from the static paths above and needs no scripts or network.
    image = b64encode(role_art(role).encode("utf-8")).decode("ascii")
    return (
        f'<div class="wv-identity wv-identity-{side}">'
        f'<img alt="" class="wv-role-art" src="data:image/svg+xml;base64,{image}">'
        '<div class="wv-identity-copy">'
        f'<strong>{label}{title}</strong><span>{cue}</span></div></div>'
    )


def render_card(st, role, seat, key) -> bool:
    """Render the caller's own projected role. Key is a stable game identifier."""
    _seat_number(seat)
    if type(role) is not str or role not in _CARDS:
        st.caption(f"{seat} 号 · 身份未公开")
        return False
    # Widget keys are exposed as DOM classes. Keep identifiers out of those
    # classes, and never bind the switch to an action ID or polling revision.
    scope = sha256(str(key).encode("utf-8")).hexdigest()[:24]
    with st.container(horizontal=True, vertical_alignment="center", key=f"wv_hand_{scope}_{seat}"):
        # An empty element would clear the card on every fragment poll and
        # replay its animation. Reserve its position with a stable block.
        slot = st.container(gap=None)
        shown = st.toggle("查看身份牌", key=f"wv_private_card_{scope}_{seat}")
        slot.html(face_html(role if shown else "未知", seat))
        return shown


def stylesheet():
    """CSS shared by the guide and the player's compact, two-sided card."""
    return """
.wv-identity {
    display:flex;
    gap:clamp(8px, 2vw, 16px);
    align-items:center;
    align-self:stretch;
    position:relative;
    isolation:isolate;
    border:1px solid #947851;
    border-radius:10px;
    padding:8px 16px;
    color:#fff2d8;
    background:
        radial-gradient(ellipse at 15% 40%, #224658, transparent 62%),
        linear-gradient(118deg, #142e40, #081724);
    box-sizing:border-box;
    transform-origin:center;
}
.wv-identity::before {
    content:"";
    position:absolute;
    inset:4px;
    pointer-events:none;
    border:1px solid #b79b624d;
    border-radius:6px;
}
.wv-identity .wv-role-art {width:min(88px,34%);height:auto;flex:none;aspect-ratio:1}
.wv-identity .wv-identity-copy {
    display:grid;
    gap:5px;
    line-height:1.55;
}
.wv-identity .wv-identity-copy strong {
    color:#ffe2ad;
    font:600 21px/1.4 "Noto Serif SC","Songti SC","SimSun",serif;
    letter-spacing:.05em;
}
.wv-identity .wv-identity-copy span {color:#d4e7e9;font-size:14px}
[class*="st-key-wv_private_card_"] label {min-height:44px}
[class*="st-key-wv_hand_"] > [data-testid="stLayoutWrapper"] {
    min-width:min(100%,260px);
    max-width:520px;
}
[class*="st-key-wv_hand_"] .wv-identity {min-height:106px}
@media (max-width:520px) {
    [class*="st-key-wv_hand_"] {row-gap:0}
    [class*="st-key-wv_hand_"] .wv-identity {min-height:92px}
}
@media (max-width:680px) {
    .wv-identity {padding:8px 11px}
    .wv-identity .wv-role-art {width:min(68px,34%)}
    .wv-identity .wv-identity-copy strong {font-size:18px}
    .wv-identity .wv-identity-copy span {font-size:13px}
}
@media (prefers-reduced-motion:no-preference) {
    [class*="st-key-wv_hand_"] .wv-identity-face {animation:wv-card-unveil .4s ease-out}
    [class*="st-key-wv_hand_"] .wv-identity-back {animation:wv-card-fold .32s ease-out}
    @keyframes wv-card-unveil {
        from {transform:perspective(850px) rotateY(-90deg)}
        to {transform:perspective(850px) rotateY(0)}
    }
    @keyframes wv-card-fold {
        from {transform:perspective(850px) rotateY(90deg)}
        to {transform:perspective(850px) rotateY(0)}
    }
}
"""

"""The lobby lists public identities from both engines, never a live deal."""

import json

import streamlit.components.v2 as components

from engine.club_boards import PRESETS, WOLF_ROLES, board_name, roles_for
from engine.config import GAME_BOARDS
from engine.roles import ROLE_CLASSES
from ui.club_rules import role_skill, widget_source
from ui.moon_cards import role_cue
from ui.role_assets import PORTRAITS, SHEET_COUNT, atlas_url, fallback_url, image_script


def catalogue():
    club = {}
    for size, board in PRESETS:
        for name in dict.fromkeys(roles_for(size, board)):
            club.setdefault(name, {}).setdefault(board_name(size, board), []).append(size)

    # Artwork order never enables a role in either game's deal or action registry.
    cards = []
    for index, name in enumerate(PORTRAITS):
        ai = [title for title, deck in GAME_BOARDS.items() if name in ROLE_CLASSES and name in deck]
        presets = club.get(name, {})
        if not (ai or presets):
            continue
        if name == "丘比特":
            camp = "特殊"  # The lovers can change Cupid's side after the link.
        elif name in ROLE_CLASSES:
            camp = ROLE_CLASSES[name].camp
        else:
            camp = "狼人" if name in WOLF_ROLES else "好人"
        cards.append(dict(name=name, index=index, camp=camp, ai=ai, club=presets,
                          cue=("线下竞选时只能普通自爆，公布死讯后按讨论阶段提示行动。"
                               if name == "白狼王" and presets else role_cue(name)), skill=role_skill(name) if presets else ""))
    return cards


def render_library():
    # Register on this Streamlit runtime and only once the user opens the guide.
    library = components.component(
        "lobby_role_library", isolate_styles=False,
        html='<section class="swv-library" aria-label="身份图鉴"></section>',
        css=widget_source("library.css"), js=image_script() + "\n" + widget_source("library.js"),
    )
    payload = dict(cards=catalogue(), sheets=[
        dict(url=atlas_url(index), fallback=fallback_url(index)) for index in range(SHEET_COUNT)
    ])
    library(data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), key="lobby_role_library")

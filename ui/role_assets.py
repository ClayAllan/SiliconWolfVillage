"""Public-only illustrated sheets. Slot order is part of the asset format."""
from base64 import b64encode
from functools import lru_cache
from pathlib import Path

from streamlit import runtime

from ui.moon_cards import role_art

PORTRAITS = (
    "狼人", "机械狼", "通灵师", "预言家", "女巫", "猎人", "守卫", "平民",
    "白狼王", "狼美人", "守墓人", "骑士", "丘比特", "摄梦人", "恶灵骑士", "魔术师",
    "白痴", "石像鬼", "噩梦之影", "奇迹商人",
)
_FILES = ("club_roles.jpg", "extra_roles.jpg")
SHEET_COUNT = (len(PORTRAITS) + 7) // 8


@lru_cache(maxsize=2)
def _atlas(index):
    return (Path(__file__).with_name("assets") / _FILES[index]).read_bytes()


def atlas_url(index=0):
    if index >= len(_FILES):
        return fallback_url(index)
    sheet = _atlas(index)
    if runtime.exists():
        path = runtime.get_instance().media_file_mgr.add(sheet, "image/jpeg", f"club-role-art-{index}")
        return "." + path if path.startswith("/media/") else path
    return "data:image/jpeg;base64," + b64encode(sheet).decode("ascii")


@lru_cache(maxsize=4)
def fallback_url(index=0):
    # Use the same 4×2 geometry as the JPEG so fallback never changes roles.
    cells = "".join(
        f'<g transform="translate({i % 4 * 120} {i // 4 * 120})">{role_art(name)}</g>'
        for i, name in enumerate(PORTRAITS[index * 8:index * 8 + 8])
    )
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="480" height="240">{cells}</svg>'
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode("ascii")


@lru_cache(maxsize=1)
def image_script():
    return (Path(__file__).with_name("club_table_widgets") / "portraits.js").read_text(encoding="utf-8") + "\n"

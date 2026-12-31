"""Public avatar assets. No player, game, or role information enters a media URL."""
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path

from streamlit import runtime

from service.club_avatar_ids import AVATARS, NEUTRAL_AVATAR, valid_avatar


NEUTRAL_AVATAR_READER = 1
CATALOG = dict(zip(AVATARS, (
    "枫火赤狐", "雾枝松鼠", "午夜黑猫", "暖炉橘猫", "霜岭雪豹", "蜂蜜棕熊",
    "林间白鹿", "暮羽渡鸦", "古树夜枭", "秋栗小熊猫", "溪岸水獭", "苔原刺猬",
    "风尘剑客", "翠林游侠", "街角诗人", "铜轮钟表匠", "琉璃工匠", "赤霞酒馆主人",
    "灯塔守望者", "银发旅人", "山城信使", "星图绘师", "假面舞者", "风雪船长",
    "星辰幼龙", "桂月白兔", "萤火精灵", "幽蓝灯灵", "水晶海马", "梦境鲸鱼",
    "云团小兽", "冰雪凤凰", "森林树灵", "星光水母", "魔法蘑菇", "极光蝠灵",
), strict=True))
_ROOT = Path(__file__).with_name("assets") / "avatars"
_GROUPS = ("forest", "traveler", "fantasy")


@lru_cache(maxsize=76)
def _asset(path):
    if path == "club_neutral.svg":
        return (_ROOT.parent / path).read_bytes()
    return (_ROOT / path).read_bytes()


def _url(path):
    if not runtime.exists():
        return ""
    try:
        raw = _asset(path)
        mime = "image/svg+xml" if path == "club_neutral.svg" else "image/webp"
        src = runtime.get_instance().media_file_mgr.add(raw, mime, "club-avatar-" + path)
    except (OSError, RuntimeError):
        return ""
    return "." + src if src.startswith("/media/") else src


def sheets():
    sources = {group: group + "_v1.webp" for group in _GROUPS}
    sources[NEUTRAL_AVATAR] = "club_neutral.svg"
    return {group: url for group, path in sources.items() if (url := _url(path))}


def thumbnail(avatar_id):
    if avatar_id == NEUTRAL_AVATAR:
        try:
            return "data:image/svg+xml;base64," + b64encode(_asset("club_neutral.svg")).decode("ascii")
        except OSError:
            return ""
    if not valid_avatar(avatar_id):
        return ""
    try:
        return "data:image/webp;base64," + b64encode(_asset("small/" + avatar_id + ".webp")).decode("ascii")
    except OSError:
        return ""


def avatar_html(avatar_id, size=40):
    """Use public sheets for rosters. Keep an anonymous silhouette behind missing images."""
    size = max(16, min(int(size), 256))
    label = "默认头像"
    image = ""
    if avatar_id == NEUTRAL_AVATAR:
        src = _url("club_neutral.svg")
        if src:
            image = f"url('{src}') center/cover no-repeat,"
    elif valid_avatar(avatar_id):
        label = CATALOG[avatar_id]
        group, number = avatar_id.split("_")
        index = int(number) - 1
        large = size > 64
        src = _url("large/" + avatar_id + ".webp" if large else group + "_v1.webp")
        if src:
            crop = "center/cover" if large else f"{index % 4 * 100 / 3}% {index // 4 * 50}%/400% 300%"
            image = f"url('{escape(src, quote=True)}') {crop} no-repeat,"
    return (f'<span class="c-avatar" role="img" aria-label="{label}" style="display:inline-block;'
            f'width:{size}px;height:{size}px;border-radius:50%;vertical-align:middle;flex:none;'
            f'background:{image}radial-gradient(circle at 50% 35%,#e2ebef 21%,transparent 22%),'
            'radial-gradient(ellipse 36% 36% at 50% 95%,#e2ebef 97%,transparent 100%),#516c7c;'
            'box-shadow:0 0 0 1px #8b9da3"></span>')

"""Public avatar assets. No player, game, or role information enters a media URL."""
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path

from streamlit import runtime

from service.club_profiles import AVATARS, valid_avatar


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


@lru_cache(maxsize=75)
def _asset(path):
    return (_ROOT / path).read_bytes()


def _url(path):
    if not runtime.exists():
        return ""
    try:
        raw = _asset(path)
        src = runtime.get_instance().media_file_mgr.add(raw, "image/webp", "club-avatar-" + path)
    except (OSError, RuntimeError):
        return ""
    return "." + src if src.startswith("/media/") else src


def sheets():
    return {group: url for group in _GROUPS if (url := _url(group + "_v1.webp"))}


def thumbnail(avatar_id):
    if not valid_avatar(avatar_id):
        return ""
    try:
        return "data:image/webp;base64," + b64encode(_asset("small/" + avatar_id + ".webp")).decode("ascii")
    except OSError:
        return ""


def avatar_html(avatar_id, size=40):
    """Use public sheets for rosters. The crescent remains behind a missing image."""
    size = max(16, min(int(size), 256))
    label = "默认头像"
    image = ""
    if valid_avatar(avatar_id):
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
            f'background:{image}radial-gradient(circle at 61% 42%,#153344 33%,transparent 34%),'
            'radial-gradient(circle at 50% 50%,#ffe2a1 42%,#153344 43%);'
            'box-shadow:0 0 0 1px #ac9267"></span>')

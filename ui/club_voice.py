"""Map only public in-person referee prompts to the on-device soundboard."""

from functools import lru_cache
import json
from pathlib import Path
import re

from streamlit import runtime


_ASSETS = Path(__file__).with_name("club_table_widgets")
_LOBBY = {
    "seating": "请按现场座次入座，确认就绪。",
    "cards": "请大家查看并确认自己的身份。",
}
# One line can include a result from the previous turn as well as the new
# instruction. Preserve that order, particularly when dawn leads to election.
_FIXED = {
    **{text: stage for stage, text in _LOBBY.items()},
    "天黑请闭眼。": "dark",
    "守卫请睁眼，选择守护对象。": "guard",
    "守卫请闭眼。狼人请睁眼，相互确认并决定刀口。": "wolf",
    "狼人请睁眼，相互确认并决定刀口。": "wolf",
    "警长竞选顺延至明天。": "postpone",
    "狼人请闭眼。女巫请睁眼，确认是否使用药剂。": "witch",
    "女巫请闭眼。预言家请睁眼，选择查验对象并查看结果。": "seer",
    "预言家请闭眼。猎人请睁眼，查看开枪状态。": "hunter",
    "猎人请闭眼。天亮了，请大家睁眼。": "dawn",
    "猎人请闭眼。": "hunterOff",
    "预言家请闭眼。": "seerOff",
    "守墓人请睁眼，查看昨日报告。": "grave",
    "守墓人请闭眼。": "graveOff",
    "魔术师请睁眼，选择交换两名玩家或不交换。": "magician",
    "魔术师请闭眼。": "magicianOff",
    "摄梦人请睁眼，选择今晚的梦游者。": "dreamer",
    "摄梦人请闭眼。": "dreamerOff",
    "石像鬼请睁眼，确认状态并行动。": "gargoyle",
    "石像鬼请闭眼。": "gargoyleOff",
    "狼美人请睁眼，选择今晚魅惑的对象。": "beauty",
    "狼美人请闭眼。": "beautyOff",
    "噩梦之影请睁眼，选择今晚要恐惧的对象。": "nightmare",
    "噩梦之影请闭眼。": "nightmareOff",
    "奇迹商人请睁眼，选择是否赋予幸运儿技能。": "merchant",
    "奇迹商人请闭眼。": "merchantOff",
    "幸运儿请睁眼，确认状态并行动。": "lucky",
    "幸运儿请闭眼。": "luckyOff",
    # These transitions have different predecessors on the mechanical or trial boards.
    # Match the combined classic prompts above before individual sentences.
    "守卫请闭眼。": "guardOff",
    "狼人请闭眼。": "wolfOff",
    "机械狼请睁眼，确认状态并行动。": "mech",
    "机械狼请闭眼。": "mechOff",
    "女巫请睁眼，确认是否使用药剂。": "witch",
    "女巫请闭眼。": "witchOff",
    "通灵师请睁眼，选择查验对象并查看结果。": "medium",
    "通灵师请闭眼。": "mediumOff",
    "猎人请睁眼，查看开枪状态。": "hunter",
    "机械狼请睁眼，确认开枪状态。": "mechCheck",
    "天亮了，请大家睁眼。": "dawn",
    "现在开始警长竞选，请独立选择是否上警。": "join",
    "现在开始警长复选，请独立选择是否上警。": "reElect",
    "请上警玩家选择是否退水。": "withdraw",
    "现在开始警长投票，请独立投票。": "elect",
    "现在开始警长 PK 投票，请独立投票。": "electPK",
    "现在开始放逐投票，请独立投票。": "vote",
    "现在开始放逐 PK 投票，请独立投票。": "exilePK",
    "请出局玩家查看手机，其他玩家稍候。": "death",
    "本局不设警长。": "noBadge",
    "昨夜是平安夜。": "safe",
    "本轮无人被放逐。": "tie",
    "全员弃票。": "abstain",
    "复投再次平票。": "retied",
    "警徽已撕毁。": "rip",
    "游戏结束，好人阵营获胜。": "good",
    "游戏结束，狼人阵营获胜。": "evil",
}
_NUMBERED = {
    "上警名单为#。": "up #",
    "#退水。": "# down",
    "#当选警长，放逐票计一票半。": "# badge",
    "请#进行警上发言，说完请点结束发言。": "# speak",
    "请#进行白天发言，说完请点结束发言。": "# speak",
    "请#进行遗言，说完请点结束发言。": "# last",
    "请#进行警长竞选 PK 发言，说完请点结束发言。": "# pk",
    "请#进行放逐 PK 发言，说完请点结束发言。": "# pk",
    "请#提出归票建议。": "# rec",
    "#建议放逐#。": "# suggest #",
    "#平票，进入 PK。": "# tied",
    "昨夜出局的是#。": "dead #",
    "#被放逐。": "# exiled",
    "#猎人开枪，#出局。": "# shoot # out",
    "#开枪，#出局。": "# fire # out",
    "请#处理警徽。": "# transfer",
    "警徽移交给#。": "move #",
    "请警长#决定发言顺序。": "# order",
    "#狼人自爆，白天结束。": "# boom",
    "#自爆，白天结束。": "# explode",
    "#出局。": "# out",
    "#狼人自爆。": "# boomElection",
    "#翻牌白痴，免除放逐并失去投票权。": "# idiotFlip",
    "#翻牌白痴，免除放逐，失去投票权与警徽。": "# idiotFlipBadge",
    "#殉情出局。": "# martyr",
    "#翻牌骑士，决斗#。": "# knightDuel #",
    "#出局，白天结束。": "# duelEnd",
    "#以死谢罪。": "# duelFail",
    "请#继续白天发言，说完请点结束发言。": "# resumeSpeak",
    "请#继续放逐 PK 发言，说完请点结束发言。": "# resumeSpeak",
}
# Separate eye-closing from the next role's instructions. A resumed night
# calls only the current role and a small board never calls an absent guard.
_LEAD = {"wolf": "guardOff", "witch": "wolfOff", "seer": "witchOff",
         "hunter": "seerOff", "dawn": "hunterOff"}
# A final wolf can end the game before the selected target actually dies.
# Only speak a second seat if the referee published the matching result.
_KING = re.compile(r"([1-9]|1[0-2])号白狼王自爆，白天结束。(?:\1号白狼王带走([1-9]|1[0-2])号。)?")
_SEATS = re.compile(r"[0-9]+号(?:、[0-9]+号)*")


def _clips(text):
    """Resolve a single line or leave it for local speech synthesis."""
    if text in _FIXED:
        clip = _FIXED[text]
        return [_LEAD[clip], clip] if "请闭眼。" in text and clip in _LEAD else [clip]
    template = _NUMBERED.get(_SEATS.sub("#", text))
    if not template:
        return []
    groups = iter(_SEATS.findall(text))
    clips = []
    for part in template.split():
        if part == "#":
            clips.extend("s" + seat[:-1] for seat in next(groups).split("、"))
        else:
            clips.append(part)
    return clips


def public_cue(view):
    stage = view["stage"]
    game = view.get("game") or {}
    prompt = _LOBBY.get(stage, "") if not game else game["prompt"]
    prompt = _KING.sub(lambda m: f"{m[1]}号自爆，白天结束。" + (f"{m[2]}号出局。" if m[2] else ""), prompt)
    rest = view.get("break_state") or {}
    lines = []
    while prompt:
        # Match the combined instruction before splitting ordinary sentences.
        line = next((s for s in _FIXED if prompt.startswith(s)), None)
        if not line:
            line = prompt[:prompt.index("。") + 1] if "。" in prompt else prompt
        lines.append({"text": line, "clips": _clips(line)})
        prompt = prompt[len(line):]
    remaining = game.get("remaining")
    return {
        "overdue": stage == "playing" and (
            remaining == 0 or (remaining is None and game.get("elapsed", 0) >= 60)
        ),
        "turn": game["turn"] if stage == "playing" else stage,
        "lines": lines,
        "paused": view["paused"],
        "breakPhase": "overdue" if rest.get("overdue") else rest.get("phase", "live"),
        "requested": bool(rest.get("requested")),
        "night": bool(game.get("night")),
        "warning": bool(game.get("speaker") and 0 < (game.get("remaining") or 0) <= 10),
    }


@lru_cache(maxsize=1)
def _bank():
    clips = json.loads((_ASSETS / "host.json").read_text(encoding="utf-8"))
    return (_ASSETS / "host.mp3").read_bytes(), clips


@lru_cache(maxsize=1)
def _reminder():
    return (_ASSETS / "reminder.mp3").read_bytes()


@lru_cache(maxsize=1)
def _mechanical_bank():
    return ((_ASSETS / "mechanical.mp3").read_bytes(),
            json.loads((_ASSETS / "mechanical.json").read_text(encoding="utf-8")))


def sound_bank(*, include_mechanical=False):
    # The same content-addressed media URL is served as for st.audio. Don't
    # resend a base64 soundtrack every time the table polls.
    try:
        data, clips = _bank()
        url = runtime.get_instance().media_file_mgr.add(data, "audio/mpeg", "club-host")
    except (AttributeError, OSError, RuntimeError, ValueError):
        return {"url": "", "clips": {}}
    try:
        reminder = runtime.get_instance().media_file_mgr.add(
            _reminder(), "audio/mpeg", "club-reminder"
        )
    except (AttributeError, OSError, RuntimeError, ValueError):
        reminder = ""
    result = {"url": url, "clips": clips, "reminderUrl": reminder}
    if include_mechanical:
        try:
            extra, offsets = _mechanical_bank()
            result["extraUrl"] = runtime.get_instance().media_file_mgr.add(
                extra, "audio/mpeg", "club-mechanical"
            )
            result["extraClips"] = offsets
        except (AttributeError, OSError, RuntimeError, ValueError):
            pass  # The player can still use local speech for the full prompt.
    return result

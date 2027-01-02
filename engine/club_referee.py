"""Face-to-face referee for the club's in-person boards.

The club owns authentication, seating, clocks, locking and the deal. Callers
must verify the current table generation and turn under that lock before act().
Only view() is meant to leave the server. The full timeline is for settlement.
"""

from collections import Counter
from math import ceil
from random import randint

from engine.club_boards import PACK_ROLES, require_playable, rules_for
from engine.club_mechanical import MechanicalWolf, Medium, settle as settle_mechanical
from engine.game_engine import GameEngine
from engine.roles import BaseRole, Werewolf, create_role


# A minimum interval even if the role is out or has no usable ability. A player
# can take longer, but the clock never decides a missing human action.
_NIGHT = {
    "guard": ("守卫", 14, "天黑请闭眼。守卫请睁眼，选择守护对象。"),
    "wolf": ("狼人", 24, "守卫请闭眼。狼人请睁眼，相互确认并决定刀口。"),
    "witch": ("女巫", 18, "狼人请闭眼。女巫请睁眼，确认是否使用药剂。"),
    "seer": ("预言家", 15, "女巫请闭眼。预言家请睁眼，选择查验对象并查看结果。"),
    "hunter": ("猎人", 10, "预言家请闭眼。猎人请睁眼，查看开枪状态。"),
}
_MECHANICAL_NIGHT = {
    "guard": _NIGHT["guard"],
    "wolf": _NIGHT["wolf"],
    "mechanic": ("机械狼", 24, "狼人请闭眼。机械狼请睁眼，确认状态并行动。"),
    "witch": ("女巫", 18, "机械狼请闭眼。女巫请睁眼，确认是否使用药剂。"),
    "medium": ("通灵师", 15, "女巫请闭眼。通灵师请睁眼，选择查验对象并查看结果。"),
    "hunter": ("猎人", 10, "通灵师请闭眼。猎人请睁眼，查看开枪状态。"),
    "mechanic_gun": ("机械狼", 10, "猎人请闭眼。机械狼请睁眼，确认开枪状态。"),
}
_NIGHT_OPEN = {
    "nightmare": ("噩梦之影", 15, "噩梦之影请睁眼，选择今晚要恐惧的对象。"),
    "merchant": ("奇迹商人", 18, "奇迹商人请睁眼，选择是否赋予幸运儿技能。"),
    "lucky": ("幸运儿", 15, "幸运儿请睁眼，确认状态并行动。"),
    "guard": ("守卫", 14, "守卫请睁眼，选择守护对象。"),
    "magician": ("魔术师", 18, "魔术师请睁眼，选择交换两名玩家或不交换。"),
    "dreamer": ("摄梦人", 15, "摄梦人请睁眼，选择今晚的梦游者。"),
    "wolf": ("狼人", 24, "狼人请睁眼，相互确认并决定刀口。"),
    "mechanic": ("机械狼", 24, "机械狼请睁眼，确认状态并行动。"),
    "gargoyle": ("石像鬼", 18, "石像鬼请睁眼，确认状态并行动。"),
    "beauty": ("狼美人", 15, "狼美人请睁眼，选择今晚魅惑的对象。"),
    "witch": ("女巫", 18, "女巫请睁眼，确认是否使用药剂。"),
    "seer": ("预言家", 15, "预言家请睁眼，选择查验对象并查看结果。"),
    "medium": ("通灵师", 15, "通灵师请睁眼，选择查验对象并查看结果。"),
    "grave": ("守墓人", 12, "守墓人请睁眼，查看昨日报告。"),
    "hunter": ("猎人", 10, "猎人请睁眼，查看开枪状态。"),
    "mechanic_gun": ("机械狼", 10, "机械狼请睁眼，确认开枪状态。"),
}
_NIGHT_PHASES = {
    "噩梦之影": "nightmare", "奇迹商人": "merchant", "幸运儿": "lucky",
    "守卫": "guard", "魔术师": "magician", "摄梦人": "dreamer",
    "狼人": "wolf", "普狼": "wolf", "机械狼": "mechanic", "石像鬼": "gargoyle",
    "狼美人": "beauty", "女巫": "witch", "预言家": "seer", "通灵师": "medium",
    "猎人验枪": "hunter", "机械狼验枪": "mechanic_gun", "守墓人": "grave",
}


def _build_night_roles(night_order):
    roles = {}
    prev_label = None
    for step in night_order:
        phase = _NIGHT_PHASES[step]
        label, seconds, cue = _NIGHT_OPEN[phase]
        prefix = "天黑请闭眼。" if prev_label is None else f"{prev_label}请闭眼。"
        roles[phase] = (label, seconds, prefix + cue)
        prev_label = label
    return roles
_ELECTION = {"join", "election_speech", "withdraw", "election_pk"}
_DISCUSSION = {"order", "speech", "recommend", "exile_pk"}
_BALLOTS = {"election_vote", "election_runoff", "vote", "exile_runoff"}
_PROGRESS = _BALLOTS | {"join", "withdraw"}
_SPEECHES = {
    "election_speech": "警上发言", "election_pk": "警长竞选 PK 发言",
    "speech": "白天发言", "exile_pk": "放逐 PK 发言", "last_words": "遗言",
}


def _numbers(seats):
    return "、".join(f"{s}号" for s in seats) or "无"


def _action(name, label, options=()):
    return {
        "action": name, "label": label,
        "choices": [{"value": n, "label": text} for n, text in options],
    }


def _targets(seats, zero=None):
    return [(s, f"{s}号") for s in seats] + ([(0, zero)] if zero else [])


class _Idiot(BaseRole):
    role_name = "白痴"

    def __init__(self, seat):
        super().__init__(seat)
        self.revealed = False


class _Gargoyle(Werewolf):
    role_name = "石像鬼"

    def __init__(self, seat):
        super().__init__(seat)
        self.has_knife = False
        self.checks = []


class _Nightmare(Werewolf):
    role_name = "噩梦之影"

    def __init__(self, seat):
        super().__init__(seat)
        self.last_feared = None


class _Merchant(BaseRole):
    role_name = "奇迹商人"

    def __init__(self, seat):
        super().__init__(seat)
        self.used = False


_LUCKY_SKILL_NAMES = {1: ("seer", "查验"), 2: ("poison", "毒药"), 3: ("guard", "守护")}


class _ClubGame(GameEngine):
    """Use the dealt seats for settlement and win checks on smaller tables."""

    def __init__(self, rules):
        super().__init__(None, memory_only=True)
        self.rules = rules

    def alive_seats(self):
        return [s for s, player in self.players.items() if player["alive"]]

    def check_winner(self):
        winner = super().check_winner()
        # The real dual-side role keeps both sides alive on 11-seat presets.
        # A learned ability never changes the seat's original role.
        dual = self.rules.dual_role or ("守卫" if self.rules.dual_guard else None)
        if winner == "狼人" and dual and self.players[self.role_seats[dual]]["alive"]:
            return None
        return winner


class Referee:
    """Synchronize private simultaneous choices and in-person speech.

    Use the canonical engine for night settlement, roles, weighted
    counts and terminal checks. No prompts, model calls or online game saves.
    """

    def __init__(self, roles, now, *, election=True, night_spacing=False, board=None):
        if (not isinstance(roles, (list, tuple)) or not all(type(r) is str for r in roles)
                or type(election) is not bool):
            raise ValueError("请核对自动法官的身份配置与警长设置。")
        require_playable(len(roles), board)
        rules = rules_for(len(roles), board)
        if Counter(roles) != Counter(rules.roles):
            raise ValueError("请核对自动法官的身份配置与警长设置。")
        g = self._game = _ClubGame(rules)
        self._seats = range(1, len(roles) + 1)
        # The table has already dealt in seat order. setup() would reshuffle.
        g.players = {s: {"role": r, "alive": True} for s, r in enumerate(roles, 1)}
        local = {"通灵师": Medium, "机械狼": MechanicalWolf, "白痴": _Idiot, "石像鬼": _Gargoyle,
                 "噩梦之影": _Nightmare, "奇迹商人": _Merchant}
        g.roles = {s: local[r](s) if r in local else create_role(r, s) for s, r in enumerate(roles, 1)}
        g.role_seats = {r: s for s, r in enumerate(roles, 1) if r not in ("狼人", "平民")}
        # The pack is a visibility/action group. Victory uses the actual camp.
        g.wolves = [s for s in self._seats if roles[s-1] in PACK_ROLES]
        self._mechanic = g.roles.get(g.role_seats.get("机械狼"))
        self._gargoyle = g.roles.get(g.role_seats.get("石像鬼"))
        self._idiot = g.roles.get(g.role_seats.get("白痴"))
        self._nightmare = g.roles.get(g.role_seats.get("噩梦之影"))
        self._ghost = g.roles.get(g.role_seats.get("恶灵骑士"))
        self._merchant = g.roles.get(g.role_seats.get("奇迹商人"))
        self._lucky_seat = None
        self._lucky_skill = None
        self._lucky_used = False
        self._lucky_checks = []
        self._last_dream = None
        self._magic_used = set()
        self._duel_ended_day = False
        self._resume_day = None
        self._night_roles = _build_night_roles(rules.night_order)
        self._seer = g.role_seats["通灵师" if self._mechanic else "预言家"]
        g.published_alive = dict.fromkeys(self._seats, True)
        self.timeline = []
        self._public = []
        self._private = {s: [] for s in self._seats}
        self._inspections = []
        self._news = []
        self._last_wolf = None
        self._exiled = None
        self._deaths = {}
        self._election = "first" if election else None
        self._tally = None
        self.fast_demo = False
        # The live table and its examples provide pacing. Rules-only simulations
        # can advance with a synthetic clock without a playback device.
        self._night_spacing = night_spacing
        self.turn = 0
        self._night(now)

    def _seat(self, seat):
        if type(seat) is not int or seat not in self._seats:
            raise ValueError("请使用本场已确认的座位。")

    @property
    def winner(self):
        return self._game.winner

    def _alive(self):
        return self._game.alive_seats()

    def _record(self, text, *, public=False, say=False):
        line = f"第{self._game.day}天 · {text}"
        self.timeline.append(line)
        if public:
            self._public.append(line)
        if say:
            self._news.append(text)

    def _publish(self, text, *, say=True):
        self._record(text, public=True, say=say)

    def _enter(self, now, phase, title, prompt, required=(), *, seconds=None, speaker=None):
        self.turn += 1
        self.phase, self.title, self.speaker = phase, title, speaker
        self._required, self._answers = list(required), {}
        self._started = now
        self._until = None if seconds is None else now + seconds
        self._transition_at = None
        self.prompt = "".join(self._news) + prompt
        self._news.clear()

    def _end_if_won(self, now):
        g = self._game
        g.winner = g.check_winner()
        if not g.winner:
            return False
        self._publish(f"游戏结束，{g.winner}阵营获胜。")
        self._enter(now, "end", "游戏结束", "")
        return True

    def _night(self, now):
        g = self._game
        # Only a concluded exile ballot sets _exiled. Consume it once,
        # so an interrupted day or a draw cannot reuse an older result.
        g.last_exiled_seat = self._exiled
        g.last_exiled_camp = g.roles[self._exiled].camp if self._exiled else None
        self._exiled = None
        g.day += 1
        g.night = {}
        self._deaths = {}
        self._night_step(next(iter(self._night_roles)), now)

    def _night_step(self, phase, now):
        g = self._game
        role, seconds, prompt = self._night_roles[phase]
        self._note_start = {s: len(self._private[s]) for s in self._seats}
        alive = self._alive()
        if phase == "wolf":
            required = [s for s in g.wolves if (s in alive or s == self._last_wolf)
                        and not (g.day == 1 and self._nightmare and s == self._nightmare.seat)]
            if self._mechanic:
                self._mechanic.has_knife = not required
            if self._gargoyle:
                self._gargoyle.has_knife = not required
            feared = g.night.get("feared")
            if g.day == 1 and self._nightmare and feared in required:
                g.night["wolf_feared"] = True
            for s in required:
                if s == self._last_wolf:
                    self._private[s].append("自爆后，你仍可参与本夜最后一次狼队讨论与落刀。")
                if g.night.get("wolf_feared"):
                    self._private[s].append(f"第{g.day}夜 · 噩梦之影首夜误恐狼队友，今晚狼队无法落刀。")
                else:
                    self._private[s].append(f"第{g.day}夜 · 狼队行动席位为{_numbers(required)}。")
        elif phase == "lucky":
            required = [self._lucky_seat] if (self._lucky_seat in alive and not self._lucky_used) else []
            if required:
                skill_cn = {"seer": "查验", "poison": "毒药", "guard": "守护"}[self._lucky_skill]
                self._private[self._lucky_seat].append(f"第{g.day}夜 · 你是幸运儿，拥有一次【{skill_cn}】技能。")
        else:
            actor = g.role_seats[role]
            required = [actor] if actor in alive else []
            feared = g.night.get("feared")
            if phase == "nightmare" and required:
                self._previous_fear = self._nightmare.last_feared
            if phase == "merchant" and required and self._merchant.used:
                required = []
            if phase == "guard" and required:
                self._previous_guard = g.roles[actor].last_guarded
                if feared == actor:
                    self._private[actor].append(f"第{g.day}夜 · 你被噩梦之影恐惧，今晚守护失效。")
            if phase == "dreamer" and required:
                self._previous_dream = self._last_dream
            if phase == "beauty" and required:
                self._previous_charm = g.roles[actor].charm_target
            if phase == "mechanic" and required:
                status = "已继承狼刀" if self._mechanic.has_knife else "尚未继承狼刀"
                self._private[actor].append(f"第{g.day}夜 · 你{status}。")
            if phase == "gargoyle" and required:
                status = "已继承狼刀" if self._gargoyle.has_knife else "尚未继承狼刀"
                self._private[actor].append(f"第{g.day}夜 · 你{status}。")
            if phase == "mechanic_gun" and self._mechanic.learned != "猎人":
                required = []
            if phase in ("hunter", "mechanic_gun") and required:
                status = "具备开枪能力" if self._can_shoot(actor) else "不能开枪"
                self._private[actor].append(f"第{g.day}夜 · 你{status}。")
            if phase == "seer" and required and feared == actor:
                self._private[actor].append(f"第{g.day}夜 · 你被噩梦之影恐惧，今晚无法查验。")
            if phase == "witch" and required:
                witch = g.roles[actor]
                if feared == actor:
                    self._private[actor].append(f"第{g.day}夜 · 你被噩梦之影恐惧，今晚无法使用药剂。")
                elif not witch.antidote_available and not witch.poison_available:
                    required = []
                else:
                    kills = self._rescuable(actor)
                    if witch.antidote_available:
                        if kills:
                            self._private[actor].append(f"第{g.day}夜 · 刀口为{_numbers(kills)}。两瓶药本夜最多用一瓶。")
                        else:
                            self._private[actor].append(f"第{g.day}夜 · 今晚没有可救的目标。仅首夜可以自救。")
                    else:
                        self._private[actor].append(f"第{g.day}夜 · 解药已用，不能查看刀口。")
        if self._night_spacing:
            # Cover one 1.5s poll, the eye-closing clip (including the initial
            # howl at nightfall) and a full 3s gap. Preserve the action window.
            # Reserve another second for the longer closing calls of 3/4-character roles.
            order = list(self._night_roles)
            idx = order.index(phase)
            prev_phase = order[idx - 1] if idx > 0 else None
            long_close = prev_phase in ("mechanic", "medium", "grave", "magician", "dreamer", "gargoyle", "beauty",
                                        "nightmare", "merchant", "lucky")
            handoff = 8 if long_close else 7
            now += (9 if prompt.startswith("天黑") else handoff) + 6 * len(self._news)
        self._enter(now, phase, f"第{g.day}夜 · {role}", prompt, required, seconds=seconds)

    def closing(self, now):
        return self.phase == "closing" or (self.phase in self._night_roles and now < self._started)

    def _map_target(self, seat):
        swap = self._game.night.get("magic_swap")
        if not seat or not swap:
            return seat
        a, b = swap
        return b if seat == a else a if seat == b else seat

    def _night_resolution(self):
        g = self._game
        if self._mechanic:
            return settle_mechanical(g.night), False
        deaths = {}
        feared = g.night.get("feared")
        actual_kill = self._map_target(g.night.get("wolf_kill"))
        raw_guard = g.night.get("guard_target")
        actual_guard = self._map_target(raw_guard) if raw_guard and feared != g.role_seats.get("守卫") else None
        lucky_guard = g.night.get("lucky_guard")
        actual_poison = self._map_target(g.night.get("witch_poison"))
        lucky_poison = g.night.get("lucky_poison")
        saved = g.night.get("witch_save")
        dream = g.night.get("dream_target")
        ghost_seat = self._ghost.seat if self._ghost else None
        reflected = bool(self._ghost and self._ghost.has_reflected)
        triggered_reflect = False
        if actual_kill and actual_kill != dream and actual_kill != ghost_seat:
            guarded = actual_kill in (actual_guard, lucky_guard)
            if guarded == (actual_kill == saved):
                deaths[actual_kill] = "wolf"
        if actual_poison and actual_poison != dream:
            if actual_poison == ghost_seat and not reflected:
                reflected = triggered_reflect = True
                witch_seat = g.role_seats.get("女巫")
                if witch_seat and g.players[witch_seat]["alive"] and witch_seat != dream:
                    deaths[witch_seat] = "reflect"
            else:
                deaths[actual_poison] = "poison"
        if lucky_poison and lucky_poison != dream:
            if lucky_poison == ghost_seat and not reflected:
                reflected = triggered_reflect = True
                if self._lucky_seat and g.players[self._lucky_seat]["alive"] and self._lucky_seat != dream:
                    deaths[self._lucky_seat] = "reflect"
            else:
                deaths[lucky_poison] = "poison"
        seer_check = g.night.get("seer_check")
        if seer_check and ghost_seat and self._map_target(seer_check[0]) == ghost_seat and not reflected:
            reflected = triggered_reflect = True
            seer_seat = g.role_seats.get("预言家")
            if seer_seat and g.players[seer_seat]["alive"] and seer_seat != dream:
                deaths[seer_seat] = "reflect"
        backfire = g.night.get("merchant_backfire")
        if backfire and g.players[backfire]["alive"]:
            deaths[backfire] = "backfire"
        if dream and dream == self._last_dream:
            deaths[dream] = "dream"
        dreamer_seat = g.role_seats.get("摄梦人")
        if dreamer_seat in deaths and dream and dream not in deaths:
            deaths[dream] = "dream"
        beauty_seat = g.role_seats.get("狼美人")
        if beauty_seat in deaths:
            charmed = g.roles[beauty_seat].charm_target
            if charmed and g.players[charmed]["alive"] and charmed not in deaths:
                deaths[charmed] = "charm"
        return deaths, triggered_reflect

    def _settle_night_map(self):
        return self._night_resolution()[0]

    def _can_shoot(self, hunter):
        g = self._game
        if g.night.get("feared") == hunter:
            return False
        cause = self._settle_night_map().get(hunter, "wolf")
        return cause not in ("poison", "dream", "charm", "reflect", "backfire") and g.roles[hunter].has_death_action(g, cause)

    def _rescuable(self, witch):
        """The witch only sees a knife target she may legally save."""
        g = self._game
        if not g.roles[witch].antidote_available or g.night.get("feared") == witch:
            return []
        kill = self._map_target(g.night.get("wolf_kill"))
        if self._ghost and kill == self._ghost.seat:
            return []
        return sorted(target for target in (kill, g.night.get("pierce"))
                      if target and (target != witch or g.day == 1))

    def _role_info(self, seat):
        """Return fresh, seat-scoped night details, never an engine-owned collection."""
        phase, g = self.phase, self._game
        if not seat or phase not in self._night_roles:
            return None
        if phase == "wolf":
            if seat not in self._required:
                return None
            wolves = [{"seat": s, "alive": g.published_alive[s], "lastNight": s == self._last_wolf}
                      for s in g.wolves if not (g.day == 1 and self._nightmare and s == self._nightmare.seat)]
            return {"kind": phase, "wolves": wolves, "total": len(wolves),
                    "alive": sum(w["alive"] for w in wolves)}
        if phase == "lucky":
            if seat != self._lucky_seat or not g.players[seat]["alive"] or self._lucky_used:
                return None
            return {"kind": "lucky", "skill": self._lucky_skill,
                    "checks": [{"round": d, "target": t, "camp": c} for d, t, c in self._lucky_checks]}
        if seat != g.role_seats[self._night_roles[phase][0]] or not g.players[seat]["alive"]:
            return None
        if phase == "nightmare":
            return {"kind": "nightmare", "previous": (self._previous_fear or 0) if g.day > 1 else None}
        if phase == "merchant":
            return {"kind": "merchant", "used": self._merchant.used, "skill": g.night.get("merchant_skill")}
        if phase == "grave" and not self._submitted(seat):
            return {"kind": phase, "target": g.last_exiled_seat, "camp": g.last_exiled_camp}
        if phase == "mechanic":
            return self._mechanic.info()
        if phase == "gargoyle":
            return {"kind": "gargoyle", "hasKnife": self._gargoyle.has_knife,
                    "checks": [{"round": d, "target": t, "camp": c} for d, t, c in self._gargoyle.checks]}
        if phase == "guard":
            return {"kind": phase, "previous": (self._previous_guard or 0) if g.day > 1 else None}
        if phase == "dreamer":
            return {"kind": phase, "previous": (self._previous_dream or 0) if g.day > 1 else None}
        if phase == "beauty":
            return {"kind": phase, "previous": (self._previous_charm or 0) if g.day > 1 else None}
        if phase == "magician":
            return {"kind": phase, "used": sorted(self._magic_used), "first": g.night.get("magic_first")}
        if phase == "witch":
            witch = g.roles[seat]
            kills = self._rescuable(seat)
            info = {"kind": phase, "antidote": witch.antidote_available, "poison": witch.poison_available,
                    "kill": kills[0] if kills else None}
            if self._mechanic:
                info["kills"] = kills
            return info
        if phase in ("seer", "medium"):
            return {"kind": "seer", "checks": [{"round": day, "target": target, "camp": camp}
                                                for day, target, camp in self._inspections]}
        if phase in ("hunter", "mechanic_gun") and seat in self._required:
            return {"kind": "hunter", "canShoot": self._can_shoot(seat)}

    def _submitted(self, seat):
        # A single seat acts for the pack. Keep only the real submitter in the audit.
        if self.phase == "wolf":
            return seat in self._required and bool(self._answers)
        return seat in self._answers

    def _actions(self, seat):
        """Build the same allow-list for rendering and for accepting commands."""
        g, phase = self._game, self.phase
        alive = self._alive()
        buttons = []
        others = [s for s in alive if s != seat]
        if (seat in g.wolves and seat in alive and g.players[seat]["role"] not in ("狼美人", "恶灵骑士")
                and phase in _ELECTION | _DISCUSSION):
            buttons.append(_action("explode", "自爆"))
            if phase in _DISCUSSION and g.players[seat]["role"] == "白狼王":
                buttons.append(_action("explode_take", "自爆带人", _targets(others)))
        if (g.players[seat]["role"] == "骑士" and seat in alive
                and not g.roles[seat].has_dueled and phase in _DISCUSSION):
            buttons.append(_action("duel", "骑士决斗", _targets(others)))
        if seat not in self._required or self._submitted(seat):
            return buttons
        if phase == "nightmare":
            valid = [s for s in others if s != self._nightmare.last_feared]
            return [_action("fear", "确认恐惧", _targets(valid, "今晚不恐惧"))]
        if phase == "merchant":
            if "merchant_skill" in g.night:
                _, skill_cn = _LUCKY_SKILL_NAMES[g.night["merchant_skill"]]
                return [_action("merchant_target", f"确认赋予{skill_cn}", _targets(others))]
            return [_action("merchant_skill", "选择赋予技能",
                            [(1, "赋予查验"), (2, "赋予毒药"), (3, "赋予守护"), (0, "今晚不发动")])]
        if phase == "lucky":
            if self._lucky_skill == "guard":
                return [_action("lucky_guard", "确认幸运守护", _targets(alive, "留待后夜"))]
            if self._lucky_skill == "poison":
                return [_action("lucky_poison", "使用幸运毒药", _targets(others, "留待后夜"))]
            if "lucky_check" in g.night:
                return [_action("ack_lucky", "已知晓，结束查验")]
            return [_action("lucky_seer", "使用幸运查验", _targets(others, "留待后夜"))]
        if phase == "mechanic":
            return self._mechanic_actions(alive, others)
        if phase == "gargoyle":
            if self._gargoyle.has_knife:
                return [_action("gargoyle_kill", "确认落刀", _targets(alive, "空刀"))]
            if "gargoyle_check" in g.night:
                return [_action("ack_gargoyle", "已知晓，结束查验")]
            return [_action("gargoyle_check", "确认查验", _targets(others))]
        if phase == "magician":
            avail = [s for s in alive if s not in self._magic_used]
            if "magic_first" in g.night:
                first = g.night["magic_first"]
                return [_action("magic_second", f"确认与{first}号交换", _targets([s for s in avail if s != first]))]
            return [_action("magic_first", "确认交换", _targets(avail if len(avail) >= 2 else [], "今晚不交换"))]
        if phase == "dreamer":
            return [_action("dream", "确认摄梦", _targets(others))]
        if phase == "beauty":
            valid = [s for s in others if s != g.roles[seat].charm_target] or others
            return [_action("charm", "确认魅惑", _targets(valid))]
        if phase == "guard":
            if g.night.get("feared") == seat:
                return [_action("guard", "确认被恐惧", [(0, "空守")])]
            valid = [s for s in alive if s != g.roles[seat].last_guarded]
            return [_action("guard", "确认守护", _targets(valid, "空守"))]
        if phase == "wolf":
            if g.night.get("wolf_feared"):
                buttons.append(_action("wolf", "确认空刀", [(0, "被恐惧，今晚空刀")]))
            else:
                buttons.append(_action("wolf", "确认落刀", _targets(alive, "空刀")))
        elif phase == "witch":
            if g.night.get("feared") == seat:
                buttons.append(_action("skip", "被恐惧，今晚不用药"))
            else:
                kills = self._rescuable(seat)
                witch = g.roles[seat]
                if kills:
                    buttons.append(_action("antidote", "使用解药", [(kill, f"救{kill}号") for kill in kills]))
                if witch.poison_available:
                    buttons.append(_action("poison", "使用毒药", _targets(others)))
                buttons.append(_action("skip", "今晚不用药"))
        elif phase in ("seer", "medium"):
            if g.night.get("feared") == seat:
                buttons.append(_action("ack_seer", "已知晓，结束行动"))
            elif "seer_check" in g.night:
                buttons.append(_action("ack_seer", "已知晓，结束查验"))
            else:
                buttons.append(_action("seer", "确认查验", _targets(others)))
        elif phase == "grave":
            buttons.append(_action("ack_grave", "已知晓，结束查看"))
        elif phase in ("hunter", "mechanic_gun"):
            buttons.append(_action("ack_hunter", "已知晓，结束查看"))
        elif phase == "join":
            buttons.insert(0, _action("join", "确认上警选择", [(1, "上警"), (0, "不上警")]))
        elif phase == "withdraw":
            buttons.insert(0, _action("withdraw", "确认退水选择", [(0, "继续竞选"), (1, "退水")]))
        elif phase in _SPEECHES:
            buttons.insert(0, _action("speak", "结束发言"))
        elif phase in _BALLOTS:
            targets = [s for s in self._targets if s != seat]
            buttons.append(_action("vote", "确认投票", _targets(targets, "弃票")))
        elif phase == "death":
            buttons.append(_action("shoot", "确认猎人行动", _targets(alive, "不开枪")))
        elif phase == "transfer":
            buttons.append(_action("transfer", "处理警徽", _targets(alive, "撕毁警徽")))
        elif phase == "order":
            order = [(1, "警左 · 座位号递减"), (2, "警右 · 座位号递增")]
            if self._deaths:
                order += [(3, "死左 · 座位号递减"), (4, "死右 · 座位号递增")]
            buttons.insert(0, _action("order", "确定发言顺序", order))
        elif phase == "recommend":
            rec_targets = [s for s in others if not (self._idiot and self._idiot.revealed and s == self._idiot.seat)]
            buttons.insert(0, _action("recommend", "提交归票建议", _targets(rec_targets, "不归票")))
        return buttons

    def _mechanic_actions(self, alive, others):
        m, g = self._mechanic, self._game
        action = m.next_action(g)
        if action == "mechanic_kill":
            return [_action(action, "确认落刀", _targets(alive, "空刀"))]
        if action == "learn":
            return [_action(action, "确认学习", _targets(others, "暂不学习"))]
        if action == "ack_learn":
            return [_action(action, "已知晓，结束学习")]
        if action == "guard":
            return [_action(action, "确认守护", _targets([s for s in alive if s != m.last_guarded], "空守"))]
        if action == "poison":
            return [_action(action, "使用毒药", _targets(others)), _action("skip", "今晚不用药")]
        if action == "seer":
            return [_action(action, "确认查验", _targets(others))]
        if action == "ack_seer":
            return [_action(action, "已知晓，结束查验")]
        if action == "pierce":
            targets = [s for s in alive if s != g.night["wolf_kill"]]
            return [_action(action, "确认破盾刀", _targets(targets, "保留破盾刀"))]
        return [_action("ack_mechanic", "已知晓，结束行动")]

    def view(self, seat, now):
        if seat is not None:
            self._seat(seat)
        g = self._game
        private = list(self._private[seat]) if seat is not None else []
        # Project only information already disclosed to this seat. The current
        # cue must not contain an earlier role action or a previous night's news.
        notes, marks, result = [], {}, None
        if seat and self.phase in self._night_roles:
            offset = getattr(self, "_note_start", {}).get(seat, len(private))
            notes = private[offset:]
            if self.phase == "wolf" and seat in self._required:
                marks = {s: "狼队" for s in self._required if s != seat}
                if self._answers:
                    result = {"kind": "wolf", "target": g.night["wolf_kill"] or 0}
            if seat in self._required and self.phase in ("seer", "medium", "hunter", "mechanic_gun"):
                if self._submitted(seat):
                    notes = []
                elif self.phase in ("hunter", "mechanic_gun"):
                    result = {"kind": "hunter", "canShoot": self._can_shoot(seat)}
                elif "seer_check" in g.night:
                    target, camp = g.night["seer_check"]
                    result = {"kind": "seer", "target": target, "camp": camp}
            if self.phase == "grave" and seat in self._required and not self._submitted(seat):
                # Unlike a log entry, this result expires on acknowledgement.
                result = self._role_info(seat)
                if g.last_exiled_seat:
                    notes = [f"昨天放逐的{g.last_exiled_seat}号属于{g.last_exiled_camp}阵营。"]
                else:
                    notes = ["首夜暂无结果。" if g.day == 1 else "昨天没有投票放逐结果。"]
            if self.phase == "mechanic" and seat in self._required and not self._submitted(seat):
                if "learn_target" in g.night:
                    result = dict(kind="learn", target=g.night["learn_target"], role=self._mechanic.learned)
                elif "mechanic_check" in g.night:
                    target, identity = g.night["mechanic_check"]
                    result = dict(kind="seer", target=target, camp=identity)
                marks = {target: identity for _, target, identity in self._mechanic.checks}
            if self.phase == "gargoyle" and seat in self._required and not self._submitted(seat):
                if "gargoyle_check" in g.night:
                    target, identity = g.night["gargoyle_check"]
                    result = dict(kind="seer", target=target, camp=identity)
                marks = {target: identity for _, target, identity in self._gargoyle.checks}
            if self.phase == "magician" and seat in self._required and not self._submitted(seat):
                marks = {s: "已换" for s in self._magic_used}
                if "magic_first" in g.night:
                    marks[g.night["magic_first"]] = "待换"
            if self.phase == "lucky" and seat in self._required and not self._submitted(seat):
                if "lucky_check" in g.night:
                    target, camp = g.night["lucky_check"]
                    result = dict(kind="seer", target=target, camp=camp)
                marks = {target: camp for _, target, camp in self._lucky_checks}
        if seat == self._seer:
            marks = {target: camp for _, target, camp in self._inspections}
        progress = None
        if self.phase in _PROGRESS:
            progress = {"done": len(self._answers), "total": len(self._required)}
        tally = None
        if self._tally and self._tally["turn"] == self.turn:
            tally = {**self._tally, "votes": dict(self._tally["votes"])}
        deadline = self._deadline()
        covered = self.closing(now)
        return {
            "elapsed": max(0, int(now - getattr(self, "_started", now))),
            "notes": [] if covered else notes, "marks": {} if covered else marks,
            "result": None if covered else result, "role_info": None if covered else self._role_info(seat),
            "turn": self.turn, "phase": "closing" if covered else self.phase,
            "title": "请闭眼" if covered else self.title, "prompt": self.prompt,
            "round": g.day, "night": covered or self.phase in self._night_roles, "speaker": self.speaker,
            "next_speaker": self._queue[0] if self.phase in _SPEECHES and self._queue else None,
            "progress": progress, "tally": tally,
            "remaining": None if covered or deadline is None else max(0, ceil(deadline - now)),
            "alive": [s for s in self._seats if g.published_alive[s]], "sheriff": g.sheriff,
            "public": list(self._public), "private": [] if covered else private,
            "submitted": self._submitted(seat), "winner": self.winner,
            "actions": self._actions(seat) if seat and not covered else [],
        }

    def act(self, seat, action, value, now):
        self._seat(seat)
        if self.closing(now):
            raise ValueError("请保持闭眼，等待下一条口令。")
        button = next((b for b in self._actions(seat) if b["action"] == action), None)
        if button is None or type(action) is not str:
            raise ValueError("不是你的行动，或本轮已提交。请刷新后核对。")
        options = button["choices"]
        if options:
            if type(value) is not int or value not in [option["value"] for option in options]:
                raise ValueError("请选择本轮允许的选项。")
        elif value is not None:
            raise ValueError("此操作无需目标。")
        if action in ("explode", "explode_take"):
            # Distinct names and disjoint value types prevent a stale capture
            # or a missing target from silently becoming an ordinary explosion.
            self._explode(seat, now, value)
            return
        if action == "duel":
            self._duel(seat, value, now)
            return
        if self.phase == "mechanic":
            if not self._mechanic_choice(seat, action, value):
                return
        elif self.phase == "magician":
            if not self._magician_choice(seat, action, value):
                return
        elif self.phase == "merchant":
            if not self._merchant_choice(seat, action, value):
                return
        elif self.phase in self._night_roles and action not in ("ack_seer", "ack_grave", "ack_hunter", "ack_gargoyle", "ack_lucky"):
            self._night_choice(seat, action, value)
            if action in ("seer", "gargoyle_check") or (action == "lucky_seer" and value):
                # Expose the result on the same turn, even after the minimum
                # window. Only a separate acknowledgement completes this seat.
                return
            if action == "wolf":
                # Leave time for the other phones to poll the shared result,
                # even if the decision came in after the wolf countdown.
                self._wolf_time = now
                self._transition_at = now + 3
        self._answers[seat] = value
        # Sample once, only for a valid final night action after the public
        # minimum. Keep this hold separate from the countdown and voice cues.
        if (self.phase in self._night_roles and not self.fast_demo and now >= self._until
                and all(self._submitted(s) for s in self._required)):
            self._transition_at = max(self._transition_at or now, now + randint(2, 5))
        self.tick(now)

    def _deadline(self):
        # Keep the original deadline intact when switching demo speed mid-turn.
        # An empty window spans a poll so the cue still reaches the example.
        if not self.fast_demo or (self.phase not in self._night_roles and self.phase != "death"):
            return self._until
        if self.phase == "wolf" and self._answers:
            return self._wolf_time + 2
        # Even the synthetic fast example should not flag a dead keeper
        # by switching from an unbounded timer to a two-second countdown.
        return self._started + 2 if self.phase == "grave" or not self._required else None

    def tick(self, now):
        """Advance at most one timed window. Never auto-vote on behalf of a seat."""
        if self.phase == "closing":
            if now < self._until:
                return False
            self._news.append("天亮了，请大家睁眼。")
            self._settle_dawn(now)
            return True
        if self.winner or not all(self._submitted(seat) for seat in self._required):
            return False
        phase = self.phase
        if phase in self._night_roles or phase == "death":
            deadline = self._deadline()
            if deadline is not None and now < deadline:
                return False
            if not self.fast_demo and self._transition_at is not None and now < self._transition_at:
                return False
        if phase in self._night_roles:
            self._next_night_step(now)
        elif phase == "join":
            self._after_join(now)
        elif phase == "withdraw":
            self._after_withdraw(now)
        elif phase in _SPEECHES:
            self._after_speech(now)
        elif phase in _BALLOTS:
            self._after_vote(now)
        elif phase == "death":
            self._after_shot(now)
        elif phase == "transfer":
            self._transfer(now)
        elif phase == "order":
            self._discussion(now, self._answers[self._game.sheriff])
        elif phase == "recommend":
            target = self._answers[self.speaker]
            if target:
                self._publish(f"{self.speaker}号建议放逐{target}号。")
            self._ballot("vote", self._alive(), self._alive(), now)
        return True

    def _mechanic_choice(self, seat, action, value):
        """Return whether this private step completes the entire mechanical turn."""
        m, g = self._mechanic, self._game
        if action.startswith("ack_"):
            return True
        if action == "mechanic_kill":
            g.night["wolf_kill"] = value or None
            note = f"落刀{value}号" if value else "空刀"
        elif action == "learn":
            if value:
                m.learn(g, value)
            note = f"学习{value}号，目标身份为{m.learned}" if value else "暂不学习"
        elif action == "guard":
            m.last_guarded = g.night["mechanic_guard"] = value or None
            note = f"守护{value}号" if value else "空守"
        elif action == "seer":
            identity = g.players[value]["role"]
            g.night["mechanic_check"] = (value, identity)
            m.checks.append((g.day, value, identity))
            note = f"查验{value}号，结果为{identity}"
        elif action == "poison":
            m.poison = False
            g.night["mechanic_poison"] = value
            note = f"毒药给{value}号"
        elif action == "skip":
            note = "未用药"
        elif action == "pierce":
            if value:
                m.pierce = False
                g.night["pierce"] = value
            note = f"破盾刀给{value}号" if value else "保留破盾刀"
        self._private[seat].append(f"第{g.day}夜 · {note}。")
        self._record(f"{seat}号机械狼{note}。")
        if action == "mechanic_kill":
            return m.next_action(g) is None
        return action != "seer" and not (action == "learn" and value)

    def _magician_choice(self, seat, action, value):
        """Return whether this private step completes the magician turn."""
        g = self._game
        if action == "magic_first":
            if value == 0:
                g.night["magic_swap"] = None
                self._private[seat].append(f"第{g.day}夜 · 今晚未交换号码牌。")
                self._record(f"{seat}号魔术师未交换。")
                return True
            g.night["magic_first"] = value
            return False
        first = g.night["magic_first"]
        g.night["magic_swap"] = (first, value)
        self._magic_used.update((first, value))
        note = f"交换{first}号与{value}号"
        self._private[seat].append(f"第{g.day}夜 · {note}。")
        self._record(f"{seat}号魔术师{note}。")
        return True

    def _merchant_choice(self, seat, action, value):
        g = self._game
        if action == "merchant_skill":
            if value == 0:
                self._private[seat].append(f"第{g.day}夜 · 今晚未发动奇迹技能。")
                self._record(f"{seat}号奇迹商人未发动技能。")
                return True
            g.night["merchant_skill"] = value
            return False
        skill_code, skill_cn = _LUCKY_SKILL_NAMES[g.night["merchant_skill"]]
        self._merchant.used = True
        if g.roles[value].camp == "狼人":
            g.night["merchant_backfire"] = seat
            self._record(f"{seat}号奇迹商人误选狼人{value}号，技能作废并反噬。")
        else:
            self._lucky_seat = value
            self._lucky_skill = skill_code
            self._lucky_used = False
            self._record(f"{seat}号奇迹商人向{value}号赋予{skill_cn}。")
        self._private[seat].append(f"第{g.day}夜 · 向{value}号赋予{skill_cn}。")
        return True

    def _night_choice(self, seat, action, value):
        g = self._game
        if action == "fear":
            self._nightmare.last_feared = g.night["feared"] = value or None
            note = f"恐惧{value}号" if value else "今晚未恐惧"
        elif action == "lucky_guard":
            if value:
                g.night["lucky_guard"] = value
                self._lucky_used = True
            note = f"幸运守护{value}号" if value else "保留幸运守护"
        elif action == "lucky_poison":
            if value:
                g.night["lucky_poison"] = value
                self._lucky_used = True
            note = f"幸运毒杀{value}号" if value else "保留幸运毒药"
        elif action == "lucky_seer":
            if value:
                camp = g.roles[value].camp
                g.night["lucky_check"] = (value, camp)
                self._lucky_checks.append((g.day, value, camp))
                self._lucky_used = True
                note = f"幸运查验{value}号，结果为{camp}"
            else:
                note = "保留幸运查验"
        elif action == "guard":
            g.roles[seat].last_guarded = g.night["guard_target"] = value or None
            note = f"守护{value}号" if value else "空守"
        elif action == "dream":
            g.night["dream_target"] = value
            note = f"摄梦{value}号"
        elif action == "charm":
            g.roles[seat].charm_target = g.night["charm_target"] = value
            note = f"魅惑{value}号"
        elif action == "gargoyle_kill":
            g.night["wolf_kill"] = value or None
            note = f"落刀{value}号" if value else "空刀"
        elif action == "gargoyle_check":
            identity = g.players[value]["role"]
            g.night["gargoyle_check"] = (value, identity)
            self._gargoyle.checks.append((g.day, value, identity))
            note = f"查验{value}号，结果为{identity}"
        elif action == "wolf":
            g.night["wolf_kill"] = value or None
            note = f"刀口为{value}号" if value else "空刀"
            self._record(f"狼队落刀 · {seat}号确认{note}。")
            for wolf in self._required:
                self._private[wolf].append(f"第{g.day}夜 · 狼队最终{note}。")
            return
        elif action == "antidote":
            g.night["witch_save"] = value
            g.roles[seat].antidote_available = False
            note = f"解药救{value}号"
        elif action == "poison":
            g.night["witch_poison"] = value
            g.roles[seat].poison_available = False
            note = f"毒药给{value}号"
        elif action == "skip":
            note = "未用药"
        else:
            effective = self._map_target(value)
            camp = g.roles[effective].camp
            if self.phase == "medium":
                camp = g.players[effective]["role"]
                if effective == self._mechanic.seat and self._mechanic.learned:
                    camp = self._mechanic.learned
            g.night["seer_check"] = (value, camp)
            self._inspections.append((g.day, value, camp))
            note = f"查验{value}号，结果为{camp}"
        self._private[seat].append(f"第{g.day}夜 · {note}。")
        self._record(f"{seat}号{note}。")

    def _next_night_step(self, now):
        if self.phase == "wolf":
            self._last_wolf = None
        order = list(self._night_roles)
        if self.phase != order[-1]:
            self._night_step(order[order.index(self.phase) + 1], now)
            return
        close = self._night_roles[self.phase][0] + "请闭眼。"
        if self._night_spacing:
            self._enter(now, "closing", "请闭眼", close, seconds=8 if self._mechanic else 7)
            return
        self._news.append(close + "天亮了，请大家睁眼。")
        self._settle_dawn(now)

    def _settle_dawn(self, now):
        g = self._game
        self._deaths, triggered_reflect = self._night_resolution()
        if self._ghost and triggered_reflect:
            self._ghost.has_reflected = True
        if "摄梦人" in g.role_seats:
            self._last_dream = g.night.get("dream_target")
        self._record("夜间结算，" + (_numbers(sorted(self._deaths)) + "出局。" if self._deaths else "平安夜。"))
        # Election days keep even the night's victims eligible until the result
        # is public. Check terminal batches first, before hunter or last words.
        for seat in self._deaths:
            g.players[seat]["alive"] = False
        terminal = g.check_winner()
        if self._election and not terminal:
            for seat in self._deaths:
                g.players[seat]["alive"] = True
            title = "警长复选" if self._election == "resumed" else "警长竞选"
            self._enter(now, "join", title, f"现在开始{title}，请独立选择是否上警。", self._alive())
        else:
            self._morning(now)

    def _after_join(self, now):
        self._candidates = [s for s in self._required if self._answers[s]]
        if not self._candidates or len(self._candidates) == len(self._required):
            self._elect(None, now)
            return
        self._publish(f"上警名单为{_numbers(self._candidates)}。")
        if len(self._candidates) == 1:
            self._elect(self._candidates[0], now)
            return
        rng = self._game.rng
        first, direction = rng.choice(self._candidates), rng.choice([1, -1])
        order = self._circle(first, direction, self._candidates, start_at_anchor=True)
        self._speeches("election_speech", order, now)

    def _circle(self, anchor, direction, seats, *, start_at_anchor=False):
        start = 0 if start_at_anchor else 1
        count = len(self._seats)
        ring = [1 + ((anchor - 1 + direction * k) % count) for k in range(start, start + count)]
        return [s for s in ring if s in seats]

    def _after_withdraw(self, now):
        out = [s for s in self._candidates if self._answers[s]]
        left = [s for s in self._candidates if s not in out]
        if out:
            self._publish(f"{_numbers(out)}退水。")
        # Withdrawing does not reinstate eligibility to vote for sheriff.
        voters = [s for s in self._alive() if s not in self._candidates]
        if len(left) <= 1:
            self._elect(left[0] if left else None, now)
        else:
            self._ballot("election_vote", left, voters, now)

    def _elect(self, winner, now):
        self._game.sheriff, self._election = winner, None
        self._publish(f"{winner}号当选警长，放逐票计一票半。" if winner else "本局不设警长。")
        self._morning(now)

    def _speeches(self, phase, order, now):
        self._queue = list(order)
        self._publish(_SPEECHES[phase] + "顺序 " + " → ".join(map(str, order)) + "。", say=False)
        self._next_speaker(phase, now)

    def _next_speaker(self, phase, now):
        seat = self._queue.pop(0)
        label = _SPEECHES[phase]
        self._enter(now, phase, label, f"请{seat}号进行{label}，说完请点结束发言。",
                    [seat], seconds=120, speaker=seat)

    def _after_speech(self, now):
        phase = self.phase
        if self._queue:
            self._next_speaker(phase, now)
        elif phase == "election_speech":
            self._enter(now, "withdraw", "退水", "请上警玩家选择是否退水。", self._candidates)
        elif phase == "election_pk":
            voters = [s for s in self._alive() if s not in self._candidates]
            self._ballot("election_runoff", self._tied, voters, now)
        elif phase == "exile_pk":
            voters = [s for s in self._alive() if s not in self._tied]
            self._ballot("exile_runoff", self._tied, voters, now)
        elif phase == "last_words":
            if self._last_wolf == self.speaker:
                # Election explosion: finish the wolf's speech before disclosing
                # the outstanding night deaths and opening the normal skill window.
                self._morning(now)
            elif self._exiled:
                self._death_window(now)
            else:
                self._badge_or_continue(now)
        else:
            seat = self._game.sheriff
            if not seat:
                self._ballot("vote", self._alive(), self._alive(), now)
                return
            self._enter(now, "recommend", "归票", f"请{seat}号提出归票建议。",
                        [seat], speaker=seat)

    def _ballot(self, phase, targets, voters, now):
        if self._idiot and self._idiot.revealed:
            voters = [s for s in voters if s != self._idiot.seat]
            if phase == "vote":
                targets = [s for s in targets if s != self._idiot.seat]
        self._targets = list(targets)
        label = {"election_vote": "警长投票", "election_runoff": "警长 PK 投票",
                 "vote": "放逐投票", "exile_runoff": "放逐 PK 投票"}[phase]
        if not voters or not targets:
            self._publish("没有可参与复投的玩家。")
            self._exile(None, now)
            return
        self._enter(now, phase, label, f"现在开始{label}，请独立投票。", voters)

    def _vote_text(self):
        return "、".join(f"{s}→{self._answers[s] or '弃'}" for s in sorted(self._answers))

    def _after_vote(self, now):
        winner, _, totals = self._game._weighted_tally(self._answers)
        self._tally = {"turn": self.turn + 1, "title": self.title, "votes": dict(totals),
                       "abstain": sum(target == 0 for target in self._answers.values())}
        totals_line = "、".join(f"{s}号{n:g}票" for s, n in sorted(totals.items()))
        self._publish(self.title + " · " + self._vote_text() + "。", say=False)
        if totals:
            self._publish("计票 · " + totals_line + "。", say=False)
        else:
            self._publish("全员弃票。")
        election = self.phase.startswith("election_")
        if winner is None and totals:
            if self.phase in ("vote", "election_vote"):
                top = max(totals.values())
                self._tied = sorted(s for s, n in totals.items() if n == top)
                self._publish(f"{_numbers(self._tied)}平票，进入 PK。")
                self._speeches("election_pk" if election else "exile_pk", self._tied, now)
                return
            self._publish("复投再次平票。")
        if election:
            self._elect(winner, now)
        else:
            self._exile(winner, now)

    def _remove(self, seats):
        for s in seats:
            self._game.players[s]["alive"] = False
            self._game.published_alive[s] = False

    def _morning(self, now):
        self._remove(self._deaths)
        self._exiled = None
        self._publish(f"昨夜出局的是{_numbers(sorted(self._deaths))}。" if self._deaths else "昨夜是平安夜。")
        if self._end_if_won(now):
            return
        if self._deaths:
            self._death_window(now)
        else:
            self._badge_or_continue(now)

    def _exile(self, seat, now):
        if seat is None:
            self._publish("本轮无人被放逐。")
            self._night(now)
            return
        g = self._game
        if self._idiot and seat == self._idiot.seat and not self._idiot.revealed:
            self._idiot.revealed = True
            if g.sheriff == seat:
                g.sheriff = None
                self._publish(f"{seat}号翻牌白痴，免除放逐，失去投票权与警徽。")
            else:
                self._publish(f"{seat}号翻牌白痴，免除放逐并失去投票权。")
            self._night(now)
            return
        self._exiled = seat
        self._remove([seat])
        self._publish(f"{seat}号被放逐。")
        if self._end_if_won(now):
            return
        if g.players[seat]["role"] == "狼美人":
            charmed = g.roles[seat].charm_target
            if charmed and charmed in self._alive():
                self._remove([charmed])
                self._publish(f"{charmed}号殉情出局。")
                if self._end_if_won(now):
                    return
        self._speeches("last_words", [seat], now)

    def _death_window(self, now, *, taken=None):
        if "猎人" not in self._game.role_seats:
            # No gun exists on this public deck, even before any deaths.
            self._finish_deaths(now)
            return
        # Always show the same neutral phase, even for non-hunters and poisoned
        # hunters. Not shooting never publishes the dying player's identity.
        if taken is not None:
            deaths = {taken: "taken"}
        else:
            deaths = {self._exiled: "vote"} if self._exiled else self._deaths
        self._pending_guns = [
            s for s in sorted(deaths)
            if deaths[s] not in ("poison", "dream", "charm", "reflect", "backfire")
            and not (deaths is self._deaths and self._game.night.get("feared") == s)
            and self._game.roles[s].has_death_action(self._game, deaths[s])
        ]
        self._next_gun(now)

    def _next_gun(self, now):
        shooter = [self._pending_guns.pop(0)] if self._pending_guns else []
        self._enter(now, "death", "出局结算", "请出局玩家查看手机，其他玩家稍候。",
                    shooter, seconds=14)

    def _after_shot(self, now):
        hunter = self._required[0] if self._required else None
        target = self._answers.get(hunter)
        if target:
            self._remove([target])
            label = "" if self._mechanic else "猎人"
            self._publish(f"{hunter}号{label}开枪，{target}号出局。")
            if self._end_if_won(now):
                return
            if self._mechanic and self._game.roles[target].has_death_action(self._game, "shot"):
                self._pending_guns.append(target)
        elif self._required:
            self._record(f"{hunter}号{self._game.players[hunter]['role']}未开枪。")
        # Every shot on a two-gun board gets the same public response window.
        if self._pending_guns or (target and self._mechanic):
            self._next_gun(now)
            return
        self._finish_deaths(now)

    def _finish_deaths(self, now):
        words = sorted(s for s in self._deaths if s != self._last_wolf)
        # A daytime take may follow a completed first dawn. Its victims
        # receive no dawn speeches, and old speeches must never play twice.
        dawn = not self._exiled and (not self._last_wolf or self._election)
        if dawn and self._game.day == 1 and words:
            self._speeches("last_words", words, now)
        else:
            self._badge_or_continue(now)

    def _badge_or_continue(self, now):
        sheriff = self._game.sheriff
        if self._last_wolf and self._election:
            if self._game.rules.badge_explosions == 2 and self._election == "first":
                self._election = "resumed"
                self._publish("警长竞选顺延至明天。")
            else:
                self._publish("双爆吞警徽。" if self._election == "resumed" else "单爆吞警徽。", say=False)
                self._election = None
                self._publish("本局不设警长。")
        if sheriff and sheriff not in self._alive():
            self._enter(now, "transfer", "警徽移交", f"请{sheriff}号处理警徽。", [sheriff])
        elif self._exiled or self._last_wolf or self._duel_ended_day:
            self._duel_ended_day = False
            self._night(now)
        else:
            self._order(now)

    def _transfer(self, now):
        g = self._game
        g.sheriff = self._answers[g.sheriff] or None
        self._publish(f"警徽移交给{g.sheriff}号。" if g.sheriff else "警徽已撕毁。")
        if self._resume_day is not None:
            saved = self._resume_day
            self._resume_day = None
            self._continue_after_failed_duel(saved, now)
            return
        self._badge_or_continue(now)

    def _duel(self, seat, target, now):
        g = self._game
        g.roles[seat].has_dueled = True
        self._publish(f"{seat}号翻牌骑士，决斗{target}号。")
        if g.roles[target].camp == "狼人":
            self._remove([target])
            self._publish(f"{target}号出局，白天结束。")
            if self._end_if_won(now):
                return
            self._duel_ended_day = True
            self._badge_or_continue(now)
            return
        self._remove([seat])
        self._publish(f"{seat}号以死谢罪。")
        if self._end_if_won(now):
            return
        saved = (self.phase, self.speaker, seat, list(getattr(self, "_queue", [])),
                 list(getattr(self, "_tied", [])))
        if g.sheriff == seat:
            self._resume_day = saved
            self._enter(now, "transfer", "警徽移交", f"请{seat}号处理警徽。", [seat])
            return
        self._continue_after_failed_duel(saved, now)

    def _continue_after_failed_duel(self, saved, now):
        phase, speaker, knight, queue, tied = saved
        alive = self._alive()
        if phase == "order":
            self._order(now)
        elif phase == "recommend":
            if speaker == knight:
                self._ballot("vote", alive, alive, now)
            else:
                self._enter(now, "recommend", "归票", f"请{speaker}号提出归票建议。",
                            [speaker], speaker=speaker)
        elif phase in ("speech", "exile_pk"):
            self._queue = [s for s in queue if s in alive]
            self._tied = [s for s in tied if s in alive]
            self.phase = phase
            if speaker == knight:
                self._after_speech(now)
            else:
                label = _SPEECHES[phase]
                self._enter(now, phase, label, f"请{speaker}号继续{label}，说完请点结束发言。",
                            [speaker], seconds=120, speaker=speaker)
        else:
            self._order(now)

    def _order(self, now):
        sheriff = self._game.sheriff
        if sheriff:
            self._enter(now, "order", "警长定序", f"请警长{sheriff}号决定发言顺序。", [sheriff])
        else:
            self._discussion(now, None)

    def _discussion(self, now, choice):
        g = self._game
        if choice is None:
            direction = g.rng.choice([1, -1])
            anchor = min(self._deaths) if self._deaths else g.rng.choice(self._alive())
            order = self._circle(anchor, direction, self._alive())
        else:
            anchor = g.sheriff if choice in (1, 2) else min(self._deaths)
            order = self._circle(anchor, -1 if choice in (1, 3) else 1, self._alive())
        self._speeches("speech", order, now)

    def _explode(self, seat, now, target):
        self._remove([seat])
        self._last_wolf = seat
        if self.phase in _ELECTION:
            self._publish(f"{seat}号狼人自爆。")
            self._speeches("last_words", [seat], now)
            return
        role = "白狼王" if target is not None else "狼人"
        self._publish(f"{seat}号{role}自爆，白天结束。")
        if self._end_if_won(now):
            return
        if target is None:
            self._badge_or_continue(now)
            return
        self._remove([target])
        self._publish(f"{seat}号白狼王带走{target}号。")
        if not self._end_if_won(now):
            self._death_window(now, taken=target)

"""Face-to-face referee for the club's in-person boards.

The club owns authentication, seating, clocks, locking and the deal. Callers
must verify the current table generation and turn under that lock before act().
Only view() is meant to leave the server. The full timeline is for settlement.
"""

from collections import Counter
from math import ceil
from random import randint

from engine.club_boards import roles_for
from engine.game_engine import GameEngine
from engine.roles import create_role


# A minimum interval even if the role is out or has no usable ability. A player
# can take longer, but the clock never decides a missing human action.
_NIGHT = {
    "guard": ("守卫", 14, "天黑请闭眼。守卫请睁眼，选择守护对象。"),
    "wolf": ("狼人", 24, "守卫请闭眼。狼人请睁眼，相互确认并决定刀口。"),
    "witch": ("女巫", 18, "狼人请闭眼。女巫请睁眼，确认是否使用药剂。"),
    "seer": ("预言家", 15, "女巫请闭眼。预言家请睁眼，选择查验对象并查看结果。"),
    "hunter": ("猎人", 10, "预言家请闭眼。猎人请睁眼，查看开枪状态。"),
}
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


class _ClubGame(GameEngine):
    """Use the dealt seats for settlement and win checks on smaller tables."""

    def alive_seats(self):
        return [s for s, player in self.players.items() if player["alive"]]


class Referee:
    """Synchronize private simultaneous choices and in-person speech.

    Use the canonical engine for night settlement, roles, weighted
    counts and terminal checks. No prompts, model calls or online game saves.
    """

    def __init__(self, roles, now, *, election=True, night_spacing=False):
        if (not isinstance(roles, (list, tuple)) or not all(type(r) is str for r in roles)
                or Counter(roles) != Counter(roles_for(len(roles))) or type(election) is not bool):
            raise ValueError("请核对自动法官的身份配置与警长设置。")
        g = self._game = _ClubGame(None, memory_only=True)
        self._seats = range(1, len(roles) + 1)
        # The table has already dealt in seat order. setup() would reshuffle.
        g.players = {s: {"role": r, "alive": True} for s, r in enumerate(roles, 1)}
        g.roles = {s: create_role(roles[s-1], s) for s in self._seats}
        g.role_seats = {r: s for s, r in enumerate(roles, 1) if r not in ("狼人", "平民")}
        g.wolves = [s for s in self._seats if g.roles[s].camp == "狼人"]
        g.published_alive = dict.fromkeys(self._seats, True)
        self.timeline = []
        self._public = []
        self._private = {s: [] for s in self._seats}
        self._inspections = []
        self._news = []
        self._last_wolf = None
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
        g.day += 1
        g.night = {}
        self._deaths = {}
        self._night_step("guard" if "守卫" in g.role_seats else "wolf", now)

    def _night_step(self, phase, now):
        g = self._game
        role, seconds, prompt = _NIGHT[phase]
        self._note_start = {s: len(self._private[s]) for s in self._seats}
        alive = self._alive()
        if phase == "wolf":
            if "守卫" not in g.role_seats:
                prompt = "天黑请闭眼。狼人请睁眼，相互确认并决定刀口。"
            required = [s for s in g.wolves if s in alive or s == self._last_wolf]
            for s in required:
                if s == self._last_wolf:
                    self._private[s].append("自爆后，你仍可参与本夜最后一次狼队讨论与落刀。")
                self._private[s].append(f"第{g.day}夜 · 狼队行动席位为{_numbers(required)}。")
        else:
            actor = g.role_seats[role]
            required = [actor] if actor in alive else []
            if phase == "guard" and required:
                self._previous_guard = g.roles[actor].last_guarded
            if phase == "hunter" and required:
                status = "具备开枪能力" if self._can_shoot(actor) else "不能开枪"
                self._private[actor].append(f"第{g.day}夜 · 你{status}。")
            if phase == "witch" and required:
                witch = g.roles[actor]
                if not witch.antidote_available and not witch.poison_available:
                    required = []
                kill = self._rescuable(actor)
                if witch.antidote_available:
                    if kill:
                        self._private[actor].append(f"第{g.day}夜 · 刀口为{kill}号。两瓶药本夜最多用一瓶。")
                    else:
                        self._private[actor].append(f"第{g.day}夜 · 今晚没有可救的目标。仅首夜可以自救。")
                else:
                    self._private[actor].append(f"第{g.day}夜 · 解药已用，不能查看刀口。")
        if self._night_spacing:
            # Cover one 1.5s poll, the eye-closing clip (including the initial
            # howl at nightfall) and a full 3s gap. Preserve the action window.
            now += (9 if prompt.startswith("天黑") else 7) + 6 * len(self._news)
        self._enter(now, phase, f"第{g.day}夜 · {role}", prompt, required, seconds=seconds)

    def closing(self, now):
        return self.phase == "closing" or (self.phase in _NIGHT and now < self._started)

    def _can_shoot(self, hunter):
        g = self._game
        cause = "poison" if g.night.get("witch_poison") == hunter else "wolf"
        return g.roles[hunter].has_death_action(g, cause)

    def _rescuable(self, witch):
        """The witch only sees a knife target she may legally save."""
        g = self._game
        kill = g.night.get("wolf_kill")
        if g.roles[witch].antidote_available and (kill != witch or g.day == 1):
            return kill
        return None

    def _role_info(self, seat):
        """Return fresh, seat-scoped night details, never an engine-owned collection."""
        phase, g = self.phase, self._game
        if not seat or phase not in _NIGHT:
            return None
        if phase == "wolf":
            if seat not in self._required:
                return None
            wolves = [{"seat": s, "alive": g.published_alive[s], "lastNight": s == self._last_wolf}
                      for s in g.wolves]
            return {"kind": phase, "wolves": wolves, "total": len(wolves),
                    "alive": sum(w["alive"] for w in wolves)}
        if seat != g.role_seats[_NIGHT[phase][0]] or not g.players[seat]["alive"]:
            return None
        if phase == "guard":
            return {"kind": phase, "previous": (self._previous_guard or 0) if g.day > 1 else None}
        if phase == "witch":
            witch = g.roles[seat]
            return {"kind": phase, "antidote": witch.antidote_available, "poison": witch.poison_available,
                    "kill": self._rescuable(seat)}
        if phase == "seer":
            return {"kind": phase, "checks": [{"round": day, "target": target, "camp": camp}
                                              for day, target, camp in self._inspections]}
        if phase == "hunter":
            return {"kind": phase, "canShoot": self._can_shoot(seat)}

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
        if seat in g.wolves and seat in alive and phase in _ELECTION | _DISCUSSION:
            buttons.append(_action("explode", "自爆"))
        if seat not in self._required or self._submitted(seat):
            return buttons
        others = [s for s in alive if s != seat]
        if phase == "guard":
            valid = [s for s in alive if s != g.roles[seat].last_guarded]
            return [_action("guard", "确认守护", _targets(valid, "空守"))]
        if phase == "wolf":
            buttons.append(_action("wolf", "确认落刀", _targets(alive, "空刀")))
        elif phase == "witch":
            kill = self._rescuable(seat)
            witch = g.roles[seat]
            if kill:
                buttons.append(_action("antidote", "使用解药", [(kill, f"救{kill}号")]))
            if witch.poison_available:
                buttons.append(_action("poison", "使用毒药", _targets(others)))
            buttons.append(_action("skip", "今晚不用药"))
        elif phase == "seer":
            if "seer_check" in g.night:
                buttons.append(_action("ack_seer", "已知晓，结束查验"))
            else:
                buttons.append(_action("seer", "确认查验", _targets(others)))
        elif phase == "hunter":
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
            buttons.insert(0, _action("recommend", "提交归票建议", _targets(others, "不归票")))
        return buttons

    def view(self, seat, now):
        if seat is not None:
            self._seat(seat)
        g = self._game
        private = list(self._private[seat]) if seat is not None else []
        # Project only information already disclosed to this seat. The current
        # cue must not contain an earlier role action or a previous night's news.
        notes, marks, result = [], {}, None
        if seat and self.phase in _NIGHT:
            offset = getattr(self, "_note_start", {}).get(seat, len(private))
            notes = private[offset:]
            if self.phase == "wolf" and seat in self._required:
                marks = {s: "狼队" for s in self._required if s != seat}
                if self._answers:
                    result = {"kind": "wolf", "target": g.night["wolf_kill"] or 0}
            if seat in self._required and self.phase in ("seer", "hunter"):
                if self._submitted(seat):
                    notes = []
                elif self.phase == "hunter":
                    result = {"kind": "hunter", "canShoot": self._can_shoot(seat)}
                elif "seer_check" in g.night:
                    target, camp = g.night["seer_check"]
                    result = {"kind": "seer", "target": target, "camp": camp}
        if seat and self._game.role_seats["预言家"] == seat:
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
            "round": g.day, "night": covered or self.phase in _NIGHT, "speaker": self.speaker,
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
        if action == "explode":
            self._explode(seat, now)
            return
        if self.phase in _NIGHT and action not in ("ack_seer", "ack_hunter"):
            self._night_choice(seat, action, value)
            if action == "seer":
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
        if (self.phase in _NIGHT and not self.fast_demo and now >= self._until
                and all(self._submitted(s) for s in self._required)):
            self._transition_at = max(self._transition_at or now, now + randint(2, 5))
        self.tick(now)

    def _deadline(self):
        # Keep the original deadline intact when switching demo speed mid-turn.
        # An empty window spans a poll so the cue still reaches the example.
        if not self.fast_demo or (self.phase not in _NIGHT and self.phase != "death"):
            return self._until
        if self.phase == "wolf" and self._answers:
            return self._wolf_time + 2
        return self._started + 2 if not self._required else None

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
        if phase in _NIGHT or phase == "death":
            deadline = self._deadline()
            if deadline is not None and now < deadline:
                return False
            if not self.fast_demo and self._transition_at is not None and now < self._transition_at:
                return False
        if phase in _NIGHT:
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

    def _night_choice(self, seat, action, value):
        g = self._game
        if action == "guard":
            g.roles[seat].last_guarded = g.night["guard_target"] = value or None
            note = f"守护{value}号" if value else "空守"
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
            camp = g.roles[value].camp
            g.night["seer_check"] = (value, camp)
            self._inspections.append((g.day, value, camp))
            note = f"查验{value}号，结果为{camp}"
        self._private[seat].append(f"第{g.day}夜 · {note}。")
        self._record(f"{seat}号{note}。")

    def _next_night_step(self, now):
        g = self._game
        if self.phase == "wolf":
            self._last_wolf = None
        if self.phase != "hunter":
            order = list(_NIGHT)
            self._night_step(order[order.index(self.phase) + 1], now)
            return
        if self._night_spacing:
            self._enter(now, "closing", "请闭眼", "猎人请闭眼。", seconds=7)
            return
        self._news.append("猎人请闭眼。天亮了，请大家睁眼。")
        self._settle_dawn(now)

    def _settle_dawn(self, now):
        g = self._game
        self._deaths = g.settle_night()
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
        self._targets = list(targets)
        label = {"election_vote": "警长投票", "election_runoff": "警长 PK 投票",
                 "vote": "放逐投票", "exile_runoff": "放逐 PK 投票"}[phase]
        if not voters:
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
        self._exiled = seat
        self._remove([seat])
        self._publish(f"{seat}号被放逐。")
        if not self._end_if_won(now):
            self._speeches("last_words", [seat], now)

    def _death_window(self, now):
        # Always show the same neutral phase, even for non-hunters and poisoned
        # hunters. Not shooting never publishes the dying player's identity.
        hunter = self._game.role_seats["猎人"]
        deaths = {self._exiled: "vote"} if self._exiled else self._deaths
        may_shoot = (hunter in deaths and
                     self._game.roles[hunter].has_death_action(self._game, deaths[hunter]))
        self._enter(now, "death", "出局结算", "请出局玩家查看手机，其他玩家稍候。",
                    [hunter] if may_shoot else [], seconds=14)

    def _after_shot(self, now):
        hunter = self._game.role_seats["猎人"]
        target = self._answers.get(hunter)
        if target:
            self._remove([target])
            self._publish(f"{hunter}号猎人开枪，{target}号出局。")
            if self._end_if_won(now):
                return
        elif self._required:
            self._record(f"{hunter}号猎人未开枪。")
        words = sorted(s for s in self._deaths if s != self._last_wolf)
        if not self._exiled and self._game.day == 1 and words:
            self._speeches("last_words", words, now)
        else:
            self._badge_or_continue(now)

    def _badge_or_continue(self, now):
        sheriff = self._game.sheriff
        if self._last_wolf and self._election:
            if len(self._game.wolves) == 4 and self._election == "first":
                self._election = "resumed"
                self._publish("警长竞选顺延至明天。")
            else:
                self._publish("双爆吞警徽。" if self._election == "resumed" else "单爆吞警徽。", say=False)
                self._election = None
                self._publish("本局不设警长。")
        if sheriff and sheriff not in self._alive():
            self._enter(now, "transfer", "警徽移交", f"请{sheriff}号处理警徽。", [sheriff])
        elif self._exiled or self._last_wolf:
            self._night(now)
        else:
            self._order(now)

    def _transfer(self, now):
        g = self._game
        g.sheriff = self._answers[g.sheriff] or None
        self._publish(f"警徽移交给{g.sheriff}号。" if g.sheriff else "警徽已撕毁。")
        self._badge_or_continue(now)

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

    def _explode(self, seat, now):
        self._remove([seat])
        self._last_wolf = seat
        if self.phase in _ELECTION:
            self._publish(f"{seat}号狼人自爆。")
            self._speeches("last_words", [seat], now)
            return
        self._publish(f"{seat}号狼人自爆，白天结束。")
        if not self._end_if_won(now):
            self._badge_or_continue(now)

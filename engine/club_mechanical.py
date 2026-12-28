"""Club-only roles and night resolution for the mechanical wolf table."""

from engine.roles import BaseRole, Werewolf


class Medium(BaseRole):
    role_name = "通灵师"


class MechanicalWolf(Werewolf):
    """Learning grants a skill and a disguise, never another camp or a pack seat."""

    role_name = "机械狼"

    def __init__(self, seat):
        super().__init__(seat)
        self.learned = self.learned_day = None
        self.has_knife = self.poison = self.pierce = False
        self.last_guarded = None
        self.checks = []

    def learn(self, game, target):
        self.learned = game.players[target]["role"]
        self.learned_day = game.day
        self.poison = self.learned == "女巫"
        self.pierce = self.learned == "狼人"
        game.night["learn_target"] = target

    def has_death_action(self, engine, cause):
        return self.learned == "猎人" and cause != "poison"

    def next_action(self, game):
        """Only the next unresolved choice is legal within the shared public turn."""
        night = game.night
        if self.has_knife and "wolf_kill" not in night:
            return "mechanic_kill"
        if not self.learned:
            return "learn"
        if self.learned_day == game.day:
            return "ack_learn"
        if self.learned == "通灵师":
            return "ack_seer" if "mechanic_check" in night else "seer"
        if self.learned == "守卫":
            return "guard"
        if self.poison:
            return "poison"
        if self.pierce and self.has_knife and night["wolf_kill"]:
            return "pierce"
        return None

    def info(self):
        return dict(kind="mechanic", learned=self.learned, hasKnife=self.has_knife,
                    poison=self.poison, pierce=self.pierce, previous=self.last_guarded or 0,
                    checks=[dict(round=d, target=t, camp=c) for d, t, c in self.checks])


def settle(night):
    """Pure projection for both gun checks and the simultaneous dawn batch."""
    deaths = {}
    kill, extra = night.get("wolf_kill"), night.get("pierce")
    shield = night.get("mechanic_guard")
    saved = night.get("witch_save")
    # Two shields are still one protection. A simultaneous rescue cancels it.
    if kill and (kill in (night.get("guard_target"), shield)) == (kill == saved):
        deaths[kill] = "wolf"
    # Piercing disables protection but leaves the antidote effective.
    if extra and extra != saved:
        deaths[extra] = "wolf"
    for target in (night.get("witch_poison"), night.get("mechanic_poison")):
        if target and target != shield:
            deaths[target] = "poison"
    return deaths

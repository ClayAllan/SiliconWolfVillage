"""Seat-bound human requests. The form is a projection, never the validator."""
import json
import uuid
from dataclasses import dataclass, field

from agent.model_protocol import TARGET_KINDS, parse_action


# Only fields emitted by the corresponding human form may reach the parser.
# In particular a second "targets" field must never mask a vote_target.
_FIELDS = {
    **{kind: {"vote_target"} for kind in TARGET_KINDS | {"vote"}},
    **{kind: {"speech"} for kind in ("speech", "ack", "order")},
    "consolidation": {"speech", "vote_target"},
    "link": {"targets"},
    "swap": {"targets"},
    "antidote": {"use_antidote"},
    "join_police": {"join_police"},
    "withdraw": {"withdraw"},
    "badge_target": {"badge_target"},
    "react_duel": {"is_duel", "duel_target"},
    "react_explode": {"is_explode", "explode_target"},
}


@dataclass(frozen=True, slots=True)
class PendingHumanAction:
    game_id: str
    day: int
    phase: str
    seat: int
    kind: str
    allowed_targets: tuple[int, ...] | None
    validation_targets: tuple[int, ...] | None
    allowed_flags: tuple[str, ...]
    skill_targets: tuple[int, ...]
    explosion_requires_target: bool
    action_id: str = field(init=False, default_factory=lambda: f"human:{uuid.uuid4().hex}")

    @classmethod
    def issue(cls, engine, seat, kind, context):
        targets = context.get("allowed_targets")
        # The visible choices follow the original, pre-swap seat rules. A secret
        # number swap can only narrow validation on the server, never the form.
        visible = None if targets is None else tuple(targets)
        legal = visible
        if engine.local_seats and kind in {"check", "poison", "guard", "charm", "dream"}:
            role = engine.roles[seat]
            forbidden = {getattr(role, "last_guarded", None)} if kind == "guard" else {seat}
            if kind == "charm":
                forbidden.add(getattr(role, "charm_target", None))
            legal = tuple(s for s in visible if s == 0 or engine.map_night_target(s) not in forbidden)
        action = cls(
            game_id=engine.game_id, day=engine.day, phase=engine.phase, seat=seat, kind=kind,
            allowed_targets=visible, validation_targets=legal,
            allowed_flags=tuple(context["allowed_flags"]),
            skill_targets=tuple(context["skill_targets"]),
            explosion_requires_target=context["explosion_requires_target"],
        )
        action.check_turn(engine)
        return action

    def check_turn(self, engine):
        if (type(self.seat) is not int or not 1 <= self.seat <= 12
                or not engine.is_human(self.seat)
                or type(engine.current_speaker) is not int or engine.current_speaker != self.seat):
            raise ValueError("真人行动席位不匹配")
        if (engine.game_id != self.game_id or engine.day != self.day
                or engine.phase != self.phase or engine.winner):
            raise ValueError("行动请求已过期，请刷新页面后重试")

    def form(self, label, prompt, public):
        return {
            "action_id": self.action_id, "seat": self.seat, "kind": self.kind,
            "label": label, "phase": self.phase, "day": self.day, "prompt": prompt,
            "public": bool(public), "allowed_flags": list(self.allowed_flags),
            "allowed_targets": None if self.allowed_targets is None else list(self.allowed_targets),
        }

    def validate(self, engine, action_id, payload):
        self.check_turn(engine)
        if type(action_id) is not str or action_id != self.action_id:
            raise ValueError("行动请求已过期，请刷新页面后重试")
        if not isinstance(payload, dict) or not payload or not payload.keys() <= _FIELDS.get(self.kind, set()):
            raise ValueError("行动内容与当前请求不匹配")
        context = {
            "allowed_targets": self.validation_targets, "allowed_flags": self.allowed_flags,
            "skill_targets": self.skill_targets, "explosion_requires_target": self.explosion_requires_target,
        }
        response = parse_action(json.dumps(payload, ensure_ascii=False), self.kind, context)
        response.update(reasoning="真人玩家提交", _human_action=True, decision_source="human")
        return response

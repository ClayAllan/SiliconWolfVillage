"""Offline stand-ins for AI seats. No client, credentials, network or model provider."""
import json
import random

from agent.model_protocol import parse_action
from engine import config


class OfflinePlayers:
    good_model = wolf_model = "local-simulation"
    base_url = ""

    def __init__(self, humans, seed):
        self._humans = frozenset(humans)
        self._rng = random.Random(seed)
        self._sequence = 0
        self.clear()

    def clear(self):
        self._pending = {}
        self._contexts = {}
        self._wolves = set()

    def init_agent(self, seat, role, style, private_memory, roster=None):
        if config.ROLE_CLASSES[role].camp == "狼人":
            self._wolves.add(seat)

    def set_recorder(self, recorder, context):
        pass

    def set_hard_facts(self, seat, text):
        pass

    def set_truth(self, text):
        pass

    def inject(self, seat, text):
        pass

    def set_action_context(self, seat, context):
        self._contexts[seat] = context

    def _choose(self, seat, kind, prompt, context):
        targets = [s for s in context.get("allowed_targets", ()) if s]
        choice = self._rng.choice(targets) if targets else 0
        if kind in {"link", "swap"}:
            return {"targets": self._rng.sample(targets, 2)}
        if kind in {"join_police", "withdraw"}:
            return {kind: self._rng.random() < (0.23 if kind == "join_police" else 0.12)}
        if kind == "order":
            return {"speech": "警左"}
        if kind == "badge_target":
            return {"badge_target": choice}
        if kind == "antidote":
            return {"use_antidote": True}
        if kind == "ack":
            return {"speech": "已确认"}
        if kind in {"react_explode", "react_duel"}:
            return {"is_explode" if kind == "react_explode" else "is_duel": False}
        if kind == "consolidation":
            return {"speech": f"这轮我建议集中投给 {choice} 号。", "vote_target": choice}
        if kind == "speech":
            if "狼人战术讨论" in prompt and seat in self._wolves:
                return {"speech": "今晚优先考虑队友之外的目标，白天各自发言。"}
            return {"speech": self._rng.choice((
                "我先保留判断，想听听大家怎么解释自己的选择。",
                "请后面发言的人给出具体的投票理由，方便下一轮核对。",
                "我会把今天的发言和最后的投票放在一起看。",
                "目前线索还少，暂时不跟随没有依据的指认。",
            ))}
        if kind == "vote" and seat in self._wolves and "狼人落刀" in prompt:
            others = sorted(set(targets) - self._wolves)
            choice = others[0] if others else 0
        if kind == "poison" and self._rng.random() < 0.6:
            choice = 0
        return {"vote_target": choice}

    def submit_ai_response(self, seat, prompt, response_kind="speech"):
        if seat in self._humans or self._pending:
            raise RuntimeError("模拟席位调度异常")
        context = self._contexts.pop(seat)
        raw = self._choose(seat, response_kind, prompt, context)
        response = parse_action(json.dumps(raw), response_kind, context)
        self._sequence += 1
        key = f"offline-{self._sequence}"
        self._pending[key] = response
        return key

    def poll_ai_response(self, request_id):
        return True, self._pending.pop(request_id)

    def cancel_ai_response(self, request_id, reason):
        self._pending.pop(request_id, None)
        return {"_is_fallback": True, "decision_source": "manual_skip", "speech": ""}

    def cancel_all_pending(self, reason):
        self._pending.clear()

    def has_pending(self):
        return bool(self._pending)

    def submit_memory_compression(self, seats):
        if not self._humans.isdisjoint(seats):
            raise RuntimeError("真人席位不能参与模拟压缩")
        return "offline-compression"

    def poll_memory_compression(self, request_id):
        return True, {"compressed": 0, "fallback": 0}

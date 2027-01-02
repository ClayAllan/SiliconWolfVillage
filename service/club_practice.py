"""One player's practice table, available only inside an isolated example session."""

from engine.club_boards import roles_for
from service.club_table import _require
from storage.club_store import MemoryStore


def _example(club, eid, rid):
    if type(club.store) is not MemoryStore:
        raise PermissionError("仅限本机示例。")
    event = club.tables.read(club)["events"].get(eid, {})
    if type(rid) is not str or not rid or event.get("round_id") != rid or event.get("mode") != "auto":
        return None
    table = club.tables.get(eid, event)
    if not table or table.seats[0] != event.get("creator"):
        return None
    return table


def choose_role(club, eid, rid, role):
    """Swap only in the initial simulated deal, before the viewer reads seat 1."""
    with club.tables.lock:
        table = _example(club, eid, rid)
        _require(table and table.stage == "cards" and 1 not in table.read and not table.practice,
                 "请在身份确认前重新创建体验桌。")
        if role is not None:
            _require(type(role) is str and role in roles_for(len(table.seats), table.board), "请选择本板子的身份。")
            index = table.roles.index(role)
            table.roles[0], table.roles[index] = table.roles[index], table.roles[0]
        table.practice = True
        table.epoch += 1


def _bot_choice(seat, view):
    """Choose from this actor's own projection without inspecting the full deal."""
    legal = {a["action"]: a["choices"] for a in view["actions"]
             if a["action"] not in ("explode", "explode_take", "duel")}
    if not legal:
        return None
    if "skip" in legal:
        return "skip", None
    action = next(iter(legal))
    values = [o["value"] for o in legal[action]]
    if not values:
        return action, None
    if action == "join":
        return action, int(seat in (2, 3))
    if action in ("withdraw", "transfer", "recommend"):
        return action, 0
    if action == "order":
        return action, 2
    choices = [v for v in values if v]
    if action in ("wolf", "mechanic_kill", "gargoyle_kill"):
        # Pick only among non-teammates. Leave the learner their first dawn.
        choices = [v for v in choices if v != seat and v not in view["marks"]]
    if action in ("wolf", "mechanic_kill", "gargoyle_kill", "shoot", "vote") and view["round"] == 1:
        choices = [v for v in choices if v != 1] or choices
    if not choices:
        return action, 0
    # A common rotating target avoids endless all-abstain nights and PK loops.
    return action, choices[(view["round"] - 1) % len(choices)]


def practice_step(club, eid, rid, *, fast=False):
    """Advance one visible example window per poll, leaving all human choices open."""
    with club.tables.lock:
        table = _example(club, eid, rid)
        _require(type(fast) is bool)
        if not table or not table.practice:
            return
        if table.stage == "cards":
            table.fast_demo = fast
            return
        if table.stage != "playing":
            return
        game = table.game
        game.fast_demo = fast
        turn = game.turn
        table.tick()
        if table.pause_at is not None or table.stage != "playing" or game.turn != turn:
            return
        now = table.time()
        first = game.view(1, now)
        available = [a["action"] for a in first["actions"]]
        if "wolf" in available:
            return  # One pack submission would otherwise preempt the learner.
        wait = 1 if fast else 3
        if "explode_take" in available or "duel" in available:
            # Allow time to choose a target and check the second prompt.
            wait = 8 if fast else 12
        elif "explode" in available:
            wait = 4 if fast else 7
        if first["elapsed"] < wait:
            return
        for seat in range(2, len(table.seats) + 1):
            move = _bot_choice(seat, game.view(seat, now))
            if move:
                action, value = move
                game.act(seat, action, value, now)
                if game.turn != turn:
                    break

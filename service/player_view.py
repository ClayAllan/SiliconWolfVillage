"""Live player data. Re-evaluate knowledge on each read under the service lock."""
from copy import deepcopy

from service.room_view import project_room
from service.view_projection import has_wolf_private_view, is_last_stand_wolf


def player_view(engine, seat):
    view = project_room(engine, "seat", seat, include_reasoning=False)
    view["messages"] = list(engine.seat_messages.get(seat, ()))
    view["wolf_talk"] = []
    if has_wolf_private_view(engine, seat):
        view["wolf_talk"] = [(s, text) for s, text in engine.current_wolf_talk]
    eliminated = (not engine.players[seat]["alive"] and engine.published_alive.get(seat) is False
                  and not is_last_stand_wolf(engine, seat))
    if eliminated or view["winner"]:
        for number, player in engine.players.items():
            view["players"][str(number)]["role"] = player["role"]
    return view


def player_form(engine, action):
    # Never forward an AI prompt, reasoning, unfiltered context or a hidden action.
    form = deepcopy(engine.pending_human_action)
    form.pop("prompt", None)
    form.pop("allowed_flags", None)
    if action.kind == "antidote":
        form["victim"] = engine.map_night_target(engine.night.get("wolf_kill"))
    elif action.kind == "ack":
        form["grave"] = (engine.last_exiled_seat, engine.last_exiled_camp)
    elif action.kind == "react_duel":
        form["allowed_targets"] = list(action.skill_targets)
    return form


def explosion_targets(engine, seat):
    role = engine.roles[seat]
    window = engine._human_explode_window
    if (engine.winner or engine._day_interrupted or engine._human_explode_requested
            or window not in {"election", "discussion"} or not engine.players[seat]["alive"]
            or role.camp != "狼人" or role.role_name in {"狼美人", "恶灵骑士"}):
        return []
    if role.role_name == "白狼王" and window == "discussion":
        return [0] + [s for s in engine.alive_seats() if s != seat]
    return [0]

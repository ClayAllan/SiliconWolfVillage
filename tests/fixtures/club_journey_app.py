"""Loopback-only launcher for run_club_journey_browser. Never installed as an app."""
import secrets
from time import monotonic
from unittest.mock import patch

import streamlit as st

from engine.club_boards import roles_for
from service.club import Club, empty_v2
from service.club_practice import _bot_choice
from service.club_table import table_action, table_view
from storage.club_store import MemoryStore
from ui import club_ui


@st.cache_resource(show_spinner=False)
def fixture():
    club = Club(MemoryStore(empty_v2()), secrets.token_urlsafe(32), secrets.token_urlsafe(32),
                features={"profiles", "avatars", "snapshots", "admin"})
    groups = {}
    for size in (8, 12):
        prefix = "秋叶" if size == 8 else "松风"
        host, *players = [
            club.register(club.group, f"fixture{size}_{i}", "syntheticOnly", nickname=f"{prefix}{i:02}")
            for i in range(size + 1)
        ]
        for person in players[:2]:
            club.edit_profile(person, revision=1, operation_id=secrets.token_hex(16), avatar_id="forest_01")
        eid = club.create(host, f"2030-01-{size:02} 18:00",
                          f"同城模拟{size}人桌 · 北门进楼后走到长廊尽头左转再上二层沿路向南至月光桌游馆西区大厅",
                          mode="auto", size=size, election=size == 12)
        for person in players[2:]:
            club.signup(person, eid, "确定参加")
        groups[size] = host, players, eid
    return club, groups, {}


def finish(club, eid, rid, people):
    """Use legal synthetic actions and an injected clock, never force a winner."""
    now = monotonic()
    with club.tables.lock, patch("service.club_table.monotonic", lambda: now):
        club.tables.tables[eid].game._game.rng.seed(42)
        for _ in range(350):
            now += 120
            for person in people:
                view = table_view(club, person, eid, rid)
                if view["archived"]:
                    return
                assert view["stage"] == "playing"
                choice = _bot_choice(view["seat"], view["game"])
                if choice:
                    action, value = choice
                    table_action(club, person, eid, rid, view["token"], "game:" + action, value)
                    break
    raise AssertionError("Synthetic table failed to archive")


def advance(club, group, state, step):
    host, players, first = group
    doc = club.view(host)
    eid = doc["gatherings"][first]["games"][-1]
    rid = doc["events"][eid]["round_id"]

    def act(person, action, value=None):
        token = table_view(club, person, eid, rid)["token"]
        table_action(club, person, eid, rid, token, action, value)
        return token

    if step == "seat":
        for seat, person in enumerate(players[2:], 3):
            act(person, "seat", seat)
            if person != players[-1]:
                act(person, "ready")
        state[first] = rid, table_view(club, players[0], eid, rid)["token"]
    elif step == "deal":
        # Use a known deal so cross-seat leaks can also be tested on the wire.
        deck = roles_for(len(players))
        deck[1], deck[-1] = deck[-1], deck[1]
        with club.tables.lock, patch("service.club_table._deal", return_value=deck):
            act(players[-1], "ready")
        for person in players[2:]:
            act(person, "read")
    elif step == "finish":
        assert table_view(club, host, eid, rid)["stage"] == "playing"
        finish(club, eid, rid, players)
        report, avatars = club.replay(host, first)
        assert report["players"][1]["name"] == "秋叶01" and avatars["秋叶01"] == "forest_01"
        state["replay"] = report, avatars
        club.edit_profile(players[0], revision=2, operation_id=secrets.token_hex(16), nickname="新秋叶",
                          password="syntheticOnly", avatar_id="forest_02")
        assert club.replay(host, first) == state["replay"]
    elif step == "second":
        assert first != eid and club.replay(host, first) == state["replay"]
        old_rid, token = state[first]
        for game, attempt in [(first, old_rid), (eid, rid)]:
            try:
                table_action(club, players[0], game, attempt, token, "seat", 1)
            except ValueError:
                pass
            else:
                raise AssertionError("First-game command replayed")
        view = table_view(club, players[0], eid, rid)
        assert view["seat"] == 2 and view["seats"][1] == "新秋叶"
        assert not view["ready"] and not view["read"] and not view["role"]
    elif step == "loss":
        # Emulate a replacement cloud process without touching the durable lock.
        with club.tables.lock:
            club.tables.drop(eid, rid)
        assert table_view(club, host, eid, rid)["stage"] == "lost"
        assert club.view(host)["events"][eid]["status"] == "进行中"
    else:
        raise AssertionError(step)


def main():
    from ui.club_links import event_locator

    club, groups, state = fixture()
    step = st.query_params.get("fixture")
    if step:
        size = int(st.query_params["size"])
        if step == "link":
            st.code(event_locator(groups[size][2]))
        else:
            advance(club, groups[size], state, step)
            st.success("fixture-" + step)
        return
    # Override only the backing store. Entry, password checks, routing, signup
    # and the private/public table projections are the actual application.
    club_ui._configured = lambda: club
    club_ui.render_club()


if __name__ == "__main__":
    main()

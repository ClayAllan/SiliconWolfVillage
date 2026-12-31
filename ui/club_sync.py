"""Repaint an open meeting only after a relevant, authorized change."""

from dataclasses import dataclass

import streamlit as st

from service.club_meetings import feed_for, read_feed
from storage.club_store import ClubStoreError


@dataclass(frozen=True)
class MeetingState:
    access: tuple
    roster: tuple
    profiles: tuple


@dataclass
class Cursor:
    revision: int
    signature: MeetingState
    waiting: bool = False


def signature(data, eid):
    e = data["events"].get(eid)
    if not e:
        return None
    names = [*e["queue"], *e["maybe"], *e["roster"], e["judge"]]
    # Leave the displayed terms of a stale signup intact for consent checks.
    return MeetingState(
        access=(e["status"], data["can_organize"], eid in data["created_events"],
                e["judge"], e.get("round_id"), e.get("attempt_id")),
        roster=(e["queue"], e["maybe"], e["roster"], e.get("proposed"), e.get("size", 12)),
        profiles=tuple(data["profile_revisions"].get(n) for n in names),
    )


def edit_key(section, eid):
    return f"club_edit_{section}_{eid}_{st.session_state.get('club_edit_epoch', 0)}"


def observe(club, who, data, eid, revision, *, confirming):
    _watch(club, who, eid, Cursor(revision, signature(data, eid)), confirming)


PENDING = "名单有更新。请先完成确认或收起编辑区，再核对最新名单。"


@st.fragment(run_every=4)
def _watch(club, who, eid, cursor, confirming):
    ss = st.session_state
    if (ss.get("club_last_meet") != eid or ss.get("club_hosting") or ss.get("club_public_screen")
            or ss.get("club_identity", who) != who or ss.get("club_clicked_signup")):
        return
    feed = feed_for(club)
    if cursor.revision == feed.version:
        if cursor.waiting:
            st.caption(PENDING)
        return
    try:
        revision, data = read_feed(feed, club, who)
    except PermissionError:
        # Remove the stale page via the normal fresh login check.
        st.rerun()
    except (ClubStoreError, ValueError):
        st.caption("暂时无法同步，显示上次的名单。稍后会自动重试，也可以点「刷新」。")
        return
    current = signature(data, eid)
    if current == cursor.signature:
        cursor.revision = revision
        cursor.waiting = False
        return
    editing = any(ss.get(edit_key(section, eid)) for section in ("signup", "seats", "event"))
    if (confirming or editing) and current and current.access == cursor.signature.access:
        cursor.revision = revision
        cursor.waiting = True
        st.caption(PENDING)
        return
    ss.club_sync_pending = (feed.identity, who, eid)
    st.rerun()

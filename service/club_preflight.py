"""Private opening checklist on top of the existing process-local table registry."""

from service import club_table
from service.club_codec import snapshot_cards


class TableLoginRequired(PermissionError):
    """An invalid session is distinct from losing access to one specific table."""


def table_view(club, who, eid, rid, public=False):
    # Use the live service even on a worker which imported it before rollout.
    # Keep the same lock through projection and never copy or replace a runtime.
    with club.tables.lock:
        try:
            view = club_table.table_view(club, who, eid, rid, public=public)
        except PermissionError as exc:
            try:
                club._check(club.tables.read(club), who)
            except PermissionError:
                raise TableLoginRequired(str(exc)) from exc
            raise
        if public or not view["controller"] or view["paused"]:
            return view

        seats = view["seats"]
        if view["stage"] == "seating":
            # _access shares the club's existing 30-second cache. Recheck
            # authority in case the cache expired at this exact boundary.
            table, admin, stage, data = club_table._access(club, who, eid, rid)
            if not admin or stage != "seating":
                raise PermissionError("本桌主持权限或名单已变化，请刷新核对。")
            cards = snapshot_cards(data, eid)
            view["preflight"] = {
                "unseated": [cards[n]["nickname"] if cards else n for n in table.roster if n not in table.seats],
                "unready": [i for i, name in enumerate(seats, 1) if name and i not in view["ready"]],
            }
        elif view["stage"] == "cards":
            view["preflight"] = {"unread": [i for i in range(1, len(seats) + 1) if i not in view["read"]]}
        return view

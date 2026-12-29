"""Non-authorizing gathering links. Resolve only in an authenticated club view."""

from hashlib import sha256
import re


def event_locator(eid):
    """Hash the original game ID, stable through rescheduling and later games."""
    return sha256(("club-event:" + eid).encode("utf-8")).hexdigest()[:24]


def parse_entry(params):
    if params.get_all("play") != ["club"] or set(params) - {"play", "event"}:
        raise ValueError
    if "event" not in params:
        return None
    values = params.get_all("event")
    if len(values) != 1 or not re.fullmatch(r"[0-9a-f]{24}", values[0]):
        raise ValueError
    return values[0]


def latest_game(data, locator):
    """Use only events already visible to this account. Ambiguity fails closed."""
    roots = data.get("gatherings", data["events"])
    matches = [eid for eid in roots if event_locator(eid) == locator]
    if len(matches) != 1:
        return None
    root = matches[0]
    return data["gatherings"][root]["games"][-1] if "gatherings" in data else root

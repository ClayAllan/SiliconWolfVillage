"""Stable seating calculations shared with the editor and lock screen."""
from service.club_series import reseat


def seats_for(event, size):
    """Keep in-range seats first, then fill from displaced and available players."""
    seats = reseat(event.get("proposed", []), size, event["queue"] + event["maybe"])
    extras = iter(name for name in event["queue"] if name not in seats)
    return [name or next(extras, None) for name in seats]


def rows(size):
    """Zero-based indices in visual order, like the in-person hand."""
    for left in range((size + 1) // 2):
        right = size - 1 - left
        yield (left, right) if left < right else (left,)

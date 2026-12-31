"""Stable public identifiers for in-person profile choices and frozen cards."""
from hashlib import sha256


NEUTRAL_AVATAR = "neutral"
AVATARS = tuple(f"{group}_{i:02}" for group in ("forest", "traveler", "fantasy") for i in range(1, 13))


def valid_avatar(value):
    return type(value) is str and value in AVATARS


def valid_snapshot_avatar(value):
    # The neutral silhouette is a frozen rendering, never an account choice.
    return type(value) is str and (value == NEUTRAL_AVATAR or valid_avatar(value))


def legacy_default_avatar(mid):
    # Freeze both the algorithm and the original pool across catalogue additions.
    index = int.from_bytes(sha256(("swv-avatar-v1:" + mid).encode()).digest()[:8], "big")
    return AVATARS[index % 36]


def matches_locked_card(data, name, frozen):
    """A lock must agree with the explicit choice, or a known generation of the default."""
    mid = data["ids"][name]
    profile = data.get("profiles", {}).get(mid, {})
    if frozen["nickname"] != profile.get("nickname", name):
        return False
    selected = profile.get("avatar_id")
    if selected is not None:
        return frozen["avatar_id"] == selected
    return frozen["avatar_id"] in (NEUTRAL_AVATAR, legacy_default_avatar(mid))

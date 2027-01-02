"""Keep the club dependency graph coherent across a Streamlit source update.

Only the club entry points use this lock. Rebind an explicit list in dependency
order once per release. Never reload globals of a running fragment, replace a
storage client or recreate a deal. No module name comes from a request.
"""

import importlib
import importlib.util
import sys
from threading import RLock

_lock = RLock()
_MODULES = (
    "engine.club_boards", "engine.club_referee",
    "service.club_avatar_ids", "service.club_reports", "service.club_profiles",
    "service.club_codec", "service.club_series", "service.club_table", "service.club",
    "service.club_meetings", "service.club_signup", "service.club_preflight",
    "service.club_practice", "service.club_rollout",
    "ui.moon_cards", "ui.role_assets", "ui.club_voice", "ui.club_portraits", "ui.club_avatars",
    "ui.club_component", "ui.club_personal", "ui.club_rules", "ui.club_picker",
    "ui.club_seating", "ui.club_meeting", "ui.club_series", "ui.club_sync",
    "ui.club_seat_editor", "ui.club_table", "ui.club_desk", "ui.role_library", "ui.club_ui",
)
# Only stable process state and unchanged types held by signed-in sessions.
_SHARED = {
    "service.club": ("Identity", "_attempt_lock", "_attempts"),
    "service.club_table": ("_routers", "_demos", "_registry_lock"),
    "service.club_meetings": ("_feeds", "_registry_lock"),
    "service.club_signup": ("Choice", "Changed"),
    "service.club_preflight": ("TableLoginRequired",),
}


def _cached(name):
    package, _, attr = name.rpartition(".")
    return sys.modules.get(name) or getattr(sys.modules.get(package), attr, None)


def _refresh(version):
    importlib.invalidate_caches()
    previous = {}
    for name in _MODULES:
        package, _, attr = name.rpartition(".")
        parent = sys.modules.get(package)
        previous[name] = (parent, attr, sys.modules.get(name), getattr(parent, attr, None))
    try:
        for name, (parent, attr, cached, bound) in previous.items():
            old = cached or bound
            if old is None:  # Unused modules can still be imported lazily.
                continue
            spec = importlib.util.spec_from_file_location(name, old.__file__)
            fresh = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(fresh)
            for key in _SHARED.get(name, ()):
                if hasattr(old, key):
                    setattr(fresh, key, getattr(old, key))
            sys.modules[name] = fresh
            setattr(parent, attr, fresh)
        view = importlib.import_module("ui.club_ui")
        if view.MEETING_LAYOUT != version:
            raise ImportError("Incomplete club deployment")
        return view
    except BaseException:
        for name, (parent, attr, cached, bound) in reversed(previous.items()):
            if cached is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = cached
            if bound is not None:
                setattr(parent, attr, bound)
            elif hasattr(parent, attr):
                delattr(parent, attr)
        raise


def current_club(version):
    with _lock:
        view = _cached("ui.club_ui")
        if view is not None and getattr(view, "MEETING_LAYOUT", 0) >= version:
            return view
        if view is None and not any(_cached(name) for name in _MODULES if name != "ui.role_assets"):
            return importlib.import_module("ui.club_ui")
        return _refresh(version)

"""Select the current hand renderer once, without reloading a live table service."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from ui import club_table


if not hasattr(club_table, "_sync_hand"):
    # A rolling update may leave the old renderer in the worker. Load only
    # this stateless UI, preserving existing sessions and component definitions.
    spec = spec_from_file_location("ui.club_ready_view", Path(__file__).with_name("club_table.py"))
    club_table = module_from_spec(spec)
    spec.loader.exec_module(club_table)

render_table = club_table.render_table
render_preferences = club_table.render_preferences
table_style = club_table.table_style

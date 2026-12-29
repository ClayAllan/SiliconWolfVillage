"""Use a separate interpreter to test real module replacement, never the CI worker's imports."""
import subprocess
import sys
from pathlib import Path
from unittest import TestCase


class ReleaseTest(TestCase):
    def test_rolling_update(self):
        subprocess.run([sys.executable, "-c", _PROBE], cwd=Path(__file__).resolve().parents[1],
                       check=True, timeout=60)


_PROBE = """
from concurrent.futures import ThreadPoolExecutor
import sys
from unittest.mock import patch
from ui.club_release import current_club
from ui import club_ui as old, club_desk
from engine import club_boards, game_engine
from service import club as previous, club_table, club_signup, club_codec, club_meetings
from storage import club_store

version = old.MEETING_LAYOUT
assert current_club(version) is old
room, actors, eid = old._demo('auto')
person = actors['玩家']
rid = room.store.read()['events'][eid]['round_id']
first = old.table_view(room, person, eid, rid)
table = room.tables.tables[eid]
feed = old.feed_for(room)
previous._limit_login('scope', 'synthetic')
old.MEETING_LAYOUT -= 1
club_boards.READ_PRESETS = ()
club_codec.NEUTRAL_AVATAR_READER = 0
try:
    current_club(version + 1)
except ImportError:
    pass
else:
    raise AssertionError('mixed source should not start')
assert sys.modules['ui.club_ui'] is old
assert sys.modules['service.club'] is previous
assert sys.modules['engine.club_boards'] is club_boards
assert old.feed_for(room) is feed

with ThreadPoolExecutor(max_workers=6) as pool:
    views = list(pool.map(current_club, [version] * 12))
view = views[0]
assert all(v is view for v in views) and view is not old
from engine import club_boards as updated
from service import club as now, club_codec as codec, club_meetings as meetings
from ui import club_desk as desk
assert len(updated.READ_PRESETS) == 15 and not club_boards.READ_PRESETS
assert codec.NEUTRAL_AVATAR_READER and desk.club_table.NEUTRAL_AVATAR_READER
assert sys.modules['engine.game_engine'] is game_engine
assert sys.modules['storage.club_store'] is club_store
assert now._attempt_lock is previous._attempt_lock
assert now._attempts is previous._attempts and now._attempts['scope','synthetic'][0] == 1
assert view.Identity is previous.Identity and view.club_signup.Choice is club_signup.Choice
after = view.MeetingClub(room.store, room.group, room.admin, features=room.features)
assert after.tables is room.tables and after.tables.tables[eid] is table
assert view.feed_for(after) is feed
assert view.table_view(after, person, eid, rid)['token'] == first['token']
with patch.object(club_meetings, 'project', side_effect=AssertionError):
    assert meetings.read_feed(feed, after, person)[1]['events'][eid]['round_id'] == rid
try:
    meetings.read_feed(feed, after, view.Identity(person.name, 'bad', person.member_id))
except PermissionError:
    pass
else:
    raise AssertionError('unauthorized cached projection')
with patch.object(club_table, '_Table', side_effect=AssertionError):
    next_id = 'another'
    now.club_table.open_table(after.tables, next_id, room.store.read()['events'][eid])
    assert next_id in after.tables.tables
assert room.tables.tables[eid] is table
"""

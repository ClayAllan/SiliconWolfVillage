"""The meeting chart never treats a queue rank or a lock as a live seat."""

from copy import deepcopy
from unittest import TestCase

from service.club_table import table_action, table_view
from ui import club_ui
from ui.club_meeting import Seating, next_step
from ui.club_seating import rows, seats_for


class MeetingSeatingTests(TestCase):
    def test_emphasis_and_queue_are_not_seat_assignments(self):
        self.assertEqual(next_step(False, True, True, 1, 12, False), "share")
        self.assertEqual(next_step(False, True, True, 12, 12, False), "desk")
        self.assertEqual(next_step(False, False, False, 1, 12, False), "signup")
        self.assertEqual(next_step(False, True, True, 1, 12, True), "signup")
        self.assertEqual(next_step(True, False, False, 12, 12, False), "desk")
        queue = Seating.from_event(dict(status="报名中", queue=["甲"], maybe=["乙"]))
        chart = queue.html("甲", None)
        self.assertEqual(chart.count('role="listitem"'), 1)
        self.assertNotIn("空位", chart)
        self.assertEqual(queue.personal_status("甲", "已报名 · 正选第 1 位"), "已报名 · 等待排座")

    def test_rolling_update_accepts_the_previous_seating_module(self):
        # An already-imported layout 3 worker has the old seating module.
        from importlib.util import module_from_spec, spec_from_file_location
        from types import SimpleNamespace
        from unittest.mock import patch

        old = SimpleNamespace(rows=rows, seats_for=seats_for, Seating=object)
        spec = spec_from_file_location("ui.club_rollout_view", club_ui.__file__)
        current = module_from_spec(spec)
        with patch("ui.club_seating", old):
            spec.loader.exec_module(current)
            self.assertIs(current.club_seating, old)
            self.assertIs(current.club_meeting.Seating, Seating)
            self.assertIs(current.club_meeting.next_step, next_step)

    def test_mirrored_numbers_include_odd_middle_once(self):
        for size in range(8, 13):
            pairs = list(rows(size))
            self.assertEqual([r[0] for r in pairs], list(range((size + 1) // 2)))
            self.assertEqual([r[1] for r in pairs if len(r) == 2], list(range(size - 1, (size - 1) // 2, -1)))
            self.assertEqual(sorted(i for pair in pairs for i in pair), list(range(size)))

    def test_status_map_and_default_lock_share_one_plan(self):
        event = dict(status="报名中", queue=["account"], maybe=[], proposed=[None] * 3 + ["account"] + [None] * 8)
        original = deepcopy(event)
        plan = Seating.from_event(event)
        cards = {"account": {"nickname": "<测试>", "recent": True}}
        chart = plan.html("account", cards)
        self.assertIn('<small>04</small>', chart.split('class="self"')[1].split("</div>")[0])
        self.assertIn("近期改名", chart)
        self.assertIn("&lt;测试&gt;", chart)
        self.assertNotIn("account", chart)
        self.assertEqual(plan.personal_status("account", "已递补 · 正选第 1 位"), "已递补 · 正选 · 建议座位 04 号")
        self.assertEqual(plan.count, 1)
        self.assertEqual(list(plan.places), seats_for(event, 12))
        self.assertEqual(event, original)
        del event["proposed"]
        self.assertNotIn("<small>", Seating.from_event(event).html("account", cards))

    def test_substitutes_do_not_erase_registrations_or_renumber_waitlist(self):
        names = [f"F{i:02}" for i in range(1, 12)]
        event = dict(status="报名中", size=8, queue=names[:10], maybe=names[10:],
                     proposed=[names[n - 1] for n in (9, 11, 3, 1, 4, 5, 6, 7)])
        plan = Seating.from_event(event)
        html = plan.html("F01", None) + plan.overflow({})
        for name in names:
            self.assertEqual(html.count(name), 1)
        self.assertIn("正选待排座", html)
        self.assertIn("候补第 2 位", html)
        self.assertEqual(plan.personal_status("F02", "已报名 · 正选第 2 位"), "已报名 · 正选 · 待排座")
        self.assertEqual(plan.personal_status("F09", "候补第 1 位"), "候补第 1 位 · 建议座位 01 号")
        self.assertEqual(plan.personal_status("F11", "待定"), "待定 · 建议座位 02 号")
        self.assertEqual(plan.count, 8)
        event["queue"].remove("F01")
        changed = Seating.from_event(event)
        self.assertEqual(changed.waiting, ("F10",))
        self.assertEqual(changed.places[3], "F02")
        self.assertEqual(changed.personal_status("F09", "已递补 · 正选第 8 位"), "已递补 · 正选 · 建议座位 01 号")

    def test_locked_rosters_are_attendance_only_even_after_private_swaps(self):
        club, people, game = club_ui._demo("paper", 8)
        host, first, members = people["群主"], people["青禾"], people["全员"]

        def event():
            return club.view(host)["events"][game]

        club.change_mode(host, game, "auto", previous=event())
        seats = event()["queue"][:8]
        seats[0], seats[3] = seats[3], seats[0]
        club.arrange(host, game, seats, previous=event())
        partner = members[seats[0]]
        rid = club.start(host, game, seats, previous=event())
        for who, target in ((first, 1), (partner, 4)):
            token = table_view(club, who, game, rid)["token"]
            table_action(club, who, game, rid, token, "swap", target)
        self.assertEqual(table_view(club, first, game, rid)["seats"][0], first.name)
        with self.assertRaises(PermissionError):
            table_view(club, people["玩家"], game, rid)
        locked = event()
        self.assertEqual(locked["roster"][3], first.name)
        chart = Seating.from_event(locked)
        self.assertNotIn("<small>", chart.html(first.name, None))
        self.assertIn("以电子牌桌为准", chart.html(first.name, None))
        self.assertEqual(chart.personal_status(first.name, "已确认到场"), "已确认到场")
        paper = Seating.from_event(dict(locked, mode="paper"))
        self.assertEqual(paper.personal_status(first.name, "已确认到场"), "已确认到场")
        self.assertNotIn("<small>", paper.html(first.name, None))
        self.assertIn("以现场法官安排为准", paper.html(first.name, None))

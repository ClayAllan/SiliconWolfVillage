"""Authenticated gathering navigation through the real app and synthetic stores."""

from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from engine.club_boards import board_name, roles_for
from service.club import Club, Identity, empty_club, empty_v2
from storage.club_store import MemoryStore
from ui.club_links import event_locator, latest_game
from ui.club_ui import CLUB_URL

APP = str(Path(__file__).resolve().parents[1] / "app.py")


class ClubLinksTest(TestCase):
    def setUp(self):
        self.owner = Identity("", "XZ1_456-k9E")
        self.club = Club(MemoryStore(empty_v2()), "Ab3-Gh7_90M", self.owner.key)
        self.member = self.club.register(self.club.group, "测试成员", "test-member")
        self.a = self.club.create(self.owner, "2027-01-01 18:00", "甲厅")
        self.b = self.club.create(self.owner, "2027-01-02 18:00", "乙厅")
        configured = patch("ui.club_ui._configured", return_value=self.club)
        self.configure = configured.start()
        self.addCleanup(configured.stop)

    def open(self, eid=None):
        app = AppTest.from_file(APP, default_timeout=20)
        app.query_params["play"] = "club"
        if eid:
            app.query_params["event"] = event_locator(eid)
        return app.run()

    def click(self, app, label):
        next(b for b in app.button if b.label == label).click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)

    def login(self, app):
        app.text_input[0].set_value(self.member.name)
        app.text_input[1].set_value("test-member")
        self.click(app, "成员登录")

    def check_target(self, app, gid):
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.session_state["club_last_meet"], gid)
        place = self.club.view(self.owner)["events"][gid]["place"]
        self.assertTrue(any(place in h.proto.body and "c-meet" in h.proto.body for h in app.get("html")))
        for key in ("club_hosting", "club_public_screen", "club_result"):
            self.assertNotIn(key, app.session_state)

    def test_strict_route_rejects_invalid_or_duplicate_parameters_before_configuration(self):
        locator = event_locator(self.b)
        self.assertRegex(locator, r"^[0-9a-f]{24}$")
        for params in [
            {"play": ["club", "club"]}, {"play": ["club", "remote"]}, {"room": "test"},
            {"table": "test"}, {"event": [locator, locator]}, {"event": ["", locator]},
            {"event": ""}, {"event": "a" * 25}, {"event": "a" * 23}, {"event": locator + "\n"},
            {"event": "A" * 24}, {"event": "０" * 24}, {"event": "a" * 23 + "/"},
            {"event": locator, "other": "invalid"}, {"event": locator, "play": "other"},
        ]:
            with self.subTest(params=params):
                app = AppTest.from_file(APP, default_timeout=20)
                app.query_params.update({"play": "club", **params})
                app.run()
                self.assertFalse(app.exception)
                self.assertTrue(app.error)
                self.assertFalse(app.text_input)
        self.configure.assert_not_called()

    def test_anonymous_demo_registration_logout_and_login(self):
        with patch.object(self.club, "view", side_effect=AssertionError):
            app = self.open(self.b)
            unknown = self.open("0" * 16)
            self.assertEqual([c.value for c in app.caption], [c.value for c in unknown.caption])
            self.assertTrue(any("登录或注册后" in c.value for c in app.caption))
            self.assertFalse(app.warning)
            self.assertFalse(app.error)
            self.click(app, "查看示例")
            self.assertNotIn("club_link", app.session_state)
            self.assertTrue(any("【示例" in code.value and CLUB_URL not in code.value for code in app.code))
            self.click(app, "退出体验")
        app.radio[0].set_value("注册账号").run()
        for item, value in zip(app.text_input, ("新测试", self.club.group, "test-member", "test-member"), strict=True):
            item.set_value(value)
        app.checkbox[0].check()
        self.click(app, "注册账号")
        self.check_target(app, self.b)
        self.assertEqual(app.query_params["event"], [event_locator(self.b)])
        self.assertEqual(self.club.view(self.owner)["events"][self.b]["queue"], [])
        app.segmented_control(key="club_menu").set_value("我的").run()
        self.click(app, "退出登录")
        self.login(app)
        self.check_target(app, self.b)
        self.assertTrue(any(v.value.endswith(CLUB_URL + "&event=" + event_locator(self.b)) for v in app.code))

    def test_legacy_entry_existing_session_picker_and_changed_schedule(self):
        app = self.open()
        self.login(app)
        self.check_target(app, self.a)
        app.query_params["event"] = event_locator(self.b)
        app.run()
        self.check_target(app, self.b)
        self.club.reschedule(self.owner, self.b, "2027-01-03 19:00", "新乙厅", previous=("2027-01-02 18:00", "乙厅"))
        self.click(app, "刷新")
        self.check_target(app, self.b)
        select = next(s for s in app.selectbox if s.label == "选择场次")
        select.select(self.a).run()
        self.click(app, "刷新")
        self.check_target(app, self.a)
        app.segmented_control(key="club_menu").set_value("我的").run()
        self.click(app, "刷新")
        self.assertEqual(app.segmented_control(key="club_menu").value, "我的")
        app.query_params["event"] = event_locator(self.a)
        app.run()
        self.check_target(app, self.a)
        self.assertEqual(app.segmented_control(key="club_menu").value, "约局")
        self.login(fresh := self.open(self.b))
        self.check_target(fresh, self.b)
        self.assertNotIn("甲厅", fresh.code[0].value)
        self.assertIn("新乙厅", fresh.code[0].value)

    def test_coalesced_manual_switch_discards_old_signup(self):
        before = self.club.store.read()
        for label in ("我要参加", "先待定", "我来当法官"):
            with self.subTest(label=label):
                app = self.open(self.a)
                self.login(app)
                next(s for s in app.selectbox if s.label == "选择场次").select(self.b)
                self.click(app, label)
                self.check_target(app, self.b)
                self.assertEqual(self.club.store.read(), before)
                self.assertFalse(app.success)
                self.assertTrue(any("未提交" in x.value for x in app.warning))
        self.click(app, "我要参加")
        self.assertEqual(self.club.view(self.owner)["events"][self.b]["queue"], [self.member.name])

    def test_opening_a_new_link_discards_a_delayed_signup_and_host_view(self):
        app = self.open(self.a)
        self.login(app)
        old = next(b for b in app.button if b.label == "我要参加")
        old.click()
        app.query_params["event"] = event_locator(self.b)
        app.run()
        self.check_target(app, self.b)
        self.assertFalse(app.success)
        before = self.club.store.read()
        for game in (self.a, self.b):
            self.assertFalse(before["events"][game]["queue"])
        app.session_state["club_hosting"] = self.a
        app.session_state["club_result"] = (self.a, "old", {})
        app.query_params["event"] = event_locator(self.a)
        app.run()
        self.check_target(app, self.a)
        self.assertEqual(before, self.club.store.read())

    def test_unknown_and_cancelled_never_switch_to_active_neighbor(self):
        app = self.open("0" * 16)
        self.login(app)
        self.assertTrue(any("活动不可用" in x.value for x in app.warning))
        self.assertNotIn("我要参加", [b.label for b in app.button])
        self.click(app, "查看其他活动")
        self.check_target(app, self.a)
        self.assertNotIn("event", app.query_params)
        app.query_params["event"] = event_locator(self.b)
        app.run()
        self.check_target(app, self.b)
        self.club.manage(self.owner, self.b, "取消活动")
        self.click(app, "刷新")
        for page in (app, self.open(self.b)):
            if page is not app:
                self.login(page)
            self.assertTrue(any("已取消" in x.value for x in page.info))
            self.assertNotIn("我要参加", [b.label for b in page.button])
            self.assertFalse(page.get("code"))

    def test_first_link_tracks_lock_break_second_game_and_end(self):
        from ui.club_ui import _demo
        club, actors, gid = _demo("paper", 9)
        self.club = self.configure.return_value = club
        judge = actors["法官"]
        host = self.owner = actors["群主"]
        self.a = club.create(host, "2027-01-01 18:00", "另一个场地")

        def group():
            return club.view(host)["gatherings"][gid]

        def open_link():
            app = self.open(gid)
            app.session_state["club_identity"] = judge
            return app.run()

        link = CLUB_URL + "&event=" + event_locator(gid)
        self.assertTrue(any(c.value.endswith(link) for c in open_link().code))
        roster = club.view(judge)["events"][gid]["queue"]
        rid = club.start(judge, gid, roster)
        app = open_link()
        self.check_target(app, gid)
        self.assertTrue(any("名单已锁定" in h.proto.body for h in app.get("html")))
        report = dict(schema=1, event_id=gid, attempt_id=rid, judge=judge.name, board=board_name(9),
                      winner="狼人", timeline=["好人出局，狼人获胜。"],
                      players=[dict(name=n, role=r) for n, r in zip(roster, roles_for(9))])
        club.finish(judge, gid, report, attempt_id=rid)
        self.click(app, "刷新")
        self.assertTrue(any("局间休息" in h.proto.body for h in app.get("html")))
        asleep = open_link()
        new = club.next_game(host, gid, previous=group())
        self.click(app, "刷新")
        for page in (app, open_link()):
            self.check_target(page, new)
            self.assertTrue(any("第 2 局" in h.proto.body for h in page.get("html")))
            self.assertTrue(any(c.value.endswith(link) for c in page.code))
        club.end_gathering(host, new, previous=group(), event_snapshot=club.view(host)["events"][new])
        self.click(asleep, "刷新")
        self.assertTrue(any("第 2 局" in x.value for x in asleep.info))
        self.assertNotIn("我要参加", [b.label for b in asleep.button])
        closed = open_link()
        self.assertTrue(any("已取消" in x.value for x in closed.info))
        self.assertNotIn("我要参加", [b.label for b in closed.button])
        previous = next(g for g, group in club.view(host)["gatherings"].items()
                        if group["closed"] and g != gid)
        ended = self.open(previous)
        ended.session_state["club_identity"] = judge
        ended.run()
        self.assertTrue(any("已结束" in x.value for x in ended.info))
        self.assertNotIn("我要参加", [b.label for b in ended.button])

    def test_legacy_view_and_ambiguous_locator(self):
        legacy = Club(MemoryStore(empty_club()), self.club.group, self.owner.key)
        eid = legacy.create(self.owner, "2027-02-02 19:00", "旧场")
        data = legacy.view(self.owner)
        self.assertEqual(latest_game(data, event_locator(eid)), eid)
        with patch("ui.club_links.event_locator", return_value=event_locator(self.a)):
            self.assertIsNone(latest_game(self.club.view(self.owner), event_locator(self.a)))

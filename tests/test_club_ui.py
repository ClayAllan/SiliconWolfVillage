"""Two independent Streamlit sessions with the same in-memory club."""

from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from service.club import Club, Identity, empty_club
from storage.club_store import MemoryStore
from ui.club_component import judge_html

ROOT = Path(__file__).resolve().parents[1]


class ClubUITest(TestCase):
    @staticmethod
    def start():
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        app.query_params["play"] = "club"
        return app.run()

    def click(self, app, button):
        next(x for x in app.button if x.label == button).click().run()
        self.assertFalse(app.exception)

    # Streamlit AppTest does not host v2 components. The Chrome suite uses the real hand.
    @patch("ui.club_table._voice", new=lambda *args: None)
    @patch("ui.club_table._hand", new=lambda *args: None)
    def test_examples_switch_while_retaining_isolated_tables(self):
        with patch("ui.club_ui._configured", return_value=None):
            app = self.start()
            self.click(app, "查看示例")
            self.click(app, "加入候补")
            self.assertEqual(app.session_state["club_active_example"], "paper")
            app.segmented_control(key="club_menu").set_value("战绩").run()
            for mode in ("digital", "auto", "paper", "digital"):
                app.segmented_control(key="club_sample_mode").set_value(mode).run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                self.assertEqual(app.session_state["club_active_example"], mode)
                if mode == "paper":
                    self.assertEqual(app.segmented_control(key="club_menu").value, "约局")
                    self.assertIn("模拟青禾临时退出", [b.label for b in app.button])
                else:
                    self.assertIn("返回约局", [b.label for b in app.button])
                    self.assertNotIn("club_menu", [c.key for c in app.segmented_control])
                    selector = app.selectbox(key="club_trial_seat" if mode == "digital" else "club_pick_seat")
                    self.assertEqual("真人法官" in selector.options, mode == "digital")
                    self.assertEqual(selector.value, "01 号 · 我" if mode == "digital" else None)
                    if mode == "auto":
                        self.assertTrue(app.toggle(key="club_follow").value)
                        selector.select("03 号 · 南风").run()
                        self.assertFalse(app.toggle(key="club_follow").value)
                        self.assertEqual(app.selectbox(key="club_trial_seat").value, "03 号 · 南风")
                        app.toggle(key="club_follow").set_value(True).run()
                        self.assertEqual(app.session_state["club_demo_actor"].name, "我")
                    _, _, eid = app.session_state["club_examples"][mode]
                    self.assertEqual(app.session_state["club_hosting"], eid)
                    if mode == "digital":
                        app.selectbox(key="club_trial_seat").select("真人法官").run()
            samples = app.session_state["club_examples"]
            self.assertEqual(len({id(c.store) for c, _, _ in samples.values()}), 3)
            self.assertEqual(samples["paper"][0].store.read()["events"][samples["paper"][2]]["queue"][-1], "我")
            self.click(app, "退出体验")
            self.assertNotIn("club_examples", app.session_state)
            self.assertIn("查看示例", [b.label for b in app.button])

    @patch("ui.club_table._voice", new=lambda *args: None)
    @patch("ui.club_table._hand", new=lambda *args: None)
    def test_lobby_preview_stays_offline_and_returns_to_selected_chapter(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp, patch("ui.club_ui._configured", side_effect=AssertionError), \
                patch("storage.session_storage.storage_paths", return_value=(tmp, tmp)):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=25).run()
            self.click(app, "查看示例 · 零 API")
            app.segmented_control(key="v_chapter").set_value("终局复盘").run()
            for mode in ("auto", "digital"):
                app.button(key="v_example_" + mode).click().run()
                self.assertFalse(app.exception)
                self.assertEqual(app.session_state["club_active_example"], mode)
                self.assertIsNone(app.session_state["game_service"])
                self.assertEqual(app.query_params["play"], ["club"])
                self.click(app, "退出体验")
                self.assertNotIn("play", app.query_params)
                self.assertNotIn("club_examples", app.session_state)
                self.assertEqual(app.segmented_control(key="v_chapter").value, "终局复盘")

    def test_automatic_example_guides_only_synthetic_seats_without_submitting(self):
        from service.club_table import demo_focus, table_action, table_view
        from ui.club_ui import _demo

        roles = "平民 狼人 平民 守卫 狼人 预言家 女巫 猎人 平民 狼人 狼人 平民".split()
        with patch("service.club_table._deal", return_value=roles):
            club, people, eid = _demo("auto")
        options = dict(enumerate(people["席位"], 1))
        rid = club.store.read()["events"][eid]["round_id"]
        self.assertEqual(demo_focus(club, eid, rid), 1)
        view = table_view(club, options[1], eid, rid)
        table_action(club, options[1], eid, rid, view["token"], "read")
        self.assertIsNone(demo_focus(club, eid, rid))
        with patch("service.club_table.monotonic", return_value=club.tables.tables[eid].time() + 10):
            self.assertEqual(demo_focus(club, eid, rid), 4)
        self.assertFalse(table_view(club, options[4], eid, rid)["game"]["submitted"])
        self.assertIsNone(demo_focus(club, eid, "a previous round"))
        with patch.object(club, "store", object()), self.assertRaises(PermissionError):
            demo_focus(club, eid, rid)

    def test_offline_file_includes_seed_and_no_server_credentials(self):
        html = judge_html({"players": ["</script><img>"], "event_id": "0" * 16})
        self.assertIn("window.clubImage", html)
        self.assertNotIn("</script><img>", html)
        self.assertNotIn("SWV_CLUB_TOKEN", html)
        self.assertNotIn("https://api.github.com", html)

    def test_organizer_must_confirm_the_current_locked_roster(self):
        owner = Identity("", "XZ1_456-k9E")
        club = Club(MemoryStore(empty_club()), "Ab3-Gh7_90M", owner.key)
        judge, organizer, *players = [club.register(club.group, f"成员{i}", "my-fixture") for i in range(15)]
        eid = club.create(owner, "2027-01-10 18:30", "模拟厅")
        club.signup(judge, eid, "担任法官")
        for p in players:
            club.signup(p, eid, "确定参加")
        queue = [p.name for p in players]
        club.start(judge, eid, queue[:12])
        with patch("ui.club_ui._configured", return_value=club):
            app = self.start()
            app.text_input[0].set_value(organizer.name)
            app.text_input[1].set_value("my-fixture")
            self.click(app, "成员登录")
            self.assertNotIn("重新开放报名", [b.label for b in app.button])
            club.set_organizer(owner, organizer.name, True)
            self.click(app, "刷新")
            self.assertTrue(next(b for b in app.button if b.label == "重新开放报名").disabled)
            app.checkbox[0].check().run()
            self.assertFalse(next(b for b in app.button if b.label == "重新开放报名").disabled)
            # Another organizer has already relocked the table with a new player.
            club.manage(owner, eid, "重新开放")
            club.start(judge, eid, queue[1:])
            self.click(app, "重新开放报名")
            self.assertEqual(club.view(owner)["events"][eid]["roster"], queue[1:])
            self.assertTrue(next(b for b in app.button if b.label == "重新开放报名").disabled)
            app.checkbox[0].check().run()
            self.click(app, "重新开放报名")
            self.assertEqual(club.view(owner)["events"][eid]["status"], "报名中")
            self.assertNotIn("重新开放报名", [b.label for b in app.button])
            self.assertIn("保存时间和地点", [b.label for b in app.button])

    def test_member_publishes_first_event_and_changes_judge(self):
        owner = Identity("", "XZ1_456-k9E")
        club = Club(MemoryStore(empty_club()), "Ab3-Gh7_90M", owner.key)
        creator, judge = [club.register(club.group, name, "my-fixture") for name in ("夜枭", "白鹭")]
        with patch("ui.club_ui._configured", return_value=club):
            app = self.start()
            app.text_input[0].set_value(creator.name)
            app.text_input[1].set_value("my-fixture")
            self.click(app, "成员登录")
            app.text_input[0].set_value("测试棋室")
            self.click(app, "发布活动")
            eid, = club.view(creator)["created_events"]
            self.assertIn("我要参加", [b.label for b in app.button])
            self.assertIn("保存时间和地点", [b.label for b in app.button])
            club.signup(judge, eid, "担任法官")
            self.click(app, "刷新")
            self.assertNotIn("进入法官台", [b.label for b in app.button])
            next(b for b in app.selectbox if b.label == "其他操作").select("更换法官").run()
            next(c for c in app.checkbox if c.label == "确认更换法官").check().run()
            self.click(app, "确认调整")
            self.assertIsNone(club.view(creator)["events"][eid]["judge"])

    def test_guide_can_reopen_and_signed_in_reader_returns_to_account(self):
        club = Club(MemoryStore(empty_club()), "Ab3-Gh7_90M", "XZ1_456-k9E")
        member = club.register("Ab3-Gh7_90M", "图鉴测试", "my-fixture")
        with patch("ui.club_ui._configured", return_value=club):
            app = self.start()
            self.click(app, "板子图鉴与常见问题")
            self.assertFalse(app.warning)
            self.click(app, "返回约局")
            app.text_input[0].set_value(member.name)
            app.text_input[1].set_value("my-fixture")
            self.click(app, "成员登录")
            app.segmented_control(key="club_menu").set_value("我的").run()
            self.click(app, "板子图鉴与常见问题")
            self.assertFalse(app.warning)
            self.click(app, "返回我的")
            self.assertEqual(app.segmented_control(key="club_menu").value, "我的")
            self.assertEqual(app.session_state["club_identity"].name, member.name)
            self.assertNotIn("club_examples", app.session_state)

    def test_two_sessions_registration_privilege_and_revocation(self):
        group = "Ab3-Gh7_90M"
        admin_key = "XZ1_456-k9E"
        club = Club(MemoryStore(empty_club()), group, admin_key)
        with patch("ui.club_ui._configured", return_value=club):
            admin = self.start()
            admin.radio[0].set_value("群主管理").run()
            admin.text_input[0].set_value(admin_key)
            self.click(admin, "群主管理")
            admin.text_input[0].set_value("测试棋室")
            self.click(admin, "发布活动")
            self.assertEqual(len(club.store.read()["events"]), 1)
            player = self.start()
            player.radio[0].set_value("注册账号").run()
            player.text_input[0].set_value("夜枭")
            player.text_input[1].set_value(group)
            player.text_input[2].set_value("test-member")
            player.text_input[3].set_value("test-member")
            player.checkbox[0].check()
            self.click(player, "注册账号")
            self.assertNotIn("club_new_key", player.session_state)
            self.assertNotEqual(player.session_state["club_identity"].key, "test-member")
            self.assertIn("发布新活动", [b.label for b in player.button])
            self.assertNotIn("保存时间和地点", [b.label for b in player.button])
            self.click(player, "我要参加")
            self.click(admin, "刷新")
            self.assertTrue(any("夜枭" in x.proto.body for x in admin.get("html")))
            self.assertNotIn("test-member", str(admin.get("code")))
            admin.segmented_control[0].set_value("成员与权限").run()
            admin.selectbox(key="club_delegate_name").select("夜枭").run()
            self.click(admin, "授权 夜枭 代管活动")
            self.click(player, "刷新")
            labels = [b.label for b in player.button]
            self.assertIn("发布新活动", labels)
            self.assertNotIn("club_rotate", [s.key for s in player.selectbox])
            self.assertFalse(any("撤销" in label for label in labels))
            next(t for t in player.text_input if t.label == "新集合地点").set_value("新的棋室")
            self.click(player, "保存时间和地点")
            event = next(iter(club.store.read()["events"].values()))
            self.assertEqual((event["place"], event["queue"]), ("新的棋室", ["夜枭"]))
            self.click(admin, "撤销 夜枭 的代管权限")
            self.click(player, "刷新")
            self.assertIn("发布新活动", [b.label for b in player.button])
            self.assertNotIn("保存时间和地点", [b.label for b in player.button])
            player.segmented_control[0].set_value("我的").run()
            self.click(player, "退出登录")
            player.text_input[0].set_value("夜枭")
            self.assertEqual([t.label for t in player.text_input], ["游戏昵称", "密码"])
            player.text_input[1].set_value("test-member")
            self.click(player, "成员登录")
            next(box for box in player.selectbox if box.label == "改为").select("取消报名").run()
            self.assertIn("确认取消报名", [b.label for b in player.button])
            admin.selectbox(key="club_rotate").select("夜枭").run()
            for field in ("新密码", "确认新密码"):
                next(t for t in admin.text_input if t.label == field).set_value("temp-test")
            next(c for c in admin.checkbox if "原密码" in c.label).check()
            self.click(admin, "重置 夜枭 的密码")
            self.assertTrue(admin.success)
            self.click(player, "确认取消报名")
            self.assertTrue(player.warning)
            self.assertEqual(next(iter(club.store.read()["events"].values()))["queue"], ["夜枭"])
            self.click(player, "退出")
            player.text_input[0].set_value("夜枭")
            player.text_input[1].set_value("temp-test")
            self.click(player, "成员登录")
            player.segmented_control[0].set_value("我的").run()
            for box, value in zip(player.text_input, ["temp-test", "new-test", "new-test"]):
                box.set_value(value)
            self.click(player, "保存新密码")
            self.assertTrue(player.success)
            self.assertEqual(club.login("夜枭", "new-test"), player.session_state["club_identity"])
            player.segmented_control[0].set_value("约局").run()
            self.assertIn("更改报名", [e.label for e in player.expander])

    def test_selected_event_survives_reordering_and_falls_back_on_cancellation(self):
        owner = Identity("", "XZ1_456-k9E")
        club = Club(MemoryStore(empty_club()), "Ab3-Gh7_90M", owner.key)
        actor = club.register(club.group, "月牙", "my-fixture")
        first, second, third = [
            club.create(owner, f"2027-01-{day} 18:30", "模拟厅") for day in (10, 17, 24)
        ]

        def picker():
            return next(box for box in app.selectbox if box.label == "选择场次")

        with patch("ui.club_ui._configured", return_value=club):
            app = self.start()
            app.text_input[0].set_value(actor.name)
            app.text_input[1].set_value("my-fixture")
            self.click(app, "成员登录")
            picker().select(second).run()
            self.assertEqual(picker().value, second)
            club.reschedule(owner, second, "2027-01-31 20:00", "新厅", previous=("2027-01-17 18:30", "模拟厅"))
            self.click(app, "刷新")
            self.assertEqual(picker().value, second)
            self.assertIn("新厅", picker().options[-1])
            club.manage(owner, second, "取消活动")
            self.click(app, "刷新")
            self.assertEqual(picker().value, first)
            picker().select(third).run()
            self.assertEqual(picker().value, third)

    def test_judge_opens_selected_event_and_cannot_lock_another_after_cancellation(self):
        owner = Identity("", "XZ1_456-k9E")
        club = Club(MemoryStore(empty_club()), "Ab3-Gh7_90M", owner.key)
        host = club.register(club.group, "法官甲", "test-host")
        players = [club.register(club.group, f"成员{i}", "test-pass") for i in range(12)]
        first, second = [club.create(owner, f"2027-01-{day} 18:30", "模拟厅") for day in (10, 17)]
        for eid in (first, second):
            club.signup(host, eid, "担任法官")
            for player in players:
                club.signup(player, eid, "确定参加")
        with patch("ui.club_ui._configured", return_value=club):
            app = self.start()
            app.text_input[0].set_value(host.name)
            app.text_input[1].set_value("test-host")
            self.click(app, "成员登录")
            next(box for box in app.selectbox if box.label == "选择场次").select(second).run()
            app.segmented_control[0].set_value("我的").run()
            app.segmented_control[0].set_value("约局").run()
            self.assertEqual(next(box for box in app.selectbox if box.label == "选择场次").value, second)
            self.click(app, "进入法官台")
            self.assertEqual(app.session_state["club_hosting"], second)
            club.manage(owner, second, "取消活动")
            self.click(app, "确认到场并锁定名单 · 12/12")
            self.assertEqual(club.view(owner)["events"][first]["status"], "报名中")
            self.assertNotIn("club_hosting", app.session_state)
            self.click(app, "进入法官台")
            club.manage(owner, first, "解除法官")
            self.click(app, "刷新")
            self.assertNotIn("进入法官台", [b.label for b in app.button])
            self.assertIn("我来当法官", [b.label for b in app.button])
            self.assertFalse(app.multiselect)

    def test_locked_status_uses_attendance_and_refresh_shows_promotion(self):
        from ui.club_ui import _personal_status

        who = Identity("候补甲", "fixture")
        event = dict(status="报名中", judge="主持甲", queue=[str(i) for i in range(12)] + [who.name],
                     maybe=[], roster=[])
        with patch("ui.club_ui.st.session_state", {}):
            self.assertEqual(_personal_status(who, "a", event), "候补第 1 位")
            event["queue"].pop(0)
            self.assertEqual(_personal_status(who, "a", event), "已递补 · 正选第 12 位")
            self.assertEqual(_personal_status(who, "b", event), "已报名 · 正选第 12 位")
            event.update(status="进行中", roster=list(event["queue"][:-1]) + ["替补乙"])
            self.assertIn("未在", _personal_status(who, "a", event))
            self.assertEqual(_personal_status(Identity("替补乙", "fixture"), "a", event), "已确认到场")

    def test_registration_requires_consent_invite_and_matching_password(self):
        club = Club(MemoryStore(empty_club()), "Ab3-Gh7_90M", "XZ1_456-k9E")
        with patch("ui.club_ui._configured", return_value=club):
            app = self.start()
            app.radio[0].set_value("注册账号").run()
            for invite, confirm, consent in (
                ("wrong", "new-pass", True), (club.group, "mismatch", True), (club.group, "new-pass", False)
            ):
                for box, value in zip(app.text_input, ["夜枭", invite, "new-pass", confirm]):
                    box.set_value(value)
                app.checkbox[0].set_value(consent)
                self.click(app, "注册账号")
                self.assertTrue(app.warning)
                self.assertEqual(club.store.read(), empty_club())

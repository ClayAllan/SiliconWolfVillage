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
            player.radio[0].set_value("首次加入").run()
            player.text_input[0].set_value("夜枭")
            player.text_input[1].set_value(group)
            player.text_input[2].set_value("test-member")
            player.text_input[3].set_value("test-member")
            player.checkbox[0].check()
            self.click(player, "首次加入")
            self.assertNotIn("club_new_key", player.session_state)
            self.assertNotEqual(player.session_state["club_identity"].key, "test-member")
            self.assertNotIn("发布活动", [b.label for b in player.button])
            self.click(player, "确定参加")
            self.click(admin, "刷新")
            self.assertTrue(any("夜枭" in x.proto.body for x in admin.get("html")))
            self.assertNotIn("test-member", str(admin.get("code")))
            admin.selectbox(key="club_delegate_name").select("夜枭").run()
            self.click(admin, "授权 夜枭 代管活动")
            self.click(player, "刷新")
            labels = [b.label for b in player.button]
            self.assertIn("发布活动", labels)
            self.assertNotIn("club_rotate", [s.key for s in player.selectbox])
            self.assertFalse(any("撤销" in label for label in labels))
            next(t for t in player.text_input if t.label == "新集合地点").set_value("新的棋室")
            self.click(player, "保存时间和地点")
            event = next(iter(club.store.read()["events"].values()))
            self.assertEqual((event["place"], event["queue"]), ("新的棋室", ["夜枭"]))
            self.click(admin, "撤销 夜枭 的代管权限")
            self.click(player, "刷新")
            self.assertNotIn("发布活动", [b.label for b in player.button])
            self.click(player, "退出")
            player.text_input[0].set_value("夜枭")
            self.assertEqual([t.label for t in player.text_input], ["固定昵称", "密码"])
            player.text_input[1].set_value("test-member")
            self.click(player, "成员登录")
            self.assertIn("取消报名", [b.label for b in player.button])
            admin.selectbox(key="club_rotate").select("夜枭").run()
            for field in ("新密码", "确认新密码"):
                next(t for t in admin.text_input if t.label == field).set_value("temp-test")
            next(c for c in admin.checkbox if "原密码" in c.label).check()
            self.click(admin, "重置 夜枭 的密码")
            self.assertTrue(admin.success)
            self.click(player, "取消报名")
            self.assertTrue(player.warning)
            self.assertEqual(next(iter(club.store.read()["events"].values()))["queue"], ["夜枭"])
            self.click(player, "退出")
            player.text_input[0].set_value("夜枭")
            player.text_input[1].set_value("temp-test")
            self.click(player, "成员登录")
            for box, value in zip(player.text_input, ["temp-test", "new-test", "new-test"]):
                box.set_value(value)
            self.click(player, "保存新密码")
            self.assertTrue(player.success)
            self.assertEqual(club.login("夜枭", "new-test"), player.session_state["club_identity"])
            self.assertIn("取消报名", [b.label for b in player.button])

    def test_registration_requires_consent_invite_and_matching_password(self):
        club = Club(MemoryStore(empty_club()), "Ab3-Gh7_90M", "XZ1_456-k9E")
        with patch("ui.club_ui._configured", return_value=club):
            app = self.start()
            app.radio[0].set_value("首次加入").run()
            for invite, confirm, consent in (
                ("wrong", "new-pass", True), (club.group, "mismatch", True), (club.group, "new-pass", False)
            ):
                for box, value in zip(app.text_input, ["夜枭", invite, "new-pass", confirm]):
                    box.set_value(value)
                app.checkbox[0].set_value(consent)
                self.click(app, "首次加入")
                self.assertTrue(app.warning)
                self.assertEqual(club.store.read(), empty_club())

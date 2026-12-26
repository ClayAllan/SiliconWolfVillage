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
        judge, organizer, *players = [club.register(club.group, f"成员{i}") for i in range(15)]
        eid = club.create(owner, "2027-01-10 18:30", "模拟厅")
        club.signup(judge, eid, "担任法官")
        for p in players:
            club.signup(p, eid, "确定参加")
        queue = [p.name for p in players]
        club.start(judge, eid, queue[:12])
        with patch("ui.club_ui._configured", return_value=club):
            app = self.start()
            app.text_input[0].set_value(organizer.name)
            app.text_input[1].set_value(club.group)
            app.text_input[2].set_value(organizer.key)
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
            player.checkbox[0].check()
            self.click(player, "首次加入")
            token = player.session_state["club_new_key"]
            self.assertRegex(token, r"^[A-Za-z0-9_-]{10}[AEIMQUYcgkosw048]$")
            self.click(player, "已保存，隐藏凭证")
            self.assertNotIn("发布活动", [b.label for b in player.button])
            self.click(player, "确定参加")
            self.click(admin, "刷新")
            self.assertTrue(any("夜枭" in x.proto.body for x in admin.get("html")))
            self.assertNotIn(token, str(admin.get("code")))
            admin.selectbox(key="club_delegate_name").select("夜枭").run()
            self.click(admin, "授权 夜枭 代管活动")
            self.click(player, "刷新")
            labels = [b.label for b in player.button]
            self.assertIn("发布活动", labels)
            self.assertNotIn("补发凭证", labels)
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
            player.text_input[1].set_value(group)
            player.text_input[2].set_value(token)
            self.click(player, "成员登录")
            self.assertIn("取消报名", [b.label for b in player.button])
            club.replace_key(admin.session_state["club_identity"], "夜枭")
            self.click(player, "取消报名")
            self.assertTrue(player.warning)
            self.assertEqual(next(iter(club.store.read()["events"].values()))["queue"], ["夜枭"])

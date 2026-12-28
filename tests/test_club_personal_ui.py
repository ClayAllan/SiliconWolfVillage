"""Synthetic member accounts, display-only projections and cross-session updates."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from service.club import Club, Identity, empty_v2
from storage.club_store import MAX_CLUB_BYTES, MemoryStore
from ui import club_personal, club_ui


class ClubProfileUITest(TestCase):
    def setUp(self):
        self.owner = Identity("", "XZ1_456-k9E")
        self.club = Club(MemoryStore(empty_v2()), "Ab3-Gh7_90M", self.owner.key,
                         features={"profiles", "admin", "avatars", "snapshots"})
        configured = patch("ui.club_ui._configured", return_value=self.club)
        configured.start()
        self.addCleanup(configured.stop)

    def open(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20)
        app.query_params["play"] = "club"
        return app.run()

    def click(self, app, label):
        next(b for b in app.button if b.label == label).click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)

    def public(self, app, member):
        for kind in ("html", "code", "text", "markdown", "caption", "button", "selectbox", "multiselect"):
            for element in app.get(kind):
                content = element.proto.SerializeToString()
                self.assertNotIn(member.name.encode(), content, kind)
                self.assertNotIn(member.member_id.encode(), content, kind)

    def test_registration_rename_login_private_history_and_owner_confirmation(self):
        eid = self.club.create(self.owner, "2027-01-10 18:30", "演示棋室")
        app = self.open()
        app.radio[0].set_value("注册账号").run()
        app.toggle(key="club_separate_nickname").set_value(True).run()
        for widget, value in zip(app.text_input, (" ｐrivate_test ", "白露", self.club.group, "account-test", "account-test"),
                                 strict=True):
            widget.set_value(value)
        app.checkbox[0].check()
        self.click(app, "注册账号")
        who = app.session_state["club_identity"]
        self.assertEqual(who.name, "private_test")
        self.assertIn("「private_test」", app.success[0].value)
        self.assertEqual(self.club.profile(who)["nickname"], "白露")
        self.click(app, "我来当法官")
        self.assertIn("法官 · 白露", app.code[0].value)
        self.public(app, who)
        app.segmented_control(key="club_menu").set_value("我的").run()
        self.public(app, who)
        self.click(app, "编辑资料")
        app.text_input[0].set_value("清风")
        app.text_input[1].set_value("account-test")
        self.click(app, "保存昵称")
        self.assertEqual(self.club.profile(who)["nickname"], "清风")
        self.assertEqual(self.club.login(who.name, "account-test"), who)
        self.assertEqual(self.club.view(who)["events"][eid]["judge"], who.name)
        self.public(app, who)
        app.toggle(key="club_show_login").set_value(True).run()
        self.assertIn(who.name, [x.value for x in app.code])
        app.toggle(key="club_show_history").set_value(True).run()
        self.assertIn("白露 → 清风", [x.value for x in app.text])
        self.click(app, "编辑资料")
        self.assertTrue(next(b.disabled for b in app.button if b.label == "保存昵称"))

        admin = self.open()
        admin.radio[0].set_value("群主管理").run()
        admin.text_input[0].set_value(self.owner.key)
        self.click(admin, "群主管理")
        admin.segmented_control(key="club_owner_menu").set_value("成员与权限").run()
        self.public(admin, who)
        select = next(s for s in admin.selectbox if s.label == "选择需要处理的成员")
        self.assertEqual(select.options, ["清风"])
        select.select("清风").run()
        admin.radio[0].set_value("重置改名冷却").run()
        admin.text_input[0].set_value("本人申请")
        self.click(admin, "确认处理")
        self.assertTrue(admin.warning)
        self.assertGreater(self.club.profile(who)["next_change_at"], 0)
        admin.checkbox[0].check()
        admin.text_input[0].set_value("本人申请")
        self.click(admin, "确认处理")
        self.assertEqual(self.club.profile(who)["next_change_at"], 0)
        self.assertEqual(self.club.profile(who)["history"][-1]["reason"], "本人申请")
        self.public(admin, who)

    def test_history_filters_and_judge_totals(self):
        club, people, _ = club_ui._demo("paper")
        data = club.view(people["青禾"])
        score = club_personal._score(data, people["青禾"])
        self.assertEqual((score["activities"], score["games"], score["judged"]), (1, 0, 1))
        self.assertEqual(club_personal.personal_games(data, "青禾")[0][-2:], ("法官", "主持"))
        self.assertEqual(club_personal.personal_games(data, "阿岚")[0][-2:], ("平民", "胜"))
        self.assertFalse(club_personal.personal_games(data, "我"))
        self.assertEqual(club_personal._metrics(score).count("暂无对局"), 3)

    def test_capacity_messages(self):
        with patch("ui.club_ui.st") as ui:
            for pct in (None, 69, 70, 84, 85, 94, 95, 100):
                ui.reset_mock()
                club_ui._capacity_notice(None if pct is None else MAX_CLUB_BYTES * pct // 100)
                level = ("error" if pct and pct >= 95 else "warning" if pct and pct >= 85
                         else "info" if pct and pct >= 70 else None)
                self.assertEqual([c[0] for c in ui.method_calls], [level] if level else [])

"""A stale Streamlit click must never consent to a different gathering or queue."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from engine.club_boards import MECHANICAL
from ui.club_ui import _demo


class SignupReviewTest(TestCase):
    def prepare(self, *, filled=0):
        self.club, actors, self.eid = _demo("paper")
        self.owner, self.member = actors["群主"], actors["玩家"]
        self.players = list(actors["全员"].values())[:-1]
        self.club.manage(self.owner, self.eid, "解除法官")
        for p in self.players[filled:12]:
            self.club.signup(p, self.eid, "取消报名")
        self.change("时间地点", "2027-02-01 17:00", "A 厅")
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20)
        self.app.query_params["play"] = "club"
        self.app.session_state["club_identity"] = self.member
        self.run_app()

    def run_app(self, label=None):
        with patch("ui.club_ui._configured", return_value=self.club):
            if label:
                next(b for b in self.app.button if b.label == label).click()
            self.app.run()
        self.assertFalse(self.app.exception or self.app.error)

    def event(self):
        return self.club.view(self.member)["events"][self.eid]

    def change(self, kind, when="2027-02-02 19:00", place="B 厅"):
        event = self.event()
        if kind in ("时间地点", "时间", "地点"):
            self.club.reschedule(self.owner, self.eid, event["when"] if kind == "地点" else when,
                                 event["place"] if kind == "时间" else place,
                                 previous=(event["when"], event["place"]))
        elif kind in ("人数", "竞选", "板子"):
            self.club.configure(self.owner, self.eid, 9 if kind == "人数" else 12, kind == "板子",
                                previous=event, board=MECHANICAL if kind == "板子" else None)
        elif kind == "模式":
            self.club.change_mode(self.owner, self.eid, "auto", previous=event)
        elif kind == "有人加入":
            self.club.signup(self.players[-1], self.eid, "确定参加")

    def rejected(self, label, *details):
        before = self.club.store.read()
        self.run_app(label)
        self.assertEqual(self.club.store.read(), before)
        warning = " ".join(w.value for w in self.app.warning)
        for text in details:
            self.assertIn(text, warning)

    def test_original_five_and_single_changes(self):
        for kind, details in (
            ("时间地点", ("17:00", "19:00", "A 厅", "B 厅")),
            ("人数", ("12 人", "9 人", "有警", "无警")),
            ("模式", ("实体牌", "电子牌", "自动法官")),
            ("有人加入", ()), ("无变化", ()),
            ("地点", ("A 厅", "B 厅")), ("时间", ("17:00", "19:00")),
            ("竞选", ("有警", "无警")), ("板子", ("预女猎守", "机械狼通灵师")),
        ):
            with self.subTest(kind=kind):
                self.prepare()
                self.change(kind)
                if details:
                    self.rejected("我要参加", "未提交", *details)
                    self.run_app("按新安排报名")
                else:
                    self.run_app("我要参加")
                expected = [self.players[-1].name] if kind == "有人加入" else []
                self.assertEqual(self.event()["queue"], expected + [self.member.name])

    def test_changed_selection_cannot_confirm_the_old_action_in_one_rerun(self):
        self.prepare()
        self.run_app("我要参加")
        next(s for s in self.app.selectbox if s.label == "改为").select("取消报名")
        self.run_app()
        next(s for s in self.app.selectbox if s.label == "改为").select("先待定")
        self.rejected("确认取消报名", "未提交")
        self.run_app("确认改为待定")
        self.assertEqual(self.event()["maybe"], [self.member.name])

    def test_repeat_change_and_waitlist_race(self):
        self.prepare(filled=11)
        self.change("地点")
        self.rejected("我要参加", "A 厅", "B 厅")
        self.change("地点", place="C 厅")
        self.rejected("按新安排报名", "B 厅", "C 厅")
        self.change("有人加入")
        self.rejected("按新安排报名", "正选", "候补")
        self.club.signup(self.players[-1], self.eid, "取消报名")
        self.rejected("确认加入候补", "候补", "正选")
        self.run_app("按新安排报名")
        self.assertEqual(self.event()["queue"][-1], self.member.name)

    def test_tentative_judge_and_closed(self):
        for label, confirm, field in [("先待定", "按新安排待定", "maybe"),
                                      ("我来当法官", "确认担任法官", "judge")]:
            with self.subTest(action=label):
                self.prepare()
                self.change("地点")
                self.rejected(label, "A 厅", "B 厅")
                self.run_app(confirm)
                self.assertIn(self.member.name, self.event()[field])
        self.prepare()
        self.club.signup(self.players[0], self.eid, "担任法官")
        self.rejected("我来当法官", "已有法官")
        self.club.manage(self.owner, self.eid, "取消活动")
        self.rejected("我要参加", "未提交")
        self.prepare(filled=12)
        self.club.signup(self.players[-1], self.eid, "担任法官")
        self.club.start(self.players[-1], self.eid, self.event()["queue"])
        self.rejected("加入候补", "锁定")

    def test_promotion_protected_and_cancellation_ignores_schedule(self):
        from service.club_signup import choice
        self.prepare(filled=12)
        self.run_app("加入候补")
        old = choice(self.member, self.eid, self.event(), "取消报名")
        self.club.signup(self.players[0], self.eid, "取消报名")
        with self.assertRaisesRegex(ValueError, "状态已变化"):
            self.club.signup(self.member, self.eid, "取消报名", seen=old)
        fresh = choice(self.member, self.eid, self.event(), "取消报名")
        self.change("时间地点")
        self.assertEqual(self.club.signup(self.member, self.eid, "取消报名", seen=fresh), "未报名")

    def test_retry_against_changed_manifest_and_wrong_action(self):
        from unittest.mock import Mock
        from service.club import Club
        from service.club_codec import encode
        from service.club_signup import Changed, choice
        from storage.club_store import GitHubStore
        self.prepare()
        seen = choice(self.member, self.eid, self.event(), "确定参加")
        initial = encode(self.club.store.read())[0]
        self.change("地点")
        revised = encode(self.club.store.read())[0]
        store = GitHubStore("fixture/fiction", "mock-value-not-real")
        store._read = Mock(side_effect=[(initial, "a"*40), (revised, "b"*40)])
        store._put = Mock(return_value=409)
        remote = Club(store, self.club.group, self.owner.key)
        with self.assertRaises(Changed):
            remote.signup(self.member, self.eid, "确定参加", seen=seen)
        self.assertEqual((store._read.call_count, store._put.call_count), (2, 1))
        another = self.club.create(self.owner, "2027-02-05 18:00", "C 厅")
        before = self.club.store.read()
        for who, game, action in [(self.member, another, "确定参加"), (self.players[0], self.eid, "确定参加"),
                                  (self.member, self.eid, "暂定")]:
            with self.assertRaisesRegex(ValueError, "重新选择"):
                self.club.signup(who, game, action, seen=seen)
        self.assertEqual(self.club.store.read(), before)

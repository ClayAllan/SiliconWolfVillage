"""A synthetic club night through public service calls, including stale phones."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import MECHANICAL, board_name, roles_for
from service.club import Club, Identity, empty_v2, rotation
from service.club_reports import statistics
from service.club_table import judge_seed, table_action, table_view
from storage.club_store import MemoryStore


class SeriesTest(TestCase):
    def setUp(self):
        self.owner = Identity("", "XZ1_456-k9E")
        members = [Identity(f"模拟{i}", f"fixture-{i}", f"m_{i:032x}") for i in range(1, 16)]
        self.people = {p.name: p for p in members}
        self.host = members[0]
        self.judge, self.late, self.delegate = members[12:]
        self.names = [p.name for p in members[:12]]
        doc = empty_v2()
        doc["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in members}
        doc["ids"] = {p.name: p.member_id for p in members}
        self.club = Club(MemoryStore(doc), "Ab3-Gh7_90M", self.owner.key)
        self.eid = self.club.create(self.host, "2030-01-01 17:00", "模拟厅")
        for p in members[:12]:
            self.club.signup(p, self.eid, "确定参加")
        self.club.signup(self.judge, self.eid, "担任法官")

    def group(self):
        return self.club.view(self.host)["gatherings"][self.eid]

    def event(self, gid):
        return self.club.view(self.host)["events"][gid]

    def record(self, gid, names):
        event = self.event(gid)
        board = board_name(len(names), event.get("board"))
        return dict(schema=1, event_id=gid, attempt_id=event["attempt_id"], judge=event["judge"],
                    board=board, election=event.get("election", True), winner="好人", timeline=["终局"],
                    players=[dict(name=n, role=r) for n, r in zip(names, roles_for(len(names), board))])

    def first(self):
        rid = self.club.start(self.judge, self.eid, self.names, previous=self.event(self.eid))
        report = self.record(self.eid, self.names[::-1])
        self.club.finish(self.judge, self.eid, report, attempt_id=rid)
        return report

    def act(self, name, gid, rid, action, value=None):
        who = self.people[name]
        token = table_view(self.club, who, gid, rid)["token"]
        table_action(self.club, who, gid, rid, token, action, value)

    def test_tentative_signup_vacates_carried_seat(self):
        self.first()
        gid = self.club.next_game(self.host, self.eid, previous=self.group())
        self.club.signup(self.late, gid, "确定参加")
        self.club.signup(self.host, gid, "暂定")
        event = self.event(gid)
        self.assertNotIn(self.host.name, event["proposed"])
        self.assertIn(self.host.name, event["maybe"])
        self.assertIn(self.late.name, event["queue"][:12])

    def test_paper_to_digital_fewer_seats_new_judge_and_board(self):
        original = self.first()
        first = self.club.report(self.host, self.eid)
        old = self.names[::-1]  # Actual seating in the report differs from the sign-up order.
        before = self.group()
        for name, intent in [(old[2], "提前离场"), (old[6], "本局休息"), (self.late.name, "申请加入")]:
            self.club.participate(self.people[name], self.eid, intent, previous=self.group())
        with self.assertRaises(ValueError):
            self.club.next_game(self.host, self.eid, previous=before)
        gid = self.club.next_game(self.host, self.eid, previous=self.group())
        e = self.event(gid)
        self.assertEqual(e["proposed"], [None if i in (2, 6) else n for i, n in enumerate(old)])
        self.assertNotIn(old[2], e["queue"] + e["maybe"])
        self.assertNotIn(old[6], e["queue"] + e["maybe"])
        self.assertEqual(e["queue"][-1], self.late.name)
        self.assertEqual(self.group(), dict(games=[self.eid, gid], closed=False, away=[old[2]],
                                            resting=[], waiting=[], bench=[old[6]]))
        self.club.configure(self.host, gid, 10, False, previous=e, board=MECHANICAL)
        seats = old[:10]
        seats[2], seats[6] = old[10:]
        self.assertEqual(self.event(gid)["proposed"], seats)
        self.club.manage(self.host, gid, "解除法官", previous=self.event(gid))
        self.assertEqual(rotation(self.club.view(self.host), self.event(gid))[-1], self.judge.name)
        judge = self.people[seats[4]]
        self.club.signup(judge, gid, "担任法官")
        self.assertIsNone(self.event(gid)["proposed"][4])
        seats[4] = self.judge.name
        seats[7] = self.late.name
        with self.assertRaises(PermissionError):
            self.club.arrange(self.late, gid, seats, previous=self.event(gid))
        with self.assertRaises(ValueError):
            self.club.arrange(self.host, gid, [seats[1]] + seats[1:], previous=self.event(gid))
        self.club.arrange(self.host, gid, seats, previous=self.event(gid))
        self.club.change_mode(self.host, gid, "digital", previous=self.event(gid))
        rid = self.club.start(judge, gid, seats[::-1], previous=self.event(gid))
        self.assertEqual(self.event(gid)["roster"], seats)
        self.club.finish(self.judge, self.eid, original)  # Delayed duplicate from the old phone.
        self.act(seats[0], gid, rid, "swap", 2)
        self.assertEqual(table_view(self.club, judge, gid, rid)["seats"], seats)
        self.act(seats[1], gid, rid, "swap", 1)
        seats[0], seats[1] = seats[1], seats[0]
        with patch("service.club_table._deal", return_value=list(roles_for(10, MECHANICAL))):
            for name in seats:
                self.act(name, gid, rid, "ready")
        for name in seats:
            self.act(name, gid, rid, "read")
        for person in (self.owner, self.judge):
            with self.assertRaises(PermissionError):
                judge_seed(self.club, person, gid, rid)
        seed = judge_seed(self.club, judge, gid, rid)
        self.assertEqual((seed["players"], seed["board"], seed["attempt_id"]), (seats, MECHANICAL, rid))
        with self.assertRaises(ValueError):
            self.club.finish(judge, gid, self.record(gid, seats[::-1]), round_id=rid)
        self.club.finish(judge, gid, self.record(gid, seats), round_id=rid, attempt_id=rid)
        self.assertEqual(self.club.report(self.host, self.eid), first)
        third = self.club.next_game(self.host, gid, previous=self.group())
        self.assertEqual(self.event(third)["proposed"], seats)
        self.assertIn(old[6], self.event(third)["queue"])
        self.assertNotIn(old[2], self.event(third)["queue"])
        self.assertFalse(self.group().get("bench"))
        self.club.end_gathering(self.host, third, previous=self.group(), event_snapshot=self.event(third))
        self.assertEqual(self.event(third)["status"], "已取消")
        self.assertTrue(self.group()["closed"])
        view = self.club.view(self.host)
        self.assertEqual(view["created_events"], [])
        stats = statistics(list(view["reports"].values()), gatherings=view["gatherings"])
        self.assertEqual(stats["games"], 2)
        people = stats["players"]
        for name in (self.judge.name, judge.name):
            self.assertEqual((people[name]["judged"], people[name]["games"]), (1, 1))
        self.assertEqual(people[seats[0]]["games"], 2)
        self.assertTrue(all(p["activities"] == 1 for p in people.values()))
        for name in (old[2], old[6], self.late.name):
            self.assertEqual(people[name]["games"], 1)

    def test_pending_game_requires_current_signup_snapshot_to_close(self):
        self.first()
        gid = self.club.next_game(self.host, self.eid, previous=self.group())
        pending = self.event(gid)
        group = self.group()
        self.club.signup(self.delegate, gid, "确定参加")
        self.assertEqual(group, self.group())
        with self.assertRaises(ValueError):
            self.club.end_gathering(self.host, gid, previous=group, event_snapshot=pending)
        self.assertEqual(self.event(gid)["status"], "报名中")
        self.club.end_gathering(self.host, gid, previous=group, event_snapshot=self.event(gid))
        self.assertTrue(self.group()["closed"])

    def test_swap_requires_recipient_to_have_seen_the_current_invitation(self):
        self.first()
        gid = self.club.next_game(self.host, self.eid, previous=self.group())
        self.club.change_mode(self.host, gid, "digital", previous=self.event(gid))
        rid = self.club.start(self.judge, gid, self.names)
        seats = self.names[::-1]
        recipient = self.people[seats[1]]
        old_token = table_view(self.club, recipient, gid, rid)["token"]
        self.act(seats[0], gid, rid, "swap", 2)
        with self.assertRaises(ValueError):
            table_action(self.club, recipient, gid, rid, old_token, "swap", 1)
        active_token = table_view(self.club, recipient, gid, rid)["token"]
        self.act(seats[0], gid, rid, "swap", 2)  # Withdraw before acceptance.
        with self.assertRaises(ValueError):
            table_action(self.club, recipient, gid, rid, active_token, "swap", 1)
        view = table_view(self.club, recipient, gid, rid)
        self.assertEqual(view["seats"], seats)
        self.assertEqual(view["swap"], {"incoming": [], "outgoing": None})

    def test_relock_rejects_old_import_and_duplicate_cannot_rewrite_history(self):
        eid = self.eid
        self.club.start(self.judge, eid, self.names)
        old = self.record(eid, self.names)
        self.club.manage(self.owner, eid, "重新开放", previous=self.event(eid))
        rid = self.club.start(self.judge, eid, self.names)
        self.assertNotEqual(rid, old["attempt_id"])
        new = self.record(eid, self.names)
        missing = new.copy()
        del missing["attempt_id"]
        for bad in (old, missing, dict(new, event_id="a" * 16)):
            with self.assertRaises(ValueError):
                self.club.finish(self.judge, eid, bad, attempt_id=rid)
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, eid, new, attempt_id=old["attempt_id"])
        self.club.finish(self.judge, eid, new)
        self.club.finish(self.judge, eid, new)
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, eid, dict(new, timeline=["修改"]))
        self.assertEqual(self.club.report(self.host, eid), missing)

    def test_live_requests_do_not_change_current_game_and_can_be_retracted(self):
        eid = self.eid
        self.club.start(self.judge, eid, self.names)
        locked = self.event(eid)
        snapshot = self.group()
        self.club.participate(self.judge, eid, "本局休息", previous=snapshot)
        with self.assertRaises(ValueError):
            self.club.participate(self.host, eid, "提前离场", previous=snapshot)
        for choice in ("提前离场", "继续参加"):
            self.club.participate(self.host, eid, choice, previous=self.group())
        self.assertEqual(self.group()["away"], [])
        self.assertEqual(self.event(eid), locked)
        self.club.finish(self.judge, eid, self.record(eid, self.names))
        gid = self.club.next_game(self.host, eid, previous=self.group())
        self.assertIsNone(self.event(gid)["judge"])
        self.assertNotIn(self.judge.name, self.event(gid)["queue"] + self.event(gid)["maybe"])
        self.assertEqual(self.group()["bench"], [self.judge.name])
        self.assertEqual(self.event(gid)["proposed"], self.names)
        with self.assertRaises(ValueError):
            self.club.participate(self.judge, eid, "继续参加", previous=self.group())
        self.club.signup(self.late, gid, "担任法官")
        self.club.start(self.late, gid, self.names)
        self.club.finish(self.late, gid, self.record(gid, self.names))
        self.club.end_gathering(self.host, gid, previous=self.group())
        with self.assertRaises(ValueError):
            self.club.next_game(self.owner, gid, previous=self.group())

    def test_single_game_flag_auto_closes_after_archive(self):
        self.club.store.update(lambda data: data.update(multi=False))
        self.first()
        self.assertTrue(self.group()["closed"])
        self.assertEqual(self.club.view(self.host)["created_events"], [])
        with self.assertRaises(ValueError):
            self.club.next_game(self.owner, self.eid, previous=self.group())
        self.assertEqual(self.club.report(self.host, self.eid)["timeline"], ["终局"])

    def test_no_parallel_game_or_stale_delegation(self):
        self.first()
        self.club.set_organizer(self.owner, self.delegate.name, True)
        snapshot = self.group()
        self.club.set_organizer(self.owner, self.delegate.name, False)
        with self.assertRaises(PermissionError):
            self.club.next_game(self.delegate, self.eid, previous=snapshot)
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(self.club.next_game, p, self.eid, previous=snapshot)
                     for p in (self.owner, self.host)]
        self.assertEqual(sum(isinstance(f.exception(), ValueError) for f in calls), 1)
        gid, = [f.result() for f in calls if not f.exception()]
        self.assertEqual(self.group()["games"], [self.eid, gid])
        self.club.change_mode(self.host, gid, "auto", previous=self.event(gid))
        self.assertIn(self.judge.name, self.event(gid)["queue"])
        rid = self.club.start(self.host, gid, self.names)
        for action in (self.club.next_game, self.club.end_gathering):
            with self.assertRaises(ValueError):
                action(self.host, gid, previous=self.group())
        token = table_view(self.club, self.host, gid, rid)["token"]
        with patch("service.club_table._deal", return_value=list(roles_for(12))):
            for name in self.names:
                self.act(name, gid, rid, "ready")
        with self.assertRaises(ValueError):
            self.club.reopen_table(self.host, gid, previous=self.event(gid))
        self.club.reopen_table(self.host, gid, previous=self.event(gid), void=True)
        again = self.club.start(self.host, gid, self.names)
        self.assertNotEqual(again, rid)
        with self.assertRaises(ValueError):
            table_action(self.club, self.host, gid, rid, token, "ready")
        self.assertEqual(table_view(self.club, self.host, gid, again)["ready"], [])
        self.assertEqual(self.group()["games"], [self.eid, gid])

    def test_id_survives_password_rotation_and_sessions_cannot_claim_another_id(self):
        who = self.club.register(self.club.group, "测试新增", "password17")
        self.assertRegex(who.member_id, "^m_[0-9a-f]{32}$")
        self.assertEqual(self.club.login(who.name, "password17"), who)
        self.club.set_organizer(self.owner, who.name, True)
        updated = self.club.change_password(who, "password17", "new-password")
        self.assertEqual(updated.member_id, who.member_id)
        self.assertTrue(self.club.view(updated)["can_organize"])
        for stale in (who, Identity(updated.name, updated.key),
                      Identity(updated.name, updated.key, self.host.member_id)):
            with self.assertRaises(PermissionError):
                self.club.view(stale)
        self.club.reset_password(self.owner, who.name, "final-password")
        with self.assertRaises(PermissionError):
            self.club.view(updated)
        restored = self.club.login(who.name, "final-password")
        self.assertEqual(restored.member_id, who.member_id)
        self.assertFalse(self.club.view(restored)["can_organize"])

"""Exercise the same authenticated interfaces as twelve separate phones."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from service.club import BOARD, Club, Identity, empty_club
from service.club_reports import statistics
from service.club_table import judge_draft, judge_seed, table_action, table_view
from storage.club_store import ClubStoreError, MemoryStore

ROLES = "守卫 狼人 狼人 狼人 狼人 女巫 预言家 猎人 平民 平民 平民 平民".split()


class TableTest(TestCase):
    def setUp(self):
        self.owner = Identity("", "XZ1_456-k9E")
        members = [Identity(f"席位{i}", f"fixture-{i}") for i in range(1, 16)]
        self.p = members[:12]
        self.judge, self.other, self.delegate = members[12:]
        self.names = [p.name for p in self.p]
        doc = empty_club()
        doc["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in members}
        self.store = MemoryStore(doc)
        self.club = self.connect()
        self.host = self.p[0]
        self.now = 100
        timer = patch("service.club_table.monotonic", side_effect=lambda: self.now)
        timer.start()
        self.addCleanup(timer.stop)

    def connect(self):
        return Club(self.store, "Ab3-Gh7_90M", self.owner.key)

    def prepare(self, mode="auto"):
        self.eid = self.club.create(self.host, "2030-01-01 17:00", "体验场", mode=mode)
        for p in self.p:
            self.club.signup(p, self.eid, "确定参加")
        if mode != "auto":
            self.club.signup(self.judge, self.eid, "担任法官")

    def event(self):
        return self.club.view(self.owner)["events"][self.eid]

    def start(self, mode="auto"):
        self.prepare(mode)
        host = self.host if mode == "auto" else self.judge
        self.rid = self.club.start(host, self.eid, self.names, previous=self.event())

    def view(self, who, public=False):
        return table_view(self.connect(), who, self.eid, self.rid, public)

    def act(self, p, action, value=None, token=None):
        token = token or self.view(p)["token"]
        table_action(self.connect(), p, self.eid, self.rid, token, action, value)

    def deal(self):
        with patch("service.club_table._deal", return_value=ROLES):
            for seat, p in enumerate(self.p, 1):
                self.act(p, "seat", seat)
                self.act(p, "ready")
        for p in self.p:
            self.assertEqual(self.view(p)["role"], ROLES[self.p.index(p)])
            self.act(p, "read")

    def test_legacy_and_mode_switch_check_status_creator_and_judge(self):
        self.prepare("paper")
        original = self.event()
        self.assertNotIn("mode", original)
        with self.assertRaises(PermissionError):
            self.club.change_mode(self.other, self.eid, "auto", previous=original)
        self.club.change_mode(self.host, self.eid, "auto", previous=original)
        self.assertIsNone(self.event()["judge"])
        with self.assertRaises(ValueError):
            self.club.signup(self.judge, self.eid, "担任法官")
        with self.assertRaises(PermissionError):
            self.club.start(self.other, self.eid, self.names)
        with self.assertRaises(ValueError):
            self.club.start(self.host, self.eid, self.names, previous=original)
        self.club.set_organizer(self.owner, self.delegate.name, True)
        self.rid = self.club.start(self.delegate, self.eid, self.names)
        self.assertTrue(self.view(self.delegate)["controller"])
        self.club.set_organizer(self.owner, self.delegate.name, False)
        with self.assertRaises(PermissionError):
            self.view(self.delegate)
        with self.assertRaises(ValueError):
            self.club.change_mode(self.owner, self.eid, "paper", previous=self.event())

    def test_seat_race_retries_replacement_and_old_round_rejection(self):
        self.start()
        tokens = [self.view(p)["token"] for p in self.p]
        def reserve(i):
            try:
                self.act(self.p[i], "seat", 2, tokens[i])
                return 1
            except ValueError:
                return 0
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(reserve, (0, 1))), 1)
        for n in (True, 0, 13, 2.0):
            with self.assertRaises(ValueError):
                self.act(self.p[2], "seat", n)
        self.act(self.p[2], "seat", 3, tokens[2])
        with self.assertRaises(ValueError):
            self.act(self.p[2], "seat", 4, tokens[2])
        self.act(self.p[2], "ready")
        self.act(self.p[2], "unready")
        self.act(self.p[2], "seat", 4)
        self.assertIsNone(self.view(self.p[2])["seats"][2])
        e = self.event()
        self.club.reopen_table(self.host, self.eid, previous=e)
        self.assertEqual(self.event()["queue"], self.names)
        self.assertNotEqual(self.club.start(self.owner, self.eid, self.names), self.rid)
        self.assertEqual(self.view(self.host)["stage"], "closed")
        with self.assertRaises(ValueError):
            self.club.reopen_table(self.owner, self.eid, previous=e, void=True)

    def test_one_pack_decision_and_private_acknowledgments_survive_reconnect(self):
        self.start()
        self.deal()
        self.act(self.host, "game:guard", 0)
        self.now += 60
        wolves = self.p[1:5]
        tokens = [self.view(p)["token"] for p in wolves]
        with self.assertRaises(ValueError):
            self.act(wolves[0], "game:intent", 8)

        def decide(i):
            try:
                self.act(wolves[i], "game:wolf", 9 + i, tokens[i])
                return 9 + i
            except ValueError:
                return None

        with ThreadPoolExecutor(4) as pool:
            winners = [target for target in pool.map(decide, range(4)) if target]
        self.assertEqual(len(winners), 1)
        for p in wolves:
            game = self.view(p)["game"]
            self.assertEqual(game["result"], {"kind": "wolf", "target": winners[0]})
            self.assertTrue(game["submitted"])
            self.assertFalse(game["actions"])
        self.assertIsNone(self.view(self.host, True)["game"]["result"])
        self.assertIsNone(self.view(self.p[8])["game"]["result"])

        self.now += 60
        self.act(self.p[5], "game:poison", 8)
        self.now += 60
        seer, hunter = self.p[6:8]
        stale = self.view(seer)["token"]
        self.now += 100
        self.act(seer, "game:seer", 2, stale)
        with self.assertRaises(ValueError):
            self.act(seer, "game:ack_seer", token=stale)
        for actor, ack, expected in (
            (seer, "game:ack_seer", dict(kind="seer", target=2, camp="狼人")),
            (hunter, "game:ack_hunter", dict(kind="hunter", canShoot=False)),
        ):
            self.now += 100
            self.assertEqual(self.view(actor)["game"]["result"], expected)
            self.assertIsNone(self.view(self.host, True)["game"]["result"])
            with self.assertRaises(ValueError):
                self.act(self.host, ack)
            self.act(self.owner, "pause")
            self.now += 300
            with self.assertRaises(ValueError):
                self.act(actor, ack)
            self.act(self.host, "resume")
            self.assertEqual(self.view(actor)["game"]["result"], expected)
            self.act(actor, ack)
            with self.assertRaises(ValueError):
                self.act(actor, ack)
        self.assertEqual(self.view(self.host)["game"]["phase"], "join")

    def test_hidden_projection_reconnect_pause_and_restart(self):
        self.start()
        original = self.store.read()
        self.deal()
        with self.assertRaises(PermissionError):
            self.view(self.other)
        with self.assertRaises(PermissionError):
            self.view(self.p[1], True)
        with self.assertRaises(PermissionError):
            judge_seed(self.club, self.owner, self.eid, self.rid)
        for who, public in [(self.owner, False), (self.host, True)]:
            v = self.view(who, public)
            self.assertIsNone(v["role"])
            self.assertIsNone(v["seat"])
            self.assertFalse(v["game"]["actions"] or v["game"]["private"])
        guard = self.view(self.host)
        with self.assertRaises(PermissionError):
            self.act(self.p[1], "pause")
        self.act(self.owner, "pause")
        self.now += 300
        self.assertEqual(self.view(self.host)["game"]["remaining"], guard["game"]["remaining"])
        self.assertEqual(self.view(self.host)["game"]["elapsed"], guard["game"]["elapsed"])
        self.act(self.host, "resume")
        with self.assertRaises(ValueError):
            self.act(self.host, "game:guard", 0, guard["token"])
        self.act(self.host, "game:guard", 0)
        self.now += 60
        self.act(self.p[1], "game:wolf", 7)
        self.assertEqual(self.view(self.p[2])["game"]["result"], {"kind": "wolf", "target": 7})
        self.assertFalse(self.view(self.host, True)["game"]["private"])
        self.assertEqual(self.store.read(), original)
        for lost in (False, True):
            if lost:
                self.club.tables.drop(self.eid)
                self.assertEqual(self.view(self.host)["stage"], "lost")
            with self.assertRaises(ValueError):
                self.club.reopen_table(self.owner, self.eid, previous=self.event())
            with self.assertRaises(ValueError):
                self.club.manage(self.owner, self.eid, "重新开放", previous=self.event())
        self.club.reopen_table(self.host, self.eid, previous=self.event(), void=True)
        self.assertEqual(self.event()["status"], "报名中")
        self.assertEqual(self.event()["queue"], self.names)

    def report(self, auto=False):
        return dict(schema=2 if auto else 1, event_id=self.eid, judge=None if auto else self.judge.name,
                    board=BOARD, players=[dict(name=p.name, role=r) for p, r in zip(self.p, ROLES)],
                    winner="好人", timeline=["对局结束"])

    def test_only_live_digital_judge_gets_deal_and_draft(self):
        self.start("digital")
        args = self.club, self.judge, self.eid, self.rid
        with self.assertRaises(PermissionError):
            judge_seed(*args)
        before = self.store.read()
        self.deal()
        self.assertEqual(judge_seed(*args)["roles"], ROLES)
        draft = dict(round_id=self.rid, seq=1, base=0, writer="a"*24, state={"phase": "night"})
        judge_draft(*args, draft)
        judge_draft(*args, draft)
        self.assertEqual(judge_draft(self.connect(), *args[1:]), draft)
        cleared = dict(draft, seq=2, base=1, writer="b"*24, state=None)
        judge_draft(*args, cleared)
        with self.assertRaises(ValueError):
            judge_draft(*args, dict(draft, seq=10))
        self.assertEqual(judge_draft(*args), cleared)
        with self.assertRaises(ValueError):
            judge_draft(*args, draft)
        self.assertEqual(self.store.read(), before)
        for p in (self.owner, self.host):
            with self.assertRaises(PermissionError):
                judge_draft(self.club, p, self.eid, self.rid)
        forged = self.report()
        forged["players"].reverse()
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.eid, forged, round_id=self.rid)
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.eid, self.report(), round_id="0"*16)
        self.club.finish(self.judge, self.eid, self.report(), round_id=self.rid)
        self.assertEqual(self.event()["status"], "已归档")
        with self.assertRaises(PermissionError):
            judge_draft(*args)

    def test_archive_keeps_first_and_last_turns_when_abstentions_exceed_limit(self):
        from service.club_table import _report_lines
        lines = [f"记录{i}" for i in range(1, 1026)]
        self.assertEqual(_report_lines(lines[:1000]), lines[:1000])
        report = _report_lines(lines)
        self.assertEqual(len(report), 1000)
        self.assertEqual(report[:499], lines[:499])
        self.assertIn("共 26 条", report[499])
        self.assertEqual(report[-500:], lines[-500:])

    def test_complete_game_failed_write_retry_without_duplicate_statistics(self):
        self.start()
        self.deal()
        with self.assertRaises(ValueError):
            self.club.finish(self.owner, self.eid, self.report(auto=True))
        with patch.object(self.store, "update", side_effect=ClubStoreError("暂时离线")) as save:
            for _ in range(300):
                v = self.view(self.host)
                if v["stage"] == "ended":
                    break
                self.now += 60
                for i, p in enumerate(self.p, 1):
                    v = self.view(p)
                    game = v["game"]
                    for a in game["actions"]:
                        action = a["action"]
                        if action in ("explode", "poison", "antidote"):
                            continue
                        choices = [c["value"] for c in a["choices"]]
                        value = 0 if 0 in choices else (choices or [None])[0]
                        if action == "vote" and ROLES[i-1] != "狼人":
                            value = min(j for j in game["alive"] if ROLES[j-1] == "狼人")
                        self.act(p, "game:" + action, value, v["token"])
                        break
            self.assertEqual(v["stage"], "ended")
            self.assertTrue(v["error"])
            self.assertEqual(save.call_count, 1)
            self.assertFalse(self.store.read()["reports"])
        with self.assertRaises(ValueError):
            self.club.reopen_table(self.owner, self.eid, previous=self.event(), void=True)
        self.act(self.host, "archive")
        self.assertTrue(self.view(self.p[-1])["archived"])
        self.assertNotIn("round_id", self.event())
        reports = list(self.store.read()["reports"].values())
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["winner"], "好人")
        self.assertEqual(reports[0]["players"], self.report()["players"])
        stats = statistics(reports)
        self.assertEqual(len(stats["players"]), 12)
        self.assertNotIn("幕后功臣", stats["titles"])
        self.assertNotIn(self.eid, self.club.tables.tables)

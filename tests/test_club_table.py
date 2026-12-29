"""Exercise the same authenticated interfaces as twelve separate phones."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import board_name, roles_for
from service.club import BOARD, Club, Identity, empty_club
from service.club_reports import statistics
from service.club_preflight import table_view
from service.club_table import demo_focus, judge_draft, judge_seed, table_action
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

    def small_deal(self, mode, size, *, fast=False):
        self.prepare(mode)
        host = self.host if mode == "auto" else self.judge
        self.rid = self.club.start(host, self.eid, self.names[:size], previous=self.event(),
                                   size=size, election=False)
        self.assertEqual(len(self.view(self.host)["seats"]), size)
        with self.assertRaises(ValueError):
            self.act(self.host, "seat", size + 1)
        with patch("service.club_table._deal", return_value=roles_for(size)) as deal:
            for number, player in enumerate(self.p[:size], 1):
                self.act(player, "seat", number)
                self.act(player, "ready")
            deal.assert_called_once_with(size)
        self.assertEqual(self.view(self.host)["stage"], "cards")
        if mode == "auto":
            self.assertEqual(demo_focus(self.club, self.eid, self.rid, fast=fast), 1)
            with self.assertRaises(PermissionError):
                self.view(self.p[size])
        for person in self.p[:size]:
            self.act(person, "read")

    def test_small_digital_deal_and_matching_report(self):
        self.small_deal("digital", 9)
        self.assertIsNone(demo_focus(self.club, self.eid, self.rid, fast=True))
        seed = judge_seed(self.club, self.judge, self.eid, self.rid)
        self.assertFalse(seed["election"])
        self.assertEqual(seed["roles"], roles_for(9))
        self.assertEqual(seed["board"], "预女猎")
        report = dict(schema=1, board=seed["board"], judge=seed["judge"], event_id=self.eid, winner="好人",
                      timeline=[], players=[dict(name=n, role=r) for n, r in zip(seed["players"], seed["roles"])])
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.eid, report, round_id=self.rid)
        self.club.finish(self.judge, self.eid, dict(report, election=False), round_id=self.rid)
        self.assertEqual(self.event()["status"], "已归档")

    def test_closing_covers_even_fast_tables_and_blocks_early_actions(self):
        self.start()
        self.deal()
        for delay, player, action, target, phase in (
            (9, self.host, "guard", 0, "guard"), (7, self.p[1], "wolf", 9, "wolf"),
            (7, self.p[5], "skip", None, "witch"), (7, self.p[6], "seer", 2, "seer"),
            (7, self.p[7], "ack_hunter", None, "hunter"),
        ):
            def focus():
                return demo_focus(self.club, self.eid, self.rid, fast=True)
            self.assertIsNone(focus())
            self.now += delay - .01
            v = self.view(player)
            self.assertIsNone(v["role"])
            self.assertEqual(v["game"]["phase"], "closing")
            for key in ("actions", "private", "notes", "marks", "result", "role_info"):
                self.assertFalse(v["game"][key])
            with self.assertRaises(ValueError):
                self.act(player, "game:" + action, target)
            self.now += .02
            self.assertEqual(self.view(player)["game"]["phase"], phase)
            self.act(player, "game:" + action, target)
            if phase == "seer":
                self.act(player, "game:ack_seer")
            if phase == "wolf":
                self.now += 3
        self.now += 6.9
        self.assertEqual(self.view(self.host)["game"]["phase"], "closing")
        self.now += .2
        self.assertEqual(self.view(self.host)["game"]["phase"], "join")

    def test_demo_focus_preserves_choices_and_requires_memory_only(self):
        self.small_deal("auto", 8, fast=True)
        self.now += 9
        self.assertTrue(self.club.tables.tables[self.eid].game.fast_demo)
        self.assertEqual(demo_focus(self.club, self.eid, self.rid, fast=False), 1)
        with self.assertRaises(PermissionError), patch.object(self.club, "store", object()):
            demo_focus(self.club, self.eid, self.rid, fast=True)
        self.assertIsNone(demo_focus(self.club, self.eid, "f" * 16, fast=True))
        self.assertFalse(self.club.tables.tables[self.eid].game.fast_demo)
        self.act(self.host, "pause")
        self.assertIsNone(demo_focus(self.club, self.eid, self.rid, fast=True))
        self.assertFalse(self.club.tables.tables[self.eid].game.fast_demo)
        self.now += 5
        self.act(self.host, "resume")
        self.now += 9

        def focus():
            return demo_focus(self.club, self.eid, self.rid, fast=True)

        self.assertEqual(focus(), 1)
        self.now += 120
        self.assertEqual(focus(), 1)
        self.act(self.host, "game:wolf", 0)
        self.assertIsNone(focus())
        self.now += 3
        self.assertIsNone(focus())
        self.now += 7
        roles = roles_for(8)
        witch, seer, hunter = [roles.index(role) + 1 for role in ("女巫", "预言家", "猎人")]
        self.assertEqual(focus(), witch)
        self.act(self.p[witch - 1], "game:skip")
        self.now += 7
        self.assertEqual(focus(), seer)
        self.act(self.p[seer - 1], "game:seer", 2)
        self.assertEqual(focus(), seer)
        self.act(self.p[seer - 1], "game:ack_seer")
        self.now += 7
        self.assertEqual(focus(), hunter)
        self.act(self.p[hunter - 1], "game:ack_hunter")
        self.now += 7
        self.assertEqual(self.view(self.host)["game"]["phase"], "speech")
        speaker = self.view(self.host)["game"]["speaker"]
        self.assertEqual(focus(), speaker)
        self.assertFalse(self.view(self.p[speaker - 1])["game"]["submitted"])

    def test_small_auto_ends_and_archives_without_sheriff(self):
        self.small_deal("auto", 8)
        for _ in range(250):
            self.now += 60
            i = demo_focus(self.club, self.eid, self.rid)
            if not i:
                if self.view(self.host)["archived"]:
                    break
                continue
            player = self.p[i-1]
            v = self.view(player)
            game = v["game"]
            self.assertNotIn(game["phase"], ("guard", "join", "recommend"))
            spec = next(a for a in game["actions"] if a["action"] not in ("explode", "poison", "antidote"))
            targets = [c["value"] for c in spec["choices"]]
            value = 0 if 0 in targets else (targets or [None])[0]
            if spec["action"] == "vote" and v["role"] != "狼人":
                value = min(j for j in game["alive"] if roles_for(8)[j-1] == "狼人")
            self.act(player, "game:" + spec["action"], value, v["token"])
        else:
            self.fail("示例牌桌未能归档")
        report = self.store.read()["reports"][self.eid]
        self.assertEqual(report["board"], board_name(8))
        self.assertFalse(report["election"])
        self.assertEqual(report["winner"], "好人")
        self.assertEqual(len(report["players"]), 8)
        self.assertEqual(len(self.view(self.host)["seats"]), 8)
        end = self.view(self.host, public=True)["game"]
        self.assertEqual(end["round"], 2)
        self.assertEqual(end["winner"], "好人")
        self.assertFalse(end["private"] or end["public"] or end["actions"])
        self.assertEqual(self.club.tables.read(self.club)["reports"][self.eid],
                         {"schema": 2, "winner": "好人", "round": 2})
        self.assertIsNone(demo_focus(self.club, self.eid, self.rid, fast=True))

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

    def test_private_preflight_permissions_cache_and_process_loss(self):
        self.prepare()
        for size in (8, 12):
            with self.subTest(size=size):
                self.rid = self.club.start(self.host, self.eid, self.names[:size], previous=self.event(),
                                           size=size, election=False)
                original = self.store.read()
                with patch.object(self.store, "read", wraps=self.store.read) as read, \
                        patch.object(self.store, "update", wraps=self.store.update) as write:
                    for host_screen in (False, True):
                        self.club.tables.invalidate()
                        read.reset_mock()
                        for _ in range(10):
                            for player in self.p[:size]:
                                view = self.view(player, public=player == self.host and not host_screen)
                                self.assertEqual("preflight" in view, player == self.host and host_screen)
                            self.now += 1.5
                        self.assertEqual(read.call_count, 1)
                    self.assertEqual(write.call_count, 0)
                self.assertEqual(self.view(self.owner)["preflight"], {"unseated": self.names[:size], "unready": []})
                self.club.set_organizer(self.owner, self.p[1].name, True)
                self.assertIn("preflight", self.view(self.p[1]))
                self.club.set_organizer(self.owner, self.p[1].name, False)
                self.assertNotIn("preflight", self.view(self.p[1]))
                with self.assertRaises(PermissionError):
                    self.view(self.other)
                with self.assertRaises(PermissionError):
                    self.view(Identity(self.host.name, "expired"))
                for seat, player in enumerate(self.p[:size - 1], 1):
                    self.act(player, "seat", seat)
                    self.act(player, "ready")
                self.assertEqual(self.view(self.host)["preflight"], {"unseated": [self.names[size - 1]], "unready": []})
                for player, public in [(self.host, True), (self.p[1], False)]:
                    view = self.view(player, public)
                    self.assertNotIn("preflight", view)
                    self.assertNotIn(self.names[size - 1], str(view))
                self.club.tables.drop(self.eid)
                lost = self.view(self.host)
                self.assertEqual(lost["stage"], "lost")
                self.assertNotIn("preflight", lost)
                self.assertEqual(self.store.read()["events"], original["events"])
                with self.assertRaises(ValueError):
                    self.club.reopen_table(self.host, self.eid, previous=self.event())
                self.club.reopen_table(self.host, self.eid, previous=self.event(), void=True)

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
        self.now += 9
        self.act(self.host, "game:guard", 0)
        self.now += 60
        wolves = self.p[1:5]
        tokens = [self.view(p)["token"] for p in wolves]
        self.now += 7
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
        self.view(self.host)
        self.now += 7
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
            self.now += 9
            self.assertEqual(self.view(actor)["game"]["result"], expected)
            self.act(actor, ack)
            with self.assertRaises(ValueError):
                self.act(actor, ack)
            self.now += 5
            self.view(self.host)
        self.now += 7
        self.assertEqual(self.view(self.host)["game"]["phase"], "join")

    def test_anonymous_break_requests_and_controller_confirmation_are_serialized(self):
        self.start()
        self.deal()
        members = self.p[1:6]
        tokens = [self.view(p)["token"] for p in members]
        old_control = self.view(self.owner)["token"]

        def request(i):
            try:
                self.act(members[i], "request_pause", token=tokens[i])
                return members[i]
            except ValueError:
                return None

        with ThreadPoolExecutor(5) as pool:
            pending = [p for p in pool.map(request, range(5)) if p]
        self.assertEqual(len(pending), 1)
        self.assertTrue(self.view(self.owner)["break_state"]["requested"])
        self.assertFalse(self.view(self.owner, True)["break_state"]["requested"])
        self.assertFalse(self.view(self.p[8])["break_state"]["requested"])
        self.assertNotIn(pending[0].name, str(self.view(self.host)["break_state"]))
        with self.assertRaises(ValueError):
            self.act(self.owner, "dismiss_pause", token=old_control)
        with self.assertRaises(PermissionError):
            self.act(self.p[8], "dismiss_pause")
        self.act(self.host, "dismiss_pause")
        with self.assertRaises(ValueError):
            self.act(self.p[8], "request_pause")
        self.now += 16
        with self.assertRaises(ValueError):
            self.act(pending[0], "request_pause")
        self.now += 50
        requester = pending[0]
        with self.assertRaises(ValueError):
            self.act(requester, "request_pause", token=tokens[members.index(requester)])
        self.act(self.p[8], "request_pause")
        self.assertFalse(self.view(self.host)["paused"])
        for bad in (0, -1, 4, True, 1.0, "1", [], {}):
            with self.assertRaises(ValueError):
                self.act(self.host, "pause", bad)
        self.act(self.host, "pause", 3)
        self.assertFalse(self.view(self.owner)["break_state"]["requested"])
        with self.assertRaises(ValueError):
            self.act(self.host, "dismiss_pause")

    def test_night_cover_freezes_clock_masks_cards_and_requires_explicit_resume(self):
        self.start()
        self.deal()
        self.now += 9 + 8
        before = self.view(self.host)
        self.act(self.owner, "pause", 1)
        closed = self.view(self.host)
        self.assertEqual(closed["break_state"]["phase"], "closing")
        self.assertEqual(closed["break_state"]["remaining"], 5)
        self.assertIsNone(closed["role"])
        self.assertTrue(closed["paused"])
        self.assertFalse(closed["game"]["actions"] or closed["game"]["private"])
        self.assertIsNone(closed["game"]["role_info"])
        with self.assertRaises(ValueError):
            self.act(self.host, "resume")
        self.now += 5
        with self.assertRaises(ValueError):
            self.act(self.host, "resume", token=closed["token"])
        self.assertEqual(self.view(self.p[2])["break_state"]["remaining"], 60)
        self.now += 80
        rest = self.view(self.owner, True)["break_state"]
        self.assertEqual((rest["phase"], rest["remaining"], rest["overdue"]), ("rest", 0, True))
        self.assertEqual(self.view(self.host)["game"]["remaining"], before["game"]["remaining"])
        self.act(self.host, "extend", 1)
        self.act(self.owner, "extend", 10)
        self.assertEqual(self.view(self.host)["break_state"]["remaining"], 660)
        self.act(self.owner, "resume")
        self.now += 4
        wait = self.view(self.host)
        self.assertEqual(wait["break_state"]["phase"], "resuming")
        self.assertIsNone(wait["role"])
        self.assertTrue(wait["paused"])
        self.now += 5
        with self.assertRaises(ValueError):
            self.act(self.host, "game:guard", 0, wait["token"])
        restored = self.view(self.host)
        self.assertFalse(restored["paused"])
        self.assertEqual(restored["game"], before["game"])
        self.assertEqual(restored["role"], "守卫")
        self.act(self.host, "game:guard", 0)
        self.act(self.owner, "pause")
        self.now += 600
        self.assertIsNone(self.view(self.host)["break_state"]["remaining"])
        self.act(self.host, "resume")
        self.now += 9
        self.assertTrue(self.view(self.host)["game"]["submitted"])

    def test_day_break_keeps_submitted_votes_and_speech_clock(self):
        self.small_deal("auto", 8, fast=True)
        for _ in range(16):
            self.now += 10
            i = demo_focus(self.club, self.eid, self.rid, fast=True)
            if self.view(self.host)["game"]["phase"] == "speech":
                break
            if i:
                game = self.view(self.p[i-1])["game"]
                action = next(a for a in game["actions"] if a["action"] not in ("poison", "antidote"))
                values = [p["value"] for p in action["choices"]]
                self.act(self.p[i-1], "game:" + action["action"], 0 if 0 in values else (values or [None])[0])
        else:
            self.fail("未进入白天发言")
        before = self.view(self.host)["game"]
        self.act(self.owner, "pause", 1)
        self.assertEqual(self.view(self.owner)["break_state"]["phase"], "rest")
        self.now += 75
        self.assertTrue(self.view(self.owner)["paused"])
        self.act(self.host, "resume")
        self.assertEqual(self.view(self.host)["game"], before)
        for _ in range(8):
            speaker = self.view(self.host)["game"]["speaker"]
            self.act(self.p[speaker - 1], "game:speak")
        self.act(self.p[1], "game:vote", 0)
        self.act(self.host, "pause")
        self.now += 300
        self.act(self.host, "resume")
        self.assertTrue(self.view(self.p[1])["game"]["submitted"])
        self.assertFalse(self.view(self.p[2])["game"]["submitted"])
        self.assertEqual(self.view(self.host)["game"]["progress"], {"done": 1, "total": 8})

    def test_electronic_judge_night_covers_every_phone_during_reentry(self):
        self.start("digital")
        self.deal()
        draft = dict(round_id=self.rid, seq=1, base=0, writer="a"*24,
                     state={"version": 1, "state": {"phase": "action"}})
        judge_draft(self.club, self.judge, self.eid, self.rid, draft)
        self.act(self.judge, "pause", 1)
        self.assertEqual(self.view(self.host)["break_state"]["phase"], "closing")
        self.now += 6
        self.act(self.owner, "resume")
        self.now += 4
        self.assertIsNone(self.view(self.host)["role"])
        self.assertEqual(self.view(self.judge)["break_state"]["phase"], "resuming")
        self.now += 5
        self.assertEqual(self.view(self.host)["role"], ROLES[0])

    def test_anonymous_manual_judge_break_blocks_archival_but_preserves_draft(self):
        self.start("digital")
        self.deal()
        self.assertTrue(self.view(self.judge)["controller"])
        self.assertFalse(self.view(self.host)["controller"])
        self.act(self.host, "request_pause")
        self.assertTrue(self.view(self.judge)["break_state"]["requested"])
        self.act(self.judge, "pause", 1)
        args = self.club, self.judge, self.eid, self.rid
        self.assertEqual(judge_seed(*args)["roles"], ROLES)
        draft = dict(round_id=self.rid, seq=1, base=0, writer="a"*24, state={"phase": "night"})
        judge_draft(*args, draft)
        self.assertIsNone(self.view(self.host)["role"])
        self.act(self.owner, "extend", 3)
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.eid, self.report(), round_id=self.rid)
        self.act(self.judge, "resume")
        self.assertFalse(self.view(self.host)["paused"])
        self.assertEqual(judge_draft(*args), draft)
        self.club.finish(self.judge, self.eid, self.report(), round_id=self.rid)

    def test_hidden_projection_reconnect_pause_and_restart(self):
        self.start()
        original = self.store.read()
        self.deal()
        self.now += 9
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
        self.now += 9
        with self.assertRaises(ValueError):
            self.act(self.host, "game:guard", 0, guard["token"])
        self.act(self.host, "game:guard", 0)
        self.now += 60
        self.view(self.host)
        self.now += 7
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

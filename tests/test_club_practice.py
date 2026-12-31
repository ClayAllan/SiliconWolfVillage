"""Single-role examples use the same prompts and commands as a real table."""

from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import roles_for
from service.club_practice import choose_role, practice_step
from service.club_table import demo_focus, table_action, table_view
from ui.club_ui import _demo


class PracticeTest(TestCase):
    def setUp(self):
        self.now = 100
        clock = patch("service.club_table.monotonic", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def example(self, size=8, mode="auto", election=False):
        with patch("service.club_table._deal", return_value=roles_for(size)):
            self.club, people, self.eid = _demo(mode, size, election)
        self.seats = people["席位"]
        self.rid = self.club.store.read()["events"][self.eid]["round_id"]
        self.args = self.club, self.eid, self.rid

    def view(self, seat=1):
        return table_view(self.club, self.seats[seat-1], self.eid, self.rid)

    def act(self, action, value=None, token=None):
        table_action(self.club, self.seats[0], self.eid, self.rid, token or self.view()["token"], action, value)

    def test_requires_a_fresh_automatic_demo_deal(self):
        self.example(mode="digital")
        with self.assertRaises(ValueError):
            choose_role(*self.args, "女巫")
        self.example()
        before = self.view()
        with patch.object(self.club, "store", object()):
            for f in (lambda: choose_role(*self.args, "预言家"), lambda: practice_step(*self.args, fast=True)):
                with self.assertRaises(PermissionError):
                    f()
        with self.assertRaises(ValueError):
            choose_role(self.club, self.eid, "c"*16, "猎人")
        for bad in ("守卫", "白狼王", [], False):
            with self.assertRaises(ValueError):
                choose_role(*self.args, bad)
        self.assertEqual(self.view(), before)
        choose_role(*self.args, "猎人")
        self.assertEqual(self.view()["role"], "猎人")
        with self.assertRaises(ValueError):
            choose_role(*self.args, "狼人")
        with self.assertRaises(PermissionError):
            self.view(2)
        with self.assertRaises(ValueError):
            self.act("read", token=before["token"])
        practice_step(*self.args, fast=True)
        self.assertEqual(self.view()["stage"], "cards")
        self.act("read")
        self.assertEqual(demo_focus(*self.args), 1)
        with self.assertRaises(ValueError):
            choose_role(*self.args, "女巫")
        self.example()
        self.act("read")
        self.now += 120
        practice_step(*self.args, fast=True)
        self.assertFalse(self.view()["game"]["submitted"])
        self.assertFalse(self.club.tables.tables[self.eid].game.fast_demo)
        self.assertIsNotNone(self.view(2)["role"])

    def test_waits_for_human_pack_target_and_explosion_during_another_speech(self):
        self.example()
        choose_role(*self.args, "狼人")
        self.act("read")
        for _ in range(4):
            self.now += 30
            practice_step(*self.args, fast=True)
        self.assertEqual(self.view()["game"]["phase"], "wolf")
        self.assertFalse(self.view()["game"]["submitted"])
        self.act("game:wolf", 0)
        for _ in range(25):
            self.now += 3
            practice_step(*self.args, fast=True)
            view = self.view()["game"]
            if view["phase"] == "speech" and view["speaker"] != 1:
                break
            if view["speaker"] == 1:
                self.act("game:speak")
                # If the learner spoke first, measure the next speaker's
                # protected window from the actual handover, not one poll later.
                view = self.view()["game"]
                if view["phase"] == "speech" and view["speaker"] != 1:
                    break
        else:
            self.fail("未进入白天")
        self.now += 3
        practice_step(*self.args, fast=True)
        self.assertEqual(self.view()["game"]["turn"], view["turn"])
        self.assertIn("explode", [a["action"] for a in self.view()["game"]["actions"]])
        self.act("game:explode")
        self.assertNotIn(1, self.view()["game"]["alive"])

    def test_pause_freezes_computers_and_explicit_seat_confirmations(self):
        self.example()
        choose_role(*self.args, "预言家")
        self.act("read")
        self.act("pause")
        self.now += 120
        practice_step(*self.args, fast=True)
        self.assertTrue(self.view()["paused"])
        self.assertFalse(self.view()["game"]["submitted"])
        self.act("resume")
        self.now += 5
        for _ in range(14):
            self.now += 4
            practice_step(*self.args, fast=True)
            if self.view()["game"]["phase"] == "seer":
                break
        self.act("game:seer", 2)
        for _ in range(5):
            self.now += 300
            practice_step(*self.args, fast=True)
            self.assertEqual(self.view()["game"]["result"]["target"], 2)
        self.act("game:ack_seer")
        self.now += 7
        self.assertEqual(self.view()["game"]["phase"], "hunter")

    def test_computers_and_explicit_human_decisions_can_reach_settlement(self):
        for size in range(8, 13):
            for role in set(roles_for(size)):
                with self.subTest(size=size, role=role):
                    self.example(size, election=size > 9)
                    choose_role(*self.args, role)
                    self.assertEqual(self.view()["role"], role)
                    self.act("read")
                    for step in range(400):
                        self.now += 30
                        practice_step(*self.args, fast=bool(step % 2))
                        v = self.view()
                        if v["archived"]:
                            break
                        choices = [a for a in v["game"]["actions"]
                                   if a["action"] not in ("explode", "poison", "antidote")]
                        if choices:
                            action = choices[0]
                            targets = [c["value"] for c in action["choices"]]
                            value = 0 if 0 in targets else (targets or [None])[0]
                            self.act("game:" + action["action"], value, v["token"])
                    else:
                        self.fail(f"体验局未归档：{v['game']['phase']}")
                    report = self.club.store.read()["reports"][self.eid]
                    self.assertEqual(report["players"][0]["role"], role)
                    self.assertEqual(len(report["players"]), size)
                    self.assertIn(report["winner"], ("好人", "狼人"))
                    self.assertEqual(report["election"], size > 9)

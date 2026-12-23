from engine import config
from service.player_view import explosion_targets
from test_player_room import RoomFixture


class ChannelTests(RoomFixture):
    def setUp(self):
        super().setUp()
        self.room._started = True
        self.engine.day = 2
        self.engine.phase = "第2夜"

    def role(self, seat, name):
        engine = self.engine
        engine.players[seat]["role"] = name
        engine.roles[seat] = config.ROLE_CLASSES[name](seat)
        engine.wolves = [s for s, role in engine.roles.items() if role.camp == "狼人"]
        return engine.roles[seat]

    def a_view(self):
        return self.room.read(self.a, "A")

    def b_view(self):
        return self.room.read(self.b, "B")

    def test_every_role_sees_only_own_skills_and_authorized_team(self):
        engine = self.engine
        engine.current_wolf_talk = [(6, "team-only")]
        engine.seat_messages = {1: ["own-only"], 2: ["other-only"]}
        engine.reasoning_log[6].append({"reasoning": "never-shared"})
        engine.war_board = {"day": 2, "discussion": [(6, "team-only")], "kill": 9}
        engine.war_board_recipients = [1, 2, 6]
        for name in config.ROLE_CLASSES:
            with self.subTest(name=name):
                role = self.role(1, name)
                view = self.a_view()
                wolf = role.camp == "狼人"
                self.assertEqual(view["skill_states"], {"1": role.skill_state()})
                self.assertEqual(view["messages"], ["own-only"])
                self.assertEqual(view["players"]["2"]["role"], "狼人" if wolf else "未知")
                self.assertEqual("team-only" in str(view), wolf)
                self.assertEqual(bool(view["war_board"]), wolf)
                self.assertNotIn("never-shared", str(view))
                self.assertNotIn("other-only", str(view))
                self.assertNotIn("own-only", str(self.b_view()))
                engine._human_explode_window = "discussion"
                self.assertEqual(bool(explosion_targets(engine, 1)), name in {"狼人", "白狼王"})

    def test_live_night_skill_results_do_not_cross_seats(self):
        e = self.engine
        for name, payload, message in [
            ("预言家", {"vote_target": 2}, "查验结果"), ("女巫", {"use_antidote": True}, "解药结果"),
            ("守卫", {"vote_target": 2}, "守卫行动"), ("守墓人", {"speech": "已确认"}, "验墓结果"),
            ("狼美人", {"vote_target": 3}, "魅惑结果"), ("摄梦人", {"vote_target": 2}, "摄梦结果"),
            ("魔术师", {"targets": [2, 3]}, "交换结果"),
        ]:
            with self.subTest(name=name):
                e.night = {"wolf_kill": 3}
                e.last_exiled_seat, e.last_exiled_camp = 12, "狼人"
                task = e._run_solo_night(self.role(1, name))
                self.assertEqual(next(task)["type"], "human_input_required")
                form = self.a_view()["action"]
                self.assertNotIn("prompt", form)
                if name == "女巫":
                    self.assertEqual(form["victim"], 3)
                if name == "守墓人":
                    self.assertEqual(form["grave"], (12, "狼人"))
                self.assertIsNone(self.b_view()["action"])
                e.submit_human_action(e.pending_human_action["action_id"], payload)
                list(task)
                self.assertIn(message, self.a_view()["messages"][-1])
                self.assertNotIn(message, str(self.b_view()))
                self.assertFalse(e.human_private_messages)

    def test_swap_does_not_silently_accept_illegal_effective_target(self):
        e = self.engine
        e.night = {"magician_swap": (1, 3)}
        gen = e._run_solo_night(self.role(1, "预言家"))
        next(gen)
        token = e.pending_human_action["action_id"]
        with self.assertRaises(ValueError):
            e.submit_human_action(token, {"vote_target": 3})
        self.assertIn(3, self.a_view()["action"]["allowed_targets"])
        e.submit_human_action(token, {"vote_target": 2})
        list(gen)
        self.assertIn("2号", self.a_view()["messages"][-1])

    def test_secret_swap_never_changes_any_projected_form_field(self):
        e = self.engine
        for name in ("守卫", "预言家", "女巫", "狼美人", "摄梦人"):
            with self.subTest(role=name):
                role = self.role(1, name)
                role.last_guarded = 5
                role.charm_target = 5
                forms = []
                for swap in (None, (1, 7), (5, 7)):
                    e.night = {"magician_swap": swap}
                    gen = e._run_solo_night(role)
                    next(gen)
                    form = self.a_view()["action"]
                    form.pop("action_id")
                    forms.append(form)
                    gen.close()
                self.assertEqual(forms[0], forms[1])
                self.assertEqual(forms[0], forms[2])

    def test_lovers_do_not_share_private_channels(self):
        e = self.engine
        self.role(3, "丘比特").parse_link_response(e, {"targets": [1, 2]})
        e.current_wolf_talk = [(2, "wolves-only")]
        for view in (self.a_view(), self.b_view()):
            self.assertEqual(view["lovers"], [1, 2])
        self.assertNotIn("wolves-only", str(self.a_view()))
        self.assertEqual(self.a_view()["players"]["2"]["role"], "未知")
        e.lovers = (2, 4)
        self.assertIsNone(self.a_view()["lovers"])
        self.role(1, "丘比特")
        self.assertEqual(self.a_view()["lovers"], [2, 4])

    def test_death_publication_and_last_stand_cutoff(self):
        e = self.engine
        e.current_wolf_talk = [(6, "team-only")]
        e.players[2]["alive"] = False
        e.published_alive[2] = True
        self.assertEqual(self.b_view()["players"]["3"]["role"], "未知")
        e.published_alive[2] = False
        e.pending_wolf_night_seats = [2]
        self.assertIn("team-only", str(self.b_view()))
        self.assertEqual(self.b_view()["players"]["3"]["role"], "未知")
        e.pending_wolf_night_seats = []
        e.active_last_stand_wolves = [2]
        self.assertIn("team-only", str(self.b_view()))
        e.active_last_stand_wolves = []
        self.assertNotIn("team-only", str(self.b_view()))
        self.assertEqual(self.b_view()["players"]["3"]["role"], e.players[3]["role"])
        self.assertNotIn("team-only", str(self.a_view()))

    def test_non_speaker_wolf_can_interrupt_once(self):
        e = self.engine
        e.phase = "第2天"
        e._run_day_discussion_and_vote_impl = lambda *_: e._ask(1, "p", "发言", public=True)
        self.service._generator = e._run_day_discussion_and_vote({}, False)
        self.assertTrue(self.service.step())
        self.assertIn("action", self.a_view())
        window = self.b_view()["explode"]["id"]
        with self.assertRaises(ValueError):
            self.room.explode(self.a, "A", window)
        with self.assertRaises(ValueError):
            self.room.explode(self.b, "B", window, 3)
        self.room.explode(self.b, "B", window)
        with self.assertRaises(ValueError):
            self.room.explode(self.b, "B", window)
        with self.service._condition:
            self.assertTrue(self.service._condition.wait_for(lambda: self.service._done, timeout=4))
        self.assertFalse(e.players[2]["alive"])
        self.assertTrue(e.players[1]["alive"])
        self.assertEqual(e.pending_wolf_night_seats, [2])
        self.assertFalse(e.reasoning_log[1])

    def test_wolf_discussion_mixes_ai_and_human_without_crossing_audiences(self):
        e = self.engine
        e.manager.ready = True
        gen = e._run_wolf_pack_night("D2 夜晚")
        self.assertEqual(next(gen)["type"], "human_input_required")
        e.submit_human_action(e.pending_human_action["action_id"], {"speech": "team-only"})
        while next(gen)["type"] != "human_input_required":
            pass
        self.assertEqual([s for s, _ in self.b_view()["wolf_talk"]], e.wolves)
        self.assertNotIn("team-only", str(self.a_view()))
        self.service.display_replay.capture(e)
        self.assertNotIn("team-only", str(self.service.display_replay.read("public")))
        self.assertNotIn("team-only", str(self.service.display_replay.read("seat:1")))
        gen.close()

    def test_mixed_abstentions(self):
        from storage.archive_review import _public_event
        from storage.game_archive import game_statistics

        e = self.engine
        sources = {1: "human", 11: "technical_fallback"}
        self.assertEqual(e._vote_detail("1号->弃票，11号->弃票", sources),
                         "1号->真人玩家主动弃票，11号->技术性未提交（不代表主动弃票）")
        e._log_votechart("第2天 放逐投票", {}, {1: 0, 11: 0}, None, sources)
        stats = game_statistics(e)
        self.assertEqual(stats["vote_provenance"]["technical_misses"], 1)
        self.assertEqual(stats["vote_provenance"]["active_abstentions"], 1)
        row = _public_event({"kind": "votechart", "votes": {"1": 0, "11": 0, "2": 0},
                             "decision_sources": {"1": "human", "11": "technical_fallback", "2": "hidden"}})
        self.assertEqual(row["zero_votes"], {"1": "真人玩家主动弃票", "11": "技术性未提交", "2": "来源未标注"})

    def test_knight_and_dead_hunter_receive_only_their_own_action(self):
        e = self.engine
        e.phase = "第2天"
        self.role(1, "骑士")
        action = e._ask(1, "private", "决斗", response_kind="react_duel")
        next(action)
        self.assertNotIn(1, self.a_view()["action"]["allowed_targets"])
        self.assertIsNone(self.b_view()["action"])
        token = e.pending_human_action["action_id"]
        with self.assertRaises(ValueError):
            e.submit_human_action(token, {"is_duel": True, "duel_target": 1})
        e.submit_human_action(token, {"is_duel": False})
        list(action)
        e.players[1]["alive"] = False
        action = e._run_death_action(self.role(1, "猎人"))
        next(action)
        self.assertEqual(self.a_view()["action"]["kind"], "hunt")
        self.assertIsNone(self.b_view()["action"])
        e.submit_human_action(e.pending_human_action["action_id"], {"vote_target": 2})
        list(action)
        self.assertFalse(e.players[2]["alive"])

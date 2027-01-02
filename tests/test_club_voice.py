"""Public-only audio projection and packaging. No access to live clubs or audio APIs."""
import json
import unittest
from unittest.mock import patch

from engine.club_referee import Referee
from ui.club_table import _voice
from ui.club_voice import _bank, _mechanical_bank, _FIXED, _NUMBERED, _LEAD, public_cue


def cue(prompt, **extra):
    return public_cue(dict(stage="playing", paused=False, game=dict(prompt=prompt, turn=10, **extra)))


class VoiceTests(unittest.TestCase):
    def test_night_is_identical_on_every_seat_and_public_screen(self):
        roles = ["狼人"] * 4 + ["平民"] * 4 + ["预言家", "女巫", "猎人", "守卫"]
        game = Referee(roles, 0)
        now = 0
        for action, value, expected in [
            ("guard", 2, ["dark", "guard"]), ("wolf", 5, ["guardOff", "wolf"]),
            ("skip", None, ["wolfOff", "witch"]), ("seer", 3, ["witchOff", "seer"]), ("ack_hunter", None, ["seerOff", "hunter"]),
        ]:
            def projected(seat):
                return public_cue(dict(stage="playing", paused=False, game=game.view(seat, now)))

            before = projected(None)
            self.assertEqual([c for line in before["lines"] for c in line["clips"]], expected)
            self.assertTrue(before["night"])
            self.assertEqual(set(before), {"turn", "overdue", "lines", "warning", "night", "paused", "breakPhase", "requested"})
            for seat in range(1, 13):
                self.assertEqual(projected(seat), before)
                if action and any(item["action"] == action for item in game.view(seat, now)["actions"]):
                    game.act(seat, action, value, now)
                    if action == "seer":
                        self.assertEqual(projected(seat), before)
                        game.act(seat, "ack_seer", None, now)
                self.assertEqual(projected(seat), before)
            now += 30
            self.assertTrue(game.tick(now))
        self.assertEqual([line["clips"] for line in projected(None)["lines"]], [["hunterOff", "dawn"], ["join"]])

    def test_break_cue_does_not_include_requester_or_private_actions(self):
        game = {"turn": 4, "prompt": "守卫请睁眼，选择守护对象。", "night": True,
                "private": ["secret"], "role_info": {"previous": 3}}
        rest = {"phase": "rest", "overdue": True, "remaining": 0, "requested": False}
        data = public_cue(dict(stage="playing", game=game, paused=True, break_state=rest))
        self.assertEqual(data["breakPhase"], "overdue")
        self.assertNotIn("secret", str(data))
        self.assertNotIn("previous", str(data))
        self.assertNotIn("remaining", data)
        self.assertEqual(cue("警长竞选顺延至明天。")["lines"][0]["clips"], ["postpone"])

    def test_overdue_uses_only_the_public_window(self):
        for remaining, elapsed, expected in ((1, 119, False), (0, 120, True),
                                             (None, 59, False), (None, 60, True)):
            public = cue("公开。", remaining=remaining, elapsed=elapsed)
            self.assertEqual(public["overdue"], expected)
            self.assertEqual(public, cue("公开。", remaining=remaining, elapsed=elapsed,
                                         actions=[{"action": "vote"}], role="狼人", alive=False))
        self.assertFalse(cue("公开。")["overdue"])

    def test_dynamic_announcements_keep_order_and_skip_private_information(self):
        payload = cue("1号当选警长，放逐票计一票半。昨夜出局的是3号、11号。请出局玩家查看手机，其他玩家稍候。",
                      private=["刀口为8号"], actions=[{"action": "poison"}], role="平民")
        self.assertEqual([line["clips"] for line in payload["lines"]],
                         [["s1", "badge"], ["dead", "s3", "s11"], ["death"]])
        self.assertNotIn("8", json.dumps(payload, ensure_ascii=False))
        self.assertEqual(cue("1号猎人开枪，12号出局。")["lines"][0]["clips"], ["s1", "shoot", "s12", "out"])
        self.assertEqual(cue("4号、12号平票，进入 PK。")["lines"][0]["clips"], ["s4", "s12", "tied"])
        self.assertEqual(cue("请11号进行遗言，说完请点结束发言。")["lines"][0]["clips"], ["s11", "last"])
        self.assertEqual(cue("新增公开口令。天黑请闭眼。")["lines"][1]["clips"], ["dark"])
        for remaining in (None, 0, 1, 10, 11):
            self.assertEqual(cue("公开。", speaker=1, remaining=remaining)["warning"], remaining in (1, 10))
            self.assertFalse(cue("公开。", remaining=remaining)["warning"])

    def test_speaker_survives_demo_seat_changes_and_archival_but_is_never_a_hand(self):
        view = dict(stage="cards", controller=False, paused=False, game=None, role="平民")
        with patch("ui.club_table.st.session_state", new=State()), \
                patch("ui.club_table.sound_bank", return_value={}), patch("ui.club_table._widget") as widget:
            def render(public=False, demo=False):
                _voice(view, "event", "round", public, demo)
                return widget.return_value.call_args

            self.assertIsNone(render())
            key = render(demo=True).kwargs["key"]
            view.update(controller=True, role="预言家")
            self.assertEqual(render(demo=True).kwargs["key"], key)
            self.assertNotEqual(render(public=True).kwargs["key"], key)
            key = render().kwargs["key"]
            view.update(stage="ended", game=dict(turn=123, prompt="游戏结束，好人阵营获胜。"))
            first = render().kwargs["data"]
            view["game"]["turn"] = -1
            view.update(controller=False, archived=True)
            self.assertEqual(render().kwargs["key"], key)
            self.assertEqual(render().kwargs["data"], first)
            self.assertEqual(first["turn"], "ended")
            self.assertEqual(first["lines"][0]["clips"], ["good"])

    def test_shorter_public_cues_for_small_tables_and_election(self):
        from engine.club_boards import roles_for
        game = Referee(roles_for(8), 0)
        self.assertEqual([x["clips"] for x in cue(game.view(None, 0)["prompt"])["lines"]],
                         [["dark"], ["wolf"]])
        self.assertEqual([x["clips"] for x in cue("3号狼人自爆。请3号进行遗言，说完请点结束发言。")["lines"]],
                         [["s3", "boomElection"], ["s3", "last"]])

    def test_mechanical_night_uses_public_cues_and_neutral_gun(self):
        from engine.club_referee import _MECHANICAL_NIGHT
        for phase, expected in zip(_MECHANICAL_NIGHT.values(), [
            ["dark", "guard"], ["guardOff", "wolf"], ["wolfOff", "mech"],
            ["mechOff", "witch"], ["witchOff", "medium"], ["mediumOff", "hunter"],
            ["hunterOff", "mechCheck"],
        ], strict=True):
            lines = cue(phase[2], private=["学习了猎人"], role_info={"learned": "猎人"})["lines"]
            self.assertEqual([c for line in lines for c in line["clips"]], expected)
            self.assertNotIn("学习了猎人", str(lines))
        self.assertEqual(cue("机械狼请闭眼。")["lines"][0]["clips"], ["mechOff"])
        self.assertEqual(cue("10号开枪，12号出局。")["lines"][0]["clips"], ["s10", "fire", "s12", "out"])

    def test_no_hunter_grave_and_explosion_public_cues(self):
        for text, expected in [
            ("预言家请闭眼。", ["seerOff"]),
            ("预言家请闭眼。天亮了，请大家睁眼。", ["seerOff", "dawn"]),
            ("预言家请闭眼。守墓人请睁眼，查看昨日报告。", ["seerOff", "grave"]),
            ("守墓人请闭眼。猎人请睁眼，查看开枪状态。", ["graveOff", "hunter"]),
        ]:
            public = cue(text, night=True)
            self.assertEqual([c for line in public["lines"] for c in line["clips"]], expected)
            self.assertEqual(public, cue(text, night=True, private=["8号是狼人"], notes=["昨日无放逐"],
                                         actions=[{"action": "ack_grave"}], role="守墓人", alive=False))
        boom = "11号白狼王自爆，白天结束。"
        payload = cue(boom + "11号白狼王带走12号。请出局玩家查看手机，其他玩家稍候。",
                      actions=[{"action": "shoot"}], private=["12号是猎人"])
        self.assertEqual([line["clips"] for line in payload["lines"]],
                         [["s11", "explode"], ["s12", "out"], ["death"]])
        self.assertNotIn("猎人", str(payload))
        self.assertEqual("".join(line["text"] for line in payload["lines"]),
                         "11号自爆，白天结束。12号出局。请出局玩家查看手机，其他玩家稍候。")
        final = cue(boom + "游戏结束，好人阵营获胜。", private=["预选目标12号"])
        self.assertEqual([line["clips"] for line in final["lines"]], [["s11", "explode"], ["good"]])
        for text, expected in [
            ("守卫请闭眼。", ["guardOff"]),
            ("6号翻牌白痴，免除放逐并失去投票权。", ["s6", "idiotFlip"]),
            ("6号翻牌白痴，免除放逐，失去投票权与警徽。", ["s6", "idiotFlipBadge"]),
            ("5号殉情出局。", ["s5", "martyr"]),
            ("9号翻牌骑士，决斗2号。", ["s9", "knightDuel", "s2"]),
            ("2号出局，白天结束。", ["s2", "duelEnd"]),
            ("9号以死谢罪。", ["s9", "duelFail"]),
            ("请4号继续白天发言，说完请点结束发言。", ["s4", "resumeSpeak"]),
            ("请4号继续放逐 PK 发言，说完请点结束发言。", ["s4", "resumeSpeak"]),
            ("噩梦之影请睁眼，选择今晚要恐惧的对象。", ["nightmare"]),
            ("噩梦之影请闭眼。", ["nightmareOff"]),
            ("奇迹商人请睁眼，选择是否赋予幸运儿技能。", ["merchant"]),
            ("奇迹商人请闭眼。", ["merchantOff"]),
            ("幸运儿请睁眼，确认状态并行动。", ["lucky"]),
            ("幸运儿请闭眼。", ["luckyOff"]),
        ]:
            self.assertEqual(cue(text)["lines"][0]["clips"], expected)

    def test_packaged_sound_cues(self):
        audio, clips = _bank()
        self.assertTrue(audio.startswith((b"ID3", b"\xff")))
        self.assertLess(len(audio), 2_000_000)
        required = {"preview", "night", "howl", "birds", "clock", "look"} | set(_FIXED.values())
        for template in _NUMBERED.values():
            required.update(template.replace("#", "").split())
        required.update(f"s{i}" for i in range(1, 13))
        required.update(_LEAD.values())
        required.update({"request", "closing", "rest", "breakDone", "resuming", "resumeDay",
                         "fxGuard", "fxWolf", "fxWitch", "fxSeer", "fxHunter", "bell", "gun", "blast"})
        more, offsets = _mechanical_bank()
        self.assertTrue(more.startswith((b"ID3", b"\xff")))
        self.assertLess(len(more), 240_000)
        self.assertFalse(set(clips) & set(offsets))
        self.assertEqual(required | {"fxMech", "fxMedium"}, set(clips) | set(offsets))
        end = 0
        for start, duration in sorted(offsets.values()):
            self.assertGreater(start, end)
            self.assertGreater(duration, .2)
            end = start + duration
        self.assertLess(end, len(more) / 8000)
        for clip in ("closing", "resuming"):
            self.assertLess(clips[clip][1], 5)
        for clip in ("grave", "graveOff", "explode", "magician", "magicianOff",
                     "dreamer", "dreamerOff", "gargoyle", "gargoyleOff",
                     "beauty", "beautyOff", "nightmare", "nightmareOff",
                     "merchant", "merchantOff", "lucky", "luckyOff",
                     "idiotFlip", "idiotFlipBadge", "martyr", "knightDuel",
                     "duelEnd", "duelFail", "resumeSpeak"):
            self.assertIn(clip, clips)
            self.assertIsInstance(clips[clip][0], (int, float))
        previous_end = 0
        for offset, duration in sorted(clips.values()):
            self.assertGreater(offset, previous_end)
            self.assertGreater(duration, .2)
            previous_end = offset + duration
        self.assertLess(previous_end, len(audio) / 8000)  # mono, 64 kbit/s CBR


class State(dict):
    __setattr__ = dict.__setitem__

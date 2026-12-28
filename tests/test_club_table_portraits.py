"""Only the frozen public cards may accompany a projected hand or a judge seed."""
from hashlib import sha256
import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import roles_for
from service.club import Club, Identity, empty_v2
from service.club_table import judge_seed, table_action, table_view
from storage.club_store import MemoryStore
from ui.club_component import _judge_source, judge_html
from ui.club_table import _hand, render_preferences


class PortraitProjection(TestCase):
    def setUp(self):
        data = empty_v2()
        people = [Identity(f"登录{i}", f"fixture-{i}", f"m_{i:032x}") for i in range(9)]
        data["ids"] = {p.name: p.member_id for p in people}
        data["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in people}
        self.judge = people.pop()
        self.people = people
        self.club = Club(MemoryStore(data), "Ab3-Gh7_90M", "XZ1_456-k9E", features={"snapshots", "profiles", "avatars"})
        for i, member in enumerate([*people, self.judge]):
            self.club.edit_profile(member, revision=0, operation_id=f"{i + 1:032x}", password=member.key,
                                   nickname=f"星光{i}", avatar_id="forest_03" if i < 2 else "fantasy_12")
        self.gid = self.club.create(people[0], "2030-01-02 17:00", "模拟厅", mode="digital",
                                    size=8, election=False)
        for player in people:
            self.club.signup(player, self.gid, "确定参加")
        self.club.signup(self.judge, self.gid, "担任法官")
        self.rid = self.club.start(self.judge, self.gid, [p.name for p in people])

    def act(self, player, action, value=None):
        token = table_view(self.club, player, self.gid, self.rid)["token"]
        table_action(self.club, player, self.gid, self.rid, token, action, value)

    def screen(self):
        view = table_view(self.club, self.judge, self.gid, self.rid, public=True)
        with patch("ui.club_table._widget") as widget, patch("ui.club_avatars.sheets", return_value={
                "forest": "./media/forest.webp", "fantasy": "./media/fantasy.webp"}):
            widget.return_value.return_value = SimpleNamespace(move=None)
            _hand(view, "test", None, True, False, False)
            data = widget.return_value.call_args.kwargs["data"]
        for forbidden in ("登录", "fixture-", "m_00000", "星光8", "data:image/", "credential"):
            self.assertNotIn(forbidden, json.dumps(data, ensure_ascii=False))
        self.assertFalse(any(data[k] for k in ("face", "back", "roleInfo", "actions", "marks", "private", "seat")))
        return [(r["name"], r.get("avatar")) for r in data["seats"]]

    def test_current_occupant_public_projection_and_deduplicated_offline_assets(self):
        for i, p in enumerate(self.people, 1):
            self.act(p, "seat", i)
        before = self.screen()
        self.assertEqual(before[:2], [("星光0", "forest_03"), ("星光1", "forest_03")])
        self.act(self.people[0], "swap", 3)
        self.assertEqual(self.screen(), before)
        self.act(self.people[2], "swap", 1)
        after = self.screen()
        self.assertEqual(after[:3], before[:3][::-1])
        with patch("service.club_table._deal", return_value=list(roles_for(8))):
            for action in ("ready", "read"):
                for p in self.people:
                    self.act(p, action)
                self.assertEqual(self.screen(), after)
        seed = judge_seed(self.club, self.judge, self.gid, self.rid)
        self.assertNotIn("登录", str(seed))
        self.assertEqual(seed["avatars"], {**dict(after), "星光8": "fantasy_12"})
        self.assertEqual(seed["players"], [row[0] for row in after])
        with self.assertRaises(ValueError):
            judge_html(seed)
        paper = {k: v for k, v in seed.items() if k not in {"roles", "round_id"}}
        with patch("ui.club_avatars.thumbnail", return_value="data:image/webp;base64,AAAA") as small:
            offline = judge_html(paper)
            self.assertEqual(small.call_count, 2)
            self.assertEqual(offline.count("data:image/webp;base64,AAAA"), 2)
            self.assertNotIn("登录", offline)
            self.assertNotIn("m_0000", offline)
            with patch("ui.club_avatars.sheets", return_value={"forest": "./media/test.webp"}):
                online = _judge_source(seed, offline=False)
            self.assertIn("./media/test.webp", online)
            self.assertNotIn("data:image/webp;base64,AAAA", online)

    def test_no_profile_or_account_in_device_settings(self):
        with patch("ui.club_table._widget") as widget:
            render_preferences()
        self.assertEqual(widget.return_value.call_args.kwargs["data"], {"preferences": True})

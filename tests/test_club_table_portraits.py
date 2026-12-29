"""Only the frozen public cards may accompany a projected hand or a judge seed."""
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import roles_for
from service.club import Club, Identity, empty_v2
from service.club_preflight import table_view
from service.club_table import judge_seed, table_action
from storage.club_store import MemoryStore
from ui.club_component import _judge_source, judge_html
from ui.club_table import _hand, _table_contents, render_preferences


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

    def test_preflight_uses_frozen_names_and_tracks_swaps_until_all_cards_confirmed(self):
        def projection(member, public=False):
            view = table_view(self.club, member, self.gid, self.rid, public=public)
            with patch("ui.club_table._widget") as widget, patch("ui.club_avatars.sheets", return_value={}):
                widget.return_value.return_value = SimpleNamespace(move=None)
                _hand(view, "test", None, public, member in self.people, False)
                data = widget.return_value.call_args.kwargs["data"]
            self.assertNotIn("登录", json.dumps(data, ensure_ascii=False))
            self.assertEqual(data.get("preflight"), view.get("preflight"))
            return data

        creator, other = self.people[:2]
        for seat, p in enumerate(self.people[:-1], 1):
            self.act(p, "seat", seat)
        for p in self.people[2:-1]:
            self.act(p, "ready")
        # A creator on a human-judged table is not the judge. Even the
        # serialized component data must omit the missing player's name.
        for member, public in [(creator, False), (other, False), (self.judge, True)]:
            data = projection(member, public)
            self.assertNotIn("preflight", data)
            self.assertNotIn("星光7", str(data))
        self.assertEqual(projection(self.judge)["preflight"], {"unseated": ["星光7"], "unready": [1, 2]})
        token = table_view(self.club, creator, self.gid, self.rid)["token"]
        self.act(creator, "swap", 2)
        self.act(other, "swap", 1)
        with self.assertRaises(ValueError):
            table_action(self.club, creator, self.gid, self.rid, token, "ready")
        self.act(creator, "ready")
        data = projection(self.judge)
        self.assertEqual(data["preflight"], {"unseated": ["星光7"], "unready": [1]})
        self.assertEqual(data["seats"][0]["name"], "星光1")
        self.assertEqual(data["seats"][0]["avatar"], data["seats"][1]["avatar"])
        self.act(self.people[-1], "seat", 8)
        self.act(other, "ready")
        self.assertEqual(projection(self.judge)["preflight"], {"unseated": [], "unready": [8]})
        with patch("service.club_table._deal", return_value=list(roles_for(8))):
            self.act(self.people[-1], "ready")
        for p in self.people[:-1]:
            self.act(p, "read")
        self.assertEqual(projection(self.judge)["preflight"], {"unread": [8]})
        self.assertNotIn("preflight", projection(self.judge, True))
        self.assertNotIn("preflight", projection(creator))
        self.act(self.people[-1], "read")
        self.assertNotIn("preflight", projection(self.judge))
        self.act(self.judge, "pause")
        self.assertNotIn("preflight", projection(self.judge))

    def test_recovery_messages_distinguish_authentication_sync_and_lost_deal(self):
        from storage.club_store import ClubStoreError

        def message(who, public=False):
            with patch("ui.club_table.st.warning") as warn, patch("ui.club_table._widget") as widget:
                _table_contents(self.club, who, self.gid, {"round_id": self.rid, "mode": "digital"},
                                False, public, False)
                widget.assert_not_called()
                return warn.call_args.args[0]

        self.assertIn("原账号重新登录", message(Identity(self.people[1].name, "invalid")))
        self.assertIn("无法查看本场", message(self.people[1], True))
        with patch.object(self.club.tables, "read", side_effect=ClubStoreError("unavailable")):
            self.assertIn("等待同步", message(self.judge))
        self.club.tables.drop(self.gid)
        self.assertIn("确认作废重开", message(self.judge))
        self.assertEqual(self.club.store.read()["events"][self.gid]["status"], "进行中")

    def test_rolling_worker_keeps_the_original_runtime_and_widget_registration(self):
        import ui
        from service import club_table
        from ui import club_desk

        old_ui = SimpleNamespace(render_table=object())
        table = self.club.tables.tables[self.gid]
        with patch.object(ui, "club_table", old_ui):
            updated = run_path(str(Path(club_desk.__file__)))["club_table"]
            self.assertIs(ui.club_table, old_ui)
        self.assertIs(updated.table_action, club_table.table_action)
        self.assertIs(self.club.tables.tables[self.gid], table)
        self.assertIn("preflight", updated.table_view(self.club, self.judge, self.gid, self.rid))
        with patch.object(updated.components, "component") as component:
            for name in ("hand", "voice"):
                self.assertIs(updated._registered_widget(name, None), updated._registered_widget(name, None))
                expected = {"hand": "club_trial_hand", "voice": "club_variant_voice"}[name]
                self.assertEqual(component.call_args.args[0], expected)
            self.assertEqual(component.call_count, 2)

    def test_no_profile_or_account_in_device_settings(self):
        with patch("ui.club_table._widget") as widget:
            render_preferences()
        self.assertEqual(widget.return_value.call_args.kwargs["data"], {"preferences": True})

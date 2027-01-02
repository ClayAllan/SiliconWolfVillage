"""Service acceptance for every club preset, mode, and election setting.

Synthetic identities, a monotonic test clock and deterministic electronic deals.
The two human modes exercise the real seed and import contract. The separate
judge browser suite exercises the actual offline game controls.
"""

import json
from hashlib import sha256
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from engine.club_boards import (
    BEAUTY_KNIGHT, DREAM_GHOST, GARGOYLE_GRAVE, GUARD_ONLY, IDIOT_BOARD,
    MAGICIAN_WHITE, MECHANICAL, MERCHANT_BOARD, NIGHTMARE_BOARD, PRESETS,
    WHITE_DREAM, WHITE_GRAVE, WHITE_GUARD, WOLF_ROLES,
    board_name, boards_for, roles_for,
)
from service.club import Club, Identity, empty_v2
from service.club_codec import decode, encode, hydrate, hydrate_replay, path_for
from service.club_reports import battle_text, parse_report, statistics
from service.club_table import judge_seed, table_action, table_view
from storage.club_store import MemoryStore
from ui.club_ui import _paper_seed


# Independent participant counts in the approved combinations, excluding judges.
DECKS = {
    None: {8: (2, 3), 9: (3, 3), 10: (3, 4), 11: (3, 4), 12: (4, 4)},
    MECHANICAL: {9: (2, 3), 10: (2, 4), 11: (3, 3), 12: (3, 4)},
    GUARD_ONLY: {8: (2, 3), 9: (3, 3), 10: (3, 4)},
    WHITE_GUARD: {11: (2, 4), 12: (3, 4)},
    WHITE_GRAVE: {12: (3, 4)},
    IDIOT_BOARD: {11: (4, 3), 12: (4, 4)},
    BEAUTY_KNIGHT: {12: (3, 4)},
    GARGOYLE_GRAVE: {12: (3, 4)},
    WHITE_DREAM: {12: (3, 4)},
    MAGICIAN_WHITE: {12: (3, 4)},
    DREAM_GHOST: {12: (3, 4)},
    NIGHTMARE_BOARD: {12: (3, 4)},
    MERCHANT_BOARD: {12: (4, 4)},
}


def expected_roles(size, board):
    wolves, villagers = DECKS[board][size]
    roles = ["狼人"] * wolves + ["平民"] * villagers + ["女巫"]
    roles.append("通灵师" if board == MECHANICAL else "预言家")
    if board == MECHANICAL:
        roles.append("机械狼")
    if board == GARGOYLE_GRAVE:
        roles.append("石像鬼")
    if board == BEAUTY_KNIGHT:
        roles.append("狼美人")
    if board == DREAM_GHOST:
        roles.append("恶灵骑士")
    if board == NIGHTMARE_BOARD:
        roles.append("噩梦之影")
    if board in (WHITE_GUARD, WHITE_GRAVE, WHITE_DREAM, MAGICIAN_WHITE):
        roles.append("白狼王")
    if board not in (GUARD_ONLY, BEAUTY_KNIGHT):
        roles.append("猎人")
    if board in (WHITE_GRAVE, GARGOYLE_GRAVE):
        roles.append("守墓人")
    elif board == IDIOT_BOARD:
        roles.append("白痴")
    elif board == BEAUTY_KNIGHT:
        roles.extend(["守卫", "骑士"])
    elif board in (WHITE_DREAM, DREAM_GHOST):
        roles.append("摄梦人")
    elif board == MAGICIAN_WHITE:
        roles.append("魔术师")
    elif board == MERCHANT_BOARD:
        roles.append("奇迹商人")
    elif size >= 11 or board == GUARD_ONLY:
        roles.append("守卫")
    return roles


class ClubMatrixTests(TestCase):
    def setUp(self):
        self.now = 100
        timer = patch("service.club_table.monotonic", side_effect=lambda: self.now)
        timer.start()
        self.addCleanup(timer.stop)
        self.members = [Identity(f"合成{i}", f"fixture-{i}", f"m_{i:032x}") for i in range(1, 14)]
        self.host, self.judge = self.members[0], self.members[-1]

    def create(self, size, board, mode, election):
        doc = empty_v2()
        doc["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in self.members}
        doc["ids"] = {p.name: p.member_id for p in self.members}
        self.store = MemoryStore(doc)
        self.club = self.phone()
        self.players = self.members[:size]
        self.names = [p.name for p in self.players]
        self.gid = self.club.create(self.host, "2031-01-01 18:30", "合成厅", mode=mode, size=size,
                                    election=not election, board=board)
        for p in self.players:
            self.club.signup(p, self.gid, "确定参加")
        if mode != "auto":
            self.club.signup(self.judge, self.gid, "担任法官")
        self.assertEqual(self.event()["queue"], self.names)
        self.club.configure(self.host, self.gid, size, election, previous=self.event(), board=board)
        self.assertEqual(self.event().get("board"), board)
        self.assertEqual(self.event().get("election", True), election)

    def phone(self):
        return Club(self.store, "Ab3-Gh7_90M", "XZ1_456-k9E", features={"snapshots"})

    def event(self):
        return self.club.view(self.host)["events"][self.gid]

    def view(self, who, public=False):
        return table_view(self.phone(), who, self.gid, self.rid, public=public)

    def submit(self, who, action, value=None, view=None):
        token = (view or self.view(who))["token"]
        table_action(self.phone(), who, self.gid, self.rid, token, action, value)

    def lock(self, size, board, mode, election):
        self.club.arrange(self.host, self.gid, self.names, previous=self.event())
        actor = self.host if mode == "auto" else self.judge
        self.rid = self.club.start(actor, self.gid, self.names, previous=self.event(), size=size,
                                   election=election, board=board)
        self.assertEqual(self.event()["status"], "进行中")
        self.assertEqual(self.event()["roster"], self.names)
        if mode == "paper":
            return
        with patch("service.club_table.secrets.SystemRandom.shuffle", return_value=None):
            for seat, player in enumerate(self.players, 1):
                self.assertEqual(self.view(player)["seat"], seat)
                self.submit(player, "ready")
        self.assertCountEqual([self.view(p)["role"] for p in self.players], expected_roles(size, board))
        for player in self.players:
            self.submit(player, "read")

    def human_game(self, size, board, mode, election):
        if mode == "digital":
            with self.assertRaises(PermissionError):
                judge_seed(self.club, self.host, self.gid, self.rid)
            seed = judge_seed(self.club, self.judge, self.gid, self.rid)
            self.assertEqual(seed["round_id"], self.rid)
            roles = seed["roles"]
        else:
            data = self.club.view(self.judge)
            seed = _paper_seed(self.gid, self.event(), data["snapshot_cards"][self.gid])
            self.assertNotIn("roles", seed)
            roles = roles_for(size, board)
        self.assertEqual((seed["players"], seed["judge"]), (self.names, self.judge.name))
        self.assertEqual((seed["board"], seed["election"]), (board_name(size, board), election))
        self.assertCountEqual(roles, expected_roles(size, board))
        report = dict(schema=1, event_id=seed["event_id"], attempt_id=seed["attempt_id"],
                      board=seed["board"], election=seed["election"], judge=seed["judge"],
                      players=[dict(name=n, role=r) for n, r in zip(seed["players"], roles)],
                      winner="狼人", timeline=["第1天 · 真人法官确认合成结果。"])
        body = parse_report(json.dumps(report, ensure_ascii=False).encode("utf-8"))
        self.club.finish(self.judge, self.gid, body, attempt_id=self.rid,
                         round_id=self.rid if mode == "digital" else None)

    def automatic_game(self, size, board, election):
        # Seat order is fixed by the real deal above with shuffling disabled.
        # Elect the last seat when enabled, then exile one wolf per day.
        self.club.tables.tables[self.gid].game._game.rng.seed(12)
        phases = set()
        for _ in range(400):
            projection = self.view(self.host, public=True)
            game = projection["game"]
            if projection["stage"] == "ended":
                self.assertTrue(projection["archived"])
                self.assertEqual(game["winner"], "好人")
                break
            self.assertEqual(projection["stage"], "playing")
            self.assertFalse(any(game[k] for k in ("actions", "private", "notes", "result", "role_info", "marks")))
            phases.add(game["phase"])
            if game["phase"] == "closing":
                self.now += 12
                continue
            for seat, player in enumerate(self.players, 1):
                view = self.view(player)
                hand = view["game"]
                moves = {a["action"]: a["choices"] for a in hand["actions"]
                         if a["action"] not in ("explode", "explode_take", "duel")}
                if not moves:
                    continue
                action = "skip" if "skip" in moves else next(iter(moves))
                target = min(hand["alive"])
                choices = [c["value"] for c in moves[action]]
                value = {"guard": 0, "wolf": 0, "learn": 0, "mechanic_kill": 0, "gargoyle_kill": 0,
                         "magic_first": 0, "fear": 0, "merchant_skill": 0,
                         "lucky_guard": 0, "lucky_poison": 0, "lucky_seer": 0,
                         "seer": target, "gargoyle_check": choices[0] if choices else None,
                         "charm": choices[-1] if choices else None,
                         "dream": choices[hand["round"] % len(choices)] if choices else None,
                         "join": int(seat == size), "order": 2, "recommend": 0,
                         "vote": 0 if seat == target else target}.get(action)
                self.submit(player, "game:" + action, value, view)
                break
            else:
                self.now += 45
        else:
            self.fail(f"Unfinished automatic game: {size} {board} {election} {game['phase']}")
        self.assertEqual("join" in phases, election)
        self.assertEqual("order" in phases, election)
        self.assertEqual("grave" in phases, board in (WHITE_GRAVE, GARGOYLE_GRAVE))
        self.assertEqual("hunter" in phases, board not in (GUARD_ONLY, BEAUTY_KNIGHT))
        self.assertEqual("mechanic" in phases, board == MECHANICAL)
        self.assertEqual("gargoyle" in phases, board == GARGOYLE_GRAVE)
        self.assertEqual("beauty" in phases, board == BEAUTY_KNIGHT)
        self.assertEqual("dreamer" in phases, board in (WHITE_DREAM, DREAM_GHOST))
        self.assertEqual("magician" in phases, board == MAGICIAN_WHITE)
        self.assertEqual("nightmare" in phases, board == NIGHTMARE_BOARD)
        self.assertEqual("merchant" in phases, board == MERCHANT_BOARD)
        self.assertEqual("lucky" in phases, board == MERCHANT_BOARD)

    def check_archive(self, size, board, mode, election):
        self.assertEqual(self.event()["status"], "已归档")
        record = self.club.report(self.host, self.gid)
        self.assertEqual(record["board"], board_name(size, board))
        self.assertIn(record["board"], battle_text(record))
        self.assertEqual(record["election"], election)
        self.assertEqual(record["schema"], 2 if mode == "auto" else 1)
        self.assertCountEqual([p["role"] for p in record["players"]], expected_roles(size, board))
        self.assertTrue(record["timeline"])
        manifest, files = encode(self.store.read())
        raw = files[path_for(self.gid)]
        self.assertEqual((raw["schema"], raw["mode"]), (4, mode))
        self.assertEqual(hydrate(manifest, self.gid, raw), record)
        self.assertEqual(hydrate_replay(manifest, self.gid, raw), self.club.replay(self.host, self.gid))
        data = decode(manifest)
        stats = statistics(list(data["reports"].values()), gatherings=data["gatherings"], ids=data["ids"])
        for p in record["players"]:
            result = stats["players"][data["ids"][p["name"]]]
            side = "狼人" if p["role"] in WOLF_ROLES else "好人"
            self.assertEqual(result["sides"][side]["games"], 1)
            self.assertEqual(result["roles"][p["role"]]["wins"], int(side == record["winner"]))
        if mode != "auto":
            self.assertEqual(stats["players"][self.judge.member_id]["judged"], 1)

    def test_ninety_public_service_paths(self):
        expected = {(size, b) for b, counts in DECKS.items() for size in counts}
        self.assertCountEqual(PRESETS, expected)
        completed = set()
        for (size, board), mode, election in product(PRESETS, ("paper", "digital", "auto"), (False, True)):
            with self.subTest(size=size, board=board, mode=mode, election=election):
                self.assertIn(board_name(size, board), boards_for(size))
                self.create(size, board, mode, election)
                self.lock(size, board, mode, election)
                if mode == "auto":
                    self.automatic_game(size, board, election)
                else:
                    self.human_game(size, board, mode, election)
                self.check_archive(size, board, mode, election)
                completed.add((size, board, mode, election))
        self.assertEqual(len(completed), 144)

    def test_reconfigure_while_preserving_first_report_and_reject_stale_board(self):
        self.create(12, WHITE_GUARD, "paper", True)
        self.lock(12, WHITE_GUARD, "paper", True)
        self.human_game(12, WHITE_GUARD, "paper", True)
        first = self.gid
        original = self.club.replay(self.host, first)
        group = self.club.view(self.host)["gatherings"][first]
        self.gid = self.club.next_game(self.host, first, previous=group)
        self.assertEqual(self.event()["board"], WHITE_GUARD)
        carried = self.event()
        for size, wrong in ((12, "白狼王"), (8, WHITE_GUARD), (11, WHITE_GRAVE), (12, GUARD_ONLY)):
            with self.assertRaises(ValueError):
                self.club.configure(self.host, self.gid, size, False, previous=carried, board=wrong)
            self.assertEqual(self.event(), carried)
        self.club.configure(self.host, self.gid, 12, False, previous=carried, board=WHITE_GRAVE)
        with self.assertRaises(ValueError):
            self.club.start(self.judge, self.gid, self.names, previous=carried, board=WHITE_GUARD)
        self.lock(12, WHITE_GRAVE, "paper", False)
        # Even a completely valid deck and matching attempt do not permit
        # importing a different board's report for these same twelve members.
        wrong = dict(original[0], event_id=self.gid, election=False, attempt_id=self.rid)
        with self.assertRaises(ValueError):
            self.club.finish(self.judge, self.gid, wrong)
        self.assertEqual(self.event()["status"], "进行中")
        self.human_game(12, WHITE_GRAVE, "paper", False)
        second = self.gid
        group = self.club.view(self.host)["gatherings"][first]
        self.gid = self.club.next_game(self.host, second, previous=group)
        self.club.configure(self.host, self.gid, 8, False, previous=self.event(), board=GUARD_ONLY)
        self.players = self.players[:8]
        self.names = self.names[:8]
        self.club.change_mode(self.host, self.gid, "digital", previous=self.event())
        self.lock(8, GUARD_ONLY, "digital", False)
        self.human_game(8, GUARD_ONLY, "digital", False)
        self.assertEqual(self.club.report(self.host, self.gid)["board"], GUARD_ONLY)
        self.assertEqual(self.club.replay(self.host, first), original)
        self.assertEqual(self.club.report(self.host, second)["board"], WHITE_GRAVE)
        data = self.club.view(self.host)
        stats = statistics(list(data["reports"].values()), gatherings=data["gatherings"], ids=data["ids"])
        self.assertEqual(stats["games"], 3)
        self.assertEqual(stats["players"][self.host.member_id]["activities"], 1)
        self.assertEqual(stats["players"][self.judge.member_id]["judged"], 3)

    def test_pre_profile_classic_record_remains_implicit_after_trial_release(self):
        from service.club_codec import migrate, restore_v1

        gid = "b" * 16
        names = [p.name for p in self.members[:12]]
        event = dict(when="2025-01-01 12:00", place="合成旧场", status="已归档", judge=self.judge.name,
                     queue=names, maybe=[], roster=names)
        record = dict(schema=1, event_id=gid, judge=self.judge.name, board="预女猎守", winner="狼人",
                      players=[dict(name=n, role=r) for n, r in zip(names, expected_roles(12, None))],
                      timeline=["合成旧档"])
        legacy = dict(version=1, members={p.name: sha256(p.key.encode()).hexdigest() for p in self.members},
                      events={gid: event}, reports={gid: record})
        ids = {p.name: p.member_id for p in self.members}
        manifest, files = encode(migrate(legacy, ids))
        archived = files[path_for(gid)]
        self.assertEqual(archived["schema"], 3)
        self.assertTrue({"size", "board", "election"}.isdisjoint(manifest["games"][gid]))
        self.assertEqual(hydrate_replay(manifest, gid, archived), (record, {}))
        self.assertEqual(restore_v1(manifest, files), legacy)
        manifest["games"][gid]["board"] = WHITE_GUARD
        with self.assertRaises(ValueError):
            decode(manifest)

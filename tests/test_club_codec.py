"""Synthetic end-to-end migration, indexing and recovery. No GitHub or credentials."""
from copy import deepcopy
from hashlib import sha256
import json
from unittest import TestCase

from engine.club_boards import MECHANICAL, board_name, roles_for
from service.club import empty_club
from service.club_codec import decode, encode, hydrate, migrate, path_for, reconcile, restore_v1
from service.club_reports import statistics
from storage.club_store import MAX_CLUB_BYTES


FIRST = "a" * 16
SECOND = "b" * 16
OPEN = "c" * 16
CANCELLED = "d" * 16


def _fixture():
    data = empty_club()
    names = ["Alice", "alice", *[f"示例{i}" for i in range(13)]]
    ids = {name: f"m_{i:032x}" for i, name in enumerate(names)}
    data["members"] = {name: f"{i:064x}" for i, name in enumerate(names)}
    data["members"]["alice"] = "pbkdf2_sha256$600000$" + "1" * 32 + "$" + "2" * 64
    data["organizers"] = [names[1], names[3]]
    for i, (gid, count, board, automatic) in enumerate(
        [(FIRST, 12, None, False), (SECOND, 11, MECHANICAL, True)]
    ):
        roster = names[:count-1] + [names[-2]]
        event = dict(when=f"2026-12-0{i+1} 19:00", place="合成地点", status="已归档",
                     judge=None if automatic else names[-1], queue=names[:count+1],
                     maybe=[names[-2]], roster=roster)
        report = dict(event_id=gid, judge=event["judge"], board=board_name(count, board),
                      winner="狼人" if automatic else "好人", schema=2 if automatic else 1,
                      players=[dict(name=n, role=r) for n, r in zip(reversed(roster), roles_for(count, board))],
                      timeline=["合成记录 A", "合成记录 B"])
        if automatic:
            event.update(size=count, board=board, mode="auto", election=False)
            report["election"] = False
        data["events"][gid] = event
        data["reports"][gid] = report
    data["events"][OPEN] = dict(when="2027-01-09 18:30", place="模拟厅", status="报名中",
                                judge=names[-1], creator=names[0], mode="digital",
                                queue=names[:-2], maybe=[names[-2]], roster=[])
    data["events"][CANCELLED] = dict(when="2027-01-07 18:30", place="模拟厅", status="已取消",
                                     judge=names[-1], queue=names[:-1], maybe=[], roster=[])
    return data, ids


def _hash(raw):
    return sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class ClubCodecTests(TestCase):
    def setUp(self):
        self.original, self.ids = _fixture()
        self.logical = migrate(self.original, self.ids)
        self.manifest, self.files = encode(self.logical)

    def test_reversible_registration_cancelled_and_two_terminal_formats(self):
        old = self.original
        self.assertEqual((old, self.ids), _fixture())
        manifest, files = self.manifest, self.files
        self.assertEqual(manifest["version"], 2)
        self.assertEqual(set(manifest["members"]), set(self.ids.values()))
        for name, mid in self.ids.items():
            self.assertEqual(manifest["members"][mid], dict(login_name=name, nickname=name,
                                                           credential=old["members"][name]))
        self.assertEqual(manifest["organizers"], [self.ids[n] for n in old["organizers"]])
        self.assertEqual(manifest["events"][OPEN]["creator"], self.ids["Alice"])
        self.assertTrue(manifest["events"][CANCELLED]["closed"])
        self.assertFalse(manifest["events"][OPEN]["closed"])
        self.assertNotIn("creator", manifest["events"][FIRST])
        self.assertNotIn("size", manifest["games"][FIRST])
        self.assertNotIn("合成记录", json.dumps(manifest, ensure_ascii=False))
        self.assertEqual((manifest, files), encode(migrate(old, self.ids)))
        self.assertEqual(restore_v1(manifest, files), old)
        reconcile(old, manifest, files)
        projected = decode(manifest)
        self.assertEqual(projected["ids"], self.ids)
        self.assertEqual(statistics(list(old["reports"].values())),
                         statistics(list(projected["reports"].values())))
        for gid, source in old["reports"].items():
            raw = files[path_for(gid)]
            self.assertEqual(raw["source"], source)
            self.assertEqual(raw["player_ids"], [self.ids[p["name"]] for p in source["players"]])
            self.assertEqual(raw["attempt_id"], gid)
            self.assertEqual(projected["reports"][gid], {**source, "timeline": []})
            self.assertEqual(hydrate(manifest, gid, raw), source)
        self.assertEqual(encode(projected, manifest), (manifest, {}))
        self.assertEqual(encode(self.logical, manifest), (manifest, {}))
        empty = empty_club()
        blank, files = encode(migrate(empty, {}))
        self.assertNotIn("organizers", blank)
        self.assertEqual(restore_v1(blank, files), empty)

    def test_preflight_rejects_incomplete_or_ambiguous_input(self):
        for unknown in ({"ids": self.ids}, {"gatherings": {}}, {"multi": False},
                        {"writable": True}, {"version": 2}, {"version": True}, {"unexpected": 1}):
            with self.assertRaises(ValueError):
                migrate({**self.original, **unknown}, self.ids)
        with self.assertRaises(ValueError):
            migrate(self.logical, self.ids)
        with self.assertRaises(ValueError):
            decode(self.logical)
        for bad in ({}, {**self.ids, "Alice": self.ids["alice"]}, {**self.ids, "unknown": "m_" + "3" * 32},
                    {**self.ids, "Alice": "m_" + "q" * 32}, {**self.ids, "Alice": 123}):
            with self.assertRaises(ValueError):
                migrate(self.original, bad)
        for gid in (FIRST, SECOND):
            active = deepcopy(self.original)
            active["events"][gid]["status"] = "进行中"
            if gid == SECOND:
                active["events"][gid]["round_id"] = "8" * 16
            del active["reports"][gid]
            with self.assertRaises(ValueError):
                migrate(active, self.ids)
        for gid in ("../tmp", "/reports", "A" * 16, 7, "", FIRST + ".json", FIRST + "\n"):
            with self.assertRaises(ValueError):
                path_for(gid)

    def test_corrupt_manifest_fails_closed(self):
        for change in (
            lambda d: d.update(version=2.0), lambda d: d.update(writable=1),
            lambda d: d.update(multi="yes"), lambda d: d.update(extra={}),
            lambda d: d["members"][self.ids["Alice"]].update(nickname="alice"),
            lambda d: d["members"][self.ids["Alice"]].update(nickname="alice", login_name="alice"),
            lambda d: d["games"][FIRST].update(rules_version=True),
            lambda d: d["games"][FIRST]["roster"].__setitem__(0, False),
            lambda d: d["games"][FIRST]["roster"].__setitem__(0, -1),
            lambda d: d["report_index"][FIRST]["positions"].__setitem__(0, -1),
            lambda d: d["report_index"][FIRST]["positions"].__setitem__(-1, False),
            lambda d: d["report_index"][FIRST]["roles"].append("狼人"),
            lambda d: d["report_index"][FIRST].update(path="../file"),
            lambda d: d["report_index"][FIRST].update(sha256="unknown"),
            lambda d: d["events"][OPEN].update(creator="Alice"),
            lambda d: d["events"][OPEN]["games"].append(FIRST),
            lambda d: d["events"].pop(FIRST),
        ):
            bad = deepcopy(self.manifest)
            change(bad)
            with self.assertRaises(ValueError) as exc:
                decode(bad)
            self.assertNotIn("Alice", str(exc.exception))

    def test_full_file_digest_and_independent_game_binding(self):
        manifest = deepcopy(self.manifest)
        files = self.files
        with self.assertRaises(ValueError):
            hydrate(manifest, FIRST, files[path_for(SECOND)])
        with self.assertRaises(ValueError):
            reconcile(self.original, manifest, {})
        raw = deepcopy(files[path_for(FIRST)])
        raw["source"]["timeline"].append("不同记录")
        with self.assertRaises(ValueError):
            hydrate(manifest, FIRST, raw)
        for field, value in (("game_no", True), ("event_id", OPEN), ("game_id", SECOND),
                             ("attempt_id", SECOND), ("judge_id", self.ids["Alice"]),
                             ("rules_version", 2), ("mode", "digital"), ("player_ids", [])):
            raw = {**files[path_for(FIRST)], field: value}
            manifest["report_index"][FIRST]["sha256"] = _hash(raw)
            with self.assertRaises(ValueError):
                hydrate(manifest, FIRST, raw)
        changed = deepcopy(self.original)
        changed["reports"][FIRST]["timeline"].reverse()
        with self.assertRaises(ValueError):
            reconcile(changed, self.manifest, files)

    def test_no_rewriting_or_reassigning_archives_on_new_writes(self):
        for change in (
            lambda d: d["reports"][FIRST].update(winner="狼人"),
            lambda d: d["reports"][FIRST].update(timeline=["另一份记录"]),
            lambda d: d["events"][FIRST].update(place="新地点"),
            lambda d: d["events"][FIRST].update(attempt_id="f" * 16),
            lambda d: d["ids"].update(Alice=self.ids["alice"], alice=self.ids["Alice"]),
        ):
            data = decode(self.manifest)
            change(data)
            with self.assertRaises(ValueError):
                encode(data, self.manifest)
        manifest = {**self.manifest, "writable": False, "multi": False}
        updated = decode(manifest)
        updated["members"]["Alice"] = "3" * 64
        rewritten, files = encode(updated, manifest)
        self.assertFalse(rewritten["writable"])
        self.assertFalse(rewritten["multi"])
        self.assertFalse(files)
        self.assertEqual(rewritten["report_index"], manifest["report_index"])

    def test_multiple_games_can_change_people_and_dates_without_touching_the_first(self):
        data = decode(self.manifest)
        extra = "e" * 16
        gathering = data["gatherings"][FIRST]
        gathering.update(closed=False, resting=["alice"], away=["示例0"], waiting=["示例1"])
        gathering["games"].append(extra)
        later = deepcopy(data["events"][SECOND])
        later.update(when=data["events"][FIRST]["when"], started_at="2026-12-01 23:10",
                     ended_at="2026-12-02 00:25", attempt_id="f" * 16)
        data["events"][extra] = later
        data["reports"][extra] = {**self.original["reports"][SECOND], "event_id": extra}
        updated, files = encode(data, self.manifest)
        self.assertEqual(set(files), {path_for(extra)})
        self.assertEqual(updated["events"][FIRST]["resting"], [self.ids["alice"]])
        self.assertEqual(decode(updated)["events"][extra], later)
        body = files[path_for(extra)]
        self.assertEqual((body["event_id"], body["game_no"], body["attempt_id"]), (FIRST, 2, "f" * 16))
        self.assertEqual(hydrate(updated, extra, body), data["reports"][extra])
        self.assertEqual(hydrate(updated, FIRST, self.files[path_for(FIRST)]), self.original["reports"][FIRST])
        with self.assertRaises(ValueError):
            restore_v1(updated, {**files, **self.files})
        pending = decode(self.manifest)
        pending["events"][OPEN].update(proposed=["alice", None, "Alice"] + [None] * 9)
        ms, files = encode(pending, self.manifest)
        self.assertFalse(files)
        self.assertEqual(decode(ms), pending)

    def test_synthetic_100_members_200_gatherings_600_games_fit_compact_index(self):
        data = migrate(empty_club(), {})
        data["ids"].update(self.ids)
        data["members"].update(self.original["members"])
        for i in range(15, 100):
            data["members"][f"Guest{i}"] = f"{i:064x}"
            data["ids"][f"Guest{i}"] = f"m_{i:032x}"
        for i in range(600):
            gid, eid = f"{i:016x}", f"{i - i % 3:016x}"
            source = FIRST if i % 2 else SECOND
            data["events"][gid] = dict(self.original["events"][source], when="2027-01-01 20:00",
                                       attempt_id=f"{i+600:016x}", started_at="2027-01-01 21:30",
                                       ended_at="2027-01-01 22:15")
            data["reports"][gid] = dict(self.original["reports"][source], event_id=gid,
                                        timeline=["合成的夜间与投票记录"] * 80)
            if gid == eid:
                data["gatherings"][eid] = dict(games=[], closed=True, away=[], resting=[], waiting=[])
            data["gatherings"][eid]["games"].append(gid)
        manifest, files = encode(data)
        self.assertEqual(len(files), 600)
        size = len(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")).encode())
        self.assertLess(size, MAX_CLUB_BYTES)
        self.assertGreater(sum(len(json.dumps(body)) for body in files.values()), MAX_CLUB_BYTES)
        compact = decode(manifest)
        self.assertEqual(len(compact["reports"]), 600)
        self.assertTrue(all(not r["timeline"] for r in compact["reports"].values()))
        self.assertEqual(encode(compact, manifest), (manifest, {}))

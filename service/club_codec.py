"""Private V2 storage boundary for in-person gatherings.

The engine-facing projection retains the original login names and one game per
legacy event key. On disk only member IDs identify people. Terminal reports keep
the original, ordered source (including the names shown that night) alongside
their IDs. Ordinary reads only need the compact index, never the timelines.
"""
from copy import deepcopy
from functools import wraps
from hashlib import sha256
import json
import re

from engine.club_boards import board_name
from service import club_profiles
from service.club_avatar_ids import matches_locked_card, valid_snapshot_avatar
from service.club_reports import statistics, validate_name, validate_report


NEUTRAL_AVATAR_READER = 1
_V1 = {"version", "members", "events", "reports"}
_V2 = {"version", "members", "events", "games", "report_index", "writable", "multi"}
_INDEX = {"schema", "winner", "positions", "roles", "sha256"}
_MEMBER = re.compile(r"m_[a-f0-9]{32}")
_GAME = re.compile(r"[a-f0-9]{16}")
_INVALID = "俱乐部数据、身份关联或战报校验未通过，已停止操作。"


def _require(ok):
    if not ok:
        raise ValueError(_INVALID)


def _checked(fn):
    # The input can be a corrupt remote document. Never expose its contents in
    # a KeyError, the UI, the migration log or an exception chain.
    @wraps(fn)
    def checked(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (KeyError, IndexError, ValueError, TypeError, AttributeError, RecursionError, OverflowError):
            raise ValueError(_INVALID) from None
    return checked


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _digest(value):
    return sha256(_canonical(value)).hexdigest()


def path_for(game_id):
    _require(type(game_id) is str and _GAME.fullmatch(game_id))
    return f"reports/{game_id}.json"


def _valid_ids(data):
    ids = data["ids"]
    _require(type(ids) is dict and ids.keys() == data["members"].keys())
    _require(all(type(mid) is str and _MEMBER.fullmatch(mid) for mid in ids.values()))
    _require(len(set(ids.values())) == len(ids))


@_checked
def migrate(v1, ids):
    """Build an isolated V2 projection with an externally persisted, reusable ID map."""
    from service.club import validate

    _require(type(v1) is dict and set(v1) in (_V1, _V1 | {"organizers"}))
    data = deepcopy(validate(v1))
    data.update(ids=deepcopy(ids), gatherings={}, multi=True)
    _valid_ids(data)
    for gid, game in data["events"].items():
        _require(game["status"] != "进行中")
        gathering = dict(games=[gid], closed=game["status"] != "报名中", away=[], resting=[], waiting=[])
        if "creator" in game:
            gathering["creator"] = game["creator"]
        if gid in data["reports"]:
            game["attempt_id"] = gid
        data["gatherings"][gid] = gathering
    return validate(data)


def _names(values, mapping):
    _require(type(values) is list)
    return [mapping[value] for value in values]


def _gatherings(events, mapping):
    _require(type(events) is dict)
    result = {}
    for eid, source in events.items():
        _require(type(source) is dict)
        event = deepcopy(source)
        for field in ("away", "resting", "waiting"):
            event[field] = _names(source[field], mapping)
        if "bench" in source:
            event["bench"] = _names(source["bench"], mapping)
        if "creator" in event:
            event["creator"] = mapping[source["creator"]]
        result[eid] = event
    return result


def _location(data):
    locations = {}
    for eid, event in data["gatherings"].items():
        for number, gid in enumerate(event["games"], 1):
            _require(gid not in locations)
            locations[gid] = (eid, number)
    _require(locations.keys() == data["events"].keys())
    return locations


def _positions(game, names):
    # Avoid duplicating 34-byte IDs for roster and seat order in every game.
    indexes = {name: i for i, name in enumerate(game["queue"] + game["maybe"])}
    return [indexes[name] for name in names]


def _resolve(game, positions):
    pool = game["queue"] + game["maybe"]
    _require(type(positions) is list and all(type(p) is int and 0 <= p < len(pool) for p in positions))
    return [pool[p] for p in positions]


def _participants(game):
    return game["roster"] + ([game["judge"]] if game["judge"] is not None else [])


def snapshot_cards(data, gid):
    """Server-only login -> frozen card. Never send the keys to a browser."""
    frozen = data.get("snapshots", {}).get(gid)
    if frozen is None:
        return {}
    return {name: dict(frozen[data["ids"][name]]) for name in _participants(data["events"][gid])}


def freeze_cards(data, gid, enabled, revisions=None):
    """Called inside the successful lock transaction, after final substitutions."""
    names = _participants(data["events"][gid])
    # An already upgraded account must not fall back to exposing the login
    # even after the profile editor and new feature rollout are switched off.
    if not enabled and not any(
            data["ids"][name] in data.get("profiles", {}) for name in names):
        return
    cards = {}
    for name in names:
        card = club_profiles.card(data, name)
        if revisions is not None and (type(revisions) is not dict or type(revisions.get(name)) is not int
                                      or revisions[name] != card["profile_revision"]):
            raise ValueError("到场成员资料已变化，请刷新后核对座次和法官。")
        cards[data["ids"][name]] = {k: card[k] for k in ("nickname", "avatar_id")}
    data.setdefault("snapshots", {})[gid] = cards


def release_cards(data, gid):
    """An explicitly reopened game cannot inherit an obsolete attempt."""
    if "snapshots" in data:
        data["snapshots"].pop(gid, None)
        if not data["snapshots"]:
            del data["snapshots"]


def _check_cards(data, gid, cards):
    expected = {data["ids"][n] for n in _participants(data["events"][gid])}
    _require(type(cards) is dict and set(cards) == expected)
    labels = set()
    for item in cards.values():
        _require(type(item) is dict and set(item) == {"nickname", "avatar_id"})
        labels.add(validate_name(item["nickname"]))
        _require(valid_snapshot_avatar(item["avatar_id"]))
    # Legacy accounts can differ only in case. Exact labels remain distinct.
    _require(len(labels) == len(cards))


def validate_snapshots(data):
    """Validate pending locks and the lightweight references to archived cards."""
    snapshots = data.get("snapshots", {})
    digests = data.get("archives_v4", {})
    _require(type(snapshots) is dict and type(digests) is dict)
    _require(digests.keys() <= data["reports"].keys() and snapshots.keys().isdisjoint(digests))
    for digest in digests.values():
        _require(type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest))
    for gid, cards in snapshots.items():
        _require(gid in data["events"] and data["events"][gid]["status"] in ("进行中", "已归档"))
        _check_cards(data, gid, cards)
    for gid, game in data["events"].items():
        if game["status"] == "进行中":
            for name in _participants(game):
                mid = data["ids"][name]
                if gid in snapshots:
                    _require(matches_locked_card(data, name, snapshots[gid][mid]))
                else:
                    # Only pre-upgrade locks without edited members can use
                    # the old login-label path for delayed offline imports.
                    _require(mid not in data.get("profiles", {}))


def _relabel(report, labels):
    """Only structured seat and judge labels are translated. Free text is immutable."""
    judge = report["judge"]
    if (judge is not None and judge not in labels) or any(p["name"] not in labels for p in report["players"]):
        raise ValueError("战报成员与本局锁定名单不符，请核对原始对局。")
    return validate_report(dict(report, judge=None if judge is None else labels[judge],
                                players=[dict(p, name=labels[p["name"]]) for p in report["players"]]))


def internal_report(data, gid, report):
    """Accept a judge's exact attempt-bound labels, never live or historical aliases."""
    cards = snapshot_cards(data, gid)
    if not cards:
        return report
    return _relabel(report, {c["nickname"]: login for login, c in cards.items()})


def replay_report(data, gid):
    """Render an in-memory report with its original cards, never the current profile."""
    report = data["reports"][gid]
    cards = snapshot_cards(data, gid)
    if not cards:
        _require(gid not in data.get("archives_v4", {}))
        return deepcopy(report), {}
    return (_relabel(report, {n: c["nickname"] for n, c in cards.items()}),
            {c["nickname"]: c["avatar_id"] for c in cards.values()})


def _game(source, mapping, *, reading):
    _require(type(source) is dict)
    game = deepcopy(source)
    if reading:
        version = game.pop("rules_version")
        _require(type(version) is int and version == 1)
    else:
        game["rules_version"] = 1
    for field in ("queue", "maybe"):
        game[field] = _names(source[field], mapping)
    if source["judge"] is not None:
        game["judge"] = mapping[source["judge"]]
    if "creator" in game:
        game["creator"] = mapping[source["creator"]]
    if "proposed" in game:
        _require(type(source["proposed"]) is list)
        game["proposed"] = [mapping[n] if n is not None else None for n in source["proposed"]]
    if reading:
        game["roster"] = _resolve(game, source["roster"])
    else:
        game["roster"] = _positions(source, source["roster"])
    return game


def _envelope(data, gid, location, source, cards=None):
    eid, number = location
    game = data["events"][gid]
    ids = data["ids"]
    result = dict(schema=3, event_id=eid, game_id=gid, game_no=number,
                  attempt_id=game["attempt_id"], rules_version=1, mode=game.get("mode", "paper"),
                  judge_id=None if game["judge"] is None else ids[game["judge"]],
                  player_ids=[ids[p["name"]] for p in source["players"]], source=deepcopy(source))
    if cards is not None:
        labels = {n: cards[ids[n]]["nickname"] for n in _participants(game)}
        result.update(schema=4, cards=deepcopy(cards), source=_relabel(source, labels))
    return result


def _summary(game, report, digest):
    row = dict(schema=report["schema"], winner=report["winner"], sha256=digest,
               positions=_positions(game, [p["name"] for p in report["players"]]),
               roles=[p["role"] for p in report["players"]])
    if "election" in report:
        row["election"] = report["election"]
    return row


def _project(game, gid, row):
    _require(type(row) is dict and _INDEX <= set(row) <= _INDEX | {"election", "cards_sha256"})
    _require(type(row["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]))
    names = _resolve(game, row["positions"])
    _require(type(row["roles"]) is list and len(row["roles"]) == len(names))
    result = dict(schema=row["schema"], event_id=gid, winner=row["winner"], timeline=[],
                  board=board_name(game.get("size", 12), game.get("board")), judge=game["judge"],
                  players=[dict(name=n, role=r) for n, r in zip(names, row["roles"])])
    if "election" in row:
        result["election"] = row["election"]
    return result


@_checked
def decode(manifest):
    """Strictly validate the manifest without fetching any private report files."""
    from service.club import validate

    _require(type(manifest) is dict and _V2 <= set(manifest) <= _V2 | {"organizers", "snapshots"})
    _require(type(manifest["version"]) is int and manifest["version"] == 2)
    _require(type(manifest["multi"]) is bool and type(manifest["writable"]) is bool)
    _require(all(type(manifest[k]) is dict for k in ("members", "games", "report_index")))
    members, names, profiles = {}, {}, {}
    for mid, account in manifest["members"].items():
        profile = club_profiles.decode_account(account)
        name = account["login_name"]
        _require(name not in members)
        if profile is not None:
            profiles[mid] = profile
        members[name] = account["credential"]
        names[mid] = name
    games = {gid: _game(game, names, reading=True) for gid, game in manifest["games"].items()}
    data = dict(version=1, members=members, multi=manifest["multi"], events=games,
                ids={name: mid for mid, name in names.items()},
                gatherings=_gatherings(manifest["events"], names),
                reports={gid: _project(games[gid], gid, row)
                         for gid, row in manifest["report_index"].items()})
    if "organizers" in manifest:
        data["organizers"] = _names(manifest["organizers"], names)
    if profiles:
        data["profiles"] = profiles
    if "snapshots" in manifest:
        locks = manifest["snapshots"]
        _require(type(locks) is dict and locks)
        data["snapshots"] = {}
        for gid, lock in locks.items():
            _require(type(lock) is dict and set(lock) == {"schema", "attempt_id", "cards"})
            _require(type(lock["schema"]) is int and lock["schema"] == 1)
            _require(games[gid]["status"] == "进行中" and lock["attempt_id"] == games[gid]["attempt_id"])
            data["snapshots"][gid] = deepcopy(lock["cards"])
    archived = {gid: row["cards_sha256"] for gid, row in manifest["report_index"].items()
                if "cards_sha256" in row}
    if archived:
        data["archives_v4"] = archived
    _valid_ids(data)
    _location(data)
    return validate(data)


@_checked
def encode(data, previous=None):
    """Prepare one atomic write. Existing report files cannot change or disappear."""
    from service.club import validate

    validate(data)
    _valid_ids(data)
    _require(type(data["multi"]) is bool)
    ids = data["ids"]
    locations = _location(data)
    prior = {}
    snapshots = data.get("snapshots", {})
    archived = data.get("archives_v4", {})
    if previous is not None:
        old = decode(previous)
        _require(old["multi"] == data["multi"])
        _require(old["ids"].items() <= ids.items())
        _require(old.get("profiles", {}).keys() <= data.get("profiles", {}).keys())
        _require(archived.items() <= old.get("archives_v4", {}).items())
        for gid, cards in old.get("snapshots", {}).items():
            game = data["events"][gid]
            if game["status"] != "报名中":
                _require(game["attempt_id"] == old["events"][gid]["attempt_id"] and snapshots.get(gid) == cards)
        prior = previous["report_index"]
        _require(prior.keys() <= data["reports"].keys())
        old_locations = _location(old)
        for gid in prior:
            _require(old_locations[gid] == locations[gid])
            _require(_canonical(old["events"][gid]) == _canonical(data["events"][gid]))
    _require(archived.keys() <= prior.keys())
    accounts = {ids[name]: club_profiles.encode_account(name, credential, data.get("profiles", {}).get(ids[name]))
                for name, credential in data["members"].items()}
    result = dict(version=2, multi=data["multi"], writable=True if previous is None else previous["writable"],
                  members=accounts, events=_gatherings(data["gatherings"], ids),
                  games={gid: _game(game, ids, reading=False) for gid, game in data["events"].items()},
                  report_index={})
    if "organizers" in data:
        result["organizers"] = _names(data["organizers"], ids)
    locks = {gid: dict(schema=1, attempt_id=data["events"][gid]["attempt_id"], cards=deepcopy(cards))
             for gid, cards in snapshots.items() if gid not in data["reports"]}
    if locks:
        result["snapshots"] = locks
    files = {}
    for gid, report in data["reports"].items():
        cards = snapshots.get(gid)
        if gid in prior and not report["timeline"] and cards is None:
            digest = prior[gid]["sha256"]
        else:
            body = _envelope(data, gid, locations[gid], report, cards)
            digest = _digest(body)
            if gid not in prior:
                files[path_for(gid)] = body
        row = _summary(data["events"][gid], report, digest)
        if cards is not None:
            row["cards_sha256"] = _digest(cards)
        elif gid in archived:
            row["cards_sha256"] = archived[gid]
        if gid in prior:
            _require(row == prior[gid])
        result["report_index"][gid] = row
    return result, files


def _full_report(manifest, data, locations, gid, raw):
    row = manifest["report_index"][gid]
    _require(type(raw) is dict and _digest(raw) == row["sha256"])
    source = validate_report(raw["source"])
    # Seat identities and roles come independently from positions + the game's
    # original ID pool, including the final order after a last-minute swap.
    logical = dict(data["reports"][gid], timeline=source["timeline"])
    cards = None
    if "cards_sha256" in row:
        cards = raw["cards"]
        _check_cards(data, gid, cards)
        _require(_digest(cards) == row["cards_sha256"])
    expected = _envelope(data, gid, locations[gid], logical, cards)
    _require(_canonical(raw) == _canonical(expected))
    return logical


@_checked
def hydrate(manifest, game_id, raw_report_file):
    """Join one immutable source to its index and its exact game/attempt binding."""
    data = decode(manifest)
    return _full_report(manifest, data, _location(data), game_id, raw_report_file)


@_checked
def hydrate_replay(manifest, game_id, raw_report_file):
    """Verify the whole binding before exposing just the historical public fields."""
    hydrate(manifest, game_id, raw_report_file)
    avatars = {item["nickname"]: item["avatar_id"] for item in raw_report_file.get("cards", {}).values()}
    return deepcopy(raw_report_file["source"]), avatars


@_checked
def restore_v1(manifest, files):
    """Invert a single-game migration for reconciliation, never a live downgrade."""
    from service.club import validate

    data = decode(manifest)
    locations = _location(data)
    _require(type(files) is dict and set(files) == {path_for(gid) for gid in data["reports"]})
    for gid in data["reports"]:
        data["reports"][gid] = _full_report(manifest, data, locations, gid, files[path_for(gid)])
    original = {k: deepcopy(v) for k, v in data.items() if k in _V1 | {"organizers"}}
    for game in original["events"].values():
        game.pop("attempt_id", None)
    validate(original)
    _require(_canonical(migrate(original, data["ids"])) == _canonical(data))
    return original


@_checked
def reconcile(v1, manifest, files):
    """Verify all legacy records and per-player statistics, not just totals."""
    restored = restore_v1(manifest, files)
    _require(_canonical(restored) == _canonical(v1))
    _require(statistics(list(restored["reports"].values())) == statistics(list(v1["reports"].values())))

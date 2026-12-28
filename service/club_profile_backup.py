"""Operator-only V2 profile preflight. Remote operations are exclusively reads.

Back up only club.json and its exact set of indexed terminal reports. Each
record is sealed separately with Windows user DPAPI so a long season does not
require fitting every decrypted timeline into memory at once.
"""
from functools import wraps
from hashlib import sha256
import os
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryFile

from service.club_codec import _full_report, _location, decode, encode, path_for
from service.club_migration import protect, unprotect
from service.club_reports import statistics
from storage.club_store import ClubStoreError, MAX_CLUB_BYTES, _encode, _oid, _parse


_FORMAT = "SWV-club-profile-backup-v2-1"
_MAX_FRAME = MAX_CLUB_BYTES + 64 * 1024
_ROOT = Path(__file__).resolve().parents[1]


class _Stop(ClubStoreError):
    """Only messages defined here may pass through to the operator."""


def _require(test, message="V2 资料备份核验失败，已停止。"):
    if not test:
        raise _Stop(message)


def _safe(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except _Stop:
            raise
        except Exception:
            # OS paths, DPAPI messages and repository details stay private.
            raise ClubStoreError("备份或解密核对失败，请检查本机权限、DPAPI 和私有仓库状态。") from None
    return run


def _path(backup):
    path = Path(backup)
    _require(not path.is_symlink() and path.parent.is_dir())
    path = path.resolve()
    _require(not path.is_relative_to(_ROOT) and not any((p / ".git").exists() for p in path.parents),
             "备份必须保存在代码仓库外的受保护目录。")
    return path


def _write_frame(stream, raw):
    encrypted = protect(raw)
    _require(type(encrypted) is bytes and 0 < len(encrypted) <= _MAX_FRAME and encrypted != raw)
    stream.write(len(encrypted).to_bytes(4, "big"))
    stream.write(encrypted)


def _read_frame(stream):
    prefix = stream.read(4)
    n = int.from_bytes(prefix, "big")
    _require(len(prefix) == 4 and 0 < n <= _MAX_FRAME)
    encrypted = stream.read(n)
    _require(len(encrypted) == n)
    raw = unprotect(encrypted)
    _require(type(raw) is bytes and len(raw) <= MAX_CLUB_BYTES)
    return raw


def _source(store, expected_head):
    ref, head = store._head()  # Also verifies private visibility and the configured repository.
    _require(store.login_scope == store._check_private()["full_name"].casefold())
    _require(expected_head is None or _oid(expected_head) == head, "私有分支已变化，请重新备份。")
    raw = store.read_bytes(head)
    manifest = _parse(raw)
    _require(manifest.get("version") == 2, "仅允许核验现有 V2 数据。")
    data = decode(manifest)
    _require(not any(e["status"] == "进行中" for e in data["events"].values()),
             "仍有锁定中的牌局，请先完成归档或按原流程作废。")
    roundtrip, files = encode(data, previous=manifest)
    _require(not files and _encode(roundtrip) == _encode(manifest))
    _require(data["ids"] == {v["login_name"]: mid for mid, v in manifest["members"].items()})
    tree = _oid(store._commit(head)["tree"]["sha"])
    status, listing = store._request("/git/trees/" + tree + "?recursive=1")
    _require(status == 200 and listing.get("sha") == tree and listing.get("truncated") is False
             and type(listing.get("tree")) is list)
    paths = set()
    for item in listing["tree"]:
        path = item["path"]
        if path == "reports":
            _require(item["type"] == "tree" and item["mode"] == "040000")
        if path == "club.json" or path.startswith("reports/"):
            _require(path not in paths and item["mode"] == "100644" and item.get("type", "blob") == "blob")
            paths.add(path)
    _require(paths == {"club.json", *(path_for(gid) for gid in data["reports"])},
             "战报目录与索引不完全一致，已停止。")
    header = dict(format=_FORMAT, scope=store.login_scope, ref=ref, head=head)
    return header, raw, manifest, data


def _scan(store, stream, source, *, writing):
    header, raw, manifest, data = source
    head = header["head"]
    digests = {}

    def transfer(name, original):
        if writing:
            _write_frame(stream, original)
        else:
            _require(_read_frame(stream) == original, "备份与指定提交的原始字节不一致。")
        digests[name] = sha256(original).hexdigest()

    transfer("header", _encode(header))
    transfer("club.json", raw)
    locations = _location(data)
    logins = {mid: name for name, mid in data["ids"].items()}
    from_files = []
    for gid in sorted(data["reports"]):
        path = path_for(gid)
        body = store.read_bytes(head, path)
        archive = _parse(body)
        _full_report(manifest, data, locations, gid, archive)
        transfer(path, body)
        # Rebuild the scoring inputs independently from the report file.
        # Historical nicknames may now identify entirely different people.
        report = archive["source"]
        judge = archive["judge_id"]
        players = [dict(name=logins[mid], role=p["role"])
                   for mid, p in zip(archive["player_ids"], report["players"], strict=True)]
        from_files.append(dict(report, players=players, judge=logins[judge] if judge else None, timeline=[]))
    options = dict(gatherings=data["gatherings"], ids=data["ids"])
    _require(statistics(from_files, **options) == statistics(list(data["reports"].values()), **options))
    footer = _encode(digests)
    if writing:
        _write_frame(stream, footer)
    else:
        _require(_read_frame(stream) == footer and not stream.read(1))
    _require(store.read_bytes(head) == raw and store._head() == (header["ref"], head),
             "私有分支或清单已变化，请重新备份。")
    return dict(head=head, manifest_bytes=len(raw), remaining_bytes=MAX_CLUB_BYTES - len(raw),
                reports=len(from_files), writable=manifest["writable"], multi=manifest["multi"])


@_safe
def verify(store, backup, *, expected_head=None):
    """Read back an existing protected backup against the exact current private head."""
    path = _path(backup)
    _require(path.is_file())
    source = _source(store, expected_head)
    with path.open("rb") as stream:
        return _scan(store, stream, source, writing=False)


@_safe
def preflight(store, backup, *, expected_head=None):
    """Create a fresh sealed backup, then verify every byte; never publish or restore."""
    path = _path(backup)
    _require(not path.exists(), "备份文件已存在，请使用新路径或只读核验原备份。")
    source = _source(store, expected_head)
    # No plaintext is written, even when an error interrupts the download.
    with TemporaryFile(mode="w+b", dir=path.parent) as sealed:
        _scan(store, sealed, source, writing=True)
        sealed.seek(0)
        with path.open("xb") as output:
            copyfileobj(sealed, output)
            output.flush()
            os.fsync(output.fileno())
    return verify(store, path, expected_head=source[0]["head"])

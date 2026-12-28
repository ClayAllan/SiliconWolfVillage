"""Operator-only migration. No entry point from user sessions, signup or app startup."""
import base64
import json
import secrets
from hashlib import sha256
from pathlib import Path

from service.club_codec import decode, encode, migrate, path_for, reconcile
from storage.club_store import ClubStoreError, _encode, _parse


def _require(ok):
    if not ok:
        raise ClubStoreError("迁移前提或数据复核未通过，未授权下一步写入。")


def protect(raw):
    # Only the operator's Windows account can unseal this local backup.
    import win32crypt
    return win32crypt.CryptProtectData(raw, "SWV migration", None, None, None, 1)


def unprotect(blob):
    import win32crypt
    return win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1]


def _load(store, backup):
    packed = _parse(unprotect(Path(backup).read_bytes()))
    _require(packed["scope"] == store.login_scope)
    original = base64.b64decode(packed["original"], validate=True)
    _require(sha256(original).hexdigest() == packed["digest"])
    return packed["head"], original, packed["ids"]


def _prepare(original, ids):
    source = _parse(original)
    logical = migrate(source, ids)
    manifest, files = encode(logical)
    manifest["writable"] = False
    _require(decode(manifest)["ids"] == ids)
    _encode(manifest)
    for body in files.values():
        _encode(body)
    reconcile(source, manifest, files)
    return manifest, files


def rehearse(store, backup, *, prior_backup=None):
    """Freeze a byte-exact snapshot and reusable ID map outside the repository.

    A retry uses the same protected mapping. Never silently replace a stale backup.
    """
    head, source = store.raw_snapshot()
    _require(source.get("version") == 1)
    raw = store.read_bytes(head)
    _require(_parse(raw) == source)
    path = Path(backup)
    if not path.exists():
        ids = {} if prior_backup is None else _load(store, prior_backup)[2].copy()
        _require(ids.keys() <= source["members"].keys())
        for name in source["members"]:
            if name not in ids:
                ids[name] = "m_" + secrets.token_hex(16)
        _prepare(raw, ids)
        bundle = dict(scope=store.login_scope, head=head, digest=sha256(raw).hexdigest(), ids=ids,
                      original=base64.b64encode(raw).decode("ascii"))
        encrypted = protect(json.dumps(bundle, ensure_ascii=False).encode("utf-8"))
        with path.open("xb") as file:
            file.write(encrypted)
    pinned, restored, ids = _load(store, path)
    _require(head == pinned and restored == raw)
    _prepare(restored, ids)
    _require(store.raw_snapshot()[0] == head)


def _verify(store, expected_head, expected, original, ids):
    head, manifest = store.raw_snapshot()
    _require(head == expected_head and _encode(manifest) == _encode(expected))
    _require(decode(manifest)["ids"] == ids)
    files = {path_for(gid): store.read_file(head, path_for(gid)) for gid in manifest["report_index"]}
    reconcile(_parse(original), manifest, files)
    _require(store.raw_snapshot()[0] == head)


def stage(store, backup, hosted_check):
    """First transition. The V1 source and all reports must still match the rehearsal."""
    _require(hosted_check() is True)
    previous, raw, ids = _load(store, backup)
    manifest, files = _prepare(raw, ids)
    _require(store.raw_snapshot()[0] == previous and store.read_bytes(previous) == raw)
    head = store.promote(previous, manifest, files)
    _verify(store, head, manifest, raw, ids)
    return head


def enable(store, backup, staged_head, hosted_check):
    """A failed post-cutover audit leaves V2 fenced. Never automatically downgrade."""
    _require(hosted_check() is True)
    _, raw, ids = _load(store, backup)
    manifest, _ = _prepare(raw, ids)
    _verify(store, staged_head, manifest, raw, ids)
    enabled = {**manifest, "writable": True}
    commit = store.promote(staged_head, enabled, {})
    _require(_encode(store.read_file(commit, "club.json")) == _encode(enabled))
    return commit


def rollback_fenced(store, backup, staged_head):
    _, raw, ids = _load(store, backup)
    expected, _ = _prepare(raw, ids)
    actual, manifest = store.raw_snapshot()
    _require(actual == staged_head and _encode(manifest) == _encode(expected))
    # Store also checks exact parent bytes. This is safe even when a report
    # file failed the readback audit. No branch history is rewritten.
    restored = store.restore(staged_head, raw)
    _require(store.read_bytes(restored) == raw)
    return restored

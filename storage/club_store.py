"""Private club documents. V1 uses blob CAS, V2 commits the index and immutable reports together."""
from __future__ import annotations

import base64
from collections.abc import Callable
from http.client import HTTPException, HTTPSConnection
import json
import re
from threading import RLock
from typing import TypeVar
from urllib.parse import quote


T = TypeVar("T")
MAX_CLUB_BYTES = 900 * 1024
_MAX_RESPONSE = 2 * 1024 * 1024  # Contents API wraps base64 inside a JSON envelope.
_PATH = "/contents/club.json"
_ATTEMPTS = 3
_MISSING = "未找到 club.json，请管理员核对仓库后初始化。"
_EXISTS = "俱乐部数据已存在，请刷新页面。"
_INVALID = "俱乐部数据格式异常，已停止读写，请管理员检查原文件。"
_FULL = "俱乐部数据超过 900 KiB，请管理员先备份并整理历史记录。"
_CONFLICT = "多人同时操作，数据已更新，请刷新后重试。"
_NOT_SAVED = "写入未确认，请刷新核对数据和仓库写入权限。"


class ClubStoreError(RuntimeError):
    """Safe for display. Never expose credentials, repository responses or player data."""


class _Changed(ClubStoreError):
    """Only a confirmed rejection may replay a whole user operation."""


def _oid(sha):
    if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ClubStoreError(_INVALID)
    return sha


def _parse(raw: bytes) -> dict:
    def unique_keys(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate key")
        return obj

    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys)
    except (ValueError, RecursionError):
        raise ClubStoreError(_INVALID) from None
    if not isinstance(obj, dict):
        raise ClubStoreError(_INVALID)
    return obj


def _encode(data: dict, *, bounded=True) -> bytes:
    try:
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"),
                         sort_keys=True).encode("utf-8")
    except (ValueError, TypeError, RecursionError):
        raise ClubStoreError(_INVALID) from None
    if bounded and len(raw) > MAX_CLUB_BYTES:
        raise ClubStoreError(_FULL)
    # Reject lossy conversions (integer keys, tuples) before committing any data.
    if _parse(raw) != data:
        raise ClubStoreError(_INVALID)
    return raw


def _memory_bytes(data):
    # Demos keep full timelines in RAM. Apply the byte cap to the same separate
    # files as the real store, never to all years of history concatenated.
    if isinstance(data, dict) and "gatherings" in data and "ids" in data:
        from service.club_codec import encode
        manifest, files = encode(data)
        _encode(manifest)
        for body in files.values():
            _encode(body)
        return _encode(data, bounded=False)
    return _encode(data)


def _logical(document):
    if document.get("version") == 2:
        from service.club_codec import decode
        return decode(document)
    # The distinction between a legitimate V1 file and internal views of V2
    # cannot be inferred solely from the legacy version number.
    if "gatherings" in document or "ids" in document:
        raise ClubStoreError(_INVALID)
    return document


def _report_copy(data, game_id):
    report = data.get("reports", {}).get(game_id)
    if not isinstance(report, dict):
        raise ClubStoreError("找不到已归档的对局。")
    return report


class MemoryStore:
    """Isolated demo storage. Serialize changes and copy on both sides of the callback."""

    def __init__(self, data: dict | None = None):
        self.login_scope = object()  # Each demo has an independent login budget.
        self._lock = RLock()
        self._raw = None if data is None else _memory_bytes(data)

    def initialize(self, data: dict) -> None:
        with self._lock:
            if self._raw is not None:
                raise ClubStoreError(_EXISTS)
            self._raw = _memory_bytes(data)

    def _snapshot(self) -> dict:
        if self._raw is None:
            raise ClubStoreError(_MISSING)
        return _parse(self._raw)

    def read(self) -> dict:
        with self._lock:
            return self._snapshot()

    def report(self, game_id, *, authorize=None):
        data = self.read()
        if authorize:
            authorize(data)
        return _report_copy(data, game_id)

    def replay(self, game_id, *, authorize=None):
        from service.club_codec import replay_report
        data = self.read()
        if authorize:
            authorize(data)
        _report_copy(data, game_id)
        return replay_report(data, game_id)

    def update(self, mutate: Callable[[dict], T]) -> T:
        with self._lock:
            data = self._snapshot()
            result = mutate(data)
            self._raw = _memory_bytes(data)
            return result


class GitHubStore:
    """Server-side only. Use a fine-grained token scoped to one private data repo."""

    def __init__(self, repo: str, token: str):
        if (not isinstance(repo, str)
                or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}", repo)
                or repo.split("/")[1].casefold() in {".", "..", "siliconwolfvillage"}):
            raise ClubStoreError("请指定独立的私有数据仓库，格式为 owner/repo。")
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_.=-]{1,1024}", token):
            raise ClubStoreError("请检查俱乐部数据仓库访问凭证。")
        self.login_scope = repo.casefold()  # Stable across Streamlit reruns and sessions.
        self._repo = repo
        self._token = token

    def _request(self, path: str, body: dict | None = None, *, method=None) -> tuple[int, dict]:
        # http.client never follows redirects, including repository renames or transfers.
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "SiliconWolfVillage-Club",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn = HTTPSConnection("api.github.com", timeout=10)
        try:
            conn.request(method or ("GET" if payload is None else "PUT"), f"/repos/{self._repo}{path}",
                         body=payload, headers=headers)
            response = conn.getresponse()
            status = response.status
            if status in (404, 409, 422):
                return status, {}
            if status in (401, 403, 429):
                raise ClubStoreError("GitHub 拒绝访问，请检查授权或稍后重试。")
            if status not in (200, 201):
                raise ClubStoreError("GitHub 服务异常，请刷新核对数据后再试。")
            if payload is not None and not method:
                return status, {}
            raw = response.read(_MAX_RESPONSE + 1)
            if len(raw) > _MAX_RESPONSE:
                raise ClubStoreError(_FULL)
            return status, _parse(raw)
        except (OSError, HTTPException):
            raise ClubStoreError("连接 GitHub 失败，请恢复网络并刷新核对数据后再试。") from None
        finally:
            conn.close()

    def _check_private(self) -> dict:
        status, info = self._request("")
        name = info.get("full_name")
        if (status != 200 or info.get("private") is not True or not isinstance(name, str)
                or name.casefold() != self._repo.casefold()):
            raise ClubStoreError("无法确认数据仓库为指定的私有仓库，请检查名称、可见性与授权。")
        return info

    def initialize(self, data: dict) -> None:
        self._check_private()
        status, _ = self._request(_PATH)
        if status == 200:
            raise ClubStoreError(_EXISTS)
        if status != 404:
            raise ClubStoreError("无法确认 club.json 是否存在，请稍后重试。")
        # Omitting sha makes this create-only even if a second admin races us.
        if self._put(_encode(data), None) != 201:
            raise ClubStoreError("初始化未确认，请刷新检查 club.json 和仓库写入权限。")

    def _read(self) -> tuple[dict, str]:
        self._check_private()
        raw, sha = self._content("club.json")
        self.manifest_bytes = len(raw)
        return _parse(raw), sha

    def _content(self, path, head=None):
        if path != "club.json" and (not isinstance(path, str) or not re.fullmatch(
                r"reports/[a-f0-9]{16}\.json", path)):
            raise ClubStoreError(_INVALID)
        suffix = "" if head is None else "?ref=" + _oid(head)
        status, file = self._request("/contents/" + path + suffix)
        if status == 404:
            raise ClubStoreError(_MISSING if path == "club.json" else "缺少战报文件，请核对归档。")
        content = file.get("content")
        sha = file.get("sha")
        size = file.get("size")
        if type(size) is int and size > MAX_CLUB_BYTES:
            raise ClubStoreError(_FULL)
        if (status != 200 or file.get("type") != "file" or file.get("path") != path
                or "target" in file or "submodule_git_url" in file
                or file.get("encoding") != "base64" or not isinstance(content, str)
                or not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha)
                or type(size) is not int):
            raise ClubStoreError(_INVALID)
        try:
            raw = base64.b64decode(content.replace("\n", "").replace("\r", ""), validate=True)
        except ValueError:
            raise ClubStoreError(_INVALID) from None
        if len(raw) != size or len(raw) > MAX_CLUB_BYTES:
            raise ClubStoreError(_INVALID)
        data = _parse(raw)
        _encode(data)  # Reject non-finite numbers and invalid Unicode, including escaped surrogates.
        return raw, sha

    def read(self) -> dict:
        return _logical(self._read()[0])

    def _head(self):
        branch = self._check_private().get("default_branch")
        if (not isinstance(branch, str) or not branch or
                set(branch.split("/")) & {"", ".", ".."}):
            raise ClubStoreError(_INVALID)
        ref = "heads/" + quote(branch, safe="/")
        status, info = self._request("/git/ref/" + ref)
        obj = info.get("object")
        if (status != 200 or info.get("ref") != "refs/heads/" + branch
                or not isinstance(obj, dict) or obj.get("type") != "commit"):
            raise ClubStoreError("无法确定数据分支版本。")
        return ref, _oid(obj.get("sha"))

    def read_bytes(self, head, path="club.json"):
        self._check_private()
        return self._content(path, _oid(head))[0]

    def read_file(self, head, path):
        return _parse(self.read_bytes(head, path))

    def raw_snapshot(self):
        _, head = self._head()
        return head, _parse(self._content("club.json", head)[0])

    def report(self, game_id, *, authorize=None):
        return self._read_report(game_id, authorize, replay=False)

    def replay(self, game_id, *, authorize=None):
        return self._read_report(game_id, authorize, replay=True)

    def _read_report(self, game_id, authorize, *, replay):
        from service.club_codec import hydrate, hydrate_replay, path_for
        head, document = self.raw_snapshot()
        data = _logical(document)
        if authorize:
            authorize(data)
        if document.get("version") != 2:
            source = _report_copy(data, game_id)
            return (source, {}) if replay else source
        _report_copy(data, game_id)
        raw = _parse(self._content(path_for(game_id), head)[0])
        return (hydrate_replay if replay else hydrate)(document, game_id, raw)

    def promote(self, expected_head, manifest, files):
        """Offline migration only. Never called by registration or startup."""
        from service.club_codec import reconcile
        head, previous = self.raw_snapshot()
        if head != _oid(expected_head):
            raise ClubStoreError(_CONFLICT)
        if manifest.get("version") != 2:
            raise ClubStoreError(_INVALID)
        _logical(manifest)
        if previous.get("version") == 1 and manifest.get("writable") is False:
            reconcile(previous, manifest, files)
        elif previous.get("version") == 2:
            _logical(previous)
            flags = {k: manifest[k] for k in ("writable", "multi")}
            if files or _encode({**previous, **flags}) != _encode(manifest):
                raise ClubStoreError(_INVALID)
        else:
            raise ClubStoreError(_INVALID)
        return self._publish(head, _encode(manifest), files)

    def restore(self, expected_head, original):
        """Only the exact V1 parent of a still-fenced migration can be restored."""
        head, current = self.raw_snapshot()
        if head != _oid(expected_head):
            raise ClubStoreError(_CONFLICT)
        if (current.get("version") != 2 or current.get("writable") is not False
                or type(original) is not bytes or len(original) > MAX_CLUB_BYTES):
            raise ClubStoreError(_INVALID)
        _logical(current)
        parents = self._commit(head).get("parents")
        if not isinstance(parents, list) or len(parents) != 1 or not isinstance(parents[0], dict):
            raise ClubStoreError(_INVALID)
        if (self.read_bytes(_oid(parents[0].get("sha"))) != original
                or _parse(original).get("version") != 1):
            raise ClubStoreError(_INVALID)
        return self._publish(head, original, {})

    def _commit(self, head):
        status, commit = self._request("/git/commits/" + _oid(head))
        if status != 200 or commit.get("sha") != head or not isinstance(commit.get("tree"), dict):
            raise ClubStoreError(_INVALID)
        return commit

    def _publish(self, head, manifest, files):
        """Build immutable objects off-branch. Only the final fast-forward exposes them."""
        ref, current = self._head()
        if current != head:
            raise _Changed(_CONFLICT)
        base_tree = _oid(self._commit(head)["tree"].get("sha"))
        entries = {"club.json": manifest}
        if files:
            self._add_reports(entries, files, base_tree, head)
        body = {"base_tree": base_tree,
                "tree": [dict(path=p, mode="100644", type="blob", content=raw.decode("utf-8"))
                         for p, raw in entries.items()]}
        status, tree = self._request("/git/trees", body, method="POST")
        if status != 201:
            raise ClubStoreError(_NOT_SAVED)
        commit = dict(tree=_oid(tree.get("sha")), parents=[head], message="Update club records")
        status, result = self._request("/git/commits", commit, method="POST")
        if status != 201:
            raise ClubStoreError(_NOT_SAVED)
        proposed = _oid(result.get("sha"))
        if self._head() != (ref, head):
            raise _Changed(_CONFLICT)
        try:
            status, updated = self._request("/git/refs/" + ref, dict(sha=proposed, force=False),
                                            method="PATCH")
        except ClubStoreError:
            # The connection may have dropped after the ref was updated.
            # No replay on an unknown outcome, even if a later write has landed.
            if self._head() == (ref, proposed):
                return proposed
            raise ClubStoreError(_NOT_SAVED) from None
        obj = updated.get("object")
        if status == 200 and isinstance(obj, dict) and obj.get("sha") == proposed:
            return proposed
        actual = self._head()
        if actual == (ref, proposed):
            return proposed
        if status in (409, 422) and actual[0] == ref and actual[1] != head:
            raise _Changed(_CONFLICT)
        raise ClubStoreError(_NOT_SAVED)

    def _add_reports(self, entries, files, tree, head):
        status, listing = self._request("/git/trees/" + tree + "?recursive=1")
        if (status != 200 or listing.get("sha") != tree or listing.get("truncated") is not False
                or not isinstance(listing.get("tree"), list)):
            raise ClubStoreError(_INVALID)
        paths = {}
        for item in listing["tree"]:
            if not isinstance(item, dict) or not isinstance(item.get("path"), str) or item["path"] in paths:
                raise ClubStoreError(_INVALID)
            paths[item["path"]] = item
        if "reports" in paths and paths["reports"].get("type") != "tree":
            raise ClubStoreError(_INVALID)
        for path, report in files.items():
            if not isinstance(path, str) or not re.fullmatch(r"reports/[a-f0-9]{16}\.json", path):
                raise ClubStoreError(_INVALID)
            raw = _encode(report)
            if path in paths:
                # Repeating a migration after rollback may reuse the exact historical file.
                if paths[path].get("mode") != "100644" or self.read_bytes(head, path) != raw:
                    raise ClubStoreError("同一对局已有不同战报，禁止覆盖。")
            else:
                entries[path] = raw

    def _put(self, raw: bytes, sha: str | None) -> int:
        self._check_private()
        body = {"message": "Update club records", "content": base64.b64encode(raw).decode("ascii")}
        if sha is not None:
            body["sha"] = sha
        status, _ = self._request(_PATH, body)
        return status

    def update(self, mutate: Callable[[dict], T]) -> T:
        """Run a side-effect-free callback again on fresh data after any SHA conflict."""
        schema = None
        for _ in range(_ATTEMPTS):
            document, sha = self._read()
            generation = 2 if document.get("version") == 2 else 1
            if schema is not None and schema != generation:
                raise ClubStoreError(_CONFLICT)
            schema = generation
            if generation == 2:
                from service.club_codec import encode
                if document.get("writable") is not True:
                    raise ClubStoreError("俱乐部正在维护，暂时不能写入。")
                data = _logical(document)
                result = mutate(data)
                updated, files = encode(data, previous=document)
                before, after = _encode(document), _encode(updated)
                # Keep room for one compact terminal index row per open deal.
                # Never block an archive, release, or a size-reducing mutation here.
                active = sum(g["status"] == "进行中" for g in updated["games"].values())
                if (not files and len(after) > len(before) and active
                        and len(after) + active * 1024 > MAX_CLUB_BYTES):
                    raise ClubStoreError("清单空间不足，需为锁定对局保留归档空间，请联系群主。")
                if files:
                    # Anchor the entire archive commit to the same manifest the
                    # callback authorized. Unrelated changes are retained by base_tree.
                    head, pinned = self.raw_snapshot()
                    if _encode(pinned) != before:
                        continue
                    try:
                        self._publish(head, after, files)
                    except _Changed:
                        continue
                    return result
            else:
                data = _logical(document)
                before = _encode(data)
                result = mutate(data)
                after = _encode(data)
            # Signup and other manifest-only changes still cost one blob CAS.
            if before == after:
                return result
            status = self._put(after, sha)
            if status == 200:
                return result
            if status != 409:
                raise ClubStoreError(_NOT_SAVED)
        raise ClubStoreError(_CONFLICT)

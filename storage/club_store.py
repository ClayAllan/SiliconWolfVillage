"""One private club document, with optimistic updates against the GitHub blob SHA."""
from __future__ import annotations

import base64
from collections.abc import Callable
from http.client import HTTPException, HTTPSConnection
import json
import re
from threading import Lock
from typing import TypeVar


T = TypeVar("T")
MAX_CLUB_BYTES = 900 * 1024
_MAX_RESPONSE = 2 * 1024 * 1024  # Contents API wraps base64 inside a JSON envelope.
_PATH = "/contents/club.json"
_ATTEMPTS = 3
_MISSING = "未找到 club.json，请管理员核对仓库后初始化。"
_EXISTS = "俱乐部数据已存在，请刷新页面。"
_INVALID = "俱乐部数据格式异常，已停止读写，请管理员检查原文件。"
_FULL = "俱乐部数据超过 900 KiB，请管理员先备份并整理历史记录。"


class ClubStoreError(RuntimeError):
    """Safe for display. Never expose credentials, repository responses or player data."""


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


def _encode(data: dict) -> bytes:
    try:
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"),
                         sort_keys=True).encode("utf-8")
    except (ValueError, TypeError, RecursionError):
        raise ClubStoreError(_INVALID) from None
    if len(raw) > MAX_CLUB_BYTES:
        raise ClubStoreError(_FULL)
    # Reject lossy conversions (integer keys, tuples) before committing any data.
    if _parse(raw) != data:
        raise ClubStoreError(_INVALID)
    return raw


class MemoryStore:
    """Isolated demo storage. Serialize changes and copy on both sides of the callback."""

    def __init__(self, data: dict | None = None):
        self.login_scope = object()  # Each demo has an independent login budget.
        self._lock = Lock()
        self._raw = None if data is None else _encode(data)

    def initialize(self, data: dict) -> None:
        with self._lock:
            if self._raw is not None:
                raise ClubStoreError(_EXISTS)
            self._raw = _encode(data)

    def _snapshot(self) -> dict:
        if self._raw is None:
            raise ClubStoreError(_MISSING)
        return _parse(self._raw)

    def read(self) -> dict:
        with self._lock:
            return self._snapshot()

    def update(self, mutate: Callable[[dict], T]) -> T:
        with self._lock:
            data = self._snapshot()
            result = mutate(data)
            self._raw = _encode(data)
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

    def _request(self, path: str, body: dict | None = None) -> tuple[int, dict]:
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
            conn.request("GET" if payload is None else "PUT", f"/repos/{self._repo}{path}",
                         body=payload, headers=headers)
            response = conn.getresponse()
            status = response.status
            if status in (404, 409, 422):
                return status, {}
            if status in (401, 403, 429):
                raise ClubStoreError("GitHub 拒绝访问，请检查授权或稍后重试。")
            if status not in (200, 201):
                raise ClubStoreError("GitHub 服务异常，请刷新核对数据后再试。")
            if payload is not None:
                return status, {}
            raw = response.read(_MAX_RESPONSE + 1)
            if len(raw) > _MAX_RESPONSE:
                raise ClubStoreError(_FULL)
            return status, _parse(raw)
        except (OSError, HTTPException):
            raise ClubStoreError("连接 GitHub 失败，请恢复网络并刷新核对数据后再试。") from None
        finally:
            conn.close()

    def _check_private(self) -> None:
        status, info = self._request("")
        name = info.get("full_name")
        if (status != 200 or info.get("private") is not True or not isinstance(name, str)
                or name.casefold() != self._repo.casefold()):
            raise ClubStoreError("无法确认数据仓库为指定的私有仓库，请检查名称、可见性与授权。")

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
        status, file = self._request(_PATH)
        if status == 404:
            raise ClubStoreError(_MISSING)
        content = file.get("content")
        sha = file.get("sha")
        size = file.get("size")
        if type(size) is int and size > MAX_CLUB_BYTES:
            raise ClubStoreError(_FULL)
        if (status != 200 or file.get("type") != "file" or file.get("path") != "club.json"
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
        return data, sha

    def read(self) -> dict:
        return self._read()[0]

    def _put(self, raw: bytes, sha: str | None) -> int:
        self._check_private()
        body = {"message": "Update club records", "content": base64.b64encode(raw).decode("ascii")}
        if sha is not None:
            body["sha"] = sha
        status, _ = self._request(_PATH, body)
        return status

    def update(self, mutate: Callable[[dict], T]) -> T:
        """Run a side-effect-free callback again on fresh data after any SHA conflict."""
        for _ in range(_ATTEMPTS):
            data, sha = self._read()
            before = _encode(data)
            result = mutate(data)
            after = _encode(data)
            if before == after:
                return result
            status = self._put(after, sha)
            if status == 200:
                return result
            if status != 409:
                raise ClubStoreError("写入未确认，请刷新核对数据和仓库写入权限。")
        raise ClubStoreError("多人同时操作，数据已更新，请刷新后重试。")

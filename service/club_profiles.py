"""V2 member profiles. Login names remain the private keys of legacy service calls."""
from copy import deepcopy
from hashlib import sha256
import re
import time
import unicodedata

from service.club_reports import validate_name
from storage.club_store import ClubStoreError

WEEK = 7 * 86400
HOLD = 30 * 86400
RETENTION = 90 * 86400
FEATURES = frozenset({"profiles", "avatars", "admin", "snapshots"})
AVATARS = tuple(f"{group}_{i:02}" for group in ("forest", "traveler", "fantasy") for i in range(1, 13))
_FIELDS = {"nickname", "profile_version", "profile_revision", "avatar_id", "nickname_changed_at",
           "history", "last_operation"}
_RESERVED = {"群主", "管理员", "代管员", "活动代管员", "法官", "真人法官", "自动法官",
             "系统", "官方", "官方管理员", "客服", "官方客服", "硅基狼村", "公共主持屏",
             "群主管理", "空位", "我", "发起人", "admin", "administrator", "system", "siliconwolfvillage"}
_INVALID = "成员资料格式或关联有误，已停止操作。"


def require(value, message=_INVALID):
    if not value:
        raise ValueError(message)


def now():
    return int(time.time())


def feature_set(features):
    if isinstance(features, str):
        features = [f.strip() for f in features.split(",") if f.strip()]
    if not isinstance(features, (tuple, list, set, frozenset)) or any(type(f) is not str for f in features):
        return frozenset()
    chosen = frozenset(features)
    if (not chosen <= FEATURES or (chosen and "snapshots" not in chosen)
            or ("admin" in chosen and "profiles" not in chosen)):
        return frozenset()
    return chosen


def valid_avatar(value):
    return type(value) is str and value in AVATARS


def default_avatar(mid):
    # Freeze both the algorithm and the original pool across catalogue additions.
    index = int.from_bytes(sha256(("swv-avatar-v1:" + mid).encode()).digest()[:8], "big")
    return AVATARS[index % 36]


def key(name):
    return unicodedata.normalize("NFKC", name).casefold()


def normalize(raw):
    require(type(raw) is str and 0 < len(raw) <= 64 and
            all(c.isprintable() or c == "　" for c in raw), "请使用可见的昵称字符。")
    value = validate_name(unicodedata.normalize("NFKC", raw.strip(" 　")))
    simple = key(value).replace("-", "").replace("_", "")
    require(simple, "昵称不能只有分隔符。")
    require(simple not in _RESERVED and simple.rstrip("0123456789") not in _RESERVED and not re.fullmatch(
        r"(?:硅基狼村|官方|系统|群主|管理|管理员|admin)(?:群主|系统|管理|管理员|官方|客服|admin|\d+)*", simple),
        "该名称容易与管理身份或界面标记混淆，请换一个昵称。")
    return value


def _time(value):
    return type(value) is int and 0 <= value <= 253402300799 - RETENTION


def _operation(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{32}", value)


def _reason(value):
    return (type(value) is str and 1 <= len(value) <= 80 and value.strip() == value
            and value.isprintable() and not set("<>") & set(value))


def _check_profile(profile, login):
    require(type(profile) is dict and profile.keys() == _FIELDS)
    require(type(profile["profile_version"]) is int and profile["profile_version"] == 1)
    require(type(profile["profile_revision"]) is int and 0 < profile["profile_revision"] < 2**53)
    require(profile["avatar_id"] is None or valid_avatar(profile["avatar_id"]))
    require(profile["nickname_changed_at"] is None or _time(profile["nickname_changed_at"]))
    require(_operation(profile["last_operation"]))
    nickname = validate_name(profile["nickname"])
    if nickname != login:
        require(normalize(nickname) == nickname)
    history = profile["history"]
    require(type(history) is list and len(history) <= profile["profile_revision"])
    previous = None
    for row in history:
        require(type(row) is dict and row.keys() == {"at", "old", "new", "action", "reason"})
        require(_time(row["at"]) and row["action"] in ("rename", "moderate", "reset"))
        require(_reason(row["reason"]) if row["action"] != "rename" else row["reason"] == "")
        validate_name(row["old"])
        validate_name(row["new"])
        require((row["old"] == row["new"]) == (row["action"] == "reset"))
        if previous:
            require(previous["at"] <= row["at"] and previous["new"] == row["old"])
        previous = row
    if previous:
        require(previous["new"] == nickname)
        require(profile["nickname_changed_at"] == (None if previous["action"] == "reset" else previous["at"]))


def decode_account(account):
    require(type(account) is dict)
    base = {"login_name", "credential"}
    require(base <= account.keys())
    login = validate_name(account["login_name"])
    if account.keys() == base | {"nickname"}:
        require(login == account["nickname"])
        return None
    profile = {k: deepcopy(v) for k, v in account.items() if k not in base}
    _check_profile(profile, login)
    return profile


def encode_account(name, credential, profile):
    fields = {"nickname": name} if profile is None else deepcopy(profile)
    if profile is not None:
        _check_profile(fields, name)
    return dict(login_name=name, credential=credential, **fields)


def _profile(data, name):
    return data.get("profiles", {}).get(data.get("ids", {}).get(name), {})


def _protected(data, at):
    """Lookup is reconstructed from one authenticated manifest, never an extra repository read."""
    taken = {}
    for login, mid in data["ids"].items():
        profile = _profile(data, login)
        for label in (login, profile.get("nickname", login)):
            taken.setdefault(key(label), set()).add(mid)
        for row in profile.get("history", ()):
            if row["action"] != "reset" and at < row["at"] + HOLD:
                taken.setdefault(key(row["old"]), set()).add(mid)
    return taken


def validate_profiles(data):
    profiles = data.get("profiles", {})
    require(type(profiles) is dict and profiles.keys() <= set(data["ids"].values()))
    for login, mid in data["ids"].items():
        if mid in profiles:
            _check_profile(profiles[mid], login)
    require(len({_profile(data, n).get("nickname", n) for n in data["ids"]}) == len(data["ids"]))
    taken = _protected(data, now())
    for login, mid in data["ids"].items():
        nickname = profiles.get(mid, {}).get("nickname", login)
        # Historically valid Alice/alice accounts retain exact login access.
        if nickname != login:
            require(taken[key(nickname)] == {mid})


def _available(data, value, mid, at):
    require(not (_protected(data, at).get(key(value), set()) - {mid}),
            "名称已被使用或仍在保护期内，请换一个。")


def card(data, name):
    profile = _profile(data, name)
    mid = data.get("ids", {}).get(name)
    changed = next((r["at"] for r in reversed(profile.get("history", ())) if r["action"] != "reset"), None)
    return dict(nickname=profile.get("nickname", name),
                avatar_id=profile.get("avatar_id") or (default_avatar(mid) if mid else None),
                recent=changed is not None and now() < changed + WEEK,
                profile_revision=profile.get("profile_revision", 0))


def _locked(data, name):
    return any(e["status"] == "进行中" and (name == e["judge"] or name in e["roster"])
               for e in data["events"].values())


def _initial(nickname, op):
    return dict(nickname=nickname, profile_version=1, profile_revision=1, avatar_id=None,
                nickname_changed_at=None, history=[], last_operation=op)


def registration(data, name, nickname, mid, operation, active):
    if "ids" not in data:
        require(nickname is None, "当前版本暂不支持独立展示昵称。")
        return
    at = now()
    if active or data.get("profiles"):
        require(normalize(name) == name, "请使用规范的登录账号。")
        _available(data, name, mid, at)
    if nickname is not None:
        require(active, "暂未开放独立展示昵称。")
        nickname = normalize(nickname)
        _available(data, nickname, mid, at)
        if nickname != name:
            data.setdefault("profiles", {})[mid] = _initial(nickname, operation)


def prune(data):
    cutoff = now() - RETENTION
    for profile in data.get("profiles", {}).values():
        profile["history"] = [row for row in profile["history"] if row["at"] > cutoff]


class Profiles:
    @property
    def registration_profiles_enabled(self):
        return "profiles" in self.features

    def profile(self, who, name=None):
        from service.club import validate
        data = validate(self.store.read())
        self._check(data, who)
        if name is None:
            name = who.name
        if name != who.name and (who.name or "admin" not in self.features):
            raise PermissionError("无权查看其他成员的修改记录。")
        require(name in data["members"], "成员不存在。")
        profile = _profile(data, name)
        changed = profile.get("nickname_changed_at")
        mid = data.get("ids", {}).get(name)
        return dict(**card(data, name), locked=_locked(data, name),
                    default_avatar_id=default_avatar(mid) if mid else None,
                    next_change_at=changed + WEEK if changed is not None else 0,
                    history=[deepcopy(row) for row in profile.get("history", []) if row["at"] + RETENTION > now()])

    def edit_profile(self, who, *, revision, operation_id, nickname=None, password=None, avatar_id=None):
        from service.club import Identity
        if not isinstance(who, Identity) or not who.name:
            raise PermissionError("请先使用本人账号登录。")
        if nickname is not None:
            require("profiles" in self.features, "暂未开放修改昵称。")
            self.login(who.name, password)
        if avatar_id is not None:
            require("avatars" in self.features, "暂未开放更换头像。")
            require(avatar_id == "" or valid_avatar(avatar_id), "请选择预设头像。")
        require(nickname is not None or avatar_id is not None, "请选择要修改的资料。")
        return self._update_profile(who, who.name, revision, operation_id, nickname, avatar_id, False, "")

    def moderate_profile(self, who, name, *, revision, reason, operation_id, nickname=None, reset=False):
        from service.club import Identity
        if not isinstance(who, Identity) or who.name or "admin" not in self.features:
            raise PermissionError("仅群主管理身份可执行此操作。")
        self._owner(who.key)
        require(_reason(reason), "请填写 1–80 字的处理原因，勿包含私人信息。")
        require(type(reset) is bool and reset == (nickname is None), "请选择一项管理操作。")
        return self._update_profile(who, name, revision, operation_id, nickname, None, reset, reason)

    def _update_profile(self, who, name, revision, operation, nickname, avatar_id, reset, reason):
        require(type(revision) is int and revision >= 0 and _operation(operation), "请刷新个人资料后重试。")
        validate_name(name)
        if nickname is not None:
            nickname = normalize(nickname)

        def change(data):
            require(name in data.get("ids", {}), "当前成员或数据版本不支持此操作。")
            current = _profile(data, name)
            if current.get("last_operation") == operation and current["profile_revision"] == revision + 1:
                return True
            require(current.get("profile_revision", 0) == revision, "资料已变化，请刷新后核对。")
            require(not _locked(data, name), "有锁定中的对局，归档或解除锁定后可修改。")
            at = now()
            mid = data["ids"][name]
            updated = deepcopy(current) if current else _initial(name, operation)
            old = updated["nickname"]
            if reset or (nickname is not None and nickname != old):
                if not reset:
                    last = updated["nickname_changed_at"]
                    require(reason or last is None or at >= last + WEEK, "距离上次修改昵称不足 7 天。")
                    _available(data, nickname, mid, at)
                    updated["nickname"] = nickname
                action = "reset" if reset else "moderate" if reason else "rename"
                updated["history"].append(dict(at=at, old=old, new=updated["nickname"], action=action, reason=reason))
                updated["nickname_changed_at"] = None if reset else at
            elif avatar_id is None or (avatar_id or None) == updated["avatar_id"]:
                return False
            if avatar_id is not None:
                updated["avatar_id"] = avatar_id or None
            updated.update(profile_revision=revision + 1, last_operation=operation)
            data.setdefault("profiles", {})[mid] = updated
            return True

        try:
            return self._write(who, change)
        except ClubStoreError:
            # A dropped response after a successful Contents PUT is not a negative acknowledgement.
            # Only the identical operation on the same member and revision confirms success.
            from service.club import validate
            try:
                latest = validate(self.store.read())
                self._check(latest, who)
                current = _profile(latest, name)
                if current.get("last_operation") == operation and current["profile_revision"] == revision + 1:
                    return True
            except (ValueError, PermissionError, ClubStoreError):
                pass
            raise

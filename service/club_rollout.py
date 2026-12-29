"""Optional, non-secret deployment setting in the existing private club repository."""
import base64

from service.club_profiles import feature_set
from storage.club_store import ClubStoreError, GitHubStore, _Changed, _oid, _parse


PATH = "club-profile-features.json"
STAGES = {
    "off": "",
    "snapshots": "snapshots",
    "avatars": "snapshots,avatars",
    "full": "snapshots,avatars,profiles,admin",
}
_CHANGED = "资料功能已调整，请刷新后重新核对。"


def stage_for(features):
    return next((stage for stage, value in STAGES.items() if feature_set(value) == features), "custom")


def read_stage(store, head=None):
    """Only a regular file in the configured private store can opt in."""
    try:
        if head is None:
            _, head = store._head()
        else:
            store._check_private()
        # Contents alone can transparently follow an in-repository symlink.
        tree = _oid(store._commit(head)["tree"].get("sha"))
        status, listing = store._request("/git/trees/" + tree)
        if (status != 200 or listing.get("sha") != tree or listing.get("truncated") is not False
                or not isinstance(listing.get("tree"), list)):
            return "unavailable"
        entries = [item for item in listing["tree"] if item.get("path") == PATH]
        if not entries:
            return "off"
        if len(entries) != 1 or entries[0].get("mode") != "100644" or entries[0].get("type") != "blob":
            return "unavailable"
        blob = _oid(entries[0].get("sha"))
        status, obj = store._request("/contents/" + PATH + "?ref=" + _oid(head))
        if (status != 200 or obj.get("type") != "file" or obj.get("path") != PATH
                or "target" in obj or "submodule_git_url" in obj or obj.get("encoding") != "base64"
                or type(obj.get("size")) is not int or not 0 < obj["size"] <= 128
                or type(obj.get("content")) is not str or len(obj["content"]) > 256):
            return "unavailable"
        if obj.get("sha") != blob:
            return "unavailable"
        raw = base64.b64decode(obj["content"].replace("\n", "").replace("\r", ""), validate=True)
        if len(raw) != obj["size"]:
            return "unavailable"
        config = _parse(raw)
        if (config.keys() != {"schema", "stage"} or type(config["schema"]) is not int
                or config["schema"] != 1 or type(config["stage"]) is not str or config["stage"] not in STAGES):
            return "unavailable"
        return config["stage"]
    except (ClubStoreError, ValueError, AttributeError, TypeError):
        return "unavailable"


class RolloutStore(GitHubStore):
    """A request-local store. Recheck sensitive changes against the commit that will be updated."""

    stage = "off"
    _guard = False

    def update(self, mutate):
        def sensitive_state(data):
            # Ignore expiry of old history rows during unrelated writes.
            return (len(data["members"]),
                    {mid: p["profile_revision"] for mid, p in data.get("profiles", {}).items()})

        def checked(data):
            self._guard = False
            if "ids" not in data:
                return mutate(data)
            before = sensitive_state(data)
            locked = {eid for eid, event in data["events"].items() if event["status"] == "进行中"}
            result = mutate(data)
            self._guard = before != sensitive_state(data) or any(
                eid not in locked and event["status"] == "进行中" for eid, event in data["events"].items())
            return result

        try:
            return super().update(checked)
        finally:
            self._guard = False

    def _put(self, raw, sha):
        if not self._guard or sha is None:
            return super()._put(raw, sha)
        _, head = self._head()
        if self._content("club.json", head)[1] != sha:
            return 409
        current = read_stage(self, head)
        if current not in STAGES:
            raise ClubStoreError("暂时无法核对资料设置，新注册、锁局和资料修改已暂停，请稍后刷新重试。")
        if current != self.stage:
            raise ClubStoreError(_CHANGED)
        # A blob-only compare would miss a concurrent edit of the separate switch.
        try:
            self._publish(head, raw, {})
        except _Changed:
            return 409
        return 200

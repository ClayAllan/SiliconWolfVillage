"""Compare two private #53 downloads locally without printing their contents."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from storage.save_package import load_save_file


def differences(before, after):
    """Input must be two validated v6 snapshots, taken before any further action."""
    old, new = before["engine"], after["engine"]
    if not old.get("game_id") or not old.get("human_seat"):
        raise ValueError("Expected a human-seat save")
    groups = {
        "对局与阶段": ("game_id", "day", "phase", "winner"),
        "身份及存活状态": ("players", "published_alive", "wolves", "role_seats"),
        "技能状态": ("role_skills", "pending_wolf_night_seats", "pending_wolf_night_day"),
        "真人座位": ("human_seat",),
        "私密技能结果": ("human_private_messages",),
    }
    failed = [name for name, fields in groups.items()
              if any(old.get(field) != new.get(field) for field in fields)]
    # AgentManager.load_state restores these fields, excluding transient request context.
    memory_fields = ("system", "role", "hard_facts", "summary", "recent",
                     "public_evidence", "public_cursor", "public_seen", "decisions")
    prior = before["manager"]["agent_memory"]
    restored = after["manager"]["agent_memory"]
    if any(row.get(field) != restored[seat].get(field)
           for seat, row in prior.items() for field in memory_fields):
        failed.append("玩家记忆")
    return failed


def main(args):
    if len(args) != 2:
        print("用法：python tests/compare_v6_saves.py 原存档.json 恢复后重新保存的存档.json")
        return 2
    try:
        first, second = (load_save_file(p.name, p.parent) for p in map(Path, args))
        if first == second:
            print("两份存档完全相同，无法确认是否重新保存。请核对保存提示中的文件名。")
            return 2
        failed = differences(first, second)
    except (OSError, ValueError, RuntimeError):
        # Validation errors can include private field names or filesystem paths.
        print("无法比较。请确认两份文件均为可读取的 v6 真人存档，并保留原始文件名。")
        return 2
    if failed:
        print("存在差异：" + "、".join(failed))
        return 1
    print("两份存档的对局阶段、身份、存活状态、技能、真人座位、私密结果及玩家记忆一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

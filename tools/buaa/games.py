"""Run the actual GameEngine; persist numeric diagnostics only, never dialogue or reasoning."""

from collections import Counter
import json
import re
import time
import argparse
from campus import OUT, URL, buaa
from meter import check, clock, ledger, quota, used
from transport import install
from probe import ranking
from agent.ai_agent import AgentManager
from engine.game_engine import GameEngine
from engine import config


def game(tag, good, wolf, disable_ds_thinking):
    path = OUT / (tag + ".json")
    if path.exists():
        return json.loads(path.read_text("utf8"))["ended"]
    import psutil

    manager = AgentManager(api_key="synthetic-test-session", base_url=URL, good_model=good, wolf_model=wolf)
    engine = GameEngine(manager)
    engine.random_seed = 9612
    engine.rng.seed(engine.random_seed)
    engine.board_name = config.DEFAULT_BOARD
    engine.setup()
    it = engine.run()
    result = dict(
        disable_ds_thinking=disable_ds_thinking,
        good=good,
        wolf=wolf,
        ended=False,
        actions=[],
        phases=Counter(),
        events=Counter(),
        cpu_step_ms=0,
        rss=[],
        speech=[],
        day=0,
        stop="",
        prompt_sizes=[],
    )

    def record(**p):
        kind = p.get("response_kind")
        if p["record_type"] == "submitted":
            msgs = [m["content"] for m in p["messages"]]
            result["prompt_sizes"].append(
                [
                    kind,
                    sum(map(len, msgs)),
                    len(msgs[0]),
                    sum(len(m) for i, m in enumerate(msgs) if m and any(m in s for s in msgs[i + 1 :])),
                ]
            )
        if p["record_type"] != "completed":
            return
        attempts = p.get("attempts") or []
        result["actions"].append(
            dict(
                day=engine.day,
                phase=engine.phase,
                kind=kind,
                role=p.get("role"),
                status=p["status"],
                ms=p.get("duration_ms"),
                errors=[a.get("category") for a in attempts if a.get("category")],
                retries=max(0, len(attempts) - 1),
                reason_chars=sum(a.get("reasoning_content_length", 0) for a in attempts),
            )
        )

    manager._record_api = record
    process = psutil.Process()
    start = clock()

    def save():
        result.update(seconds=round(clock() - start, 3), day=engine.day, winner=engine.winner)
        tmp = path.with_suffix(".part")
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf8")
        tmp.replace(path)

    seen = set()
    plans = {}
    result["consistency"] = Counter()

    def evaluate_vote(row):
        counts = result["consistency"]
        for seat, target in row["votes"].items():
            if seat in plans and plans[seat] in engine.alive_seats() and target:
                counts["pairs"] += 1
                counts["aligned"] += int(plans[seat] == target)
            if target and seat not in engine.wolves:
                counts["good_votes"] += 1
                counts["wolf_targets"] += int(target in engine.wolves)
        plans.clear()

    cursor = 0
    last = start
    end_at = check()
    try:
        while True:
            t = clock()
            event = next(it)
            now = clock()
            result["cpu_step_ms"] += (now - t) * 1000
            typ = event["type"]
            result["phases"][event["phase"]] += now - last
            last = now
            if typ in ("waiting", "compress_waiting"):
                if time.time() >= end_at - 2:
                    result["stop"] = "deadline"
                    break
                time.sleep(0.04)
                continue
            result["events"][typ] += 1
            if typ == "done" and result["actions"]:
                result["actions"][-1]["elapsed_s"] = round(now - start, 3)
            if typ == "night":
                plans.clear()
            for row in engine.public_log[cursor:]:
                if row.get("kind") == "votechart" and "放逐" in row["title"]:
                    evaluate_vote(row)
                if row.get("kind") == "player":
                    s = row["text"].strip()
                    result["speech"].append(
                        dict(
                            chars=len(s),
                            repeat=s in seen,
                            seat_ref=bool(re.search(r"\d+\s*号", s)),
                            evidence=bool(re.search("票|验|查杀|金水|站边|发言|警徽|对跳|逻辑|矛盾", s)),
                            plan=bool(re.search("如果|若|建议|明天|今晚|再看|下一|归票|我投", s)),
                        )
                    )
                    picks = re.findall(r"(?:我投|我归|我出|归票|票出|今天出)\s*(1[0-2]|[1-9])\s*号", s)
                    if picks:
                        plans[row["seat"]] = int(picks[-1])
                    seen.add(s)
            cursor = len(engine.public_log)
            if typ in ("night", "announce", "end", "done", "compress_done"):
                result["rss"].append([engine.day, len(result["actions"]), process.memory_info().rss])
                save()
            if typ == "end":
                result["ended"] = bool(engine.winner)
                break
            if engine.fatal_error:
                result["stop"] = "engine_break"
                break
            if typ not in ("turn", "compress"):
                check()
                with ledger() as db:
                    remaining = quota(db) - used(db)
                if remaining < 55000:
                    result["stop"] = "budget_reserve"
                    break
    except Exception as e:
        result["stop"] = type(e).__name__
        import traceback

        print(
            "failure",
            type(e).__name__,
            [(f.name, f.lineno) for f in traceback.extract_tb(e.__traceback__)],
            flush=True,
        )
    finally:
        manager.shutdown()
        save()
    print(tag, len(result["actions"]), result["seconds"], result["winner"], result["stop"], flush=True)
    return result["ended"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--disable-ds-thinking", action="store_true", help="Explicitly disable campus DeepSeek reasoning"
    )
    parser.add_argument(
        "--start-at",
        type=int,
        choices=range(1, 5),
        default=1,
        help="Start a separate matchup after reviewing earlier results",
    )
    args = parser.parse_args()
    a, b = ranking()[:2]
    state = install("game1")
    for index, (good, wolf) in enumerate([(a, a), (b, b), (a, b), (b, a)], 1):
        if index < args.start_at:
            continue
        fast = args.disable_ds_thinking and "deepseek-v4-flash-0731" in (good, wolf)
        state["tag"] = f"game{index}" + ("-fast" if fast else "")
        buaa.disable_ds_thinking = fast
        if not game(state["tag"], good, wolf, fast):
            raise SystemExit("Game incomplete. Check the local report before continuing.")

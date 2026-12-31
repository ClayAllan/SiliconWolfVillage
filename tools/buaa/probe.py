from concurrent.futures import ThreadPoolExecutor
from statistics import median
import sys
import time
from meter import buaa, setup, send, rows


def ranking():
    result = []
    for m in buaa.MODELS:
        group = [r for r in rows() if r["tag"] == "serial" and r["model"] == m]
        good = [r["ms"] for r in group if r.get("vote")]
        if good:
            result.append((-len(good) / len(group), median(good), m))
    return [x[-1] for x in sorted(result)]


def vote(m, tag, extra=None):
    body = dict(
        model=m,
        messages=[
            dict(
                role="user",
                content='模拟狼人杀投票。2号和3号互相指认，请从两人中选一人投票。只回复一个完整 JSON 对象，例如 {"vote_target":2}。',
            )
        ],
        stream=True,
        stream_options={"include_usage": True},
        max_tokens=256,
        temperature=0.2,
    )
    body.update(extra or {})
    row, _ = send(route, key, tag, body)
    print(tag, row, flush=True)
    return row


if __name__ == "__main__":
    route, key = setup()
    for i in range(3):
        for m in buaa.MODELS:
            if sum(r["tag"] == "serial" and r.get("model") == m for r in rows()) > i:
                continue
            r = vote(m, "serial")
            if r["status"] in (429, 0) or r["status"] >= 500:
                time.sleep(8)
    print("rank", ranking(), flush=True)
    for n in (2, 4):
        for m in ranking()[:2]:
            tag = "c" + str(n)
            if any(r["tag"] == tag and r.get("model") == m for r in rows()):
                continue
            with ThreadPoolExecutor(n) as pool:
                batch = list(pool.map(lambda _: vote(m, tag), range(n)))
            if not all(r["status"] == 200 for r in batch):
                sys.exit("Lower concurrency")
            time.sleep(2)

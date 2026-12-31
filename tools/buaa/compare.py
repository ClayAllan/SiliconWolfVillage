"""Counterbalanced single-variable campus tests. No real game history is read."""

import time
from meter import buaa, rows, send, setup


def compact_case():
    notes = "；".join(
        f"{i}号狼:首夜没有公开信息，先不假定身份。明天听预言家对跳和查验，观察投票与站边是否一致，保留不同的解释。考虑先选择{target}号，避免凭空推断技能结果，白天按公开信息发言。"
        for i, target in enumerate((7, 8, 9, 7), 1)
    )
    msgs = [
        dict(role="system", content="虚构狼人杀测试，你是1号狼人，狼队是1至4号。"),
        dict(role="user", content="【狼队第1夜讨论纪要】" + notes),
        dict(
            role="user",
            content=f"【第1夜·狼人落刀·盲投】讨论结束，请暗中决定最终刀人目标。\n狼队讨论：\n{notes}\n"
            "只输出一个JSON对象，vote_target必须是7或8或9，reasoning写一句简短的选择依据。",
        ),
    ]
    return msgs


def run():
    route, key = setup()
    for name in ("compact", "thinking"):
        for i in range(3):
            for arm in ("A", "B") if i % 2 == 0 else ("B", "A"):
                tag = f"{name}-{arm}"
                if sum(r["tag"] == tag for r in rows()) > i:
                    continue
                if name == "compact":
                    msgs = compact_case()
                    body = dict(
                        model=buaa.MODELS[3],
                        messages=buaa.compact_vote(msgs) if arm == "B" else msgs,
                        temperature=0.2,
                        max_tokens=256,
                    )
                else:
                    body = dict(
                        model=buaa.MODELS[4],
                        messages=[
                            dict(
                                role="user",
                                content='模拟狼人杀投票。2号和3号互相指认，请从两人中选一人投票。只回复一个完整 JSON 对象，例如 {"vote_target":2}。',
                            )
                        ],
                        temperature=0.2,
                        max_tokens=256,
                        stream=True,
                        stream_options={"include_usage": True},
                    )
                    if arm == "B":
                        body["thinking"] = {"type": "disabled"}
                row, _ = send(route, key, tag, body, timeout=100)
                print(tag, row, flush=True)
                if row["status"] != 200:
                    return
                time.sleep(1)


if __name__ == "__main__":
    run()

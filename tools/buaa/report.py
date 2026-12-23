"""Generate compact aggregate Markdown and charts from the local numeric ledger."""

from collections import Counter
import datetime
import json
import math
from statistics import mean, median
from meter import rows, OUT, buaa, ledger, quota


def pct(n, d):
    return f"{100*n/d:.1f}%" if d else "—"


def p95(v):
    return sorted(v)[math.ceil(len(v) * 0.95) - 1] if v else 0


def sec(v):
    return f"{median(v)/1000:.2f}" if v else "—"


def table(header, data):
    return (
        ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
        + ["| " + " | ".join(str(x) for x in row) + " |" for row in data]
        + [""]
    )


def group(rs):
    ok = [r for r in rs if r.get("status") == 200]
    ms = [r["ms"] for r in ok]
    tps = [r["output"] * 1000 / r["ms"] for r in ok if r.get("output")]
    return [
        len(rs),
        pct(len(ok), len(rs)),
        sec([r["first_ms"] for r in ok if "first_ms" in r]),
        sec([r["text_ms"] for r in ok if "text_ms" in r]),
        sec(ms),
        f"{p95(ms)/1000:.2f}",
        f"{median(tps):.1f}" if tps else "—",
        sum(r.get("prompt", 0) for r in ok),
        sum(r.get("output", 0) for r in ok),
        pct(sum(bool(r.get("json")) for r in ok), len(rs)),
        pct(sum(bool(r.get("vote")) for r in ok), len(rs)),
        sum(bool(r.get("length")) for r in ok),
        sum(bool(r.get("error") == "TimeoutError") for r in rs),
        sum(r.get("status") == 429 for r in rs),
        sum(r.get("status") not in [200, 429] and r.get("error") != "TimeoutError" for r in rs),
    ]


def load(path):
    return json.loads(path.read_text("utf8"))


def game_tag(i):
    return f"game{i}-fast" if (OUT / f"game{i}-fast.json").exists() else f"game{i}"


def generate():
    all_rows = rows()
    rs = [r for r in all_rows if "status" in r]
    with ledger() as db:
        end, stop = db.execute("select * from budget").fetchone()
        cap = quota(db)
    report = [
        "# 硅基狼村 · 北航实测数据",
        "",
        "本页由 tools/buaa/report.py 从脱敏记录生成。网关的成功回执、解析和引擎采纳分别计数。未完成的对局不计胜负。",
        "",
        f'共发出 {len(all_rows)} 次推理请求，收到 {len(rs)} 次结算或错误记录。用量回执合计 {sum(r.get("tokens",0) for r in rs):,} Token，含保守预留合计 {sum(r["charged"] for r in all_rows):,} / {cap:,} Token。'
        f" 预算截止 {datetime.datetime.fromtimestamp(end):%Y-%m-%d %H:%M:%S}（本机时间）。",
        "",
        "## 1　合成投票与并发",
        "",
        "延迟单位为秒。首包取第一段非空推理或正文，正文取首段可见内容。耗时从发送到接收结束，含网络、排队、推理和传输。有效速度为回执输出 Token 除以总秒数，包含推理 Token，非纯解码速率。首包、正文、速度均取中位数。P95 使用最近秩。",
        "",
        "所有模型使用同一条中文二选一投票，温度 0.2，最多 256 个输出 Token。首轮依次串行三轮，先按合法率再按合法投票耗时中位数排序。只对前两名做并发测试。",
        "",
    ]
    header = [
        "模型 / 并发",
        "N",
        "HTTP 200",
        "首包",
        "正文",
        "P50",
        "P95",
        "Token/s",
        "输入",
        "输出",
        "JSON",
        "合法",
        "截断",
        "超时",
        "429",
        "其他错误",
    ]
    models = list(buaa.MODELS)
    data = []
    for tag in ("serial", "c2", "c4"):
        for m in models:
            g = [r for r in rs if r["tag"] == tag and r["model"] == m]
            if g:
                data.append([m + " / " + {"serial": "1", "c2": "2", "c4": "4"}[tag], *group(g)])
    report += table(header, data)
    report += [
        "JSON 按完整对象严格解析。投票还必须是指定候选中的整数。截断可与 HTTP 200 同时发生。并发组仅各跑一批，时段与负载不同，不能将差距全部归因于并发。",
        "",
    ]
    for m in models:
        r = [x["ms"] / 1000 for x in rs if x["tag"] == "serial" and x["model"] == m]
        if r:
            report.append(f"- {m}　" + " → ".join(f"{v:.2f}" for v in r) + " 秒")
    report += [
        "",
        "## 2　标准预女猎守 · 真实引擎",
        "",
        "同一随机种子 9612，12 个 AI 座位，使用 GameEngine.run() 推进，等待事件每 40 毫秒收取一次。时间包括等待与统计，不含网页观看延时。胜负只采信引擎终局事件。",
        "",
    ]
    if (OUT / "game2-fast.json").exists() and (OUT / "game2.json").exists():
        pilot = load(OUT / "game2.json")
        early = [r for r in rs if r["tag"] == "game2"]
        report += [
            f"另有一段原参数试跑，未计为完整局。运行 {pilot['seconds']:.1f} 秒，共 {len(early)} 次请求，"
            f"回执 {sum(r.get('tokens',0) for r in early):,} Token，"
            f"缺回执预留 {sum(r['charged'] for r in early if not r.get('tokens')):,} Token。"
            "因耗时过长，在本轮原预算内改用相同种子重新开局。下列含北航 DeepSeek 的重跑配置显式关闭了它的隐式思考。",
            "",
        ]
    games = []
    details = []
    names = {
        "speech": "发言或讨论",
        "guard": "守护",
        "vote": "投票或落刀",
        "check": "查验",
        "hunt": "开枪",
        "antidote": "解药",
        "poison": "毒药",
        "join_police": "上警报名",
        "withdraw": "退水",
        "order": "发言定序",
        "consolidation": "归票",
        "badge_target": "警徽处理",
        "memory_summary": "记忆摘要",
        "react_explode": "自爆判断",
        "ack": "确认",
    }
    states = {
        "engine_break": "熔断中止",
        "deadline": "到时停止",
        "budget_reserve": "额度保护",
        "RuntimeError": "检查中止",
        "TimeoutError": "超时中止",
    }
    for i in range(1, 5):
        tag = game_tag(i)
        file = OUT / (tag + ".json")
        if not file.exists():
            games.append([i, "未启动"] + ["—"] * 13)
            continue
        g = load(file)
        a = [x for x in g["actions"] if x["kind"] != "memory_summary"]
        calls = [r for r in rs if r["tag"] == tag]
        n = len(calls)
        durations = [r["ms"] / 1000 for r in calls]
        error = Counter(e for x in a for e in x["errors"])
        retry = sum(x["retries"] > 0 for x in a)
        fallback = sum(x["status"] == "fallback" for x in a)
        state = g["winner"] if g["ended"] else states.get(g["stop"], g["stop"] or "进行中")
        games.append(
            [
                i,
                state,
                g["day"],
                f"{g['seconds']/60:.2f}",
                n,
                f"{sum(r.get('tokens',0) for r in calls):,}",
                *[f"{f(durations):.2f}" if n else "—" for f in (mean, median, p95)],
                pct(error["invalid_action"], n),
                pct(error["invalid_json"], n),
                pct(fallback, len(a)),
                pct(sum(r.get("error") == "TimeoutError" for r in calls), n),
                pct(retry, len(a)),
                len(a),
            ]
        )
        details += [f"### 第 {i} 局　好人 {g['good']} · 狼人 {g['wolf']}", ""]
        failures = Counter(str(x.get("status") or x.get("error")) for x in calls if x.get("status") != 200)
        details += [
            f"**{state}**　输入 {sum(x.get('prompt',0) for x in calls):,} Token，输出 {sum(x.get('output',0) for x in calls):,} Token。"
            f"重试行动 {retry}，兜底 {fallback}，非法行动 {error['invalid_action']}，JSON 解析失败 {error['invalid_json']}。"
            + (
                "传输异常或 HTTP 错误 " + "、".join(f"{s} × {v}" for s, v in failures.items()) + "。"
                if failures
                else ""
            ),
            "",
        ]
        dayrows = []
        for day in range(1, g["day"] + 1):
            night, daytime = [g["phases"].get(f"第{day}{phase}", 0) for phase in ("夜", "天")]
            dayrows.append(
                [
                    day,
                    f"{night:.2f}",
                    f"{daytime:.2f}",
                    f"{night+daytime:.2f}",
                    sum(x["day"] == day for x in a),
                ]
            )
        details += table(["天数", "夜间秒", "白天秒", "合计秒", "行动数"], dayrows)
        kinds = []
        for k in sorted({x["kind"] for x in g["actions"]}):
            v = [x for x in g["actions"] if x["kind"] == k]
            kinds.append(
                [
                    names.get(k, k),
                    len(v),
                    sum(x["status"] == "success" for x in v),
                    f"{sum((x['ms'] or 0) for x in v)/1000:.2f}",
                    sum(x["retries"] for x in v),
                ]
            )
        details += table(["行动类型", "次数", "通过", "累计请求秒", "重试次数"], kinds)
        speeches = g["speech"]
        c = g["consistency"]
        rss = [x[2] / 2**20 for x in g["rss"]]
        p = [r["prompt"] for r in calls if "prompt" in r]
        details += [
            (
                f"引擎 next() 调用累计墙钟 {g['cpu_step_ms']/1000:.3f} 秒。进程常驻内存首样本、峰值、末样本分别为 {rss[0]:.1f}、{max(rss):.1f}、{rss[-1]:.1f} MiB。"
                if rss
                else "暂无内存样本。"
            ),
            (
                f"输入 Token 中位数 {median(p):,.0f}，最大值 {max(p):,}。共 {sum(x['kind']=='memory_summary' for x in g['actions'])} 次摘要。"
                if p
                else "暂无输入回执。"
            ),
            "",
        ]
        if speeches:
            details += [
                f"公开发言 {len(speeches)} 条，中位 {median(x['chars'] for x in speeches):.0f} 字。明确提到座位 {sum(x['seat_ref'] for x in speeches)} 条，出现票型、查验、站边等词 {sum(x['evidence'] for x in speeches)} 条，包含后续计划或投票意向词 {sum(x['plan'] for x in speeches)} 条，全文重复 {sum(x['repeat'] for x in speeches)} 条。",
                f"可配对的明确投票表态 {c.get('pairs',0)} 次，最终同票 {c.get('aligned',0)} 次。好人有效放逐投票 {c.get('good_votes',0)} 次，其中指向狼人 {c.get('wolf_targets',0)} 次。",
                "",
            ]
        roles = []
        for role in sorted(set(x["role"] for x in a if x["role"])):
            ar = [x for x in a if x["role"] == role]
            roles.append(
                [
                    role,
                    len(ar),
                    sum(x["status"] == "success" for x in ar),
                    "、".join(f"{names.get(k,k)}×{v}" for k, v in Counter(x["kind"] for x in ar).items()),
                ]
            )
        details += table(["身份", "行动", "通过", "行动分布"], roles)
    report += table(
        [
            "局",
            "胜方或状态",
            "天",
            "分钟",
            "请求",
            "Token",
            "均值秒",
            "P50",
            "P95",
            "非法",
            "JSON 失败",
            "兜底",
            "超时",
            "重试",
            "行动",
        ],
        games,
    )
    report += [
        "非法与 JSON 失败按引擎报告的 invalid_action、invalid_json 次数除以请求数，截断、空响应另计。兜底率与重试率按非摘要行动数，超时按传输请求数。阶段依据引擎 phase 归集，准备和结束另计。各类请求用时可能因并行摘要重叠。",
        "",
        "发言用关键词、全文重复和明确表态与实际投票的一致性做抽样描述。允许玩家根据新信息改票，不能将改票直接判定为逻辑错误。角色通过数衡量行动协议，不能代表技能决策最优。四局也不足以检验胜率优势。",
        "",
    ] + details
    report += ["## 3　网页与优化对照", ""]
    steps = dict(
        ready="首屏",
        selected="模型选择",
        local_503="本地注入503",
        real_recovery_usage="真实恢复与用量",
        manual="手动推进",
        skip="跳过",
        auto_pause_resume="自动、暂停和继续",
        speech_vote="发言与投票",
        save="存档",
        replay="复盘导出",
        restore="读档",
        idle_alive="静置后可用",
        incomplete="未完成",
    )
    web = [load(p) for p in sorted(OUT.glob("web*.json"))]
    for d in web:
        report += [f"网页检查记录　{' → '.join(steps.get(x,x) for x in d['checks'])}", ""]
        if d.get("samples"):
            s = d["samples"]
            report += [
                f"Chrome 首屏就绪 {d['ready_ms']/1000:.2f} 秒。观察到第 {s[-1][0]:.0f} 秒，建立 {d['sockets']} 个 WebSocket，收到 {d['ws_bytes']:,} 字节，页面错误 {d['errors']} 次。采样 DOM 节点 {min(x[2] for x in s)}–{max(x[2] for x in s)}，JS 堆峰值 {max(x[3] for x in s)/2**20:.1f} MiB。",
                "",
            ]
    for name in ("scheduler", "render"):
        f = OUT / (name + ".json")
        if not f.exists():
            continue
        d = load(f)
        if name == "scheduler":
            report += table(
                ["固定延迟秒", "原调度等待毫秒", "新调度等待毫秒"],
                [[x["delay"], x["before"], x["after"]] for x in d],
            )
        else:
            report += table(
                ["渲染方案", "观察秒", "接收字节", "接收帧", "页面错误"],
                [[x["mode"], x["seconds"], x["bytes"], x["frames"], x["errors"]] for x in d],
            )
    report += [
        "调度与渲染使用离线固定延迟，Chrome 的异常恢复先在本机注入一次 503，再发真实校园请求。下表为独立的校园 API 对照，每组按 AB、BA、AB 排列。compact 只删完全重复的狼队纪要，thinking 只为北航 DeepSeek 请求添加关闭思考字段。A 为原始，B 为实验。",
        "",
    ]
    experiments = []
    for t in ("compact-A", "compact-B", "thinking-A", "thinking-B"):
        group_rows = [r for r in rs if r["tag"] == t]
        if group_rows:
            experiments.append([t, *group(group_rows)])
    report += table(header, experiments)
    output = OUT / "实测数据.md"
    output.write_text("\n".join(report) + "\n", encoding="utf8")
    (OUT / "calls.json").write_text(json.dumps(rs, indent=1, ensure_ascii=False), encoding="utf8")
    print("summary", len(rs), sum(r.get("tokens", 0) for r in rs), games)


if __name__ == "__main__":
    generate()

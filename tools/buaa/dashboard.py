"""Build a portable, offline HTML report from numeric evidence."""

from html import escape
import json
from statistics import median
import markdown
from report import game_tag, OUT, generate, load
from campus import buaa
from meter import ledger, quota

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f4f6f5;color:#142f36;font:16px/1.75 'Microsoft YaHei',sans-serif}
main{width:min(1200px,96%);margin:auto;padding:36px 1% 100px}
header{padding:32px 36px;border-radius:16px;background:#10383c;color:white}
header p{color:#c2dcd7;margin:4px 0}h1{font-size:clamp(24px,3vw,40px);line-height:1.35;margin:12px 0}
h2{margin-top:36px;border-top:1px solid #cedbd8;padding-top:22px}h3{margin-top:30px}a{color:#007269}
section,.scroll{overflow-x:auto;background:white;border-radius:12px;border:1px solid #dfe6e4;margin:14px 0}section{padding:20px}
table{font-size:14px;white-space:nowrap;width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{padding:9px 12px;text-align:right;border-bottom:1px solid #e6ecea}td:first-child,th:first-child{text-align:left}
th{background:#deebe8;color:#173d3b}tr:hover{background:#f2f9f7}code{word-break:break-all}
.row{display:grid;grid-template-columns:215px minmax(190px,1fr) 90px;align-items:center;gap:12px;min-width:560px;font-size:14px;margin:12px 0}
.bar{background:#16877c;height:18px;border-radius:3px}.track{background:#eff4f2}
small{color:#486767}button{cursor:pointer;padding:9px 13px;border:1px solid #b2cbc6;background:white;color:#104f50;border-radius:6px;margin:3px}
button.active{background:#104f50;color:#fff}svg{max-width:100%;min-width:600px;display:block}svg text{font-size:13px;fill:#4a6466}
svg circle:hover{r:6;fill:#c17124}summary{cursor:pointer;font-weight:bold}
@media print{section,.scroll{overflow:visible;break-inside:avoid}table{font-size:8px}td,th{padding:3px}main{width:100%}button{display:none}}
"""


def render():
    generate()
    with ledger() as db:
        cap = quota(db)
    data = load(OUT / "calls.json")
    tokens = sum(x.get("tokens", 0) for x in data)
    h = [
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>北航校园版｜硅基狼村性能实测</title><style>" + STYLE + "</style><main>",
        "<header><p>SiliconWolfVillage　/　北航校园版　·　PR #96</p><h1>真实模型与对局性能实测</h1>",
        f"<p>已结算或返回错误的推理请求 {len(data)} 次　·　回执 {tokens:,} Token　·　额度上限 {cap:,} Token</p></header>",
    ]
    notes = OUT / "结论.md"

    def article(text):
        return (
            markdown.markdown(text, extensions=["tables", "fenced_code"])
            .replace("<table>", '<div class="scroll"><table>')
            .replace("</table>", "</table></div>")
        )

    if notes.exists():
        h.append(article(notes.read_text("utf-8-sig")))
    h.append('<h2>模型速度与协议表现</h2><section><div id="buttons">')
    metrics = ["总耗时中位数（秒）", "首包中位数（秒）", "合法投票率（%）", "平均消耗（Token）"]
    groups = []
    for m in buaa.MODELS:
        a = [r for r in data if r["model"] == m and r["tag"] == "serial"]
        if a:
            groups.append(
                (
                    m,
                    [
                        median(r["ms"] for r in a) / 1000,
                        median([r["first_ms"] for r in a if "first_ms" in r] or [0]) / 1000,
                        sum(bool(r.get("vote")) for r in a) / len(a) * 100,
                        sum(r.get("tokens", 0) for r in a) / len(a),
                    ],
                )
            )
    for i, k in enumerate(metrics):
        h.append(f'<button onclick="show({i})">{k}</button>')
    h.append("</div>")
    for i in range(len(metrics)):
        maximum = max([v[i] for _, v in groups] + [0.01])
        h.append('<div class="bars">')
        for name, vals in sorted(groups, key=lambda g: g[1][i], reverse=(i == 2)):
            h.append(
                f'<div class="row"><span>{escape(name)}</span><div class="track"><div class="bar" style="width:{100*vals[i]/maximum:.3f}%"></div></div><b>{vals[i]:.2f}</b></div>'
            )
        h.append("</div>")
    h.append(
        """<small>每款模型仅三次串行二选一投票。切换上方指标查看不同排序。</small></section>
    <script>function show(n){document.querySelectorAll('.bars').forEach((b,i)=>b.hidden=i!==n);document.querySelectorAll('button').forEach((b,i)=>b.classList.toggle('active',i===n))}show(0)</script>"""
    )
    for i in range(1, 5):
        calls = [r for r in data if r["tag"] == game_tag(i)]
        if not calls:
            continue
        h.append(
            f"<h2>第 {i} 局逐请求变化</h2><section><small>横轴为请求序号。悬停查看单次值。输入量缺少回执时留空。</small>"
        )
        for title, values, color in [
            ("请求总耗时（秒）", [r["ms"] / 1000 for r in calls], "#1a8279"),
            ("输入 Token", [r.get("prompt") for r in calls], "#395b99"),
        ]:
            maximum = max([1] + [v for v in values if v is not None])
            points = [
                (65 + 920 * j / max(1, len(values) - 1), 168 - 135 * (v or 0) / maximum)
                for j, v in enumerate(values)
            ]
            h.append(f'<p>{title}</p><svg viewBox="0 0 1010 205" role="img" aria-label="{title}">')
            for f in (0, 0.5, 1):
                y = 168 - 135 * f
                h.append(
                    f'<path d="M65,{y} H985" stroke="#dbe4e2"/><text x="54" y="{y+5}" text-anchor="end">{maximum*f:,.1f}</text>'
                )
            path = []
            for j, ((x, y), v) in enumerate(zip(points, values)):
                if v is not None:
                    op = "M" if j == 0 or values[j - 1] is None else "L"
                    path.append(f"{op}{x:.1f},{y:.1f}")
            h.append(f'<path stroke="{color}" stroke-width="2" fill="none" d="{" ".join(path)}"/>')
            for j, ((x, y), v) in enumerate(zip(points, values)):
                if v is None:
                    continue
                h.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.8" fill="{color}"><title>第 {j+1} 次 · {v:,.2f}</title></circle>'
                )
                if j % max(1, len(points) // 10) == 0:
                    h.append(f'<text x="{x:.1f}" y="191" text-anchor="middle">{j+1}</text>')
            h.append("</svg>")
        h.append("</section>")
    h.append(article((OUT / "实测数据.md").read_text("utf8").split("\n", 1)[1]))
    h.append("</main></html>")
    (OUT / "北航实测报告.html").write_text("\n".join(h), encoding="utf8")


if __name__ == "__main__":
    render()

"""Actual Chrome, loopback Streamlit, synthetic session and metered campus calls."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import http.client
from playwright.sync_api import sync_playwright
from campus import OUT, ROOT
from meter import clock, check
from probe import ranking

tag = "web" + str(int(time.time()))
path = OUT / (tag + ".json")
result = {"checks": [], "samples": [], "errors": 0, "ws_bytes": 0, "sockets": 0}
url = "http://127.0.0.1:18504"


def mark(step):
    result["checks"].append(step)
    path.write_text(json.dumps(result, indent=2), encoding="utf8")
    print(step, flush=True)


def wait(proc):
    for _ in range(120):
        if proc.poll() is not None:
            raise RuntimeError("Launcher failed")
        if (OUT / (tag + ".ready")).exists():
            try:
                c = http.client.HTTPConnection("127.0.0.1", 18504, timeout=1)
                c.request("GET", "/_stcore/health")
                if c.getresponse().status == 200:
                    return
            except OSError:
                pass
        time.sleep(0.5)
    raise TimeoutError()


def exercise(page, model):
    def button(s):
        return page.get_by_role("button", name=re.compile(s)).first

    def visible(text, timeout=20000):
        page.get_by_text(text, exact=False).first.wait_for(timeout=timeout)

    def expand(s):
        panel = page.locator("details").filter(has_text=s).first
        if panel.get_attribute("open") is None:
            panel.locator("summary").click()

    def settle():
        page.wait_for_timeout(850)

    def click(s):
        button(s).click()
        settle()

    def add_ws(ws):
        result["sockets"] += 1

        def receive(frame):
            result["ws_bytes"] += len(frame)

        ws.on("framereceived", receive)

    def sample():
        check()
        result["samples"].append(
            [
                round(clock() - start, 2),
                result["ws_bytes"],
                *page.evaluate(
                    "()=>[document.querySelectorAll('*').length,performance.memory.usedJSHeapSize,document.querySelectorAll('.wv-event').length]"
                ),
            ]
        )
        path.write_text(json.dumps(result, indent=2), encoding="utf8")

    page.on("websocket", add_ws)
    page.on("pageerror", lambda _: result.update(errors=result["errors"] + 1))
    page.set_default_timeout(18000)
    start = clock()
    assert page.goto(url).status == 200
    button("查看示例").wait_for()
    result["ready_ms"] = round((clock() - start) * 1000)
    result["paint"] = page.evaluate(
        "()=>performance.getEntriesByType('paint').map(x=>[x.name,x.startTime])"
    )
    mark("ready")
    page.get_by_test_id("stExpandSidebarButton").click()
    key = page.get_by_label("北航 API Key", exact=True)
    key.fill("synthetic-test-session")
    key.press("Enter")
    settle()
    expand("模型与高级设置")
    for name in ["好人阵营模型", "狼人阵营模型"]:
        page.get_by_role("combobox", name=re.compile(name)).click()
        page.get_by_role("option", name=model, exact=True).click()
        settle()
    mark("selected")
    click("测试连接")
    visible("短协议验证失败")
    mark("local_503")
    t = clock()
    click("测试连接")
    visible("短协议验证通过", 75000)
    visible("该次诊断用量")
    result["diagnose_ms"] = round((clock() - t) * 1000)
    mark("real_recovery_usage")
    click("开始新游戏")
    visible("手动推进")
    click("单步")
    visible("游戏开始")
    click("单步")
    visible("第1夜")
    mark("manual")
    for _ in range(5):
        if button("跳过当前玩家").is_enabled():
            break
        click("单步")
    click("跳过当前玩家")
    click("单步")
    mark("skip")
    page.get_by_text("🔁 自动推演", exact=True).click()
    visible("自动推进")
    settle()
    click("⏸️ 暂停")
    visible("已暂停")
    click("▶️ 继续")
    visible("自动推进")
    mark("auto_pause_resume")
    until = clock() + 300
    while clock() < until:
        sample()
        events = (OUT / (tag + "-events.jsonl")).read_text("utf8")
        if '["vote", "success"' in events and '["speech", "success"' in events:
            mark("speech_vote")
            break
        if button("▶️ 继续").is_visible():
            break
        page.wait_for_timeout(4000)
    if button("⏸️ 暂停").is_visible():
        click("⏸️ 暂停")
    visible("已暂停")
    expand("存档 / 读档")
    for _ in range(45):
        if button("保存当前进度").is_enabled():
            break
        page.wait_for_timeout(1800)
        click("单步")
    click("保存当前进度")
    visible("已存档：")
    mark("save")
    expand("复盘与导出")
    with page.expect_download() as download:
        button("导出本局复盘").click()
    result["replay_bytes"] = download.value.path().stat().st_size
    assert result["replay_bytes"] > 0
    download.value.delete()
    mark("replay")
    expand("存档 / 读档")
    click("读取存档")
    visible("已读档，将从第2夜继续")
    mark("restore")
    for _ in range(24):
        sample()
        page.wait_for_timeout(5000)
    visible("已读档，将从第2夜继续")
    mark("idle_alive")


def main():
    model = ranking()[0]
    result["model"] = model
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(map(str, [here / "browser_hook", here])),
            "SWV_BROWSER_METER": "yes",
            "SWV_WEB_TAG": tag,
            "TMP": tmp,
            "TEMP": tmp,
        }
        proc = subprocess.Popen(
            [sys.executable, "buaa_play.py", "--port", "18504"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait(proc)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    channel="chrome", args=["--disable-background-networking", "--no-proxy-server"]
                )
                page = browser.new_page(viewport={"width": 1500, "height": 1000})
                page.route(
                    "**/*", lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort()
                )
                try:
                    exercise(page, model)
                except Exception as e:
                    import traceback

                    result["failed_at"] = [
                        type(e).__name__,
                        [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename == __file__],
                    ]
                    result["controls"] = page.get_by_role("button").evaluate_all(
                        "els=>els.map(e=>e.innerText.slice(0,25)).filter(t=>/存档|单步|跳过|暂停|继续|测试连接|复盘/.test(t))"
                    )
                    mark("incomplete")
                    print(result["failed_at"], result["controls"])
                    raise SystemExit(1)
                finally:
                    browser.close()
        finally:
            proc.terminate()
            proc.wait(15)


if __name__ == "__main__":
    main()

"""Paired real-browser replay of a fixed slow response; no gateway or credentials."""

import json
import os
import subprocess
import sys
import tempfile
import time
import http.client
from campus import OUT, ROOT, sdk_httpx
from playwright.sync_api import sync_playwright

DELAY = 28
URL = "http://127.0.0.1:18505"


def server(mode):
    httpx = sdk_httpx()
    import buaa_play
    import service.live_feed as feed
    from agent import buaa
    from engine.game_engine import GameEngine

    original = feed.schedule_page_refresh
    if mode == "before":
        feed.schedule_page_refresh = lambda st, enabled, interval, **kw: original(st, enabled, interval)

    def reply(request):
        time.sleep(DELAY)
        return httpx.Response(403, json={"error": {"message": "offline synthetic stop"}})

    buaa.client_options = lambda *a: {
        "http_client": httpx.Client(transport=httpx.MockTransport(reply), trust_env=False)
    }
    init = GameEngine.__init__

    def fixed(self, manager):
        init(self, manager)
        self.rng.seed(9612)

    GameEngine.__init__ = fixed
    if mode == "before":
        from agent.ai_agent import AgentManager

        AgentManager.when_ready = None
    buaa_play.launch(18505)


def run(browser, mode):
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "TEMP": tmp, "TMP": tmp}
        proc = subprocess.Popen(
            [sys.executable, __file__, mode],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        page = browser.new_page(viewport={"width": 1500, "height": 1000})
        page.set_default_timeout(30000)
        meter = dict(mode=mode, bytes=0, frames=0, errors=0)

        def ws(sock):
            def receive(frame):
                meter["bytes"] += len(frame)
                meter["frames"] += 1

            sock.on("framereceived", receive)

        page.on("websocket", ws)
        page.on("pageerror", lambda e: meter.update(errors=meter["errors"] + 1))
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(URL + "/") else r.abort())
        try:
            for _ in range(80):
                assert proc.poll() is None
                try:
                    c = http.client.HTTPConnection("127.0.0.1", 18505, timeout=1)
                    c.request("GET", "/_stcore/health")
                    if c.getresponse().status == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.3)
            page.goto(URL)
            page.get_by_role("button", name="查看示例 · 零 API").wait_for()
            page.get_by_test_id("stExpandSidebarButton").click()
            key = page.get_by_label("北航 API Key", exact=True)
            key.fill("synthetic-offline")
            key.press("Enter")
            page.wait_for_timeout(700)
            page.get_by_text("🔁 自动推演", exact=True).click()
            page.wait_for_timeout(700)
            page.get_by_role("button", name="🎬 开始新游戏").click()
            page.get_by_text("正在等待模型响应 ·", exact=False).first.wait_for()
            page.wait_for_timeout(2000)
            meter.update(bytes=0, frames=0)
            t = time.perf_counter()
            page.wait_for_timeout(18000)
            saved = dict(meter, seconds=round(time.perf_counter() - t, 3))
            page.get_by_text("API 已暂停", exact=False).first.wait_for(timeout=25000)
            saved["paused_after_s"] = round(time.perf_counter() - t, 3)
            return saved
        finally:
            page.close()
            proc.terminate()
            proc.wait(10)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        server(sys.argv[1])
    else:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome", args=["--disable-background-networking", "--no-proxy-server"]
            )
            results = []
            for mode in ("before", "after", "after", "before"):
                results.append(run(browser, mode))
                print(results[-1], flush=True)
                (OUT / "render.json").write_text(json.dumps(results, indent=2), "utf8")
            browser.close()

"""Offline real-browser regression. The human seat is operated via the form, never by an AI."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import http.client
from playwright.sync_api import sync_playwright, expect
from campus import OUT, ROOT

URL = "http://127.0.0.1:18506"


def serve():
    import buaa_play
    from engine.game_engine import GameEngine
    from agent.ai_agent import AgentManager
    import service.game_service as service
    from unittest.mock import patch

    init = GameEngine.__init__

    def fixed(self, m):
        init(self, m)
        self.rng.seed(1)

    def offline(self, request_id, seat, kind, *args):
        assert seat != 1
        return self._normalize(
            dict(
                speech="本轮先听大家的判断。",
                vote_target=0,
                join_police=False,
                use_antidote=False,
                withdraw=False,
            )
        )

    GameEngine.__init__ = fixed
    service.rerun_delay = lambda *args: 0.06
    with patch("agent.ai_agent.OpenAI") as client, patch.object(AgentManager, "_execute_response", offline):
        client.return_value.chat.completions.create.side_effect = AssertionError("Offline")
        buaa_play.launch(18506)
        client.return_value.chat.completions.create.assert_not_called()


def play(page):
    page.set_default_timeout(30000)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(URL + "/") else r.abort())
    page.goto(URL)
    page.get_by_role("button", name="查看示例 · 零 API").wait_for()
    page.get_by_test_id("stExpandSidebarButton").click()
    key = page.get_by_label("北航 API Key", exact=True)
    key.fill("offline-synthetic")
    key.press("Enter")
    page.wait_for_timeout(700)
    page.get_by_text("🎮 真人入座模式", exact=False).first.click()
    page.wait_for_timeout(800)
    page.get_by_text("🔁 自动推演", exact=True).click()
    page.wait_for_timeout(800)
    page.get_by_role("button", name="🎬 开始新游戏").click()
    submit = page.get_by_role("button", name="提交行动", exact=True)
    page.get_by_text("确认上警", exact=True).wait_for()
    submit.click()
    print("joined form submitted", flush=True)
    speech = page.get_by_label("你的发言", exact=True)
    speech.fill("先核对票型和发言，今天我投二号。")
    submit.click()
    print("speech submitted", flush=True)
    target = page.get_by_role("combobox", name=re.compile("投票目标"))
    target.click()
    page.get_by_role("option", name="2 号", exact=True).click()
    submit.click()
    expect(target).to_have_count(0, timeout=15000)
    page.get_by_text("放逐投票票型", exact=False).first.wait_for()
    print("vote submitted and chart shown", flush=True)
    (OUT / "human.json").write_text(
        json.dumps(dict(offline=True, speech=True, vote=True, chart=True)), "utf8"
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        serve()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.Popen(
                [sys.executable, __file__, "server"],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env={**os.environ, "TMP": tmp, "TEMP": tmp},
            )
            try:
                for _ in range(100):
                    assert proc.poll() is None
                    try:
                        c = http.client.HTTPConnection("127.0.0.1", 18506, timeout=1)
                        c.request("GET", "/_stcore/health")
                        if c.getresponse().status == 200:
                            break
                    except OSError:
                        pass
                    time.sleep(0.3)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(
                        channel="chrome", args=["--disable-background-networking", "--no-proxy-server"]
                    )
                    page = browser.new_page(viewport={"width": 1500, "height": 1000})
                    try:
                        play(page)
                    finally:
                        browser.close()
            finally:
                proc.terminate()
                proc.wait(15)

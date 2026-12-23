"""Run with Playwright Chromium installed. Uses only temp archives and loopback."""
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def button(page, text):
    return page.get_by_role("button", name=text, exact=True)


def see(page, text, timeout=14000):
    expect(page.get_by_text(text, exact=False).first).to_be_visible(timeout=timeout)


def exercise(browsers, url):
    def new(index):
        page = browsers[index].new_page()
        page.set_default_timeout(10000)
        page.goto(url)
        see(page, "创建本机房间")
        return page

    host = new(0)
    button(host, "创建本机房间").click()
    see(host, "房主管理密钥")
    expect(host.get_by_test_id("stCode")).to_have_count(2)
    room, owner = host.get_by_test_id("stCode").all_inner_texts()
    secrets = [owner]

    def invite(label, hint):
        button(host, label).click()
        see(host, hint)
        secret = host.get_by_test_id("stCode").nth(1).inner_text()
        assert secret not in secrets
        secrets.append(secret)
        button(host, "已保存，隐藏密钥").click()
        expect(host.get_by_test_id("stCode")).to_have_count(1)
        return secret

    def join(secret, mode="玩家", replace=False):
        page = new(3 if mode == "公开观战" else 2 if secret == two else 1)
        page.get_by_role("tab", name="凭邀请加入").click()
        if mode != "玩家":
            page.get_by_text(mode, exact=True).click()
        page.get_by_label("房间编号").fill(room)
        page.get_by_label("邀请或管理密钥").fill(secret)
        if replace:
            page.get_by_text("替换我的旧玩家会话", exact=False).click()
        button(page, "进入房间").click()
        see(page, "公开回放" if mode == "公开观战" else "离开席位")
        return page

    one = invite("邀请 1 号", "1 号玩家邀请")
    two = invite("邀请 2 号", "2 号玩家邀请")
    public = invite("邀请公开观战", "公开观战邀请")
    a, b, watcher = join(one), join(two), join(public, "公开观战")
    see(a, "已入座 · 1 号")
    see(b, "已入座 · 2 号")
    button(host, "开始对局").click()
    see(a, "轮到你行动")
    see(a, "1 号 · 守卫")
    see(b, "2 号 · 狼人")
    for page in [host, b, watcher]:
        expect(button(page, "提交行动")).to_have_count(0)
        assert "守卫行动已记录" not in page.locator("body").inner_text()
    button(host, "暂停对局").click()
    see(a, "已暂停")
    expect(button(a, "提交行动")).to_have_count(0)
    button(host, "继续对局").click()
    see(a, "轮到你行动")
    a.close()
    see(host, "等待离线玩家重连", 24000)
    a = join(one, replace=True)
    see(a, "轮到你行动")
    expect(host.get_by_text("已入座", exact=False)).to_have_count(2, timeout=12000)
    button(host, "撤销 1 号").click()
    expect(button(host, "邀请 1 号")).to_be_visible()
    see(a, "会话已失效")
    expect(button(a, "提交行动")).to_have_count(0)
    assert "守卫行动" not in a.locator("body").inner_text()
    a.close()
    a = join(invite("邀请 1 号", "1 号玩家邀请"))
    see(a, "轮到你行动")
    a.get_by_role("combobox", name="守护目标").click()
    a.get_by_role("option", name="5 号", exact=True).click()
    button(a, "提交行动").click()
    see(a, "守卫行动已记录")
    see(b, "轮到你行动")
    b.get_by_label("你的发言").fill("offline-team-only")
    button(b, "提交行动").click()
    see(b, "offline-team-only")
    for page in (a, watcher, host):
        assert "offline-team-only" not in page.locator("body").inner_text()
    print("PASS isolation, pause, disconnect, replacement, revoke, guard and wolf discussion", flush=True)
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        if host.get_by_text("对局已结束", exact=False).count():
            break
        for page in (a, b):
            if button(page, "提交行动").is_visible():
                if page.get_by_label("你的发言").is_visible():
                    page.get_by_label("你的发言").fill("根据公开信息谨慎投票。")
                button(page, "提交行动").click()
                page.wait_for_timeout(500)
        host.wait_for_timeout(300)
    see(host, "对局已结束")
    for page in (a, b, watcher):
        see(page, "公开回放")
        expect(button(page, "提交行动")).to_have_count(0)
        assert not any(secret in page.url or secret in page.locator("body").inner_text() for secret in secrets)
    watcher.get_by_text("定位到历史事件").click()
    see(watcher, "公开事件序号")
    assert "offline-team-only" not in watcher.locator("body").inner_text()
    assert "守卫行动已记录" not in watcher.locator("body").inner_text()
    print("PASS actual game end, public replay and credential isolation", flush=True)
    return [room, *secrets]


def main():
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        url = f"http://127.0.0.1:{port}"
        script = "from local_play import launch; launch(%d, root=%r, seed=4, heartbeat=12)" % (port, folder)
        process = subprocess.Popen([sys.executable, "-c", script], cwd=ROOT)
        try:
            for _ in range(100):
                try:
                    with urllib.request.urlopen(url + "/_stcore/health", timeout=1):
                        break
                except OSError:
                    time.sleep(0.2)
            with sync_playwright() as pw:
                browsers = [pw.chromium.launch() for _ in range(4)]
                try:
                    secrets = exercise(browsers, url)
                finally:
                    for browser in browsers:
                        browser.close()
            for path in Path(folder).rglob("*"):
                if path.is_file():
                    data = path.read_bytes()
                    assert not any(secret.encode() in data for secret in secrets)
            print("PASS no credentials in archive")
        finally:
            process.terminate()
            process.wait(timeout=20)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Playwright assertions may contain the credential-bearing DOM.
        import traceback
        line = next((frame.lineno for frame in reversed(traceback.extract_tb(exc.__traceback__))
                     if Path(frame.filename).resolve() == Path(__file__).resolve()), 0)
        raise SystemExit(f"FAIL {type(exc).__name__} at browser script line {line}") from None

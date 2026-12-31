"""Run with Playwright and four independent browsers. Uses only temp archives and loopback."""
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
UI_TIMEOUT = 30_000


def browser_channels():
    raw = os.environ.get("SWV_BROWSER_CHANNELS", "").strip()
    names = [name.strip() for name in raw.split(",")] if raw else ["chromium"] * 4
    if len(names) != 4 or any(name not in {"chromium", "chrome", "msedge"} for name in names):
        raise ValueError("Expected four supported browser channels")
    return [None if name == "chromium" else name for name in names]


def wait_for_server(process, port):
    # Direct loopback socket, independent of the OS and environment proxy settings.
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Local server exited")
        connection = HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            connection.request("GET", "/_stcore/health")
            if connection.getresponse().status == 200:
                return
        except (OSError, HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(0.2)
    raise TimeoutError("Local server did not become healthy")


def button(page, text):
    return page.get_by_role("button", name=text, exact=True)


def idle_app(page):
    return page.locator('[data-testid="stApp"][data-test-script-state="notRunning"]')


def host_button(host, text):
    # Keep the idle and freshness constraints live through Playwright's click retries.
    current = idle_app(host).locator('button:not([data-stale="true"] *)')
    return button(host, text).and_(current)


def see(page, text):
    from playwright.sync_api import expect

    expect(page.get_by_text(text, exact=False).first).to_be_visible(timeout=UI_TIMEOUT)


def check_page(page):
    # Streamlit can briefly flag a missing submit while it replaces a form.
    # Only that diagnostic may settle. A persistent one must still fail.
    errors = page.locator('[data-testid="stException"], [data-testid="stAlertContentError"]')
    if errors.filter(has_not_text="Missing Submit Button").count():
        raise AssertionError("Application error during local play")
    errors.filter(has_text="Missing Submit Button").wait_for(state="detached", timeout=UI_TIMEOUT)


def wait_for_fragment(idle):
    # An idle DOM can be just about to rerun. Observe the next completed render
    # before filling, so a click is not dispatched during widget registration.
    settled = idle.evaluate("""(app, limit) => new Promise(resolve => {
        const finish = ok => {
            observer.disconnect();
            clearTimeout(timer);
            resolve(ok);
        };
        const observer = new MutationObserver(() => {
            if (app.dataset.testScriptState === "notRunning") finish(true);
        });
        const timer = setTimeout(() => finish(false), limit);
        observer.observe(app, {attributes: true, attributeFilter: ["data-test-script-state"]});
    })""", UI_TIMEOUT)
    if not settled:
        raise TimeoutError("No completed fragment refresh")


def click_host_control(host, label):
    # Host commands depend on the latest room revision. The control can still
    # look enabled immediately after another browser changes a seat.
    wait_for_fragment(idle_app(host))
    check_page(host)
    host_button(host, label).click()


def submit_action(page, retired, timeout_error, *, guard=False, discussion=False):
    # A fragment can expose its next submit button before the form finishes rendering.
    idle = idle_app(page)
    idle.wait_for(state="attached")
    check_page(page)
    controls = page.locator('[class*="st-key-send_"]')
    if guard or discussion:
        controls.wait_for(state="visible")
    keys = controls.evaluate_all("""nodes => nodes.map(node =>
        [...node.classList].find(name => name.startsWith('st-key-send_')))""")
    if not keys:
        if guard or discussion:
            raise AssertionError("Expected an action")
        return
    if len(keys) != 1 or not re.fullmatch(r"st-key-send_[a-zA-Z0-9_-]+", keys[0] or ""):
        raise AssertionError("Ambiguous action")
    key = keys[0]
    if key in retired:
        raise AssertionError("Previous action returned")
    # Keep both the inputs and the click scoped to this turn across fragment reruns.
    control = page.locator(f'[class~="{key}"]')
    wait_for_fragment(idle)
    check_page(page)
    if not control.count():
        if guard or discussion:
            raise AssertionError("Required action disappeared before submission")
        retired.add(key)
        return
    form = page.get_by_test_id("stForm").filter(has=control)
    speech = form.get_by_label("你的发言")
    if guard:
        form.get_by_role("combobox", name="守护目标").click()
        page.get_by_role("option", name="5 号", exact=True).click()
    elif discussion or speech.is_visible():
        speech.fill("offline-team-only" if discussion else "根据公开信息谨慎投票。")
    try:
        ready = idle.locator(f'[class~="{key}"]:not([data-stale="true"])')
        button(ready, "提交行动").click(timeout=UI_TIMEOUT)
    except timeout_error:
        # A refresh can retire the exact button before Playwright dispatches the click.
        if control.count():
            raise
    control.wait_for(state="detached", timeout=UI_TIMEOUT)
    check_page(page)
    retired.add(key)


def exercise(browsers, url, *, remote_key=None, long_recovery=False):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout, expect

    retired = set()

    remote = remote_key is not None
    site = "https://siliconwolfvillage.streamlit.app/?play=remote"

    def mobile_layout(page):
        if remote and page.viewport_size["width"] == 390:
            assert page.evaluate("""() => window.innerWidth === 390 &&
                document.documentElement.scrollWidth <= 390 &&
                [...document.querySelectorAll('button, textarea, input')].every(el =>
                    !el.offsetWidth || el.getBoundingClientRect().right <= 391)""")

    def new(index, link=None):
        options = {}
        if remote and index in (1, 3):
            options = dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        page = browsers[index].new_page(**options)
        page.set_default_timeout(UI_TIMEOUT)
        page.goto(link or url)
        see(page, "凭邀请加入" if link else "创建远程房间" if remote else "创建本机房间")
        mobile_layout(page)
        return page

    host = new(0)
    if remote:
        host.get_by_label("开房密钥", exact=True).fill(remote_key)
    host_button(host, "创建远程房间" if remote else "创建本机房间").click()
    see(host, "房主管理密钥")
    expect(host.get_by_test_id("stCode")).to_have_count(2, timeout=UI_TIMEOUT)
    room, owner = host.get_by_test_id("stCode").all_inner_texts()
    secrets = [owner]
    link = None
    if remote:
        assert re.fullmatch(re.escape(site) + r"&table=[a-zA-Z0-9_-]{16}", room)
        assert remote_key not in host.locator("body").inner_text()
        secrets.append(remote_key)
        link = url + room[len(site):]

    def invite(label, hint):
        click_host_control(host, label)
        see(host, hint)
        secret = host.get_by_test_id("stCode").nth(1).inner_text()
        assert secret not in secrets
        secrets.append(secret)
        host_button(host, "已保存，隐藏密钥").click()
        expect(host.get_by_test_id("stCode")).to_have_count(1, timeout=UI_TIMEOUT)
        return secret

    def join(secret, mode="玩家", replace=False):
        page = new(0 if mode == "房主" else 3 if mode == "公开观战" else 2 if secret == two else 1, link)
        if not remote:
            page.get_by_role("tab", name="凭邀请加入").click()
            page.get_by_label("房间编号").fill(room)
        if mode != "玩家":
            page.get_by_text(mode, exact=True).click()
        page.get_by_label("邀请或管理密钥").fill(secret)
        if replace:
            page.get_by_text("替换我的旧玩家会话", exact=False).click()
        button(page, "进入房间").click()
        see(page, {"公开观战": "公开回放", "房主": "真人席位", "玩家": "离开席位"}[mode])
        mobile_layout(page)
        return page

    one = invite("邀请 1 号", "1 号玩家邀请")
    two = invite("邀请 2 号", "2 号玩家邀请")
    public = invite("邀请公开观战", "公开观战邀请")
    if remote:
        stranger = new(3, link)
        assert not button(stranger, "提交行动").count()
        assert not stranger.get_by_text("公开回放", exact=True).count()
        stranger.get_by_label("邀请或管理密钥").fill(public)
        button(stranger, "进入房间").click()
        see(stranger, "邀请无效")
        stranger.close()
        host.close()
        host = join(owner, "房主")
        assert host.get_by_test_id("stCode").inner_text() == room
    if remote and long_recovery:
        # One reusable invitation, more distinct sessions than the concurrent limit.
        for _ in range(33):
            viewer = join(public, "公开观战")
            button(viewer, "退出页面").click()
            see(viewer, "你已退出")
            expect(viewer.get_by_label("邀请或管理密钥")).to_have_value("")
            viewer.close()
        print("PASS 33 explicit observer exits using the same invitation", flush=True)
    a, b, watcher = join(one), join(two), join(public, "公开观战")
    see(a, "已入座 · 1 号")
    see(b, "已入座 · 2 号")
    click_host_control(host, "开始对局")
    see(a, "轮到你行动")
    for page in (a, b):
        expect(page.locator(".wv-identity-back")).to_be_visible(timeout=UI_TIMEOUT)
        page.get_by_text("查看身份牌", exact=True).click()
        expect(page.locator(".wv-identity-face")).to_be_visible(timeout=UI_TIMEOUT)
    see(a, "1 号 · 守卫")
    see(b, "2 号 · 狼人")
    for page in [host, b, watcher]:
        expect(button(page, "提交行动")).to_have_count(0, timeout=UI_TIMEOUT)
        assert "守卫行动已记录" not in page.locator("body").inner_text()
    if remote and long_recovery:
        # Keep the real heartbeat. Two outages in the same turn cross the default
        # five-minute action deadline before the host heartbeat expires.
        a.close()
        host.wait_for_timeout(194_000)
        see(host, "等待离线玩家重连")
        a = join(one, replace=True)
        see(a, "轮到你行动")
        print("PASS player reconnect after heartbeat expiry", flush=True)
        host.close()
        b.wait_for_timeout(194_000)
        see(a, "已暂停")
        host = join(owner, "房主")
        see(host, "等待行动超时")
        click_host_control(host, "继续对局")
        see(a, "轮到你行动")
        print("PASS host reconnect and resume after action timeout", flush=True)
    click_host_control(host, "暂停对局")
    see(a, "已暂停")
    expect(button(a, "提交行动")).to_have_count(0, timeout=UI_TIMEOUT)
    click_host_control(host, "继续对局")
    see(a, "轮到你行动")
    mobile_layout(a)
    a.close()
    if not remote:
        see(host, "等待离线玩家重连")
    # Both sessions can look seated throughout a quick replacement. Wait for
    # the host's revision-specific revoke control to change before acting.
    revoke = host_button(host, "撤销 1 号")
    old = revoke.evaluate("""button => [...button.closest('[class*="st-key-revoke_1_"]').classList]
        .find(key => /^st-key-revoke_1_[0-9]+$/.test(key))""")
    assert old and re.fullmatch(r"st-key-revoke_1_[0-9]+", old)
    a = join(one, replace=True)
    host.locator(f'[class~="{old}"]').wait_for(state="detached", timeout=UI_TIMEOUT)
    see(a, "轮到你行动")
    expect(idle_app(host).get_by_text("已入座", exact=False)).to_have_count(2, timeout=UI_TIMEOUT)
    click_host_control(host, "撤销 1 号")
    expect(host_button(host, "邀请 1 号")).to_be_visible(timeout=UI_TIMEOUT)
    see(a, "会话已失效")
    expect(button(a, "提交行动")).to_have_count(0, timeout=UI_TIMEOUT)
    assert "守卫行动" not in a.locator("body").inner_text()
    a.close()
    a = join(invite("邀请 1 号", "1 号玩家邀请"))
    see(a, "轮到你行动")
    submit_action(a, retired, PlaywrightTimeout, guard=True)
    see(a, "守卫行动已记录：守护5号")
    see(b, "轮到你行动")
    submit_action(b, retired, PlaywrightTimeout, discussion=True)
    see(b, "offline-team-only")
    for page in (a, watcher, host):
        assert "offline-team-only" not in page.locator("body").inner_text()
    print("PASS isolation, pause, disconnect, replacement, revoke, guard and wolf discussion", flush=True)
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        check_page(host)
        check_page(watcher)
        if host.get_by_text("对局已结束", exact=False).count():
            break
        for page in (a, b):
            submit_action(page, retired, PlaywrightTimeout)
        host.wait_for_timeout(300)
    else:
        raise TimeoutError("Game did not finish")
    see(host, "对局已结束")
    for page in (a, b, watcher):
        check_page(page)
        see(page, "公开回放")
        expect(button(page, "提交行动")).to_have_count(0, timeout=UI_TIMEOUT)
        assert not any(secret in page.url or secret in page.locator("body").inner_text() for secret in secrets)
    watcher.get_by_text("定位到历史事件").click()
    see(watcher, "公开事件序号")
    assert "offline-team-only" not in watcher.locator("body").inner_text()
    assert "守卫行动已记录" not in watcher.locator("body").inner_text()
    print("PASS actual game end, public replay and credential isolation", flush=True)
    if remote:
        mobile_layout(watcher)
        mobile_layout(a)
        host.get_by_text("确认结束并关闭本房间", exact=True).click()
        click_host_control(host, "关闭房间")
        see(host, "房间已关闭")
        for page in (a, b, watcher):
            see(page, "会话已失效")
            expect(button(page, "提交行动")).to_have_count(0, timeout=UI_TIMEOUT)
            assert "offline-team-only" not in page.locator("body").inner_text()
        print("PASS 390px touch, host reconnect, independent invitations and immediate close", flush=True)
    return [room, *secrets]


def main():
    from playwright.sync_api import sync_playwright

    channels = browser_channels()
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        url = f"http://127.0.0.1:{port}"
        script = "from local_play import launch; launch(%d, root=%r, seed=4, heartbeat=12)" % (port, folder)
        process = subprocess.Popen([sys.executable, "-c", script], cwd=ROOT,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_for_server(process, port)
            with sync_playwright() as pw:
                browsers = []
                try:
                    for channel in channels:
                        browsers.append(pw.chromium.launch(channel=channel))
                    secrets = exercise(browsers, url)
                finally:
                    for browser in browsers:
                        browser.close()
            assert any(Path(folder).rglob("manifest.json"))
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
                     if frame.name != "see" and Path(frame.filename).resolve() == Path(__file__).resolve()), 0)
        raise SystemExit(f"FAIL {type(exc).__name__} at browser script line {line}") from None

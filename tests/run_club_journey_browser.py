"""Two overlapping V2 gatherings on loopback, four independent Chromium sessions each."""
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from run_club_table_browser import reveal
from run_local_browser import ROOT, button, wait_for_server


def check_layout(page, control):
    expect(control).to_be_visible()
    control.scroll_into_view_if_needed()
    assert page.locator('[data-testid="stMain"]').evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    assert control.evaluate("""el => {
        const r = el.getBoundingClientRect();
        const hit = el.getRootNode().elementFromPoint(r.left + r.width/2, r.top + r.height/2);
        return r.width >= 32 && r.height >= 32 && r.left >= 0 && r.right <= innerWidth && el.contains(hit);
    }"""), control


def exercise(browser, base, size):
    errors = []
    wire = {}
    labels = "秋叶" if size == 8 else "松风"
    first, second = labels + "01", labels + "02"
    face1, face2 = "1 号 · 狼人", "2 号 · " + ("猎人" if size == 8 else "守卫")
    markers = {m: m.encode("utf8") for m in ('"preflight":', face1, face2)}
    helper = browser.new_page()

    def step(name):
        helper.goto(f"{base}?fixture={name}&size={size}", wait_until="domcontentloaded")
        if name == "link":
            code = helper.locator("code").filter(has_text=re.compile("[a-f0-9]{24}")).inner_text(timeout=45000).strip()
            assert re.fullmatch("[a-f0-9]{24}", code)
            return base + "?play=club&event=" + code
        helper.get_by_text("fixture-" + name, exact=True).wait_for()

    link = step("link")

    def login(page, member):
        # A fresh session must not have a target, roster, hand or implicit seat.
        expect(page.locator(".c-welcome")).to_be_visible(timeout=16000)
        expect(page.locator(".c-meet,.village,.c-personal")).to_have_count(0)
        expect(page.get_by_text(first, exact=False)).to_have_count(0)
        page.get_by_label("登录账号", exact=True).fill(f"fixture{size}_{member}")
        page.get_by_label("密码", exact=True).fill("syntheticOnly")
        button(page, "成员登录").click()
        expect(page.locator(".c-meet")).to_contain_text(f"同城模拟{size}人桌")
        expect(page.locator(".village")).to_have_count(0)

    def visit(member, width, height, theme):
        page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme,
                                has_touch=True, is_mobile=True)
        page.set_default_timeout(25000)
        wire[page] = set()

        def observe(frame):
            payload = frame.encode("utf8") if isinstance(frame, str) else frame
            # Observe keys in the JSON projection, not JS identifiers in the
            # shared component bundle. Never log or retain complete wire frames.
            wire[page].update(m for m, data in markers.items() if data in payload)

        page.on("websocket", lambda ws: ws.on("framereceived", observe))
        page.on("pageerror", lambda err: errors.append(type(err).__name__))
        page.goto(link, wait_until="domcontentloaded")
        login(page, member)
        return page

    def lock():
        button(host, "核对到场").click()
        button(host, f"确认到场并锁定名单 · {size}/{size}").click()
        expect(panel).to_be_visible(timeout=16000)

    def enter(page):
        expect(page.locator(".c-meet")).to_contain_text("名单已锁定")
        button(page, "进入电子牌桌").click()
        expect(page.locator(".ct-phase")).to_be_visible(timeout=15000)

    host = visit(0, 390, 844, "dark")
    panel = host.locator(".host-preflight")
    summary = panel.locator("summary")

    # The distributed link must target this gathering, even with another
    # selectable event and when copied again at the start of game two.
    def check_share():
        host.get_by_text("分享本局到群里", exact=True).click()
        expect(host.locator("code").filter(has_text=link.split("?", 1)[1])).to_have_count(1)

    check_share()
    host.keyboard.press("Escape")
    print(f"{size} seats: authenticated via a shared gathering link", flush=True)
    a, b = visit(1, 320, 740, "light"), visit(2, 430, 880, "dark")
    for page in (a, b):
        check_layout(page, button(page, "我要参加"))
    for page in (a, b):
        # Both browsers originally saw two vacancies. The second action stays
        # valid even though one unrelated queue entry changed in the meantime.
        button(page, "我要参加").tap()
        expect(page.locator(".c-personal")).to_contain_text("已报名 · 等待排座")
    button(host, "刷新").click()
    expect(host.locator(".c-capacity")).to_contain_text("已满员")
    lock()
    print(f"{size} seats: two regular signups, roster locked", flush=True)
    step("seat")
    expect(summary).to_contain_text("未选座 2 人")
    public = visit(0, 1024, 768, "light")
    button(public, "开启公共主持屏").click()
    expect(public.locator(".ct-phase")).to_contain_text("公共主持屏")
    for page in (a, b):
        button(page, "刷新").click()
        enter(page)
    for page in (a, b, public):
        expect(page.locator(".host-preflight")).to_have_count(0)
    print(f"{size} seats: live private and public tables", flush=True)
    summary.click()
    expect(panel).to_contain_text(first)
    expect(panel).to_contain_text(second)
    for width, height in ((320, 740), (390, 844), (430, 880), (768, 1024), (1024, 768)):
        host.set_viewport_size({"width": width, "height": height})
        check_layout(host, summary)
        if output := os.getenv("SWV_DEMO_SHOTS"):
            host.screenshot(path=Path(output) / f"club-host-{size}-{width}.png")
    button(a, "01 号").tap()
    expect(summary).to_contain_text("未选座 1 人")
    button(b, "02 号").tap()
    expect(button(a, "02 号 · " + second)).to_be_enabled(timeout=10000)
    button(a, "02 号 · " + second).tap()
    button(b, "同意与 1 号换座").tap()
    expect(button(a, "02 号 · 我")).to_be_disabled(timeout=10000)
    expect(button(b, "01 号 · 我")).to_be_disabled(timeout=10000)
    expect(panel.locator(".waiting div")).to_contain_text([
        f"待就绪 · 01 号 {second}", f"待就绪 · 02 号 {first}",
    ])
    # Discard the connection after the swap. A new authenticated session
    # resolves the same link and the server's current seat, not the old one.
    a.context.set_offline(True)
    a.goto("about:blank")
    a.context.set_offline(False)
    a.goto(link, wait_until="domcontentloaded")
    login(a, 1)
    enter(a)
    expect(button(a, "02 号 · 我")).to_be_disabled()
    expect(a.locator('.ct-seat[data-seat="1"] .ct-avatar')).to_have_attribute("data-avatar", "forest_01")
    expect(a.locator('.ct-seat[data-seat="2"] .ct-avatar')).to_have_attribute("data-avatar", "forest_01")
    for page in (a, b):
        button(page, "确认座位").tap()
        expect(button(page, "取消就绪")).to_be_visible()
    expect(summary).to_contain_text(f"已就绪 {size-1}/{size}")
    print(f"{size} seats: swapped seats restored after offline login", flush=True)
    step("deal")
    expect(summary).to_contain_text("待确认看牌 2 人")
    reveal(a, face2)
    reveal(b, face1)
    button(a, "已记住身份").tap()
    expect(summary).to_contain_text("待确认看牌 1 人")
    button(b, "已记住身份").tap()
    expect(panel).to_have_count(0)
    for page in (host, public):
        expect(button(page, "按住看牌")).to_have_count(0)
    assert wire[a] == {face2} and wire[b] == {face1}
    assert wire[host] == {'"preflight":'} and not wire[public]
    if size == 8:
        step("finish")
        expect(button(host, "再来一局")).to_be_visible(timeout=15000)
        button(host, "再来一局").click()
        expect(host.locator(".c-meet")).to_contain_text("第 2 局 · 报名中")
        check_share()
        lock()
        expect(summary).to_contain_text("已就绪 0/8")
        step("second")
        a.goto(link, wait_until="domcontentloaded")
        login(a, 1)
        expect(a.locator(".c-meet")).to_contain_text("第 2 局 · 名单已锁定")
        enter(a)
        expect(button(a, "02 号 · 我")).to_be_disabled()
        expect(button(a, "确认座位")).to_be_enabled()
        expect(button(a, "按住看牌")).to_have_count(0)
        expect(public.locator(".ct-phase")).to_contain_text("战报已保存")
        print("PASS archived game, preserved profile, old link to game two and fresh readiness")
    else:
        step("loss")
        for page in (host, a, b, public):
            expect(page.get_by_text("云端已丢失本局", exact=False)).to_be_visible(timeout=10000)
            expect(page.locator(".village")).to_have_count(0)
        a.locator(".st-key-club_return_to_meet button").click()
        expect(a.locator(".c-meet")).to_contain_text("名单已锁定")
        expect(button(a, "作废并重新开放")).to_have_count(0)
        host.locator(".st-key-club_return_to_meet button").click()
        host.get_by_text("作废本局并重新开放", exact=True).click()
        expect(button(host, "作废并重新开放")).to_be_disabled()
        print("PASS lost process, lock retained, explicit organizer confirmation required")
    for page in (host, a, b, public, helper):
        expect(page.locator("[data-testid=stException]")).to_have_count(0)
        page.close()
    assert not errors, errors
    print(f"PASS {size} seats, four isolated sessions, signup, swap, reconnect and wire privacy")


def main():
    expect.set_options(timeout=25000)
    with TemporaryDirectory() as temp, socket.socket() as sock, sync_playwright() as pw:
        root = Path(temp)
        for package in ("agent", "engine", "service", "storage", "ui"):
            shutil.copytree(ROOT / package, root / package, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copyfile(ROOT / "tests/fixtures/club_journey_app.py", root / "app.py")
        (root / ".streamlit").mkdir()
        shutil.copyfile(ROOT / ".streamlit/config.toml", root / ".streamlit/config.toml")
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        process = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py",
                                    "--server.address=127.0.0.1", f"--server.port={port}", "--server.headless=true",
                                    "--browser.gatherUsageStats=false", "--server.fileWatcherType=none"],
                                   cwd=root, env=dict(os.environ, HOME=temp, USERPROFILE=temp), stdout=subprocess.DEVNULL)
        try:
            wait_for_server(process, port)
            browser = pw.chromium.launch(channel=os.getenv("SWV_BROWSER_CHANNEL") or None)
            try:
                for size in (8, 12):
                    exercise(browser, f"http://127.0.0.1:{port}/", size)
            finally:
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=12)


if __name__ == "__main__":
    main()

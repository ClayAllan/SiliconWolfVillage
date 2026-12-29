"""Loopback-only direct links, manual selection, sign-in and reload with disposable data."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from run_local_browser import ROOT, button, wait_for_server

sys.path.insert(0, str(ROOT))
from ui.club_links import event_locator

# Launch the real router, replacing only its storage factory in an isolated copy.
FIXTURE = """
    from unittest.mock import patch
    from service.club import Club, Identity, empty_v2
    from storage.club_store import MemoryStore

    @st.cache_resource
    def synthetic_events():
        owner = Identity("", "XZ1_456-k9E")
        club = Club(MemoryStore(empty_v2()), "Ab3-Gh7_90M", owner.key)
        club.register(club.group, "链接测试", "test-member")
        club.create(owner, "2027-02-01 18:00", "甲厅")
        with patch("service.club.secrets.token_hex", return_value="bbbbbbbbbbbbbbbb"):
            club.create(owner, "2027-02-02 19:00", "乙厅" + "东门旁桌游区" * 7)
        return club

    club_ui._configured = synthetic_events
"""


def exercise(page, url):
    locator = event_locator("b" * 16)
    link = url + "?play=club&event=" + locator
    page.set_default_timeout(30000)
    expect.set_options(timeout=30000)
    marker = page.locator('.c-welcome[data-club-links="1"]')
    meet = page.locator(".c-meet")

    def login():
        expect(marker).to_be_visible()
        expect(page.get_by_text("登录或注册后查看分享的活动。", exact=True)).to_be_visible()
        expect(meet).to_have_count(0)
        page.get_by_label("游戏昵称", exact=True).fill("链接测试")
        page.get_by_label("密码", exact=True).fill("test-member")
        button(page, "成员登录").click()
        expect(meet).to_contain_text("乙厅")
        expect(button(page, "我要参加")).to_be_visible()
        assert page.url == link

    page.goto(link, wait_until="domcontentloaded")
    expect(marker).to_be_visible()
    button(page, "查看示例").click()
    expect(meet).to_contain_text("青松桌游社")
    button(page, "退出体验").click()
    login()
    page.get_by_text("分享本局到群里", exact=True).click()
    expect(page.locator("[data-testid=stCode]").first).to_contain_text("?play=club&event=" + locator)
    page.keyboard.press("Escape")
    for theme in ("light", "dark"):
        page.emulate_media(color_scheme=theme)
        for width, height in ((320, 740), (390, 844), (430, 932), (768, 1024), (1024, 768)):
            page.set_viewport_size({"width": width, "height": height})
            expect(meet).to_contain_text("乙厅")
            assert page.locator("[data-testid=stMain]").evaluate("el=> el.scrollWidth<=el.clientWidth+1")
            assert meet.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            target = button(page, "我要参加").bounding_box()
            assert target["width"] >= 44 and target["height"] >= 32
    picker = page.locator("[data-testid=stSelectbox]").filter(has_text="选择场次")
    picker.get_by_role("combobox").click()
    page.get_by_role("option").filter(has_text="甲厅").click()
    expect(meet).to_contain_text("甲厅")
    button(page, "刷新").click()
    expect(meet).to_contain_text("甲厅")
    page.reload(wait_until="domcontentloaded")
    login()
    page.goto(url + "?play=club&event=" + "0" * 24, wait_until="domcontentloaded")
    expect(marker).to_be_visible()
    page.get_by_label("游戏昵称", exact=True).fill("链接测试")
    page.get_by_label("密码", exact=True).fill("test-member")
    button(page, "成员登录").click()
    expect(button(page, "查看其他活动")).to_be_visible()
    expect(button(page, "我要参加")).to_have_count(0)
    button(page, "查看其他活动").click()
    expect(meet).to_contain_text("甲厅")
    expect(page).to_have_url(url + "?play=club")
    for suffix in ("&event=" + locator, "&room=x", "&play=club", "&event=", "&extra=x"):
        page.goto(link + suffix, wait_until="domcontentloaded")
        expect(page.get_by_text("入口参数无效，请从大厅重新进入。", exact=True)).to_be_visible()
        expect(marker).to_have_count(0)
    print("PASS anonymous entry, demo, two events, direct sign-in, switch, reload, missing and malformed links")
    print("PASS 320/390/430/768/1024 px in both colour schemes with a 37-character place")


def main():
    with TemporaryDirectory() as temp, socket.socket() as sock, sync_playwright() as pw:
        root = Path(temp)
        for package in ("agent", "engine", "service", "storage", "ui"):
            shutil.copytree(ROOT / package, root / package, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        assert source.count("    club_ui.render_club()") == 1
        (root / "app.py").write_text(source.replace("    club_ui.render_club()", FIXTURE + "    club_ui.render_club()"),
                                     encoding="utf-8")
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
                page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                exercise(page, f"http://127.0.0.1:{port}/")
            finally:
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=12)


if __name__ == "__main__":
    main()

"""Check size changes and start trial games in disposable examples only."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

import run_club_browser
from run_role_library_browser import visit


def exercise(page, url, folder):
    page.set_default_timeout(25000)
    app = visit(page, url + "?play=club", "查看示例", profile_reader=folder is None)

    def click(text):
        app.get_by_text(text, exact=True).first.click()

    def check(text):
        expect(app.get_by_text(text, exact=False).first).to_be_visible(timeout=30000)
        expect(app.locator("[data-testid=stException]")).to_have_count(0)

    click("电子牌·自动")
    check("11 / 12 人已看牌")
    click("板子")
    picker = app.locator('.cp-picker[data-picker="sample_auto"]')

    def select(name):
        picker.get_by_role("button", name=name, exact=True).click()

    counts = {8: 2, 9: 3, 10: 3, 11: 3, 12: 4}
    for scheme in ("dark", "light"):
        page.emulate_media(color_scheme=scheme)
        for width in (320, 390, 430, 820, 1180):
            page.set_viewport_size({"width": width, "height": 844})
            for size, count in counts.items():
                select(f"{size} 人")
                expect(picker.locator(".cp-option")).to_have_count(count)
                assert picker.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
                bounds = picker.locator("button").evaluate_all(
                    "els => els.map(el => [el.offsetWidth,el.offsetHeight])")
                assert all(w >= 44 and h >= 44 for w, h in bounds), (width, bounds)
            if width == 390 and (out := os.getenv("SWV_DEMO_SHOTS")):
                picker.screenshot(path=Path(out) / ("club-list-" + scheme + ".png"))
    page.set_viewport_size({"width": 390, "height": 844})
    expect(picker).to_have_attribute("data-sheet-cp-extra", "ready")
    select("预女猎守")
    select("10 人")
    expect(picker.locator(".cp-reselect")).to_be_visible()
    expect(picker.locator(".cp-option[aria-pressed=true]")).to_have_count(0)
    select("机械狼通灵师")
    select("8 人")
    expect(picker.locator(".cp-option[aria-pressed=true]")).to_have_count(0)
    expect(picker.locator(".cp-reselect")).to_be_visible()
    click("按此配置重开示例")
    check("请打开「板子」，选择适合新人数的玩法")
    check("11 / 12 人已看牌")
    for size, title, role in [(8, "预女守", "守卫"), (12, "白狼王守卫", "白狼王"),
                              (11, "白狼王守卫", "白狼王"), (12, "白狼王守墓人", "守墓人")]:
        if not picker.is_visible():
            click("板子")
        select(f"{size} 人")
        select(title)
        chosen = picker.locator(".cp-option[aria-pressed=true]")
        expect(chosen).to_contain_text("试玩")
        expect(chosen).to_contain_text(title)
        app.locator(".st-key-club_practice_role").get_by_role("combobox").click()
        app.get_by_role("option", name=role, exact=True).click()
        click("按此配置重开示例")
        check("练习 · " + role)
        check(f"{size-1} / {size} 人已看牌")
        print("PASS", size, title, role)
    print("PASS picker, both themes, five widths and explicit replacement")


def stale_board(page, url, folder):
    from run_club_signup_browser import LAUNCHER

    (folder / "app.py").write_text(LAUNCHER, encoding="utf8")
    host = page.context.browser.new_page(viewport={"width": 390, "height": 844})
    for screen, actor in ((page, "玩家"), (host, "群主")):
        screen.goto(url + "?actor=" + actor)
        expect(screen.locator(".c-meet")).to_contain_text("预女猎守", timeout=30000)
    host.get_by_text("调整本次活动", exact=True).click()
    editor = host.locator(".cp-picker").filter(has_text="预计玩家人数")
    editor.get_by_role("button", name="白狼王守墓人", exact=True).click()
    host.get_by_text("保存人数、板子和警长设置", exact=True).click()
    expect(host.locator(".c-meet")).to_contain_text("白狼王守墓人")
    page.get_by_text("我要参加", exact=True).click()
    expect(page.get_by_text("本次未提交。", exact=False)).to_contain_text("板子从 预女猎守 改为 白狼王守墓人")
    expect(page.locator(".meet-places .self")).to_have_count(0)
    page.get_by_text("按新安排报名", exact=True).click()
    expect(page.locator(".meet-places .self")).to_have_count(1)
    expect(host.locator(".meet-places .taken")).to_have_count(12, timeout=25000)
    print("PASS stale same-size board, explicit consent and shared roster")


if __name__ == "__main__":
    if sys.argv[1:] == ["--hosted"]:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv("SWV_BROWSER_CHANNEL") or None)
            try:
                exercise(browser.new_page(is_mobile=True, has_touch=True),
                         "https://siliconwolfvillage.streamlit.app/", None)
            finally:
                browser.close()
    else:
        for probe in (exercise, stale_board):
            with patch.object(run_club_browser, "exercise", probe):
                run_club_browser.main()

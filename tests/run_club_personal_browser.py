"""Synthetic member centre checks. --hosted uses only a disposable anonymous example."""
import os
import re
import sys
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

import run_club_browser


def exercise(page, url, folder):
    def click(text):
        app.get_by_text(text, exact=True).first.click()

    def widths():
        backgrounds = set()
        for scheme in ("light", "dark"):
            page.emulate_media(color_scheme=scheme)
            page.wait_for_timeout(400)
            backgrounds.add(app.locator('[data-testid="stApp"]').evaluate("el=>getComputedStyle(el).backgroundColor"))
            for width in (320, 360, 430, 820, 1180, 390):
                page.set_viewport_size({"width": width, "height": 844})
                assert app.locator('[data-testid="stMain"]').evaluate("el=>el.scrollWidth<=el.clientWidth+1")
                expect(app.locator("[data-testid=stException]")).to_have_count(0)
                controls = app.locator(".c-profile button, .ca-picker button")
                assert controls.evaluate_all("""nodes => nodes.every(el => {
                    const r=el.getBoundingClientRect();
                    return r.width>=44 && r.height>=44 && r.left>=0 && r.right<=innerWidth+1;
                })"""), (width, scheme)
        if folder:
            assert len(backgrounds) == 2, backgrounds

    def shot(label):
        if output := os.environ.get("SWV_DEMO_SHOTS"):
            page.set_viewport_size({"width": 390, "height": 1700})
            page.wait_for_timeout(250)
            app.locator('[data-testid="stMainBlockContainer"]').screenshot(path=Path(output) / (label + ".png"))
            page.set_viewport_size({"width": 390, "height": 844})

    def decode(target, expected):
        dims = target.evaluate("""async el=>{
            const url = getComputedStyle(el).backgroundImage.match(/url\\("([^"]+)"\\)/)[1];
            const im = new Image();
            im.src = url;
            await im.decode();
            return [im.naturalWidth, im.naturalHeight]
        }""")
        assert dims == expected, dims

    page.set_default_timeout(15000)
    if folder:
        app = page
        page.goto(url + "?play=club", wait_until="domcontentloaded")
        expect(app.locator('.c-welcome')).to_have_attribute("data-profile-reader", "1", timeout=20000)
        expect(app.locator(".c-welcome")).to_have_attribute("data-avatar-reader", "1")
        expect(app.locator(".c-welcome")).to_have_attribute("data-avatar-writer", "1")
        click("查看示例")
    else:
        from run_role_library_browser import visit
        app = visit(page, url + "?play=club", "查看示例", profile_reader=True)
    click("法官")
    click("我的")
    hero = app.locator(".c-profile .c-avatar")
    expect(hero).to_be_visible()
    expect(hero).to_have_attribute("aria-label", "默认头像")
    decode(hero, [128, 128])
    expect(app.locator(".c-metrics > div")).to_have_count(6)
    widths()
    shot("profile")
    hero.click()
    picker = app.locator(".ca-picker")
    expect(picker.locator(".ca-head")).to_have_text("默认头像")
    expect(picker.locator(".ca-grid [aria-pressed=true]")).to_have_count(0)
    expect(picker.locator(".ca-head .ca-face")).to_have_css("background-image", re.compile(r"url.*"))
    decode(picker.locator(".ca-head .ca-face"), [128, 128])
    for tab in ("暮色旅人", "星夜幻想", "月影森林"):
        picker.get_by_role("button", name=tab, exact=True).click()
        expect(picker.locator(".ca-grid .ca-face")).to_have_count(12)
        tile = picker.locator(".ca-grid .ca-face").first
        expect(tile).to_have_css("background-image", re.compile(r"url.*"))
        decode(tile, [512, 384])
        if folder:
            for choice in picker.locator(".ca-grid button").all():
                choice.click()
                expect(choice).to_have_attribute("aria-pressed", "true")
                expect(picker.locator(".ca-head")).to_contain_text(choice.get_attribute("aria-label"))
    picker.get_by_role("button", name="枫火赤狐", exact=True).click()
    expect(picker.locator(".ca-head")).to_contain_text("枫火赤狐")
    widths()
    shot("avatar-picker")
    if folder:
        expect(app.get_by_role("button", name="保存头像", exact=True)).to_be_in_viewport(ratio=1)
    click("保存头像")
    expect(hero).to_have_attribute("aria-label", "枫火赤狐")
    decode(hero, [256, 256])
    click("换头像")
    click("恢复默认头像")
    expect(picker.locator(".ca-head")).to_have_text("默认头像 · 待保存")
    click("返回个人中心")
    expect(hero).to_have_attribute("aria-label", "枫火赤狐")
    click("游戏偏好")
    expect(app.locator(".preferences")).to_be_visible()
    widths()
    click("返回个人中心")
    click("我的历史对局")
    expect(app.get_by_text("保存战报 JSON", exact=True)).to_be_visible()
    # The old game's roster still has the same player's neutral snapshot.
    expect(app.locator(".c-roster .c-avatar[aria-label=默认头像]")).to_have_count(9)
    expect(app.locator(".c-roster .c-avatar[aria-label=枫火赤狐]")).to_have_count(1)
    click("我的")
    click("我的详细战绩")
    expect(app.get_by_text("查看成员战绩", exact=True)).to_be_visible()
    expect(hero).to_have_count(0)
    expect(app.get_by_text("我的战绩", exact=True)).to_be_visible()
    expect(app.locator(".c-meta .c-avatar")).to_have_attribute("aria-label", "枫火赤狐")
    click("我的")
    click("换头像")
    expect(picker.locator(".ca-head")).to_have_text("枫火赤狐")
    click("恢复默认头像")
    expect(picker.locator(".ca-head")).to_contain_text("默认")
    click("保存头像")
    expect(hero).to_have_attribute("aria-label", "默认头像")
    decode(hero, [128, 128])
    print("PASS synthetic profile, 36 avatar slots, local preferences, personal filters and default restoration")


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
        with patch.object(run_club_browser, "exercise", exercise):
            run_club_browser.main()

        # Keep hosted checks read-only. Extend the existing offline club job
        # with a separate temporary server for the stale-phone signup race.
        import run_club_signup_browser
        with patch.object(run_club_browser, "exercise", run_club_signup_browser.exercise):
            run_club_browser.main()
        import run_club_links_browser
        run_club_links_browser.main()

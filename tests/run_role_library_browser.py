"""Exercise the two anonymous illustrated guides. --hosted uses only public pages."""
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

import run_club_browser


def visit(page, url, label, *, profile_reader=False):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    limit = time.monotonic() + 60
    while time.monotonic() < limit:
        for frame in page.frames:
            link = frame.get_by_text(label, exact=True)
            if link.count() and link.first.is_visible():
                if profile_reader:
                    expect(frame.locator('.c-welcome[data-club-release="series-v2-1"]')).to_have_attribute(
                        "data-profile-reader", "1", timeout=5000)
                if "--hosted-v2" in sys.argv and "?play=club" in url:
                    expect(frame.locator(".c-welcome")).to_have_attribute(
                        "data-club-release", "series-v2-1", timeout=5000)
                link.first.click()
                return frame
        page.wait_for_timeout(500)
    raise AssertionError("Missing public guide link")


def decode(art, expected, pseudo=None):
    dims = art.first.evaluate("""async (el, pseudo) => {
        const css = getComputedStyle(el, pseudo).backgroundImage;
        const photo = new Image();
        photo.src = css.slice(5, -2);
        await photo.decode();
        return [photo.naturalWidth, photo.naturalHeight];
    }""", pseudo)
    assert dims == expected, dims


def exercise(page, url, folder):
    def capture(name, item):
        if directory := os.environ.get("SWV_DEMO_SHOTS"):
            original = page.viewport_size
            page.set_viewport_size({"width": original["width"], "height": 2300})
            item.screenshot(path=Path(directory) / (name + ".png"))
            page.set_viewport_size(original)

    page.set_viewport_size({"width": 360, "height": 844})
    frame = visit(page, url, "身份图鉴 · 全部板子")
    root = frame.locator(".swv-library")
    cards = root.locator(".sl-card")
    expect(cards).to_have_count(20, timeout=20000)
    for index in range(2):
        expect(root).to_have_attribute("data-sheet-sl-sheet-" + str(index), "ready", timeout=15000)
        decode(cards.nth(index * 8).locator(".sl-art"), [1024, 512])
    capture("library", root)
    for label, count in [("AI 对局", 14), ("线下俱乐部", 19)]:
        root.get_by_role("button", name=label, exact=True).click()
        expect(cards).to_have_count(count)
        expect(root.get_by_role("button", name="查看机械狼")).to_have_count(int(count == 19))
    root.get_by_role("button", name="查看机械狼").click()
    expect(root.locator(".sl-detail")).to_contain_text("机械狼通灵师")
    capture("mechanical", root)
    for width in (320, 390, 1024):
        page.set_viewport_size({"width": width, "height": 844})
        assert root.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    print("PASS lobby lists and decodes both sheets, mode filters and narrow layout")
    page.set_viewport_size({"width": 360, "height": 844})
    frame = visit(page, url + "?play=club", "板子图鉴与常见问题")
    guide = frame.locator(".cg")
    expect(guide).to_have_attribute("data-sheet-art", "ready", timeout=15000)
    guide.get_by_role("button", name="机械狼通灵师", exact=True).click()
    decode(guide.locator(".art"), [1024, 512])
    guide.get_by_role("button", name="白狼王守墓人", exact=True).click()
    expect(guide).to_have_attribute("data-sheet-extra-art", "ready")
    for role, phrase in [("白狼王", "竞选只能普通自爆"), ("守墓人", "首夜无结果")]:
        target = guide.get_by_role("button", name="查看" + role, exact=True)
        target.click()
        decode(target.locator(".art"), [1024, 512])
        expect(guide).to_contain_text(phrase)
    capture("club", guide)
    frame = visit(page, url + "?play=club", "查看示例")
    frame.get_by_text("板子", exact=True).first.click()
    picker = frame.locator('.cp-picker[data-picker="sample_paper"]')
    expect(picker).to_have_attribute("data-sheet-cp-atlas", "ready", timeout=15000)
    decode(picker.locator(".cp-art"), [1024, 512], "::before")
    print("PASS public club guide and example picker")
    if folder:
        # Only simulate a broken media response on the isolated local copy.
        page.route("**/media/*", lambda r: r.fulfill(content_type="text/html", body="<html>shell</html>"))
        frame = visit(page, url + "?play=club", "板子图鉴与常见问题")
        guide = frame.locator(".cg")
        expect(guide).to_have_attribute("data-sheet-art", "fallback")
        decode(guide.locator(".art"), [480, 240])
        capture("fallback", guide)
        print("PASS original SVG fallback on a 200 HTML response")


if __name__ == "__main__":
    if sys.argv[1:] in (["--hosted"], ["--hosted-v2"]):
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

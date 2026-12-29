"""Two stale phones racing for the last place. Loopback, disposable V2 store."""
import os
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect

import run_club_browser

LAUNCHER = """
import streamlit as st
from ui import club_ui

@st.cache_resource
def setup():
    club, people, game = club_ui._demo("paper")
    club.signup(people["青禾"], game, "取消报名")
    return club, people, game

club, people, game = setup()
who = people[st.query_params["actor"]]
st.html(club_ui.ui_design.stylesheet(st.context.theme.type))
st.html("<style>" + (club_ui.Path("ui/assets/club.css")).read_text(encoding="utf8") + "</style>")
club_ui._inside(club, who, False)
"""


def exercise(page, url, folder):
    (folder / "app.py").write_text(LAUNCHER, encoding="utf8")
    browser = page.context.browser
    other = browser.new_page(viewport={"width": 390, "height": 840}, color_scheme="light")
    host = browser.new_page(viewport={"width": 1180, "height": 820})
    for screen, actor in ((page, "玩家"), (other, "青禾"), (host, "群主")):
        screen.goto(url + "?actor=" + actor)
        expect(screen.locator(".c-meet")).to_be_visible(timeout=20000)

    venue = "北区活动中心" + "到场请走东侧楼梯" * 5 + "B厅"
    host.get_by_text("调整本次活动", exact=True).click()
    host.get_by_label("新集合地点").fill(venue)
    host.get_by_text("保存时间和地点", exact=True).click()
    expect(host.get_by_text("复制活动变更通知", exact=True)).to_be_visible()
    expect(host.locator("pre").filter(has_text="活动安排已更新")).to_contain_text(venue)
    for screen in (page, other):
        screen.get_by_text("我要参加", exact=True).click()
        expect(screen.get_by_text("本次未提交。", exact=False).first).to_contain_text(venue)
        expect(screen.locator(".c-meter .filled")).to_have_count(11)
        for w, h in [(320, 740), (390, 840), (430, 932), (820, 1180), (1180, 820)]:
            screen.set_viewport_size({"width": w, "height": h})
            button = screen.get_by_role("button", name="按新安排报名", exact=True)
            expect(button).to_be_visible()
            button.scroll_into_view_if_needed()
            assert button.bounding_box()["height"] >= 36
            for selector in ("[data-testid=stMain]", ".c-meet", "[data-testid=stAlert]"):
                assert screen.locator(selector).first.evaluate("e=>e.scrollWidth <= e.clientWidth+1"), (w, selector)
            if dest := os.getenv("SWV_DEMO_SHOTS"):
                scheme = "dark" if screen == page else "light"
                screen.screenshot(path=Path(dest) / f"review-{scheme}-{w}.png")
    page.get_by_text("按新安排报名", exact=True).click()
    expect(page.locator(".c-personal")).to_contain_text("正选第 12 位")
    other.get_by_text("按新安排报名", exact=True).click()
    expect(other.get_by_text("正选 改为 候补", exact=False)).to_be_visible()
    expect(other.locator(".c-personal")).to_have_count(0)
    other.get_by_text("确认加入候补", exact=True).click()
    expect(other.locator(".c-personal")).to_contain_text("候补第 1 位")
    print("PASS schedule notice, stale signup, explicit waitlist, light/dark phone and tablet widths")


if __name__ == "__main__":
    with patch.object(run_club_browser, "exercise", exercise):
        run_club_browser.main()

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
def setup(single):
    club, people, game = club_ui._demo("paper")
    if single:
        game = club.create(people["青禾"], "2030-01-01 18:30", "两列排座测试", mode="auto")
        club.signup(people["青禾"], game, "确定参加")
    else:
        club.signup(people["青禾"], game, "取消报名")
    return club, people, game

club, people, game = setup("single" in st.query_params)
st.session_state.setdefault("club_last_meet", game)
who = people[st.query_params["actor"]]
st.html(club_ui.ui_design.stylesheet(st.context.theme.type))
st.html("<style>" + (club_ui.Path("ui/assets/club.css")).read_text(encoding="utf8") + "</style>")
club_ui._inside(club, who, False)
"""


def check_seating(page, other, url):
    for screen in (page, other):
        screen.goto(url + "?actor=青禾&single=1")
        expect(screen.locator(".meet-seating")).to_have_attribute("data-layout", "queue", timeout=30000)
    expect(page.locator(".c-meet")).to_contain_text("自动同步")
    chart = page.locator(".meet-seating")
    expect(chart.locator("small")).to_have_count(0)
    expect(chart.locator(".self")).to_contain_text("青禾")
    expect(chart.locator(".free")).to_have_count(0)
    expect(chart.locator(".meet-places>div")).to_have_count(1)
    lead = page.get_by_text("分享本局到群里", exact=True)
    page.set_viewport_size({"width": 390, "height": 844})
    expect(lead).to_be_in_viewport()
    if dest := os.getenv("SWV_DEMO_SHOTS"):
        page.screenshot(path=Path(dest) / "organizer-390.png")
    expect(page.get_by_role("button", name="准备开局")).not_to_have_attribute("kind", "primary")
    grid = page.locator(".st-key-club_seat_grid")

    def field(seat):
        return grid.locator('[data-testid="stSelectbox"]').filter(has_text=f"{seat:02} 号")

    def select(seat, value):
        field(seat).get_by_role("combobox").click()
        page.get_by_role("option", name=value, exact=True).click()

    def move(old, new):
        if not field(old).is_visible():
            page.get_by_text("安排座次", exact=True).click()
        expect(field(old)).to_contain_text("青禾")
        select(old, "空位")
        select(new, "青禾")
        page.get_by_text("保存座次", exact=True).click()
        expect(chart.locator(".self small")).to_have_text(f"{new:02}")
        expect(page.locator(".c-personal")).to_have_text(f"已报名 · 正选 · 建议座位 {new:02} 号")
        expect(page.locator(".c-roster")).to_have_count(1)
        expect(chart.locator(".free")).to_have_count(11)
        expect(chart.locator(".self")).to_contain_text("青禾")
        expect(page.locator("body")).not_to_contain_text("正选第 1 位")

    move(1, 4)
    for screen, scheme in ((page, "dark"), (other, "light")):
        if screen is other:
            expect(screen.locator(".c-personal")).to_contain_text("建议座位 04 号", timeout=25000)
            expect(screen.locator(".meet-seating .self small")).to_have_text("04")
        check_widths(screen, scheme)
    # Keep another host's unsubmitted draft intact until they close it.
    other.get_by_text("安排座次", exact=True).click()
    draft = other.locator(".st-key-club_seat_grid [data-testid=stSelectbox]").filter(has_text="04 号")
    expect(draft).to_contain_text("青禾")
    draft.get_by_role("combobox").click()
    other.get_by_role("option", name="空位", exact=True).click()
    expect(draft).to_contain_text("空位")
    move(4, 12)
    expect(other.get_by_text("名单有更新。", exact=False)).to_be_visible(timeout=25000)
    expect(draft).to_contain_text("空位")
    other.get_by_text("保存座次", exact=True).click()
    expect(other.get_by_text("本次排座未保存", exact=False)).to_be_visible(timeout=20000)
    expect(other.locator(".meet-seating .self small")).to_have_text("12", timeout=25000)
    page.reload()
    expect(chart.locator(".self small")).to_have_text("12")
    expect(page.locator("[data-testid=stException]")).to_have_count(0)


def check_widths(page, scheme):
    chart = page.locator(".meet-seating")
    for width in (320, 390, 430, 820, 1180):
        page.set_viewport_size({"width": width, "height": 844})
        tiles = chart.locator(".meet-places > div")
        expect(tiles).to_have_count(12)
        assert tiles.locator("small").all_text_contents() == "01 12 02 11 03 10 04 09 05 08 06 07".split()
        assert chart.evaluate("e=>[e,...e.querySelectorAll('div')].every(n=>n.scrollWidth<=n.clientWidth+1)")
        rects = tiles.evaluate_all("els => els.map(e=>e.getBoundingClientRect().toJSON())")
        for left, right in zip(rects[::2], rects[1::2]):
            assert left["right"] < right["left"] and left["top"] == right["top"]
            assert left["height"] == right["height"]
        if dest := os.getenv("SWV_DEMO_SHOTS"):
            chart.screenshot(path=Path(dest) / f"seats-{scheme}-{width}.png")


def exercise(page, url, folder):
    (folder / "app.py").write_text(LAUNCHER, encoding="utf8")
    browser = page.context.browser
    other = browser.new_page(viewport={"width": 390, "height": 840}, color_scheme="light")
    host = browser.new_page(viewport={"width": 1180, "height": 820})
    for screen, actor in ((page, "玩家"), (other, "青禾"), (host, "群主")):
        screen.goto(url + "?actor=" + actor)
        expect(screen.locator(".c-meet")).to_be_visible(timeout=60000)

    venue = "北区活动中心" + "到场请走东侧楼梯" * 5 + "B厅"
    host.get_by_text("调整本次活动", exact=True).click()
    host.get_by_label("新集合地点").fill(venue)
    host.get_by_text("保存时间和地点", exact=True).click()
    expect(host.get_by_text("复制活动变更通知", exact=True)).to_be_visible()
    expect(host.locator("pre").filter(has_text="活动安排已更新")).to_contain_text(venue)
    for screen in (page, other):
        screen.get_by_text("我要参加", exact=True).click()
        expect(screen.get_by_text("本次未提交。", exact=False).first).to_contain_text(venue)
        expect(screen.locator(".meet-places .taken, .meet-places .self")).to_have_count(11)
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
    expect(page.locator(".c-personal")).to_contain_text("已报名 · 等待排座")
    expect(host.locator(".meet-places .taken, .meet-places .self")).to_have_count(12, timeout=25000)
    expect(other.get_by_text("名单有更新。", exact=False)).to_be_visible(timeout=25000)
    other.get_by_text("按新安排报名", exact=True).click()
    expect(other.get_by_text("正选 改为 候补", exact=False)).to_be_visible()
    expect(other.locator(".c-personal")).to_have_count(0)
    other.get_by_text("确认加入候补", exact=True).click()
    expect(other.locator(".c-personal")).to_contain_text("候补第 1 位")
    expect(host.locator(".c-people").filter(has_text="候补")).to_contain_text("青禾", timeout=25000)
    page.get_by_text("更改报名", exact=True).click()
    page.locator('[data-testid="stSelectbox"]').filter(has_text="改为").first.get_by_role("combobox").click()
    page.get_by_role("option", name="取消报名", exact=True).click()
    page.get_by_text("确认取消报名", exact=True).click()
    expect(other.locator(".c-personal")).to_contain_text("已递补 · 等待排座", timeout=25000)
    check_seating(page, other, url)
    print("PASS automatic cross-session signup, promotion, move 01 to 04 to 12 and reload")
    print("PASS schedule notice, stale signup, explicit waitlist, light/dark phone and tablet widths")


if __name__ == "__main__":
    with patch.object(run_club_browser, "exercise", exercise):
        run_club_browser.main()

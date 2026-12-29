"""Exercise the packaged hand widget with actual private and public projections."""

import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from run_local_browser import ROOT

sys.path.insert(0, str(ROOT))
from test_club_trial_hand import grave_game, king_game, projection
from engine.club_boards import GUARD_ONLY, PRESETS, WHITE_GRAVE, WHITE_GUARD, roles_for
from engine.club_referee import Referee
from ui.club_table import _seats_css
from ui.moon_cards import stylesheet


ASSETS = ROOT / "ui" / "club_table_widgets"


def check_hand(browser):
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page.set_default_timeout(3500)
    errors = []
    page.on("pageerror", errors.append)
    page.set_content('<meta name="viewport" content="width=device-width"><div class="table-widget"></div>')
    page.add_style_tag(content=(ASSETS / "widgets.css").read_text(encoding="utf8") + stylesheet() + _seats_css())
    script = (ASSETS / "hand.js").read_text(encoding="utf8") + "\n" + (ASSETS / "avatars.js").read_text(encoding="utf8")
    page.add_script_tag(content=script.replace("export default function", "window.mount = function"))

    def show(data):
        page.evaluate("""data => {
            window.cleanup?.();
            window.moves ??= [];
            window.cleanup = mount({data, parentElement:document.body,
                setTriggerValue: (key, value) => { if (key === "move") moves.push(value); }});
        }""", data)

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def move(action, value):
        assert page.evaluate("moves.splice(0)") == [dict(action=action, value=value)]

    def capture(name):
        if output := os.getenv("SWV_DEMO_SHOTS"):
            page.screenshot(path=Path(output) / ("trial-hand-" + name + ".png"))

    def layout():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert page.locator(".blast button:visible, .commands button:visible").evaluate_all("""items => items.every(item => {
            const rect = item.getBoundingClientRect();
            return rect.width > 0 && rect.left >= 0 && rect.right <= innerWidth &&
                   rect.bottom <= document.querySelector(".field").getBoundingClientRect().bottom;
        })""")

    if (8, GUARD_ONLY) in PRESETS:
        guard = Referee(roles_for(8, GUARD_ONLY), 0, board=GUARD_ONLY, election=False)
        show(projection(guard, GUARD_ONLY, 8))
        expect(button("确认守护")).to_be_visible()
        expect(page.locator(".ct-seat")).to_have_count(8)
        button("空守").tap()
        button("确认守护").tap()
        move("guard", 0)
        for phase, seat, value in [("guard", 8, 0), ("wolf", 1, 0), ("skip", 7, None), ("seer", 6, 1)]:
            now = (guard.turn - 1) * 40
            guard.act(seat, phase, value, now)
            if phase == "seer":
                guard.act(seat, "ack_seer", None, now)
            guard.tick(now + 40)
        show(projection(guard, GUARD_ONLY, None, now=160))
        expect(page.locator(".village")).to_have_attribute("data-phase", "speech")
        expect(page.locator(".ct-phase")).not_to_contain_text("猎人")

    if (12, WHITE_GUARD) in PRESETS:
        r = king_game()
        for viewer in (None, 1, 11):
            show(projection(r, WHITE_GUARD, viewer))
            expect(button("自爆带人")).to_have_count(0)
        hand = projection(r, WHITE_GUARD, 4)
        show(hand)
        button("设置").tap()
        page.locator(".privacy input").first.tap()
        expect(button("自爆带人")).to_have_count(0)
        button("本席操作").tap()
        expect(button("自爆带人")).to_be_visible()
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(button("自爆带人")).to_have_count(0)
        button("设置").tap()
        page.locator(".privacy input").first.tap()
        button("普通自爆").tap()
        expect(button("自爆带人")).to_have_count(0)
        button("取消").tap()
        button("普通自爆").tap()
        button("确认自爆").tap()
        move("explode", None)

        def choose_target():
            button("自爆带人").tap()
            expect(button("普通自爆")).to_have_count(0)
            expect(page.locator('button[data-seat="4"]')).to_be_disabled()
            expect(page.locator('button[data-seat="5"]')).to_be_disabled()
            expect(button("请选择目标")).to_be_disabled()
            page.locator('button[data-seat="7"]').tap()
            page.locator('button[data-seat="11"]').tap()
            expect(page.locator(".guide")).to_contain_text("11 号")
            button("带走 11 号").tap()
            expect(button("确认自爆并带走 11 号")).to_be_visible()
            expect(button("返回")).not_to_be_visible()
            assert not page.evaluate("moves")

        show(dict(hand, scope="target"))
        choose_target()
        for width in (320, 390, 430, 820):
            page.set_viewport_size({"width": width, "height": 740})
            layout()
            if width in (320, 390):
                capture("choose-" + str(width))
        page.set_viewport_size({"width": 390, "height": 844})
        button("取消").tap()
        button("返回").tap()
        expect(button("普通自爆")).to_be_visible()
        choose_target()
        # A subsequent speech has a new key, even if the same two actions
        # are still possible. A detached approval cannot submit to either turn.
        approve = button("确认自爆并带走 11 号")
        expect(approve).to_be_enabled()
        approve.evaluate("el => window.staleApproval = el")
        r.act(r.speaker, "speak", None, 0)
        next_hand = projection(r, WHITE_GUARD, 4)
        show(next_hand)
        page.evaluate("staleApproval.click()")
        expect(approve).to_have_count(0)
        assert not page.evaluate("moves")
        choose_target()
        show(dict(next_hand, remaining=105))  # Same logical turn, timer refresh.
        approve.tap()
        move("explode_take", 11)
        r.act(4, "explode_take", 11, 0)
        show(projection(r, WHITE_GUARD, None))
        expect(page.locator(".ct-phase")).to_contain_text("4号白狼王带走11号")
        expect(page.locator(".ct-phase")).not_to_contain_text("猎人")
        expect(button("确认猎人行动")).to_have_count(0)
        show(projection(r, WHITE_GUARD, 11))
        expect(button("确认猎人行动")).to_be_visible()

    if (12, WHITE_GRAVE) in PRESETS:
        for target, label in [(None, "首夜暂无结果"), (4, "狼人阵营"), (7, "好人阵营")]:
            grave = grave_game(target)
            show(projection(grave, WHITE_GRAVE, 12))
            expect(page.locator(".outcome.grave")).to_contain_text(label)
            expect(page.locator(".outcome.grave")).not_to_contain_text("空刀")
            if target:
                expect(page.locator(".outcome.grave")).to_contain_text(f"0{target} 号")
                layout()
                capture("grave-" + str(target))
            page.evaluate("window.dispatchEvent(new Event('blur'))")
            expect(page.locator(".outcome")).to_have_count(0)
            button("本席操作").tap()
            button("已知晓，结束查看").tap()
            move("ack_grave", None)
            for viewer in (None, 2):
                show(projection(grave, WHITE_GRAVE, viewer))
                expect(page.locator(".outcome")).to_have_count(0)
                expect(page.locator(".table-widget")).not_to_contain_text(label)
                expect(button("已知晓，结束查看")).to_have_count(0)

    assert not errors, errors
    page.close()
    print("PASS trial hand actions and privacy", [preset for preset in PRESETS if preset[1] in
                                                   (GUARD_ONLY, WHITE_GUARD, WHITE_GRAVE)])


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("SWV_BROWSER_CHANNEL") or None)
        try:
            check_hand(browser)
        finally:
            browser.close()

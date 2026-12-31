"""Mobile smoke for two consecutive games. Uses only the isolated example launcher."""

from unittest.mock import patch

from playwright.sync_api import expect

import run_club_browser


def exercise(page, url, folder):
    def click(label):
        page.get_by_text(label, exact=True).first.click()

    def check(text):
        page.get_by_text(text, exact=False).first.wait_for()
        expect(page.locator("[data-testid=stException]")).to_have_count(0)
        assert page.locator("[data-testid=stMain]").first.evaluate("el=>el.scrollWidth<=el.clientWidth+1")

    def choose(label, option):
        field = page.locator('[data-testid="stSelectbox"]').filter(has_text=label)
        field.get_by_role("combobox").click()
        field.get_by_role("combobox").fill(option)
        page.get_by_role("option", name=option, exact=True).click()

    def finish(winner):
        click("进入法官台")
        page.get_by_role("button", name="确认到场并锁定名单").click()
        inner = page.frame_locator('iframe[title="实体牌法官助手"]')

        def press(key, val=None):
            selector = f'[data-do="{key}"]'
            if val is not None:
                selector += f'[data-value="{val}"]'
            inner.locator(selector).first.click()

        press("start")
        for seats, target in [([1], 2), ([3, 4, 5, 6], 7), ([7], None), ([8], 3), ([9], None)]:
            for n in seats:
                press("seat", n)
            press("identify")
            if target:
                press("seat", target)
            press("next")
        press("skip")
        press("next")
        press("end")
        press("winner", winner)
        press("finish")
        click("确认保存本局")
        check("已保存本局")

    page.set_default_timeout(18000)
    page.goto(url + "?play=club", wait_until="domcontentloaded")
    click("查看示例")
    click("法官")
    finish("好人")
    check("本晚 1 局")
    click("休息一局")
    expect(page.locator(".c-line").filter(has_text="我的选择")).to_contain_text("休息一局")
    click("继续参加")
    expect(page.locator(".c-line").filter(has_text="我的选择")).to_contain_text("继续参加")
    click("群主")
    click("再来一局")
    check("第 2 局 · 报名中")
    click("安排座次")
    grid = page.locator(".st-key-club_seat_grid")
    fields = grid.locator('[data-testid="stSelectbox"]')
    expect(fields).to_have_count(12)
    for width in (320, 390, 768, 390):
        page.set_viewport_size({"width": width, "height": 844})
        expect(fields.first).to_be_visible()
        assert grid.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        coords = fields.evaluate_all("""els => els.map(el => {
            const r = el.getBoundingClientRect();
            return [el.querySelector('label').innerText.trim(), r.left, r.top, r.right];
        })""")
        assert [row[0] for row in coords] == [f"{seat:02} 号" for seat in (1, 12, 2, 11, 3, 10, 4, 9, 5, 8, 6, 7)]
        for i in range(0, 12, 2):
            assert coords[i][3] <= coords[i + 1][1] and abs(coords[i][2] - coords[i + 1][2]) < 2
            assert not i or coords[i][2] > coords[i - 2][2]
    click("随机排座")
    check("已随机排列本局座位")
    check("本局建议座次")
    choose("切换模拟视角", "真人法官 · 阿岚")
    click("让出法官席，加入候补")
    check("候补第 1 位")
    choose("切换模拟视角", "青禾")
    check("已报名 · 正选 · 建议座位")
    click("本局我来当法官")
    check("你是本局法官")
    finish("狼人")
    check("本晚 2 局")
    check("好人 1 胜 · 狼人 1 胜")
    click("查看本局战报")
    check("保存战报 JSON")
    check("第 2 局 · 12 人")
    choose("选择对局", "第 1 局 · 12 人 · 预女猎守 · 好人胜")
    check("第 1 局 · 12 人")
    click("战绩")
    check("全部年份 · 3 局")
    click("活动")
    click("结束本次活动")
    click("确认结束活动")
    check("活动已结束")
    expect(page.get_by_text("再来一局", exact=True)).to_have_count(0)
    print("Two archived games, judge change, reseating, per-game recap, totals and closure passed.")


if __name__ == "__main__":
    with patch.object(run_club_browser, "exercise", exercise):
        run_club_browser.main()

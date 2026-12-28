"""Exercise both new roles through the isolated mobile club example."""

import json
from unittest.mock import patch

from playwright.sync_api import expect

import run_club_browser
from run_local_browser import button, check_page


BOARD = "12 人 · 4 狼 4 民 · 机械狼通灵师"


def practice(page, url, role, size=12):
    board = {9: '9 人 · 3 狼 3 民 · 机械狼通灵师', 11: '11 人 · 4 狼 3 民 · 机械狼通灵师', 12: BOARD}[size]
    sockets = []
    page.on("websocket", sockets.append)
    page.goto(url + "?play=club", wait_until="domcontentloaded")
    if not page.get_by_text("体验自动法官", exact=True).is_visible():
        page.get_by_text("体验电子牌桌", exact=True).click()
    page.get_by_text("体验自动法官", exact=True).click()
    page.get_by_text("11 / 12 人已看牌", exact=False).first.wait_for()
    page.get_by_text("板子", exact=True).click()
    page.locator(".st-key-sample_auto_size").get_by_role("combobox").click()
    page.get_by_role("option", name=board, exact=True).click()
    page.locator(".st-key-club_practice_role").get_by_role("combobox").click()
    page.get_by_role("option", name=role, exact=True).click()
    page.get_by_text("按此配置重开示例", exact=True).click()
    page.get_by_text("练习 · " + role, exact=False).first.wait_for()
    expect(page.locator(".st-key-club_pick_seat")).to_have_count(0)
    page.get_by_text("快速体验", exact=True).click()
    expect(page.locator(".st-key-club_fast input")).to_be_checked()
    button(page, "按住看牌").hover()
    page.mouse.down()
    try:
        expect(page.locator(".wv-identity-face strong")).to_contain_text(role)
        expect(button(page, "已记住身份")).to_be_enabled()
    finally:
        page.mouse.up()
    button(page, "已记住身份").click()

    learning = role == "机械狼"
    action = "确认学习" if learning else "确认查验"
    submit = button(page, action)
    # The real demo clock includes the full close-eyes intervals.
    submit.wait_for(timeout=90000)
    expect(submit).to_be_disabled()
    expect(page.locator(".pack .claw")).to_have_count(0)
    expect(page.locator('.mine[data-seat="1"]')).to_have_count(1)
    target = min(10, size)
    expect(page.locator("button.ct-seat")).to_have_count(size)
    page.locator(f'button.ct-seat[data-seat="{target}"]').click()
    submit.click()
    if learning:
        button(page, f"确认学习 {target} 号").click()
    result = page.locator(".outcome.vision")
    expect(result).to_contain_text(f"{target} 号")
    # A shuffled deal must return an exact role, never a camp or a label
    # from the standard table. Only the medium may see a mechanical wolf.
    possible = {"平民", "狼人", "女巫", "猎人", "守卫", "通灵师"}
    if size < 11:
        possible.remove("守卫")
    if not learning:
        possible.add("机械狼")
    identity = result.locator("strong").inner_text()
    assert identity in possible, identity
    assert page.locator('[data-testid="stMain"]').evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    done = button(page, "已知晓，结束学习" if learning else "已知晓，结束查验")
    expect(done).to_be_visible()
    done.click()
    expect(done).to_have_count(0)
    check_page(page)

    # Watch only the synthetic result marker after the private view is gone.
    page.get_by_text("返回约局", exact=True).click()
    display = page.get_by_text("开启公共主持屏", exact=True)
    display.wait_for()
    leaked = []
    marker = (f"学习{target}号，目标身份为" if learning else f"查验{target}号，结果为") + identity

    def inspect(frame):
        text = frame if isinstance(frame, str) else frame.decode("utf-8", errors="ignore")
        if marker in text or json.dumps(marker)[1:-1] in text:
            leaked.append(True)

    assert sockets
    for socket in sockets:
        socket.on("framereceived", inspect)
    display.click()
    page.locator(".village.screen").wait_for()
    page.wait_for_timeout(1700)  # Include a public fragment refresh.
    expect(page.locator(".outcome, .wv-identity-face, .pack .claw")).to_have_count(0)
    expect(button(page, "本席操作")).to_have_count(0)
    assert not leaked
    check_page(page)
    print("PASS mobile practice, role result, acknowledgment and public screen:", role)


def exercise(page, url, folder):
    page.goto(url + "?play=club", wait_until="domcontentloaded")
    page.get_by_text("板子图鉴与常见问题", exact=True).click()
    guide = page.get_by_role("dialog")
    expect(guide).to_contain_text("预言家查阵营")
    guide.get_by_role("combobox").click()
    page.get_by_role("option", name=BOARD, exact=True).click()
    guide.get_by_text("同夜学习、查验，先算哪个？", exact=True).click()
    expect(guide.get_by_text("先学后验。", exact=False)).to_be_visible()
    assert guide.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    page.keyboard.press("Escape")
    expect(guide).to_have_count(0)
    check_page(page)
    for role, width, size in (("机械狼", 320, 9), ("通灵师", 390, 11), ("机械狼", 360, 12)):
        page.set_viewport_size({"width": width, "height": 844})
        practice(page, url, role, size)


if __name__ == "__main__":
    # Reuse the loopback launcher with its temporary HOME, clean config and
    # copied application; no access to a real club store or cloud service.
    with patch.object(run_club_browser, "exercise", exercise):
        run_club_browser.main()

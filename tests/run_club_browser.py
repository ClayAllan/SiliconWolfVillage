"""Exercise the group entrance, private judge frame and archive without a model or remote repository."""

import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from run_local_browser import ROOT, wait_for_server


def exercise(page, url, folder):
    def click(label):
        page.get_by_text(label, exact=True).first.click()

    def check(text, *, timeout=None):
        page.get_by_text(text, exact=False).first.wait_for(timeout=timeout)
        assert not page.locator("[data-testid=stException]").count()

    def shot(label):
        if output := os.getenv("SWV_DEMO_SHOTS"):
            page.wait_for_timeout(500)
            page.screenshot(path=Path(output) / (label + ".png"))
        assert page.locator("[data-testid=stMain]").first.evaluate("el=>el.scrollWidth<=el.clientWidth+1")

    page.set_default_timeout(18000)
    page.goto(url, wait_until="domcontentloaded")
    click("查看示例 · 零 API")
    click("终局复盘")
    check("3 轮投票")
    click("手机发牌示例")
    shot("lobby-samples")
    click("电子牌 · 自动法官")
    check("11 / 12 人已看牌")
    click("返回约局")
    click("开启公共主持屏")
    check("公共主持屏")
    click("退出公屏并登出")
    check("3 轮投票")
    click("退出示例")
    page.get_by_role("link", name="线下约局").click()
    check("查看示例")
    shot("club-entry")
    click("查看示例")
    check("加入候补")
    expect(page.locator(".meet-places .taken, .meet-places .self")).to_have_count(12)
    shot("club-signup")
    page.set_viewport_size({"width": 320, "height": 760})
    for tab in ("电子牌·真人", "电子牌·自动", "实体牌·真人"):
        click(tab)
        if tab == "实体牌·真人":
            check("加入候补")
        else:
            check("11 / 12 人已看牌")
            check("看牌后切到真人法官" if tab.endswith("真人") else "自动跟随")
            shot("modes-" + ("human" if tab.endswith("真人") else "auto"))
            if tab.endswith("自动"):
                click("板子")
                choices = page.locator('.cp-picker[data-picker="sample_auto"]')
                mechanical = choices.get_by_role("button", name="机械狼通灵师", exact=True)
                mechanical.click()
                choices.get_by_role("button", name="11 人").click()
                expect(mechanical).to_have_attribute("aria-pressed", "true")
                expect(mechanical).to_contain_text("守卫双边")
                assert choices.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
                shot("club-picker")
                choices.get_by_role("button", name="8 人").click()
                expect(mechanical).to_have_count(0)
                expect(choices.locator(".cp-reselect")).to_be_visible()
                expect(choices.locator(".cp-option[aria-pressed=true]")).to_have_count(0)
                choices.get_by_role("button", name="预女猎", exact=True).click()
                choices.get_by_role("button", name="9 人").click()
                expect(choices.get_by_role("button", name="预女猎", exact=True)).to_have_attribute("aria-pressed", "true")
                check("11 / 12 人已看牌")
                click("按此配置重开示例")
                check("8 / 9 人已看牌")
                click("快速体验")
                expect(page.locator(".ct-seat")).to_have_count(9)
                expect(page.locator(".st-key-club_fast input")).to_be_checked()
                shot("modes-small")
                click("板子")
                page.locator(".st-key-club_practice_role").get_by_role("combobox").click()
                page.get_by_role("option", name="狼人", exact=True).click()
                click("按此配置重开示例")
                check("练习 · 狼人")
                expect(page.locator(".st-key-club_pick_seat")).to_have_count(0)
                if not page.locator(".st-key-club_fast input").is_checked():
                    click("快速体验")
                card = page.get_by_role("button", name="按住看牌", exact=True)
                card.hover()
                page.mouse.down()
                try:
                    expect(page.get_by_role("button", name="已记住身份")).to_be_enabled()
                finally:
                    page.mouse.up()
                click("已记住身份")
                check("确认落刀")
                expect(page.locator(".mine.pack.acting")).to_have_attribute("data-seat", "1")
                expect(page.locator(".pack .claw")).to_have_count(3)
                click("空刀")
                click("确认空刀")
                check("狼队已行动")
                shot("practice-wolves")
                # Fast practice still observes each night handoff, including dawn.
                page.locator(".ct-seat.speaking").first.wait_for(timeout=65000)
                if page.locator(".ct-seat.speaking.mine").count():
                    click("结束发言")
                page.locator(".ct-seat.speaking:not(.mine)").first.wait_for()
                expect(page.locator(".mine")).to_have_attribute("data-seat", "1")
                page.get_by_role("button", name="自爆", exact=True).click()
                shot("practice-explode")
                click("确认自爆")
                check("第2夜")
    page.set_viewport_size({"width": 390, "height": 844})
    # Publish alongside the seeded table, then cancel only the new one.
    click("发布新活动")
    location = page.get_by_label("集合地点", exact=True)
    location.fill("模拟新场")
    publication = page.locator('.cp-picker[data-picker="club_publish"]')
    publication.get_by_role("button", name="9 人", exact=True).click()
    publication.get_by_role("button", name="机械狼通灵师", exact=True).click()
    expect(location).to_have_value("模拟新场")
    click("返回约局，保留草稿")
    check("青松桌游社")
    click("发布新活动")
    expect(location).to_have_value("模拟新场")
    expect(publication.get_by_role("button", name="机械狼通灵师")).to_have_attribute("aria-pressed", "true")
    click("发布活动")
    check("我发起的")
    check("模拟新场")
    expect(page.locator(".c-meet")).to_contain_text("机械狼通灵师 · 无警")
    expect(page.locator(".c-capacity")).to_contain_text("共 9 人")
    picker = page.locator('[data-testid="stSelectbox"]').filter(has_text="选择场次")
    adjust = page.get_by_text("调整本次活动", exact=True)
    expect(picker).to_contain_text("我发起的")
    # No extra click or refresh should be needed in either direction.
    click("法官")
    expect(adjust).to_have_count(0)
    expect(picker).to_contain_text("模拟新场")
    expect(picker).not_to_contain_text("我发起的")
    click("玩家")
    expect(adjust).to_be_visible()
    expect(picker).to_contain_text("我发起的")
    expect(picker).to_contain_text("模拟新场")
    click("调整本次活动")
    check("保存时间和地点")
    page.get_by_label("新集合地点", exact=True).fill("模拟新场二号厅")
    click("保存时间和地点")
    check("已更新，原名单和报名顺序保留")
    expect(picker).to_contain_text("模拟新场二号厅")
    expect(picker).to_contain_text("我发起的")
    shot("club-created")
    # Saving intentionally closes the old editor and resumes synchronization.
    click("调整本次活动")
    page.locator('[data-testid="stSelectbox"]').filter(has_text="其他操作").get_by_role("combobox").click()
    page.get_by_role("option", name="取消活动", exact=True).click()
    click("确认取消活动")
    click("确认调整")
    check("活动已取消")
    check("加入候补")
    # The direct action must belong to the new tentative state.
    page.set_viewport_size({"width": 320, "height": 760})
    click("先待定")
    check("已标记待定")
    click("确认加入候补")
    check("模拟青禾临时退出")
    click("我的")
    check("我的账号")
    page.get_by_role("button", name="先待定", exact=True).wait_for(state="hidden")
    expect(page.locator(".st-key-club_signup_card")).to_have_count(0)
    shot("club-account")
    click("约局")
    check("候补第 1 位")
    page.set_viewport_size({"width": 390, "height": 844})
    click("群主")
    click("成员与权限")
    click("活动代管 · 授权与撤销")
    picker = page.locator('[data-testid="stSelectbox"]').filter(has_text="指定已注册成员")
    picker.get_by_role("combobox").click()
    page.get_by_role("option", name="我", exact=True).click()
    click("授权 我 代管活动")
    check("已授权 我")
    click("法官")
    click("进入法官台")
    check("确认到场并锁定名单")
    final_picker = page.locator('.cp-picker[data-picker="event"]').filter(has_text="实际玩家人数")
    brief = page.locator(".club-brief")
    final_picker.get_by_role("button", name="11 人", exact=True).click()
    expect(brief).to_contain_text("11 人 · 预女猎守")
    final_picker.get_by_role("button", name="机械狼通灵师", exact=True).click()
    expect(brief).to_contain_text("11 人 · 机械狼通灵师")
    expect(brief).to_contain_text("双爆吞警徽")
    expect(brief).to_contain_text("守卫双边")
    expect(page.get_by_role("button", name="确认到场并锁定名单")).to_contain_text("11/11")
    final_picker.get_by_role("button", name="预女猎守", exact=True).click()
    expect(brief).to_contain_text("11 人 · 预女猎守")
    final_picker.get_by_role("button", name="12 人", exact=True).click()
    expect(page.get_by_role("button", name="确认到场并锁定名单")).to_contain_text("12/12")
    page.get_by_role("button", name="确认到场并锁定名单").click()
    check("夜间行动只存在法官设备")
    click("返回约局")
    check("名单已锁定")
    click("玩家")
    click("临时换人 · 重新开放")
    reopen = page.get_by_role("button", name="重新开放报名", exact=True)
    assert reopen.is_disabled()
    click("确认解除本次到场名单锁定")
    reopen.scroll_into_view_if_needed()
    shot("club-reopen")
    reopen.click()
    check("已重新开放报名")
    check("候补第 1 位")
    click("模拟青禾临时退出")
    check("已递补 · 等待排座")
    expect(page.locator(".c-roster .self")).to_have_count(1)
    click("法官")
    click("进入法官台")
    check("确认到场并锁定名单")
    page.get_by_role("button", name="确认到场并锁定名单").click()
    check("夜间行动只存在法官设备")
    inner = page.frame_locator('iframe[title="实体牌法官助手"]')

    def press(key, val=None):
        selector = f'[data-do="{key}"]'
        if val is not None:
            selector += f'[data-value="{val}"]'
        inner.locator(selector).first.click()

    inner.locator('[data-do="start"]').wait_for()
    shot("club-desk")
    click("离线主持 · 下载本局助手")
    with page.expect_download() as info:
        page.get_by_text("下载离线法官助手", exact=True).first.click()
    file = folder / "judge.html"
    info.value.save_as(file)
    offline = page.context.new_page()
    offline.goto(file.as_uri())
    offline.locator('[data-do="start"]').click()
    offline.locator('[data-do="seat"]').first.wait_for()
    offline.close()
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
    press("winner", "好人")
    press("finish")
    check("确认保存本局")
    press("image")
    inner.locator("dialog img").first.wait_for()
    inner.locator("dialog button").first.click()
    with page.expect_download() as info:
        press("json")
    result = folder / "outcome.json"
    info.value.save_as(result)
    press("clear")
    if os.getenv("SWV_DEMO_SHOTS"):
        shot("club-prompt")
    press("confirmClear")
    inner.locator('[data-do="start"]').wait_for()
    page.get_by_text("确认保存本局", exact=True).wait_for(state="hidden")
    click("上传对局记录")
    page.locator('input[type="file"]').set_input_files(str(result))
    check("确认保存本局")
    click("确认保存本局")
    check("已保存本局")
    click("复盘")
    check("保存战报 JSON")
    click("战绩")
    check("全部年份 · 2 局")
    shot("club-stats")
    click("退出体验")
    check("查看示例")
    for mode in ("体验自动法官", "体验电子牌真人法官"):
        if not page.get_by_text(mode, exact=True).is_visible():
            click("体验电子牌桌")
        click(mode)
        check("11 / 12 人已看牌")
        voice = page.get_by_role("button", name="开启语音", exact=True)
        if mode == "体验自动法官":
            click("声音 · 关闭")
            voice.click()
            check("本机正在播报")
            click("声音 · 开启")
            shot("club-cards")
        else:
            expect(voice).to_have_count(0)
        hold = page.get_by_role("button", name="按住看牌", exact=True)
        hold.hover()
        page.mouse.down()
        ready = page.get_by_role("button", name="已记住身份", exact=True)
        try:
            expect(ready).to_be_enabled()
        finally:
            page.mouse.up()
        ready.click()
        if mode == "体验自动法官":
            check("第1夜 · 守卫")
            check("确认守护")
            shot("club-auto")
            # Selecting the organizer by hand pins the perspective. Pause
            # stays restricted to this seat even in the example.
            page.locator(".st-key-club_pick_seat").get_by_role("combobox").click()
            page.get_by_role("option", name="01 号 · 我", exact=True).click()
            check("切到待操作座位")
            expect(hold).to_contain_text("01 号")
            click("设置")
            click("暂停对局")
            click("3 分钟")
            check("继续对局")
            check("声音 · 暂停")
            click("电子牌·真人")
            check("11 / 12 人已看牌")
            expect(page.get_by_role("button", name="关闭语音", exact=True)).to_have_count(0)
            click("电子牌·自动")
            expect(page.get_by_text("11 / 12 人已看牌")).to_have_count(0)
            check("继续对局")
            click("继续对局")
            check("第1夜 · 守卫")
            click("声音 · 关闭")
            voice.click()
            check("本机正在播报")
            click("声音 · 开启")
            check("自动跟随")
            check("声音 · 开启")
            check("确认守护")
            seats = page.locator("button.ct-seat")
            expect(seats).to_have_count(12)
            expect(page.locator(".ct-seats")).to_have_count(1)
            check("点头像选择对象")
            expect(page.get_by_role("button", name="确认守护")).to_be_disabled()
            seats.nth(5).click()
            expect(seats.nth(5)).to_have_attribute("aria-pressed", "true")
            seats.nth(8).click()
            expect(seats.nth(5)).to_have_attribute("aria-pressed", "false")
            expect(seats.nth(8)).to_have_attribute("aria-pressed", "true")
            check("已选 9 号")
            shot("club-pick")
            page.set_viewport_size({"width": 320, "height": 760})
            shot("club-pick-small")
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("button", name="确认守护", exact=True).click()
            page.get_by_text("第1夜 · 狼人", exact=True).wait_for(timeout=35000)
            check("确认落刀")
            expect(page.locator(".pack .claw")).to_have_count(4)
            expect(page.locator(".mine.pack.acting")).to_have_count(1)
            seats.nth(8).click()
            shot("club-wolf")
            click("确认落刀")
            check("狼队已行动")
            expect(page.locator(".pack .claw")).to_have_count(4)
            expect(page.locator(".outcome")).to_contain_text("09 号")
            page.get_by_text("第1夜 · 女巫", exact=True).wait_for(timeout=35000)
            click("今晚不用药")
            page.get_by_text("第1夜 · 预言家", exact=True).wait_for(timeout=35000)
            check("确认查验")
            page.locator("button.ct-seat:enabled").first.click()
            click("确认查验")
            check("已知晓，结束查验")
            expect(page.locator(".outcome.vision")).to_contain_text("阵营")
            shot("club-seer")
            # A late acknowledgment must keep both the result and the seat.
            check("等待操作")
            click("已知晓，结束查验")
            check("第1夜 · 猎人", timeout=25000)
            check("已知晓，结束查看")
            expect(page.locator(".outcome.hunter strong")).to_have_text("可开枪")
            shot("club-hunter")
            check("等待操作")
            click("已知晓，结束查看")
            check("确认上警选择", timeout=25000)
            expect(hold).to_contain_text("01 号")
            expect(page.locator(".ballot-meter")).to_contain_text("0 / 12")
            click("设置")
            check("暂停对局")
            click("关闭")
            click("返回约局")
            click("开启公共主持屏")
            check("公共主持屏")
            expect(hold).to_have_count(0)
            page.get_by_role("button", name="退出公屏并登出", exact=True).click()
        else:
            check("请听现场法官口令")
            selector = page.locator(".st-key-club_trial_seat")
            selector.get_by_role("combobox").click()
            page.get_by_role("option", name="真人法官", exact=True).click()
            check("仅本局法官能看全桌身份")
            judge = page.frame_locator('iframe[title="电子牌法官助手"]')
            judge.locator('[data-do="start"]').wait_for()
            expect(page.get_by_text("离线主持 · 下载本局助手")).to_have_count(0)
            judge.locator("#judge-audio summary").click()
            judge.get_by_role("button", name="开启语音").click()
            judge.get_by_text("本机正在播报", exact=False).wait_for()
            click("暂停对局")
            click("1 分钟")
            check("中场休息")
            expect(judge.locator("#judge-app")).to_be_hidden()
            click("继续对局")
            expect(judge.locator("#judge-app")).to_be_visible()
            shot("club-digital")
            judge.locator('[data-do="start"]').click()
            judge.get_by_text("守卫请睁眼", exact=False).first.wait_for()
            click("暂停对局")
            click("3 分钟")
            check("中场休息")
            click("继续对局")
            judge.locator("#break-clock").get_by_text("请闭眼", exact=False).wait_for()
            expect(judge.locator("#judge-app")).to_be_hidden()
            expect(judge.locator("#judge-app")).to_be_visible(timeout=14000)
            judge.get_by_text("守卫请睁眼", exact=False).first.wait_for()
            click("退出体验")
        check("查看示例")
    print("PASS auto and human electronic demo entry, role confirmation and public screen")
    print(
        "PASS member publishing, cancellation, signup, delegated reopening, promotion, relock, offline download, night, PNG, archive and totals"
    )


def main():
    with TemporaryDirectory() as temp, socket.socket() as sock:
        root = Path(temp)
        for pkg in ("agent", "engine", "service", "storage", "ui"):
            shutil.copytree(ROOT / pkg, root / pkg, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copyfile(ROOT / "app.py", root / "app.py")
        (root / ".streamlit").mkdir()
        shutil.copyfile(ROOT / ".streamlit" / "config.toml", root / ".streamlit" / "config.toml")
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "app.py",
                "--server.address=127.0.0.1",
                "--server.port=" + str(port),
                "--server.headless=true",
                "--browser.gatherUsageStats=false",
                "--server.fileWatcherType=none",
            ],
            cwd=root,
            env=dict(os.environ, HOME=temp, USERPROFILE=temp),
            stdout=subprocess.DEVNULL,
        )
        try:
            wait_for_server(proc, port)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel=os.getenv("SWV_BROWSER_CHANNEL") or None)
                page = browser.new_context(
                    viewport={"width": 390, "height": 844},
                    has_touch=True,
                    is_mobile=True,
                    color_scheme="dark",
                ).new_page()
                page.on("pageerror", lambda err: print("ERR", str(err)[:120]))
                try:
                    exercise(page, f"http://127.0.0.1:{port}/", root)
                except Exception:
                    print("Last demo screen", page.locator("body").inner_text()[-390:])
                    for f in page.frames[1:]:
                        print(f.name, f.locator("body").inner_text(timeout=1000)[-230:])
                    raise
                finally:
                    browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=12)


if __name__ == "__main__":
    main()

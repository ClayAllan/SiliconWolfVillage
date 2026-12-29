"""Exercise offline paper and an in-memory electronic judge with the real frame bridge.

    python tests/run_club_judge_browser.py
    # Set SWV_BROWSER_CHANNEL=chrome to use the locally installed browser.
"""
from __future__ import annotations

import os
import json
from pathlib import Path
import sys
import tempfile

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.club_boards import MECHANICAL, board_name, roles_for
from service.club_reports import parse_report
from ui.club_component import _judge_presets, _judge_source, judge_html


def play(page: Page, *actions):
    """Use seat numbers for seat taps and (action, value) for option buttons."""
    for step in actions:
        if isinstance(step, int):
            step = ("seat", step)
        if isinstance(step, tuple):
            action, value = step
            selector = f'[data-do="{action}"][data-value="{value}"]'
        else:
            selector = f'[data-do="{step}"]'
        page.locator(selector).first.click()
        if step in ("start", "next", "identify", "applyDay", "tally", "confirmTake") and page.locator("#eyes").is_visible():
            if page.evaluate("window.manualClock"):
                page.clock.fast_forward(3001)
            page.locator("#eyes").wait_for(state="hidden")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), step


def first_night(page, guard, knife, medicine):
    play(page, "start", 1, "identify", guard, "next",
         3, 4, 5, 6, "identify", knife, "next", 7, "identify", *medicine, "next",
         8, "identify", 3, "next", 9, "identify", "next")


def download_report(page):
    with page.expect_download() as pending:
        play(page, "json")
    return parse_report(pending.value.path().read_bytes())


def draft(page):
    return page.evaluate("JSON.parse(localStorage.getItem(localStorage.key(0)))")


def stage_layout(page: Page):
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    play(page, "start", 1)
    seats = page.locator(".stage .seat")
    assert seats.count() == 12
    boxes = seats.evaluate_all("items => items.map(item => item.getBoundingClientRect().toJSON())")
    core = page.locator(".stage-core").bounding_box()
    for index in range(6):
        left, right = boxes[index], boxes[11-index]
        assert left["right"] <= core["x"] and right["left"] >= core["x"] + core["width"]
        assert left["top"] == right["top"]
        assert left["bottom"] <= page.viewport_size["height"]
        if index:
            assert left["top"] > boxes[index-1]["bottom"]
    assert page.locator(".seat[aria-pressed=true] .ct-avatar").count() == 1


def ballot_recovery(page: Page):
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    first_night(page, 2, 2, [("drug", "poison"), 9])
    play(page, 3, 4, "withdraw", "elect", ("target", 3), ("voter", 2))
    # A duplicated voter or an ineligible vote from a stale draft must never be counted.
    original = draft(page)
    for changes in ({"ballots": original["state"]["ballots"] + [2]}, {"votes": {"3": 4}},
                    {"phase": "discussion", "reviewVoter": 2}, {"reviewVoter": 1},
                    {"votes": {"2": 8}}, {"votes": {"2": 3, "02": 4}}):
        broken = {**original, "state": {**original["state"], **changes}}
        page.evaluate("d=>localStorage.setItem(localStorage.key(0),JSON.stringify(d))", broken)
        page.reload()
        assert "无法读取草稿" in page.locator("#notice").inner_text()
        assert not page.locator('[data-do="tally"]').count()
    # Old snapshots have no outstanding dispute field.
    original["state"].pop("reviewVoter", None)
    page.evaluate("d=>localStorage.setItem(localStorage.key(0),JSON.stringify(d))", original)
    page.reload()
    play(page, "unlock")
    assert "3号 1票（2）" in page.locator("#page").inner_text()


def standalone(page: Page):
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    page.locator('[data-player="1"]').fill("02号")
    play(page, "start")
    assert page.locator("#notice").inner_text()
    page.locator('[data-player="1"]').fill("01号")
    first_night(page, 2, 2, [("drug", "save")])
    play(page, "skip")
    assert "2号出局" in page.locator("#page").inner_text()
    play(page, "next", "manual", 9, "applyDay")
    assert "猎人行动" in page.locator("#page").inner_text()
    play(page, 3, "next")
    assert page.locator('[data-do="seat"][data-value="2"]').is_disabled()
    play(page, "lock")
    assert page.locator("#page").is_hidden()
    page.reload()
    assert page.locator("#curtain").is_visible()
    play(page, "unlock", "undo")
    assert "猎人行动" in page.locator("#page").inner_text()
    assert page.locator('[data-do="seat"][data-value="3"]').get_attribute("aria-pressed") == "true"
    play(page, "next", "next", "next", "next", 4, "next", "next", "next")
    play(page, "end", ("winner", "好人"), "finish")
    report = download_report(page)
    assert report["winner"] == "好人" and len(report["players"]) == 12
    assert any("猎人" in line and "3" in line for line in report["timeline"]), report["timeline"]
    with page.expect_download() as image:
        play(page, "image")
    assert image.value.path().read_bytes().startswith(b"\x89PNG")
    play(page, "clear", "cancelClear")
    assert page.locator('[data-do="json"]').is_visible()
    play(page, "clear", "confirmClear")
    assert page.evaluate("localStorage.length") == 0


def pause_and_privacy(page: Page):
    page.add_init_script("""
        window.cues = [];
        window.addEventListener("club-cue", event => { window.cues.push(event.detail); });
    """)
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    play(page, "start")
    assert page.locator("body.dim").count()
    play(page, "dim")
    assert not page.locator("body.dim").count()
    play(page, 1, "identify", 2, "break")
    assert page.locator("#judge-app").is_hidden() and page.locator("#break").is_visible()
    assert "守卫" not in page.locator("body").inner_text()
    assert page.locator('[data-do="breakTime"]').count() == 4
    play(page, ("breakTime", 1), ("breakTime", 3))
    assert page.locator("#break-clock").inner_text().startswith(("03:", "04:"))
    # No wall-clock wait and no automatic resume after an overdue reminder.
    page.evaluate("() => {const now=Date.now(); Date.now=()=>now+246000}")
    page.locator("#break-clock").get_by_text("时间到").wait_for()
    assert page.locator("#judge-app").is_hidden()
    assert page.evaluate("window.cues.at(-1).breakPhase") == "overdue"
    play(page, "manualBreak", "resumeBreak")
    assert "闭眼" in page.locator("#break-tip").inner_text()
    assert page.locator("#resume-break").is_disabled()
    page.evaluate("() => {const now=Date.now(); Date.now=()=>now+8000}")
    play(page, "resumeBreak")
    assert page.locator('[data-do="seat"][data-value="2"]').get_attribute("aria-pressed") == "true"
    play(page, "next", 3, 4, 5, 6, "identify")
    assert page.locator(".stage .pack").count() == 4
    assert page.locator(".stage .seat.pack .ct-avatar").count() == 4
    play(page, 2, "next", 7, "identify", "next", 8, "identify", 3, "next", 9, "identify")
    assert page.locator(".stage .pack").count() == 0
    assert draft(page)["state"]["inspections"] == [{"day": 1, "seat": 3}]
    play(page, "next")
    assert page.locator("#break").is_hidden()
    assert not page.locator("body.dim").count()
    cues = page.evaluate("window.cues")
    assert all(set(cue) == {"phase", "paused", "breakPhase", "mechanical"} and not cue["mechanical"] for cue in cues)
    assert [cue["phase"] for cue in cues if cue["phase"] != "idle" and not cue["paused"]] == [
        "guard", "guard", "wolf", "witch", "seer", "hunter", "dawn"]
    play(page, "toggleTimer", "break", ("breakTime", 5))
    left = draft(page)["pause"]["left"]
    assert 0 < left <= 90_000
    page.reload()
    assert page.locator("#break").is_visible()
    play(page, "resumeBreak", "unlock")
    assert "警长竞选" in page.locator("#page").inner_text()
    assert page.locator("#clock").inner_text() != "时间到"


def exile_runoff(page: Page):
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    first_night(page, 2, 2, [])
    play(page, 1, "elect", "next", "toggleTimer", "break", ("breakTime", 1))
    page.evaluate("() => {const now=Date.now();Date.now=()=>now+66000}")
    page.locator("#break-clock").get_by_text("时间到").wait_for()
    play(page, "resumeBreak")
    assert page.locator("#clock").inner_text() != "时间到"
    assert "暂停计时" in page.locator("#page").inner_text()
    play(page, "ballots", ("target", 3), ("voter", 2), ("target", 4), ("voter", 6), "tally")
    assert "放逐 PK 发言" in page.locator("#page").inner_text()
    assert page.locator(".pk-seat").inner_text().startswith("3")
    play(page, "explode", 5, "applyDay")
    assert draft(page)["state"]["day"] == 2
    play(page, "undo", "undo", "next")
    assert page.locator(".pk-seat").inner_text().startswith("4")
    page.reload()
    play(page, "unlock", "next")
    assert "放逐 PK 复投" in page.locator("#page").inner_text()
    assert not page.locator('[data-do="explode"],[data-do="raceBoom"]').count()
    assert page.locator('[data-do="voter"]:enabled').count() == 10
    assert page.locator('[data-do="voter"][data-value="3"]').is_disabled()
    assert page.locator('[data-do="voter"][data-value="4"]').is_disabled()
    assert page.locator('[data-do="target"]').count() == 3
    play(page, ("target", 3), ("voter", 2), ("target", 4), ("voter", 6))
    original = draft(page)
    for patch in ({"votes": {"3": 4}}, {"ballots": [3, *original["state"]["ballots"][1:]]}):
        bad = {**original, "state": {**original["state"], **patch}}
        page.evaluate("v=>localStorage.setItem(localStorage.key(0),JSON.stringify(v))", bad)
        page.reload()
        assert "无法读取草稿" in page.locator("#notice").inner_text()
    page.evaluate("v=>localStorage.setItem(localStorage.key(0),JSON.stringify(v))", original)
    page.reload()
    play(page, "unlock", "tally")
    assert draft(page)["state"]["dead"] == []
    assert any("再次平票" in text for text in draft(page)["state"]["timeline"])
    play(page, "undo", ("voter", 1))
    assert "4号 2.5票" in page.locator("#page").inner_text()
    play(page, "tally")
    assert draft(page)["state"]["dead"] == [4]


def all_tied(page: Page):
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    page.locator('[data-config="size"]').select_option("8")
    page.locator('[data-config="board"]').select_option(value=board_name(8))
    play(page, "start", 1, 2, "identify", "next", 5, "identify", "next",
         6, "identify", 1, "next", 7, "identify", "next", "next", "ballots")
    for voter in range(1, 9):
        play(page, ("target", voter % 8 + 1), ("voter", voter))
    play(page, "tally")
    assert draft(page)["state"]["ballots"] == []
    page.reload()
    play(page, "unlock", "explode", 1, "applyDay")
    assert draft(page)["state"]["day"] == 2
    play(page, "undo", "undo")
    for seat in range(1, 9):
        assert page.locator(".pk-seat").inner_text().startswith(str(seat))
        play(page, "next")
    state = draft(page)["state"]
    assert state["day"] == 2 and state["dead"] == []
    assert any("无人可复投" in line for line in state["timeline"])


def fallback_eyes(page: Page):
    """The phone clock starts on the end event, not on submission to its TTS."""
    page.clock.install()
    page.set_content('<div class="table-widget"></div>')
    source = (ROOT / "ui/club_table_widgets/voice.js").read_text(encoding="utf8")
    page.add_script_tag(content=source.replace("export default function", "window.renderVoice = function"))
    page.evaluate("""() => {
        window.calls = [];
        Object.defineProperty(window, "speechSynthesis", {value: {
            getVoices: () => [{lang:"zh-CN",localService:true}],
            speak: u => { window.voice = u; calls.push([u.text, performance.now()]); },
            cancel: () => {}
        }});
        window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
        window.turn = (turn, text, paused = false) => renderVoice({
            parentElement:document.body, data:{turn, paused, breakPhase:"live", lines:[{text, clips:[]}]}
        });
        turn(1, "天黑请闭眼。守卫请睁眼。");
        document.querySelector("button").click();
    }""")
    page.clock.fast_forward(8000)
    assert page.evaluate("calls.map(c => c[0])") == ["天黑请闭眼。"]
    ended = page.evaluate("() => { voice.onend(); return performance.now(); }")
    page.clock.fast_forward(2500)
    assert page.evaluate("calls.length") == 1
    page.clock.fast_forward(550)
    assert page.evaluate("calls[1][0]") == "守卫请睁眼。"
    assert page.evaluate("calls[1][1]") - ended >= 2999
    page.evaluate('turn(2, "守卫请闭眼。狼人请睁眼。")')
    page.evaluate('() => { voice.onend(); turn(2, "", true); }')
    page.clock.fast_forward(4000)
    assert page.evaluate("calls.at(-1)[0]") == "守卫请闭眼。"
    page.evaluate('turn(3, "猎人请闭眼。")')
    page.evaluate('() => { voice.onend(); turn(4, "天亮了，请大家睁眼。"); }')
    page.clock.fast_forward(2500)
    assert page.evaluate("calls.at(-1)[0]") == "猎人请闭眼。"
    page.clock.fast_forward(550)
    assert page.evaluate("calls.at(-1)[0]") == "天亮了，请大家睁眼。"


def offline_voice(page: Page, directory: Path):
    from ui.club_voice import _bank

    _, clips = _bank()
    offline = directory / "voice.html"
    offline.write_text(judge_html(), encoding="utf-8")
    page.add_init_script("""
        window.played = [];
        window.scheduled = {};
        const start = AudioBufferSourceNode.prototype.start;
        AudioBufferSourceNode.prototype.start = function(...args) {
            start.apply(this, args);
            window.played.push(args[1]);
            window.scheduled[args[1]] = args[0];
        };
    """)
    page.goto(offline.as_uri())

    def heard(*names):
        offsets = [clips[name][0] for name in names]
        page.wait_for_function("n => played.includes(n)", arg=offsets[-1])
        played = page.evaluate("played.splice(0)")
        assert [n for n in played if n in offsets] == offsets, names
        if len(names) == 2:
            closing, opening = names
            start = page.evaluate("scheduled")
            end = start[str(clips[closing][0])] + clips[closing][1]
            assert start[str(clips[opening][0])] - end >= 2.9999
            accent = "birds" if opening == "dawn" else "fx" + opening.capitalize()
            assert start[str(clips[accent][0])] - end >= 2.9999

    page.locator("#judge-audio summary").click()
    page.get_by_role("button", name="开启语音").click()
    play(page, "start")
    heard("dark", "guard")
    play(page, 1, "identify", 2, "break", ("breakTime", 1))
    heard("closing")
    page.evaluate("() => {const now=Date.now(); Date.now=()=>now+6000}")
    heard("rest")
    page.evaluate("() => {const now=Date.now(); Date.now=()=>now+62000}")
    heard("breakDone")
    play(page, "resumeBreak")
    heard("resuming")
    page.evaluate("() => {const now=Date.now(); Date.now=()=>now+8000}")
    play(page, "resumeBreak")
    heard("guard")
    play(page, "next")
    heard("guardOff", "wolf")
    play(page, 3, 4, 5, 6, "identify", 2, "next")
    heard("wolfOff", "witch")
    play(page, 7, "identify", "next")
    heard("witchOff", "seer")
    play(page, 8, "identify", 3, "next")
    heard("seerOff", "hunter")
    play(page, 9, "identify", "next")
    heard("hunterOff", "dawn")


def event_copy(page: Page, directory: Path):
    seed = dict(event_id="fedcba9876543210", judge="测试员", board="预女猎守",
                players=[f"甲{i}" for i in range(1, 13)])
    offline = directory / "judge.html"
    offline.write_text(judge_html(seed), encoding="utf-8")
    page.goto(offline.as_uri())
    assert page.locator('[data-field="judge"]').is_editable() is False
    play(page, ("swap", 1), ("swap", 2))
    assert page.locator('[data-player="1"]').input_value() == "甲2"
    first_night(page, 2, 2, [("drug", "poison"), 9])
    play(page, 3, 4, "withdraw", "elect", ("target", 3), ("voter", 2), ("voter", 2))
    assert "重复点击" in page.locator("#page").inner_text()
    assert draft(page)["state"]["votes"] == {"2": 3}
    play(page, "keepVote", ("target", 4), ("voter", 2))
    assert "原票" in page.locator("#page").inner_text()
    assert not page.locator('[data-do="tally"],[data-do="target"]').count()
    assert page.locator("#undo").is_disabled()
    page.reload()
    play(page, "unlock")
    assert draft(page)["state"]["votes"] == {"2": 3}
    play(page, "keepVote", ("voter", 5), "tally")
    assert "PK" in page.locator("#page").inner_text()
    assert draft(page)["state"]["votes"] == {}
    assert page.locator('[data-do="raceBoom"]').count() == 1
    play(page, ("target", 3), ("voter", 2), ("target", 4), ("voter", 2), "changeVote")
    assert not page.locator('[data-do="raceBoom"]').count()
    assert draft(page)["state"]["votes"] == {"2": 4}
    assert "4号 1票（2）" in page.locator("#page").inner_text()
    play(page, "tally", "next")
    # Poisoned hunter skips the gun prompt. A sheriff vote breaks a 1:1 tie.
    play(page, "ballots", ("target", 3), ("voter", 4), ("target", 4), ("voter", 1))
    assert "1.5票" in page.locator("#page").inner_text()
    play(page, ("target", 5), ("voter", 4), "voidVote")
    assert "废票（4）" in page.locator("#page").inner_text()
    assert "1.5票" not in page.locator("#page").inner_text()
    play(page, ("target", 3), ("voter", 4), "changeVote", ("target", 0), ("voter", 5),
         ("target", 4), ("voter", 5), "voidVote", ("voter", 6), ("voter", 6), "removeVote")
    assert draft(page)["state"]["votes"] == {"4": 3, "1": 4, "5": -1}
    assert "3号 1.5票（4）" in page.locator("#page").inner_text()
    assert "废票（5）" in page.locator("#page").inner_text()
    assert "弃票（2、3、6、7、8、10、11、12）" in page.locator("#page").inner_text()
    play(page, "tally")
    assert page.locator('[data-do="seat"][data-value="2"]').is_disabled()
    assert page.locator('[data-do="seat"][data-value="3"]').is_disabled()
    play(page, "end", ("winner", "狼人"), "finish")
    result = download_report(page)
    assert result["event_id"] == seed["event_id"]
    assert result["judge"] == seed["judge"]
    assert result["players"][0] == {"name": "甲2", "role": "守卫"}
    assert any("毒杀" in item for item in result["timeline"])
    assert any("废票（5）" in item and "3号 1.5票（4）" in item for item in result["timeline"])
    assert not any("猎人带走" in item for item in result["timeline"])
    play(page, "image")
    assert page.locator("dialog img").first.evaluate("(el)=>el.complete && el.naturalWidth>0")


def smaller_boards(page: Page):
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    for count in (8, 9, 10, 11, 12):
        deck = roles_for(count)
        wolves = deck.count("狼人")
        page.locator('[data-config="size"]').select_option(str(count))
        page.locator('[data-config="board"]').select_option(value=board_name(count))
        assert ("无警长" in page.locator("#page").inner_text()) == (count < 10)
        page.locator('[data-config="election"]').select_option("no" if count == 10 else "yes")
        assert page.locator("[data-player]").count() == count
        play(page, "start")
        if "守卫" in deck:
            play(page, 8, "identify", "next")
        assert "狼人请睁眼" in page.locator("#page").inner_text()
        seats = page.locator(".stage .seat")
        boxes = seats.evaluate_all("items => items.map(item => item.getBoundingClientRect().toJSON())")
        assert len(boxes) == count
        left = (count + 1) // 2
        right_side = boxes[left:][::-1]
        assert all(a["right"] < b["left"] for a, b in zip(boxes[:left], right_side))
        assert abs(boxes[0]["top"] + boxes[left-1]["bottom"] -
                   right_side[0]["top"] - right_side[-1]["bottom"]) < 2
        play(page, *range(1, wolves + 1), "identify", 7, "next", 5, "identify", "next",
             6, "identify", 1, "next", 7, "identify", "next")
        assert draft(page)["state"]["phase"] == ("morning" if count == 10 else "election")
        if count in (8, 12):
            play(page, "raceBoom", 1, "applyDay")
            assert "自爆狼人遗言" in page.locator("#page").inner_text()
            assert "7号出局" not in page.locator("#page").inner_text()
            page.reload()
            play(page, "unlock", "next")
            assert "7号出局" in page.locator("#page").inner_text()
            play(page, "next")
            assert "猎人行动" in page.locator("#page").inner_text()
            play(page, 4, "next")
            assert "首夜出局者遗言" in page.locator("#page").inner_text()
            play(page, "next")
            assert draft(page)["state"]["day"] == 2
            if count == 12:
                play(page, "next")
            play(page, "next", "next", 2, "next", "next")
            if count == 12:
                assert "警长复选" in page.locator("#page").inner_text()
                assert page.locator('[data-do="seat"][data-value="1"]').is_disabled()
                play(page, "raceBoom", 2, "applyDay", "next")
            assert draft(page)["state"]["phase"] == "morning"
            assert any(("双爆" if count == 12 else "单爆") in x for x in draft(page)["state"]["timeline"])
        elif count == 9:
            play(page, 2, "elect")
            assert draft(page)["state"]["sheriff"] == 2
        elif count == 11:
            play(page, *range(1, 12), "elect")
            assert draft(page)["state"]["sheriff"] == 0
        play(page, "next")
        if count not in (8, 12):
            play(page, "next")  # The first-night hunter has not shot yet.
        assert draft(page)["state"]["phase"] == ("action" if count == 12 else "discussion")
        assert bool(page.locator('[data-do="electNow"]').count()) == (count not in (10, 12))
        play(page, "end", ("winner", "好人"), "finish")
        report = download_report(page)
        assert report["board"] == board_name(count)
        assert report.get("election", True) == (count != 10)
        assert sorted(p["role"] for p in report["players"]) == sorted(deck)
        play(page, "clear", "confirmClear")

    # An unpublished night victim can also explode before the announcement.
    page.locator('[data-config="size"]').select_option("8")
    page.locator('[data-config="board"]').select_option(value=board_name(8))
    page.locator('[data-config="election"]').select_option("yes")
    play(page, "start", 1, 2, "identify", 1, "next", 5, "identify", "next",
         6, "identify", 1, "next", 7, "identify", "next", "raceBoom", 1, "applyDay", "next")
    assert "1号出局" in page.locator("#page .banner h2").inner_text()
    assert draft(page)["state"]["dead"] == [1]
    play(page, "next")
    assert draft(page)["state"]["day"] == 2  # No duplicate last words.
    assert any("天亮，1号出局" in line for line in draft(page)["state"]["timeline"])


def smaller_mechanical_paper(page: Page):
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    # The raw HTML catalog and generated offline files must match.
    assert json.loads(page.locator("#club-presets").text_content()) == json.loads(_judge_presets())
    page.locator('[data-config="board"]').select_option(value=MECHANICAL)
    page.locator('[data-config="size"]').select_option("8")
    assert not page.locator('[data-do="start"]').count()
    assert "请重新选择板子" in page.locator("#page").inner_text()
    assert not page.locator('[data-config="board"] option', has_text=MECHANICAL).count()
    for count in (9, 10):
        page.locator('[data-config="size"]').select_option(str(count))
        page.locator('[data-config="board"]').select_option(value=MECHANICAL)
        assert ("无警长" in page.locator("#page").inner_text()) == (count == 9)
        if count == 9:
            page.locator('[data-config="election"]').select_option("yes")
        details = page.locator("#page details").text_content()
        assert "守卫" not in details and "单爆吞警徽" in details
        play(page, "start", 1, 2, "identify", 3, "identify")
        page.reload()
        play(page, "unlock", 4, "identify", 5, "identify", 6, "identify")
        assert "狼人请睁眼" in page.locator("#page").inner_text()
        assert page.locator(".seat.pack").count() == 2
        play(page, "next", "next", "next", 3, "next", "next", "next", "raceBoom", 1, "applyDay")
        state = draft(page)["state"]
        assert not state["reelect"] and "单爆吞警徽" in state["timeline"][-1]
        play(page, "next", "next")
        assert "狼人请睁眼" in page.locator("#page").inner_text()
        play(page, "end", ("winner", "好人"), "finish")
        report = download_report(page)
        assert report["board"] == MECHANICAL
        assert sorted(p["role"] for p in report["players"]) == sorted(roles_for(count, MECHANICAL))
        play(page, "clear", "confirmClear")


def smaller_mechanical_judge(page: Page):
    def deal(roles, snapshot=None):
        seed = dict(event_id="fedcba9876543210", round_id="1234567890abcdef", judge="测试员",
                    board=MECHANICAL, players=[f"成员{i}" for i in range(len(roles))],
                    roles=roles)
        page.set_content(_judge_source(seed, offline=False))
        page.evaluate("""draft => {
            window.manualClock = true;
            window.clubDraft = value => window.saved = value;
            window.clubRestore(draft);
        }""", snapshot)

    for count in (9, 10):
        cards = roles_for(count, MECHANICAL)
        deal(cards)
        assert ("无警长" in page.locator("#page").inner_text()) == (count == 9)
        play(page, "start")
        assert "狼人请睁眼" in page.locator("#page").inner_text()
        invalid = page.evaluate("saved")
        invalid["state"]["state"]["night"]["guard"] = 1
        deal(cards, invalid)
        assert "无法读取草稿" in page.locator("#notice").inner_text()
    cards = "守卫 狼人 狼人 狼人 机械狼 女巫 通灵师 猎人 平民 平民 平民".split()
    deal(cards)
    assert "守卫双边" in page.locator("#page").inner_text()
    play(page, "start", "next", "next", 1, "next", "next", 5, "next", "next", "next")
    saved = page.evaluate("saved")
    assert saved["state"]["state"]["inspections"][0]["role"] == "守卫"
    play(page, "raceBoom", 2, "applyDay", "next", "next", "next", "next", "next", "next",
         5, "next", "next", "next")
    assert "警长复选" in page.locator("#page").inner_text()
    play(page, "raceBoom", 3, "applyDay")
    assert "双爆吞警徽" in page.evaluate("saved.state.state.timeline.at(-1)")
    # The machine learned the guard but is not a second member of either good side.
    for dead, winner in (([6, 7, 8, 9, 10, 11], ""), ([1, 9, 10, 11], "狼人"),
                         ([1, 6, 7, 8], "狼人"), ([2, 3, 4, 5], "好人")):
        saved["state"]["state"].update(phase="morning", dead=dead)
        deal(cards, saved)
        play(page, "unlock", "next")
        if not winner:
            assert "白天讨论" in page.locator("#page").inner_text()
            play(page, "end")
            assert "待法官裁定" in page.locator("#page").inner_text()
        else:
            assert winner + "阵营胜利" in page.locator("#page").inner_text()


def mechanical_paper(page: Page, directory: Path):
    from ui.club_voice import _bank, _mechanical_bank
    clips = {**_bank()[1], **_mechanical_bank()[1]}
    board = "机械狼通灵师"
    seed = dict(event_id="fedcba9876543210", judge="测试员", board=board, election=False,
                players=[f"成员{i}" for i in range(1,13)])
    path = directory / "mechanical.html"
    path.write_text(judge_html(seed), encoding="utf-8")
    page.add_init_script("""
        window.cues = [];
        window.starts = [];
        const start = AudioBufferSourceNode.prototype.start;
        AudioBufferSourceNode.prototype.start = function(t, offset, ...args) {
            start.call(this, t, offset, ...args);
            starts.push([t, offset, this.buffer.duration]);
        };
        window.addEventListener("club-cue", e => { if (!e.detail.paused) cues.push(e.detail) });
    """)
    page.goto(path.as_uri())
    page.locator("#judge-audio summary").click()
    page.get_by_role("button", name="开启语音").click()
    play(page, "start", 1, "identify", 2, 3, 4, "identify", 5, "identify", 6, "identify",
         7, "identify", 8, "identify")
    assert page.locator("#page").get_by_text("守卫请睁眼").count()
    page.wait_for_function("n => starts.some(row => row[1] === n)", arg=clips["guard"][0])
    play(page, 9, "next")
    assert page.locator(".seat.pack").count() == 3
    play(page, 10, "next", 1, "next", "next", 5)
    assert "5 号 · 守卫" in page.locator("#page").inner_text()
    play(page, "next", "next", "next")
    cues = page.evaluate("cues")
    assert [x["phase"] for x in cues if x["phase"] != "idle"] == [
        "guard","wolf","mech","witch","medium","hunter","mechCheck","dawn"]
    assert all(set(x) == {"phase","paused","breakPhase","mechanical"} and x["mechanical"] for x in cues)
    starts = page.evaluate("starts")

    def scheduled(name, occurrence):
        offset, length = clips[name]
        time, duration = [(t, d) for t, off, d in starts if off == offset][occurrence]
        assert offset + length <= duration, name
        return time

    for closing, opening, effect, occurrence in [
        ("wolfOff", "mech", "fxMech", 0), ("mechOff", "witch", "fxWitch", 0),
        ("witchOff", "medium", "fxMedium", 0), ("mediumOff", "hunter", "fxHunter", 0),
        ("hunterOff", "mechCheck", "fxMech", -1), ("mechOff", "dawn", "birds", -1),
    ]:
        end = scheduled(closing, occurrence) + clips[closing][1]
        for name in (opening, effect):
            assert scheduled(name, occurrence) - end >= 2.9999, name
    page.get_by_role("button", name="关闭语音").click()
    play(page, "next", "explode")
    assert page.locator('[data-do="seat"][data-value="5"]').is_disabled()
    play(page, "undo", "manual", 2, "applyDay", "next", 9, "next", 8, "next",
         ("drug","poison"), 8, "next", 5, "next")
    assert "枪可用" in page.locator("#page").inner_text()
    play(page, "next", "next")
    assert draft(page)["state"]["dead"] == [10,2,9]
    page.reload()
    play(page, "unlock")
    assert draft(page)["state"]["machine"]["lastGuard"] == 8
    play(page, "end", ("winner","狼人"), "finish")
    report = download_report(page)
    assert report["board"] == board and report["players"][4]["role"] == "机械狼"
    assert any("机械狼守护" in entry for entry in report["timeline"])
    page.evaluate("""() => {
        window.roleColors = {};
        const draw = CanvasRenderingContext2D.prototype.fillText;
        CanvasRenderingContext2D.prototype.fillText = function(text, ...args) {
            if (["狼人", "机械狼", "通灵师"].includes(text)) roleColors[text] = this.fillStyle;
            draw.call(this, text, ...args);
        };
    }""")
    play(page, "image")
    colors = page.evaluate("roleColors")
    assert colors["机械狼"] == colors["狼人"] != colors["通灵师"]


def mechanical_judge(page: Page):
    seed = dict(event_id="fedcba9876543210", round_id="1234567890abcdef", judge="测试员",
                board="机械狼通灵师", election=False, players=[f"成员{i}" for i in range(1,13)],
                roles="守卫 狼人 狼人 狼人 机械狼 女巫 通灵师 猎人 平民 平民 平民 平民".split())

    def deal(snapshot=None):
        page.set_content(_judge_source(seed))
        page.evaluate("""draft => {
            window.manualClock = true;
            window.clubDraft = value => window.saved = value;
            window.clubRestore(draft);
        }""", snapshot)

    deal()
    play(page,"start","next",2,"next",2,"next","next",5,"next","next","next","next")
    assert page.evaluate("saved.state.state.inspections[0].role") == "狼人"
    play(page,"manual",3,"applyDay","next",4,"next","next","next",5,"next","next","next","next")
    play(page,"manual","applyDay",9,"next","next",10,"next")
    assert page.locator('[data-do="seat"][data-value="10"]').is_disabled()
    play(page,9,"next",("drug","save"))
    assert "刀口 9号、10号" in page.locator("#page").inner_text()
    assert page.locator(".seat:enabled").count() == 2
    play(page,10,"next",5,"next","next","next")
    saved = page.evaluate("saved")
    assert saved["state"]["state"]["dead"] == [2,3,4,9]
    assert saved["state"]["state"]["machine"]["pierced"]
    deal(saved)
    play(page,"unlock","next","manual","applyDay","next","next",11,"next")
    assert "女巫请睁眼" in page.locator("#page").inner_text()
    saved["state"]["state"]["machine"]["target"] = 5
    deal(saved)
    assert "无法读取草稿" in page.locator("#notice").inner_text()
    # A copied gun works on the learning night. Its target may also have a gun.
    deal()
    play(page,"start","next",5,"next",8,"next","next",5,"next","next","next","next")
    assert "机械狼开枪" in page.locator("#page").inner_text()
    play(page,8,"next")
    assert "猎人行动" in page.locator("#page").inner_text()
    # Poison takes precedence over a normal knife and prevents the copied shot.
    deal()
    play(page,"start","next",5,"next",8,"next",("drug","poison"),5,"next",5,"next","next")
    assert "中毒，禁止开枪" in page.locator("#page").inner_text()
    play(page,"next","next")
    assert "白天讨论" in page.locator("#page").inner_text()
    # A delayed disguise must not rewrite an earlier inspection. A copied
    # poison is independent of the witch and also disables the true hunter.
    deal()
    play(page,"start","next","next","next","next",5,"next","next","next","next","manual","applyDay")
    play(page,"next","next",6,"next","next",5,"next","next","next","next","manual","applyDay")
    assert page.evaluate("saved.state.state.inspections.map(x => x.role)") == ["机械狼","女巫"]
    play(page,"next","next",8,"next","next",5,"next")
    assert "中毒，禁止开枪" in page.locator("#page").inner_text()
    assert page.evaluate("saved.state.state.machine.poisonSpent && saved.state.state.poison")
    expired = page.evaluate("saved")
    for mismatch in ({"step":"6"}, {"night":{**expired["state"]["state"]["night"], "inherited":True}},
                     {"machine":{**expired["state"]["state"]["machine"], "poisonSpent":False}},
                     {"machine":{**expired["state"]["state"]["machine"], "day":3}}):
        draft_data = expired["state"]
        deal({**expired, "state":{**draft_data, "state":{**draft_data["state"], **mismatch}}})
        assert "无法读取草稿" in page.locator("#notice").inner_text()


def digital_frame(host: Page):
    seed = dict(event_id="fedcba9876543210", round_id="1234567890abcdef", judge="测试员",
                players=[f"成员{i}" for i in range(1, 13)],
                roles="守卫 平民 狼人 狼人 狼人 狼人 女巫 预言家 猎人 平民 平民 平民".split())
    try:
        judge_html(seed)
    except ValueError:
        pass
    else:
        raise AssertionError("An offline file must never contain a live electronic deal")
    bridge = (ROOT / "ui/assets/club_frame.js").read_text(encoding="utf-8").removeprefix("export default ")

    def load(payload, snapshot=None):
        host.set_content('<style>body{margin:0}</style><iframe style="display:block;width:100%;border:0"></iframe>')
        host.evaluate("""data => {
            window.sent = [];
            window.result = null;
            const render = (""" + bridge + """);
            render({
                data: new TextEncoder().encode(JSON.stringify(data)), parentElement: document.body,
                setTriggerValue: (key, value) => { if (key === 'draft') sent.push(JSON.parse(value)); },
                setStateValue: (key, value) => { if (key === 'report') window.result = value; }
            });
        }""", {"source": _judge_source(payload), "draft": snapshot})
        frame = host.main_frame.child_frames[0]
        frame.locator("#judge-app").wait_for(state="attached")
        frame.evaluate("""() => {
            window.storageAccess = 0;
            Object.defineProperty(window, 'localStorage', {get() {
                window.storageAccess++;
                throw Error('Unexpected local storage access');
            }});
        }""")
        return frame

    for changes in ({"roles": None}, {"board": "其他板子"}, {"roles": seed["roles"][:-1] + ["女巫"]},
                    {"election": 0}, {"players": seed["players"][:7], "roles": seed["roles"][:7]},
                    {"round_id": ""}, {"judge": seed["players"][0]}):
        page = load({**seed, **changes})
        assert "电子牌信息不完整" in page.locator("#judge-app").inner_text()
        assert not page.locator('[data-do="start"]').count()

    small = {**seed, "board": board_name(9), "players": seed["players"][:9], "roles": roles_for(9),
             "election": False}
    page = load(small)
    assert page.locator(".stage .seat").count() == 9
    assert not page.locator("[data-config]").count()
    play(page, "start")
    assert "狼人请睁眼" in page.locator("#page").inner_text()
    play(page, 8, "next", "next", 1, "next", "next")
    assert "8号出局" in page.locator("#page").inner_text()
    play(page, "next", "end", ("winner", "好人"), "finish")
    result = parse_report(host.evaluate("window.result").encode())
    assert result["election"] is False and result["board"] == board_name(9)
    snapshot = host.evaluate("sent.at(-1)")
    page = load({**small, "election": True}, snapshot)
    assert "无法读取草稿" in page.locator("#notice").inner_text()
    page = load(seed)
    assert "电子牌已发出" in page.locator("#page").inner_text()
    assert not page.locator("#pause").is_visible()
    assert not page.locator('[data-do="swap"]').count()
    assert page.locator('[data-player="1"]').is_editable() is False
    play(page, "start")
    assert "守卫请睁眼" in page.locator("#page").inner_text()
    assert not page.locator('[data-do="identify"]').count()
    play(page, 2, "next")
    assert "3号、4号、5号、6号" in page.locator("#page").inner_text()
    page.locator(".stage .pack").first.wait_for()
    page.evaluate("window.postMessage({type:'club-pause', paused:true}, '*')")
    assert page.locator("#break").is_hidden()
    host.evaluate("document.querySelector('iframe').contentWindow.postMessage({type:'club-pause',paused:true},'*')")
    page.locator("#break").wait_for()
    assert page.locator("#judge-app").is_hidden() and "狼人" not in page.locator("body").inner_text()
    play(page, "foldBreak")
    assert page.locator("#break-tip").is_hidden() and page.locator("#judge-app").is_hidden()
    host.evaluate("document.querySelector('iframe').contentWindow.postMessage({type:'club-pause',paused:true,resuming:true},'*')")
    page.locator("#break-clock").get_by_text("请闭眼", exact=False).wait_for()
    for _ in range(2):
        host.evaluate("document.querySelector('iframe').contentWindow.postMessage({type:'club-pause',paused:false},'*')")
    assert page.locator("#judge-app").is_hidden()
    assert "狼人" not in page.locator("body").inner_text()
    page.locator(".stage .pack").first.wait_for()
    original = host.evaluate("sent.at(-1)")
    assert original["round_id"] == seed["round_id"] and original["seq"] == 3
    assert page.evaluate("storageAccess") == 0
    # Even a copied draft, including undo history, cannot replace a new deal.
    saved = original["state"]
    changed_roles = {**saved["state"]["role"], "1": "平民", "2": "守卫"}
    for changes in ({"round_id": "0" * 16}, {"names": seed["players"][::-1]},
                    {"phase": "register"}, {"role": changed_roles}):
        broken = {**saved, "history": [{**saved["history"][0], **changes}]}
        page = load(seed, {**original, "state": broken})
        assert "无法读取草稿" in page.locator("#notice").inner_text()
        assert page.locator('[data-do="start"]').is_visible()
    page = load({**seed, "roles": seed["roles"][::-1]}, original)
    assert "无法读取草稿" in page.locator("#notice").inner_text()
    page = load({**seed, "round_id": "f" * 16}, original)
    assert page.locator('[data-do="start"]').is_visible()
    page = load(seed, original)
    assert page.locator("#curtain").is_visible()
    play(page, "unlock")
    assert "狼人请睁眼" in page.locator("#page").inner_text()
    play(page, 2, "next", ("drug", "save"), "next", 3)
    assert "狼人" in page.locator("#page .judge-lamp strong").inner_text()
    play(page, "next", "next", "skip")
    assert "2号出局" in page.locator("#page").inner_text()
    play(page, "next", "manual", 9, "applyDay", 3, "next")
    assert "守卫请睁眼" in page.locator("#page").inner_text()
    assert page.locator('[data-do="seat"][data-value="2"]').is_disabled()
    play(page, "end", ("winner", "好人"), "finish")
    with host.expect_download() as pending:
        play(page, "json")
    result = parse_report(pending.value.path().read_bytes())
    assert result == json.loads(host.evaluate("window.result"))
    assert result["players"] == [dict(name=n, role=r) for n, r in zip(seed["players"], seed["roles"])]
    assert result["event_id"] == seed["event_id"] and result["judge"] == seed["judge"]
    assert any("猎人" in entry and "3 号" in entry for entry in result["timeline"])
    play(page, "clear", "confirmClear")
    assert page.evaluate("storageAccess") == 0
    sent = host.evaluate("sent")
    assert [s["seq"] for s in sent] == list(range(original["seq"] + 1, sent[-1]["seq"] + 1))
    cleared = sent[-1]
    assert cleared["state"] is None and host.evaluate("window.result") is None
    page = load(seed, cleared)
    assert page.locator('[data-do="start"]').is_visible()
    play(page, "start")
    assert host.evaluate("sent.at(-1).seq") == cleared["seq"] + 1
    assert "守卫请睁眼" in page.locator("#page").inner_text()


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
        channel = os.getenv("SWV_BROWSER_CHANNEL", "chromium")
        browser = playwright.chromium.launch(channel=None if channel == "chromium" else channel)
        errors = []
        requests = []
        try:
            for width, exercise in ((320, stage_layout), (390, stage_layout), (1024, stage_layout), (320, standalone), (320, ballot_recovery), (390, event_copy),
                                    (320, smaller_boards), (320, digital_frame), (320, pause_and_privacy), (320, exile_runoff), (320, all_tied),
                                    (320, fallback_eyes), (320, offline_voice), (320, mechanical_paper),
                                    (320, smaller_mechanical_paper), (390, smaller_mechanical_judge),
                                    (390, mechanical_judge)):
                page = browser.new_page(
                    viewport={"width": width, "height": 816}, is_mobile=True, has_touch=True, offline=True
                )
                page.set_default_timeout(14_000)
                if exercise not in (digital_frame, fallback_eyes, offline_voice):
                    page.clock.install()
                    page.add_init_script("window.manualClock = true")
                page.on("pageerror", errors.append)
                page.on("request", lambda req: requests.append(req.url.split(":")[0]))
                if exercise in (event_copy, offline_voice, mechanical_paper):
                    exercise(page, Path(folder))
                else:
                    exercise(page)
                print(f"PASS {exercise.__name__} at {width} px")
                page.close()
            assert not errors, errors
            assert not ({"http", "https"} & set(requests)), requests
            print("PASS offline paper and in-memory digital judge, draft recovery, skills, voting and export")
        finally:
            browser.close()


if __name__ == "__main__":
    main()

"""Run an automatic table across independent mobile sessions on loopback only."""

from base64 import b64encode
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from run_local_browser import ROOT, button, wait_for_server


# This launcher exists only inside the disposable copy. No login shortcuts, frozen
# decks or synthetic users are shipped in the Streamlit app.
LAUNCHER = """
from hashlib import sha256
import secrets
from unittest.mock import patch

import streamlit as st

from engine.config import GAME_BOARDS
from service.club import Club, Identity, empty_club
from service.club_table import table_action, table_view
from storage.club_store import MemoryStore
from ui.club_desk import render_table


def act(club, who, eid, rid, action, value=None):
    token = table_view(club, who, eid, rid)["token"]
    table_action(club, who, eid, rid, token, action, value)


@st.cache_resource
def fixture():
    people = [Identity(f"成员{i}", secrets.token_urlsafe(32)) for i in range(1, 13)]
    data = empty_club()
    data["members"] = {p.name: sha256(p.key.encode()).hexdigest() for p in people}
    club = Club(MemoryStore(data), secrets.token_urlsafe(32), secrets.token_urlsafe(32))
    eid = club.create(people[0], "2027-01-09 18:30", "模拟厅", mode="auto")
    for p in people:
        club.signup(p, eid, "确定参加")
    rid = club.start(people[0], eid, [p.name for p in people])
    for seat, p in enumerate(people[2:], 3):
        act(club, p, eid, rid, "seat", seat)
        if seat != 12:
            act(club, p, eid, rid, "ready")
    return club, people, eid, rid


if st.query_params.get("play") == "club":
    from ui.club_ui import _demo, render_club

    if "club_examples" not in st.session_state:
        club, actors, eid = _demo("auto")
        st.session_state.club_examples = {"auto": (club, actors, eid)}
        st.session_state.club_example_start = "auto"
        rid = club.store.read()["events"][eid]["round_id"]
        act(club, actors["席位"][0], eid, rid, "read")
        game = club.tables.tables[eid].game

        def finish_on_fast(now):
            if game.fast_demo and not game.winner:
                game._game.day = 5
                game._remove([s for s, p in game._game.players.items() if p["role"] == "平民"])
                game._publish("昨夜出局的是4号、10号、11号、12号。")
                game._end_if_won(now)

        game.tick = finish_on_fast
    render_club()
    st.stop()

club, people, eid, rid = fixture()
page = st.query_params["fixture"]
if page == "deal":
    # Keep real seat ownership, readiness and validation. Fix only the shuffle
    # for the final confirmation, so seats 1 and 2 are always guard and wolf.
    deck = list(GAME_BOARDS["12人标准预女猎守"])
    deck.remove("守卫")
    deck.remove("狼人")
    with patch("service.club_table._deal", return_value=["守卫", "狼人"] + deck):
        act(club, people[-1], eid, rid, "ready")
    st.success("模拟就绪完成")
elif page == "read":
    for p in people[2:]:
        act(club, p, eid, rid, "read")
    st.success("模拟看牌完成")
else:
    who = people[{"creator": 0, "member": 1, "public": 0}[page]]
    event = club.store.read()["events"][eid]
    render_table(club, who, eid, event, demo=False, public=page == "public")
"""


def reveal(page, expected):
    hold = button(page, "按住看牌")
    ready = button(page, "已记住身份")
    expect(ready).to_be_disabled()
    face = page.locator(".wv-identity-face")
    expect(face).to_have_count(0)
    hold.hover()
    page.mouse.down()
    try:
        expect(face.locator("strong")).to_have_text(expected)
        expect(ready).to_be_enabled()
    finally:
        page.mouse.up()
    expect(face).to_have_count(0)


def exercise(browser, url):
    errors = []
    received = {}
    preflight = set()
    offsets = json.loads((ROOT / "ui/club_table_widgets/host.json").read_text(encoding="utf8"))

    def plays(page, clip):
        page.wait_for_function("offset => window.played.includes(offset)", arg=offsets[clip][0], timeout=13000)

    def check_eye_gap(page, closing, *following):
        # Compare times on Web Audio's clock, not wall-clock delays between
        # Playwright calls. The accent must also wait until eyes have closed.
        starts = page.evaluate("window.scheduled")
        start, _, duration = next(cue for cue in starts if cue[1] == offsets[closing][0])
        assert duration == offsets[closing][1]
        for clip in following:
            at = next(cue[0] for cue in starts if cue[1] == offsets[clip][0])
            assert at - start - duration >= 3 - 1e-6, (closing, clip, at - start - duration)

    # Inspect private markers in the actual Streamlit traffic as well as the
    # rendered DOM. Do not retain complete messages or dump them on failure.
    markers = ("1 号 · 守卫", "2 号 · 狼人", "狼队行动席位", "第1夜 · 空守")

    def visit(name):
        context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        page = context.new_page()
        # Observe real decoded audio starts without replacing the browser mixer.
        page.add_init_script("""
            window.played = [];
            window.scheduled = [];
            const proto = AudioBufferSourceNode.prototype;
            const start = proto.start;
            proto.start = function(...args) {
                const result = start.apply(this, args);
                window.played.push(args[1]);
                window.scheduled.push(args);
                return result;
            };
        """)
        received[page] = set()

        def inspect(frame):
            content = frame if isinstance(frame, str) else frame.decode("utf-8", errors="ignore")
            received[page].update(m for m in markers if m in content or json.dumps(m)[1:-1] in content)
            if '"preflight":{' in content:
                preflight.add(page)

        page.on("websocket", lambda ws: ws.on("framereceived", inspect))
        page.on("pageerror", lambda err: errors.append(type(err).__name__))
        page.goto(url + name, wait_until="domcontentloaded")
        return page

    def phase(page, text, timeout=16000):
        expect(page.locator(".ct-phase")).to_contain_text(text, timeout=timeout)

    creator, member, public = (visit(name) for name in ("creator", "member", "public"))
    for page in (creator, member, public):
        phase(page, "9 / 12 人就绪")
    phase(public, "公共主持屏")
    panel = creator.locator(".host-preflight")
    expect(panel.locator("summary")).to_have_text("已就绪 9/12 · 未选座 2 人 · 待就绪 1 人")
    panel.locator("summary").click()
    expect(panel.locator(".waiting div")).to_have_text(["未选座 · 成员1", "未选座 · 成员2", "待就绪 · 12 号 成员12"])
    for width, height in ((320, 720), (430, 900), (768, 1024), (1024, 768), (390, 844)):
        creator.set_viewport_size({"width": width, "height": height})
        assert panel.evaluate("e => e.scrollWidth <= e.clientWidth + 1")
        assert panel.locator("summary").bounding_box()["height"] >= 44
        assert panel.bounding_box()["y"] >= creator.locator(".field").evaluate("e => e.getBoundingClientRect().bottom - 1")
    for page in member, public:
        expect(page.locator(".host-preflight")).to_have_count(0)
    expect(button(member, "开启语音")).to_have_count(0)
    creator.get_by_text("声音 · 关闭", exact=True).click()
    expect(button(creator, "开启语音")).to_be_visible()
    assert not creator.evaluate("window.played.length")
    button(creator, "试听").click()
    plays(creator, "preview")
    plays(creator, "howl")
    expect(button(creator, "开启语音")).to_be_visible()
    expect(button(public, "01 号")).to_have_count(0)
    # Both clients act on a snapshot showing seat 1 vacant. Either may win.
    choices = [button(page, "01 号").element_handle() for page in (creator, member)]
    for choice in choices:
        choice.evaluate("el => el.click()")
    occupant = public.locator(".ct-seats > div").first.locator("b")
    expect(occupant).not_to_have_text("空位", timeout=16000)
    name = occupant.inner_text()
    assert name in ("成员1", "成员2")
    guard, wolf = (creator, member) if name == "成员1" else (member, creator)
    expect(button(guard, "01 号 · 我")).to_be_disabled()
    expect(button(wolf, "01 号 · " + name)).to_be_disabled()
    expect(button(wolf, "确认座位")).to_have_count(0)
    button(wolf, "02 号").click()
    for page in (guard, wolf):
        button(page, "确认座位").click()
    phase(public, "11 / 12 人就绪")
    expect(panel.locator("summary")).to_have_text("已就绪 11/12 · 未选座 0 人 · 待就绪 1 人")
    helper = visit("deal")
    helper.get_by_text("模拟就绪完成", exact=True).wait_for()
    phase(public, "0 / 12 人已看牌")
    expect(button(public, "按住看牌")).to_have_count(0)
    reveal(guard, markers[0])
    guard.reload(wait_until="domcontentloaded")
    reveal(guard, markers[0])
    reveal(wolf, markers[1])
    helper.goto(url + "read", wait_until="domcontentloaded")
    helper.get_by_text("模拟看牌完成", exact=True).wait_for()
    button(guard, "已记住身份").click()
    phase(public, "11 / 12 人已看牌")
    expect(panel.locator("summary")).to_have_text("待确认看牌 1 人")
    panel.locator("summary").click()
    expect(panel.locator(".waiting div")).to_have_text("待确认看牌 · 02 号 " + ("成员1" if wolf is creator else "成员2"))
    panel.locator("summary").click()
    if not creator.get_by_label("氛围音效").is_visible():
        creator.get_by_text("声音 · 关闭", exact=True).click()
    creator.get_by_label("氛围音效").uncheck()
    button(creator, "开启语音").click()
    plays(creator, "cards")
    phase(wolf, "11 / 12 人已看牌", timeout=20000)
    button(wolf, "已记住身份").click()
    expect(guard.locator('.village[data-phase="closing"] .ct-phase')).to_contain_text("请闭眼")
    expect(button(guard, "空守")).to_have_count(0)
    for page in (guard, wolf, public):
        phase(page, "第1夜 · 守卫")
    expect(panel).to_have_count(0)
    public.get_by_text("声音 · 关闭", exact=True).click()
    expect(button(public, "开启语音")).to_be_visible()
    plays(creator, "dark")
    plays(creator, "guard")
    check_eye_gap(creator, "dark", "guard")
    assert offsets["night"][0] not in creator.evaluate("window.played")
    creator.get_by_label("氛围音效").check()
    plays(creator, "night")
    assert not public.evaluate("window.played.length")
    expect(button(public, "本席操作")).to_have_count(0)
    for page in (member, public):
        expect(button(page, "暂停对局")).to_have_count(0)
    button(member, "申请暂停").click()
    button(member, "匿名申请暂停").click()
    expect(public.locator(".request")).to_have_count(0)
    button(creator, "同意 3 分钟").click()
    expect(button(creator, "重播口令")).to_be_disabled()
    for page in (member, public):
        phase(page, "已暂停")
        expect(button(page, "本席操作")).to_have_count(0)
    plays(creator, "closing")
    button(creator, "继续对局").click()
    plays(creator, "rest")
    plays(creator, "resuming")
    for page in (guard, wolf, public):
        phase(page, "第1夜 · 守卫")
    expect(button(guard, "空守")).to_be_visible()
    expect(button(wolf, "空守")).to_have_count(0)
    # Let the public minimum elapse. Only the anonymous recording should start,
    # exactly once. No timeout is allowed to replace a human choice.
    creator.wait_for_function("window.played.includes(0)", timeout=26500)
    phase(public, "等待操作")
    button(guard, "设置").click()
    guard.get_by_label("隐私保护模式").click()
    button(guard, "设置").click()
    expect(guard.get_by_label("隐私保护模式")).to_be_checked()
    button(guard, "关闭").click()
    expect(button(guard, "空守")).to_have_count(0)
    button(guard, "本席操作").click()
    expect(button(guard, "空守")).to_be_visible()
    assert creator.evaluate("window.played.filter(v => v === 0).length") == 1
    button(guard, "空守").click()
    button(guard, "确认守护").click()
    expect(wolf.locator('.village[data-phase="closing"] .ct-phase')).to_contain_text("请闭眼", timeout=12000)
    expect(button(wolf, "确认落刀")).to_have_count(0)
    expect(wolf.locator(".pack .mark .claw")).to_have_count(0)
    assert markers[2] not in received[wolf]
    phase(public, "第1夜 · 狼人", timeout=25000)
    phase(wolf, "第1夜 · 狼人")
    plays(creator, "wolf")
    plays(creator, "fxWolf")
    plays(creator, "guardOff")
    check_eye_gap(creator, "guardOff", "fxWolf", "wolf")
    assert creator.evaluate("window.played").count(offsets["guard"][0]) == 2
    # Simulate a mobile browser waking up. The cached turn must not be read
    # back before a server refresh, even if the turn happens to be unchanged.
    creator.evaluate("""
        () => {
            Object.defineProperty(document, "hidden", {value:true, configurable:true});
            document.dispatchEvent(new Event("visibilitychange"));
            delete document.hidden;
            document.dispatchEvent(new Event("visibilitychange"));
        }
    """)
    creator.wait_for_function("offset => window.played.filter(n => n === offset).length === 2",
                              arg=offsets["wolf"][0], timeout=12000)
    button(creator, "关闭语音").click()
    expect(creator.get_by_text("等待同步座位和进度", exact=False)).to_have_count(0)
    expect(button(creator, "本席操作")).to_be_enabled()
    if not button(wolf, "确认落刀").is_visible():
        button(wolf, "本席操作").click()
    wolf.get_by_text("狼队行动席位", exact=False).wait_for()
    expect(button(wolf, "确认落刀")).to_be_disabled()
    expect(wolf.locator(".pack .mark .claw")).to_have_count(4)
    expect(wolf.locator(".mine.pack.acting")).to_have_count(1)
    expect(public.locator(".mark")).to_have_count(0)
    wolf.locator('button[data-seat="8"]').click()
    button(wolf, "确认落刀").click()
    expect(wolf.locator(".outcome")).to_contain_text("08 号", timeout=10000)
    expect(public.locator(".outcome")).to_have_count(0)
    button(guard, "设置").click()
    expect(guard.get_by_label("隐私保护模式")).to_be_checked()
    button(guard, "关闭").click()
    for page in (guard, wolf, public, helper):
        expect(page.locator("[data-testid=stException]")).to_have_count(0)
        assert page.locator("[data-testid=stMain]").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    assert not errors, errors
    assert received[guard] == {markers[0], markers[3]}, received[guard]
    assert received[wolf] == {markers[1], markers[2]}, received[wolf]
    assert not received[public]
    assert preflight == {creator}
    print("PASS contested seats, private hands, reconnect, public screen, 12 reads, pause and night handoffs")


def exercise_result(browser, url):
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page.add_init_script("""
        window.played = [];
        const start = AudioBufferSourceNode.prototype.start;
        AudioBufferSourceNode.prototype.start = function(...args) {
            start.apply(this, args);
            window.played.push(args[1]);
        };
    """)
    page.goto(url + "?play=club")
    page.get_by_text("声音 · 关闭", exact=True).click()
    button(page, "开启语音").click()
    offsets = json.loads((ROOT / "ui/club_table_widgets/host.json").read_text(encoding="utf8"))
    page.wait_for_function("n => played.includes(n)", arg=offsets["guard"][0], timeout=12000)
    page.get_by_text("快速体验", exact=True).click()
    reveal_report = button(page, "揭晓身份与战报")
    expect(reveal_report).to_be_visible()
    expect(page.locator(".st-key-club_follow_bar")).to_have_count(0)
    page.wait_for_function("n => played.includes(n)", arg=offsets["evil"][0], timeout=12000)
    expected = ["dead", "s4", "s10", "s11", "s12", "evil"]
    assert page.evaluate("played.slice(-6)") == [offsets[k][0] for k in expected]
    for width in (320, 360, 390, 430):
        page.set_viewport_size({"width": width, "height": 844})
        field = page.locator(".village[data-phase=ended] .field")
        expect(field).to_contain_text("战报已保存")
        assert field.bounding_box()["width"] > width * .9
        assert field.locator(".center").bounding_box()["width"] > width * .68
        for selector in (".badge", "h2", ".ct-phase p"):
            assert field.locator(selector).evaluate("""el => {
                const range = document.createRange();
                range.selectNodeContents(el);
                return range.getClientRects().length === 1;
            }""")
    button(page, "刷新").click()
    expect(reveal_report).to_be_visible()
    reveal_report.click()
    expect(page.get_by_text("保存战报 JSON", exact=True)).to_be_visible()
    page.wait_for_timeout(3200)  # past two previous table poll deadlines
    expect(page.locator(".village, .st-key-club_follow_bar")).to_have_count(0)
    expect(page.locator("[data-testid=stException]")).to_have_count(0)
    expect(page.get_by_text("往期对局", exact=True)).to_be_visible()
    assert page.evaluate("n => played.filter(x => x === n).length", offsets["evil"][0]) == 1
    page.close()
    print("PASS mobile result, single winner announcement, refresh and stable recap")


def exercise_seat_speech(browser):
    """Without a downloadable bank, prefer local Mandarin and read whole seat numbers."""
    page = browser.new_page()
    page.set_content('<div class="table-widget"></div>')
    script = (ROOT / "ui/club_table_widgets/voice.js").read_text(encoding="utf8")
    page.add_script_tag(content=script.replace("export default function", "window.renderVoice = function"))
    page.evaluate("""() => {
        Object.defineProperty(window, "speechSynthesis", {value: {
            getVoices: () => [{lang:"zh-CN",localService:false}, {lang:"zh-HK",localService:true},
                              {lang:"zh-CN",localService:true}],
            cancel: () => {},
            speak: u => { window.utterance = u; window.spoken = [u.text, u.voice.lang, u.voice.localService]; }
        }});
        window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
        renderVoice({parentElement: document.body, data: {turn:1, lines:[
            {text:"昨夜出局的是4号、10号、11号、12号。",clips:["dead","s4","s10","s11","s12"]},
            {text:"请出局玩家查看手机，其他玩家稍候。",clips:["death"]}
        ]}});
    }""")
    page.locator("summary").click()
    button(page, "开启语音").click()
    page.wait_for_function("window.spoken", timeout=3000)
    assert page.evaluate("spoken") == ["昨夜出局的是四号、十号、十一号、十二号。", "zh-CN", True]
    page.evaluate("""() => {
        for (const turn of [2,3]) renderVoice({parentElement:document.body,
            data:{turn,lines:[{text:turn+"号发言。",clips:[]}]}});
    }""")
    assert page.evaluate("spoken[0]").startswith("昨夜出局")
    page.evaluate("utterance.onend()")
    assert page.evaluate("spoken[0]") == "三号发言。"
    # Simulate a slow local closing call. The dawn turn has already passed
    # by the time the device finishes saying "close your eyes".
    page.evaluate("""() => {
        const send = (turn, lines) => renderVoice({parentElement:document.body, data:{turn,lines}});
        send(4,[{text:"猎人请闭眼。",clips:["hunterOff"]}]);
        window.advanceDawn = () => {
            send(5,[{text:"天亮了，请大家睁眼。",clips:["dawn"]},
                    {text:"昨夜出局的是12号。",clips:["dead","s12"]},
                    {text:"请出局玩家查看手机，其他玩家稍候。",clips:["death"]}]);
            send(6,[{text:"请12号进行遗言。",clips:["s12","last"]}]);
        };
    }""")
    page.wait_for_function("spoken[0] === '猎人请闭眼。'")
    page.evaluate("advanceDawn(); utterance.onend()")
    assert page.evaluate("spoken[0]") == "猎人请闭眼。"
    page.wait_for_function("spoken[0] === '天亮了，请大家睁眼。昨夜出局的是十二号。'", timeout=5500)
    page.evaluate("utterance.onend()")
    assert page.evaluate("spoken[0]") == "请十二号进行遗言。"
    # A late failure loading the recorded close must preserve the report
    # received during decoding, even if the local voice starts a turn later.
    page.evaluate("""() => {
        window.AudioContext = class {
            state = "running";
            decodeAudioData() {
                return new Promise((resolve, reject) => { window.failDecode = reject; });
            }
        };
        renderVoice({parentElement:document.body, data:{turn:7, url:"data:audio/mpeg;base64,AA==",
            lines:[{text:"机械狼请闭眼。", clips:["mechOff"]}]}});
    }""")
    page.wait_for_function("!!window.failDecode")
    page.evaluate("""() => {
        renderVoice({parentElement:document.body, data:{turn:8,
            lines:[{text:"昨夜是平安夜。", clips:["safe"]}]}});
        failDecode();
    }""")
    page.wait_for_function("spoken[0] === '机械狼请闭眼。'")
    page.evaluate("""() => {
        renderVoice({parentElement:document.body, data:{turn:9,
            lines:[{text:"请8号发言。", clips:["s8","speak"]}]}});
        utterance.onend();
    }""")
    page.wait_for_function("spoken[0] === '昨夜是平安夜。'", timeout=5500)
    page.evaluate("utterance.onend()")
    assert page.evaluate("spoken[0]") == "请八号发言。"
    page.close()


def exercise_recovery(browser):
    """Exercise denied browser capabilities and a tab waking on obsolete data."""
    page = browser.new_page()
    page.set_content('<div class="table-widget"></div>')
    script = (ROOT / "ui/club_table_widgets/voice.js").read_text(encoding="utf8")
    page.add_script_tag(content=script.replace("export default function", "window.renderVoice = function"))
    page.evaluate("""() => {
        window.spoken = [];
        window.wakes = [];
        Object.defineProperty(navigator, "wakeLock", {value: {request: async () => {
            window.denied = true;
            throw new DOMException("screen", "NotAllowedError");
        }}});
        Object.defineProperty(window, "speechSynthesis", {value: {
            getVoices: () => [{lang:"zh-CN",localService:true}],
            cancel: () => {},
            speak: u => spoken.push(u.text)
        }});
        window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
        window.show = (sync, turn, text) => renderVoice({
            parentElement:document.body, data:{sync, turn, lines:[{text, clips:[]}]},
            setTriggerValue:key => wakes.push(key)
        });
        window.wake = () => {
            Object.defineProperty(document, "hidden", {value:true, configurable:true});
            document.dispatchEvent(new Event("visibilitychange"));
            delete document.hidden;
            document.dispatchEvent(new Event("visibilitychange"));
        };
        show(0, 1, "旧口令");
    }""")
    page.locator("summary").click()
    button(page, "开启语音").click()
    expect(page.get_by_text("请保持亮屏", exact=False)).to_be_visible()
    assert page.evaluate("!!window.denied && spoken.join() === '旧口令'")
    page.evaluate("wake(); show(0, 1, '旧口令')")
    expect(button(page, "重播口令")).to_be_disabled()
    assert page.evaluate("spoken") == ["旧口令"]
    page.evaluate("show(1, 2, '新口令')")
    assert page.evaluate("spoken") == ["旧口令", "新口令"]
    # Replaying manually or re-enabling a muted speaker after sleep must
    # not read a stale instruction while the network is catching up.
    button(page, "关闭语音").click()
    page.evaluate("wake()")
    expect(button(page, "重播口令")).to_be_disabled(timeout=1000)
    expect(button(page, "开启语音")).to_be_disabled()
    page.evaluate("show(2, 3, '当前口令')")
    expect(button(page, "开启语音")).to_be_enabled()
    assert page.evaluate("spoken") == ["旧口令", "新口令"]
    page.evaluate("window.dispatchEvent(new Event('offline'))")
    expect(button(page, "重播口令")).to_be_disabled()
    page.evaluate("window.dispatchEvent(new Event('online')); show(3, 4, '恢复口令')")
    expect(button(page, "重播口令")).to_be_enabled()
    assert page.evaluate("wakes") == ["sync", "sync", "sync"]
    page.evaluate("""() => {
        speechSynthesis.getVoices = () => [];
        window.AudioContext = class {
            state = "suspended";
            async resume() { throw new DOMException("audio", "NotAllowedError"); }
        };
        renderVoice({parentElement:document.body, data:{turn:4, url:"data:audio/mpeg;base64,AA==",
            lines:[{text:"屏幕口令", clips:[]}]}});
    }""")
    button(page, "试听").click()
    expect(page.get_by_text("请按屏幕口令主持", exact=False)).to_be_visible()
    expect(button(page, "开启语音")).to_be_enabled()
    page.close()
    print("PASS wake lock and audio denial, fresh voice after sleep, no stale muted replay")


def exercise_morning_audio(browser):
    """Use the real sprite and verify completion, not just scheduled starts."""
    assets = ROOT / "ui/club_table_widgets"
    page = browser.new_page()
    page.set_content('<div class="table-widget"></div>')
    script = (assets / "voice.js").read_text(encoding="utf8")
    page.add_script_tag(content=script.replace("export default function", "window.renderVoice = function"))
    page.evaluate("""bank => {
        const entries = Object.entries(bank.clips);
        window.started = []; window.finished = []; window.stopped = [];
        const proto = AudioBufferSourceNode.prototype, start = proto.start, stop = proto.stop;
        proto.start = function(t, offset, length) {
            this.clip = entries.find(([, v]) => v[0] === offset)[0];
            started.push(this.clip);
            this.addEventListener("ended", () => finished.push(this.clip));
            return start.call(this, t, offset, length);
        };
        proto.stop = function(...args) { stopped.push(this.clip); return stop.apply(this,args); };
        window.send = (turn, clips, flags={}) => renderVoice({parentElement:document.body,
            data:{...bank, turn, lines:clips.map(ids=>({text:"公开口令。",clips:ids})), ...flags}});
        send(1, [["dawn"],["dead","s4","s12"],["death"]]);
    }""", {"clips": json.loads((assets / "host.json").read_text(encoding="utf8")),
           "url": "data:audio/mpeg;base64," + b64encode((assets / "host.mp3").read_bytes()).decode()})
    page.locator("summary").click()
    button(page, "开启语音").click()
    page.wait_for_function("started.includes('s12')")
    page.evaluate("send(2, [['last']]); send(3, [['speak']])")
    assert not page.evaluate("started.includes('speak')")
    page.wait_for_function("started.includes('speak')", timeout=12000)
    assert page.evaluate("finished.filter(x=>['dead','s4','s12'].includes(x))") == ["dead","s4","s12"]
    assert not page.evaluate("stopped.some(x=>['dead','s4','s12'].includes(x)) || started.includes('last')")
    page.evaluate("send(4, [['safe']]); send(5, [['order']])")
    page.wait_for_function("started.includes('order')", timeout=5000)
    assert page.evaluate("finished.includes('safe') && !stopped.includes('safe')")
    page.evaluate("send(6, [['dead','s10']])")
    page.wait_for_function("started.includes('s10')")
    page.evaluate("send(7, [['last']]); send(7, [], {paused:true,breakPhase:'rest'})")
    page.wait_for_function("started.includes('rest')")
    assert page.evaluate("stopped.includes('s10') && !started.includes('last')")
    page.close()
    print("PASS complete morning numbers, quiet night, latest turn and pause priority")


def exercise_board(browser):
    """Run the shipped widget against isolated turn projections, with no server commands."""
    page = browser.new_page(viewport={"width": 320, "height": 760}, has_touch=True)
    assets = ROOT / "ui" / "club_table_widgets"
    page.set_content('<meta name="viewport" content="width=device-width"><div class="table-widget"></div>')
    for css in ("widgets.css", "seats.css"):
        page.add_style_tag(path=assets / css)
    script = (assets / "hand.js").read_text(encoding="utf-8")
    page.add_script_tag(content=script.replace("export default function", "window.mount = function"))
    page.set_default_timeout(3000)

    def action(kind, label, *choices):
        return dict(action=kind, label=label, choices=[dict(value=n, label=text) for n, text in choices])

    def show(*actions, night=True, **attrs):
        phase = actions[0]["action"] if actions else "idle"
        projection = dict(
            stage="playing", automatic=True, phase=phase, seat=1, playing=True,
            night=night, back="<img>", actions=actions, scope=phase,
            private=["仅自己可见"], seats=[
                dict(n=n, name="<i>甲</i>" if n == 1 else f"玩家{n}", status="", style="")
                for n in range(1, 13)
            ],
        )
        projection.update(attrs)
        page.evaluate("""data => {
            window.cleanup?.();
            window.moves ??= [];
            window.cleanup = mount({data, parentElement:document.body,
                setTriggerValue: (key, value) => {
                    if (key === "wake") (window.wakes ??= []).push(value);
                    else moves.push(value);
                }});
        }""", projection)

    def move(kind, value):
        assert page.evaluate("moves") == [dict(action=kind, value=value)]
        page.evaluate("moves = []")

    buttons = page.locator("button.ct-seat")

    def seat(n):
        return buttons.nth(n - 1)

    ballot = action("vote", "确认投票", (3, "3号"), (8, "8号"), (0, "弃票"))
    show(ballot, night=False)
    expect(buttons).to_have_count(12)
    expect(seat(1)).to_be_disabled()
    boxes = [seat(n).bounding_box() for n in range(1, 13)]
    for i in range(6):
        assert boxes[i]["x"] < boxes[11-i]["x"]
        assert abs(boxes[i]["y"] - boxes[11-i]["y"]) < 1
        if i:
            assert boxes[i-1]["y"] < boxes[i]["y"]
    expect(seat(1)).to_have_text("1我·<i>甲</i>")
    seat(3).tap()
    private = page.get_by_text("仅自己可见")
    expect(private).to_have_count(0)
    seat(8).tap()
    expect(private).to_have_count(0)
    show(ballot, night=False)  # Same turn, fresh projection.
    expect(private).to_have_count(0)
    expect(seat(8)).to_have_attribute("aria-pressed", "true")
    expect(seat(3)).to_have_attribute("aria-pressed", "false")
    assert not page.evaluate("moves")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(page.get_by_text("仅自己可见")).to_have_count(0)
    expect(buttons).to_have_count(0)
    button(page, "本席操作").tap()
    expect(private).to_be_visible()
    button(page, "隐藏本席操作").tap()
    expect(private).to_have_count(0)
    show(action("speak", "结束发言"), night=False)
    show(ballot, night=False)
    seat(3).tap()
    expect(private).to_have_count(0)
    button(page, "确认投票").tap()
    expect(private).to_have_count(0)
    move("vote", 3)

    # No receipt has arrived yet. A timeout must not claim the vote failed,
    # and backgrounding the tab must never resubmit or expose the old ballot.
    expect(page.get_by_text("操作结果未确认", exact=False)).to_be_visible(timeout=8000)
    assert not page.evaluate("moves")
    page.evaluate("""() => {
        Object.defineProperty(document, "hidden", {value:true, configurable:true});
        document.dispatchEvent(new Event("visibilitychange"));
        delete document.hidden;
        document.dispatchEvent(new Event("visibilitychange"));
    }""")
    expect(page.get_by_text("等待同步", exact=False)).to_be_visible(timeout=1000)
    expect(button(page, "本席操作")).to_be_disabled()
    assert not page.evaluate("moves")
    assert page.evaluate("wakes") == [True]

    show(action("antidote", "使用解药", (2, "救2号")), action("poison", "使用毒药", (3, "3号")),
         action("skip", "今晚不用药"))
    expect(buttons).to_have_count(12)
    expect(private).to_have_count(0)
    expect(seat(3)).to_be_disabled()
    seat(2).tap()
    button(page, "毒药").tap()
    expect(seat(2)).to_be_disabled()
    expect(button(page, "使用毒药")).to_be_disabled()
    seat(3).tap()
    button(page, "使用毒药").tap()
    move("poison", 3)

    for kind, label, final in (("shoot", "确认猎人行动", "确认向 2 号开枪"),
                               ("transfer", "处理警徽", "确认将警徽交给 2 号")):
        show(action(kind, label, (2, "2号")))
        seat(2).tap()
        button(page, label).tap()
        assert not page.evaluate("moves")
        button(page, "取消").tap()
        button(page, label).tap()
        button(page, final).tap()
        move(kind, 2)

    show(action("join", "确认上警选择", (1, "上警"), (0, "不上警")), action("explode", "自爆"), night=False)
    expect(button(page, "上警")).to_be_visible()
    expect(button(page, "自爆")).to_be_visible()
    expect(private).to_have_count(0)
    expect(buttons).to_have_count(0)
    button(page, "上警").tap()
    button(page, "自爆").tap()
    expect(button(page, "确认上警选择")).to_be_disabled()
    button(page, "取消").tap()
    button(page, "确认上警选择").tap()
    move("join", 1)
    show(action("explode", "自爆"), night=False, phase="join", scope="joined", submitted=True)
    button(page, "自爆").tap()
    button(page, "确认自爆").tap()
    move("explode", None)
    show(action("explode", "自爆"), night=False, phase="speech", scope="speaking", speaker=2)
    expect(button(page, "自爆")).to_be_visible()

    show(action("explode", "自爆"), night=False, phase="exile_pk", scope="pk", speaker=2)
    expect(page.locator(".blast .explode")).to_be_visible()
    expect(page.locator(".mine.acting")).to_have_count(0)
    show(action("seer", "确认查验", (3, "3号")), phase="seer", scope="later",
         roleInfo={"kind": "seer", "checks": [{"round": 1, "target": 3, "camp": "好人"}]},
         marks={"3": "好人"})
    expect(page.locator(".mark")).to_have_text("好人")
    seat(3).tap()
    button(page, "确认查验").tap()
    expect(page.locator(".guide")).to_contain_text("第 1 夜已验为好人")
    button(page, "仍要查验 3 号").tap()
    move("seer", 3)
    show(action("wolf", "确认落刀", (2, "2号"), (0, "空刀")), marks={"3": "狼队"})
    expect(page.locator(".pack .claw")).to_have_count(1)
    expect(page.get_by_text("意向", exact=False)).to_have_count(0)
    seat(2).tap()
    button(page, "空刀").tap()
    button(page, "确认空刀").tap()
    move("wolf", 0)
    show(phase="wolf", scope="accepted", submitted=True, result=dict(kind="wolf", target=0))
    expect(page.locator(".outcome")).to_contain_text("空刀")
    expect(button(page, "确认落刀")).to_have_count(0)

    ack = action("ack_seer", "已知晓，结束查验")
    show(ack, phase="seer", scope="checked", result=dict(kind="seer", target=3, camp="好人"),
         marks={"3": "好人", "4": "狼人"})
    expect(page.locator(".vision")).to_contain_text("03 号 · 玩家3")
    expect(page.locator(".mark")).to_have_text("好人")
    expect(private).to_have_count(0)
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(page.locator(".outcome,.mark")).to_have_count(0)
    assert not page.evaluate("moves")
    button(page, "本席操作").tap()
    expect(page.locator(".mark")).to_have_count(2)
    button(page, ack["label"]).tap()
    move("ack_seer", None)
    show(action("seer", "确认查验", (2, "2号")), scope="next-seer", marks={"3": "好人"})
    expect(button(page, "确认查验")).to_be_visible()
    expect(page.locator(".mark")).to_have_count(0)
    button(page, "本席操作").tap()
    expect(page.locator(".mark")).to_have_text("好人")
    button(page, "隐藏本席操作").tap()
    expect(page.locator(".mark")).to_have_count(0)
    hunter = action("ack_hunter", "已知晓，结束查看")
    show(hunter, phase="hunter", scope="hunter", result=dict(kind="hunter", canShoot=False))
    expect(page.locator(".hunter.negative strong")).to_have_text("不可开枪")
    expect(page.locator(".mark")).to_have_count(0)
    button(page, "设置").tap()
    page.get_by_label("隐私保护模式").tap()
    show(hunter, phase="hunter", scope="another-night", result=dict(kind="hunter", canShoot=True))
    expect(page.locator(".outcome")).to_have_count(0)
    expect(private).to_have_count(0)
    button(page, "本席操作").tap()
    expect(page.locator(".hunter strong")).to_have_text("可开枪")
    button(page, hunter["label"]).tap()
    move("ack_hunter", None)
    show(action("explode", "自爆"), phase="speech", scope="hidden", night=False)
    expect(button(page, "自爆")).to_have_count(0)
    button(page, "本席操作").tap()
    expect(button(page, "自爆")).to_be_visible()
    show(ballot, night=False)
    expect(buttons).to_have_count(0)
    button(page, "本席操作").tap()
    expect(buttons).to_have_count(12)
    assert not page.evaluate("moves")
    page.close()
    print("PASS avatar selection, privacy reset, potion modes, secondary confirmations and non-seat choices")


def main():
    with TemporaryDirectory() as temp, socket.socket() as sock:
        root = Path(temp)
        for pkg in ("agent", "engine", "service", "storage", "ui"):
            shutil.copytree(ROOT / pkg, root / pkg, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (root / "app.py").write_text(LAUNCHER, encoding="utf-8")
        (root / ".streamlit").mkdir()
        shutil.copyfile(ROOT / ".streamlit" / "config.toml", root / ".streamlit" / "config.toml")
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        proc = subprocess.Popen(
            [
                sys.executable, "-m", "streamlit", "run", "app.py",
                "--server.address=127.0.0.1", "--server.port=" + str(port),
                "--server.headless=true", "--browser.gatherUsageStats=false",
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
                try:
                    exercise_recovery(browser)
                    exercise_board(browser)
                    exercise_seat_speech(browser)
                    exercise_morning_audio(browser)
                    exercise_result(browser, f"http://127.0.0.1:{port}/")
                    exercise(browser, f"http://127.0.0.1:{port}/?fixture=")
                finally:
                    browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=12)


if __name__ == "__main__":
    main()

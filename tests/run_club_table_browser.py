"""Run an automatic table across independent mobile sessions on loopback only."""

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
from ui.club_table import render_table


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
    offsets = json.loads((ROOT / "ui/club_table_widgets/host.json").read_text(encoding="utf8"))

    def plays(page, clip):
        page.wait_for_function("offset => window.played.includes(offset)", arg=offsets[clip][0], timeout=13000)

    # Inspect private markers in the actual Streamlit traffic as well as the
    # rendered DOM. Do not retain complete messages or dump them on failure.
    markers = ("1 号 · 守卫", "2 号 · 狼人", "狼队行动席位", "第1夜 · 空守")

    def visit(name):
        context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        page = context.new_page()
        # Observe real decoded audio starts without replacing the browser mixer.
        page.add_init_script("""
            window.played = [];
            const proto = AudioBufferSourceNode.prototype;
            const start = proto.start;
            proto.start = function(...args) {
                const result = start.apply(this, args);
                window.played.push(args[1]);
                return result;
            };
        """)
        received[page] = set()

        def inspect(frame):
            content = frame if isinstance(frame, str) else frame.decode("utf-8", errors="ignore")
            received[page].update(m for m in markers if m in content or json.dumps(m)[1:-1] in content)

        page.on("websocket", lambda ws: ws.on("framereceived", inspect))
        page.on("pageerror", lambda err: errors.append(type(err).__name__))
        page.goto(url + name, wait_until="domcontentloaded")
        return page

    def phase(page, text, timeout=10000):
        expect(page.locator(".ct-phase")).to_contain_text(text, timeout=timeout)

    creator, member, public = (visit(name) for name in ("creator", "member", "public"))
    for page in (creator, member, public):
        phase(page, "9 / 12 人就绪")
    phase(public, "公共主持屏")
    expect(button(member, "开启语音")).to_have_count(0)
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
    expect(occupant).not_to_have_text("空位")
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
    creator.get_by_label("氛围音效").uncheck()
    button(creator, "开启语音").click()
    plays(creator, "cards")
    button(wolf, "已记住身份").click()
    for page in (guard, wolf, public):
        phase(page, "第1夜 · 守卫")
    expect(button(public, "开启语音")).to_be_visible()
    plays(creator, "dark")
    plays(creator, "guard")
    assert offsets["night"][0] not in creator.evaluate("window.played")
    creator.get_by_label("氛围音效").check()
    plays(creator, "night")
    assert not public.evaluate("window.played.length")
    expect(button(public, "本席操作")).to_have_count(0)
    for page in (member, public):
        expect(button(page, "暂停对局")).to_have_count(0)
    button(creator, "暂停对局").click()
    expect(button(creator, "重播口令")).to_be_disabled()
    for page in (member, public):
        phase(page, "已暂停")
        expect(button(page, "本席操作")).to_have_count(0)
    button(creator, "继续对局").click()
    for page in (guard, wolf, public):
        phase(page, "第1夜 · 守卫")
    button(guard, "本席操作").click()
    button(guard, "空守").click()
    button(guard, "确认守护").click()
    phase(public, "第1夜 · 狼人", timeout=25000)
    phase(wolf, "第1夜 · 狼人")
    plays(creator, "wolf")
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
    button(wolf, "本席操作").click()
    wolf.get_by_text("狼队行动席位", exact=False).wait_for()
    expect(button(wolf, "确认最终刀票")).to_be_disabled()
    for page in (guard, wolf, public, helper):
        expect(page.locator("[data-testid=stException]")).to_have_count(0)
        assert page.locator("[data-testid=stMain]").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    assert not errors, errors
    assert received[guard] == {markers[0], markers[3]}, received[guard]
    assert received[wolf] == {markers[1], markers[2]}, received[wolf]
    assert not received[public]
    print("PASS contested seats, private hands, reconnect, public screen, 12 reads, pause, guard and wolves")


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
                    exercise(browser, f"http://127.0.0.1:{port}/?fixture=")
                finally:
                    browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=12)


if __name__ == "__main__":
    main()

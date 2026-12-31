"""Synthetic mobile table, device settings and airplane-mode paper export."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from run_local_browser import ROOT, wait_for_server
from run_club_judge_browser import play
from ui.club_component import judge_html


APP = """
import streamlit as st
from ui.club_ui import _demo, render_club
from ui.club_table import _hand, render_preferences
from service.club_table import judge_seed, table_action, table_view
from ui.club_component import judge_widget

if st.query_params.get("play") == "club":
    st.session_state.setdefault("club_examples", {})
    st.session_state.setdefault("club_example_start", "auto")
    render_club()
elif "fixture" in st.query_params:
    mode = st.query_params["fixture"]
    club, actors, eid = _demo(mode)
    rid = club.store.read()["events"][eid]["round_id"]
    who = actors["席位"][0]
    if mode == "digital":
        table_action(club, who, eid, rid, table_view(club, who, eid, rid)["token"], "read")
        seed = judge_seed(club, actors["法官"], eid, rid)
        judge_widget(seed, "synthetic_judge", on_draft=lambda draft: None)
    else:
        # Public speech with a sheriff, a next speaker and an eliminated seat.
        view = table_view(club, who, eid, rid, public=True)
        view.update(stage="playing", game=dict(title="白天讨论", prompt="请 3 号发言", speaker=3,
                    sheriff=3, next_speaker=4, alive=list(range(1, 12)), night=False, phase="speech"))
        _hand(view, "public_speech", None, True, False, True)
else:
    render_preferences()
"""


def capture(page, name):
    if output := os.getenv("SWV_DEMO_SHOTS"):
        page.screenshot(path=Path(output) / (name + ".png"))


def check_table(browser, url):
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page.set_default_timeout(15000)
    requests, errors = [], []
    page.on("pageerror", errors.append)
    page.on("request", lambda r: requests.append(r.url) if r.url.endswith(".webp") else None)
    page.goto(url + "?play=club")
    ready = page.locator('.ct-seats .ct-avatar[data-avatar-state="ready"]')
    expect(ready).to_have_count(12, timeout=25000)
    ids = ready.evaluate_all("""async nodes => Promise.all(nodes.map(async el => {
        const im = new Image();
        im.src = getComputedStyle(el).backgroundImage.slice(5, -2);
        await im.decode();
        const [w, h] = el.dataset.avatar === "neutral" ? [128, 128] : [512, 384];
        if (im.naturalWidth !== w || im.naturalHeight !== h) throw Error("wrong portrait");
        return el.dataset.avatar;
    }))""")
    assert ids.count("neutral") == 9
    assert set(ids) == {"neutral", "forest_01", "traveler_04", "fantasy_02"}
    assert len(set(requests)) == 3
    count = len(requests)
    ready.first.evaluate("el => window.originalSeat = el")
    # Allow two fragment ticks. Timers must neither remount a held seat nor fetch the sheets again.
    page.wait_for_timeout(3350)
    assert ready.first.evaluate("el => window.originalSeat === el")
    assert len(requests) == count
    capture(page, "club-table-auto")
    for width in (320, 360, 390, 430):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.locator('[data-testid="stMain"]').evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        assert ready.evaluate_all("""nodes => nodes.every(el => {
            const b = el.getBoundingClientRect(); return b.width >= 32 && b.left >= 0 && b.right <= innerWidth;
        })""")
    page.get_by_text("电子牌·真人", exact=True).first.click()
    page.get_by_text("看牌后切到真人法官", exact=True).wait_for()
    expect(ready).to_have_count(12)
    assert ready.evaluate_all("nodes => nodes.map(el => el.dataset.avatar)") == ids
    capture(page, "club-table-digital")
    page.goto(url)
    page.locator(".preferences .speech input").fill("43")
    page.locator(".preferences .ambient input").fill("27")
    page.locator(".preferences .mix input").uncheck()
    page.locator(".preferences .manual input").check()
    page.locator(".preferences .dim input").check()
    page.reload()
    expect(page.locator(".preferences .speech input")).to_have_value("43")
    expect(page.locator(".preferences .ambient input")).to_have_value("27")
    expect(page.locator(".preferences .ambient input")).to_be_disabled()
    expect(page.locator(".preferences .manual input")).to_be_checked()
    page.emulate_media(color_scheme="dark")
    page.goto(url + "?fixture=digital")
    judge = page.frame_locator('iframe[title="电子牌法官助手"]')
    expect(judge.locator('.stage .ct-avatar[data-avatar-state="ready"]')).to_have_count(12)
    expect(judge.locator(".voice-panel .speech input")).to_have_value("43")
    expect(judge.locator(".voice-panel .ambient input")).to_be_disabled()
    page.goto(url + "?fixture=auto")
    expect(ready).to_have_count(12)
    expect(page.locator(".emblem .speaker")).to_have_attribute("data-avatar", ids[2])
    expect(page.locator(".emblem .speaker")).to_have_attribute("data-avatar-state", "ready")
    expect(page.locator(".ct-seat.speaking .sheriff")).to_have_count(1)
    expect(page.locator(".ct-seat.up-next")).to_have_count(1)
    expect(page.locator(".ct-seat.out")).to_have_count(1)
    expect(page.locator(".ct-seat .mark, .ct-seat.pack, .ct-seat.mine")).to_have_count(0)
    capture(page, "club-table-public")
    page.route("**/media/*", lambda route: route.fulfill(status=200, content_type="text/html", body="<html/>"))
    page.goto(url + "?play=club")
    fallback = page.locator('.ct-seats .ct-avatar[data-avatar-state="fallback"]')
    expect(fallback).to_have_count(12)
    assert fallback.first.evaluate('el => getComputedStyle(el).backgroundImage.includes("radial-gradient")')
    assert fallback.nth(2).evaluate('el => getComputedStyle(el).backgroundImage.includes("image/svg+xml")')
    expect(page.locator(".village.dim")).to_have_count(1)
    expect(page.locator(".voice-panel .speech input")).to_have_value("43")
    expect(page.locator(".voice-panel .ambient input")).to_be_disabled()
    expect(page.locator(".voice-panel summary")).to_have_text("声音 · 关闭")
    assert not errors, errors
    page.close()
    print("PASS real WebP + SVG, two modes, four widths, fragment reuse, preferences and broken-image fallback")


def check_offline(browser, folder):
    page = browser.new_page(offline=True, viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page.set_default_timeout(8000)
    requests, errors = [], []
    page.on("pageerror", errors.append)
    page.on("request", lambda r: requests.append(r.url) if r.url.startswith("http") else None)
    names = [f"秋叶{i}" for i in range(1, 13)]
    avatars = {name: f"forest_{i:02}" for i, name in enumerate(names, 1)}
    avatars.update({"秋叶2": "fantasy_12", "秋叶3": "forest_01", "秋叶4": "neutral", "晚钟": "neutral"})
    seed = dict(event_id="0123456789abcdef", attempt_id="123456789abcdef0", players=names,
                judge="晚钟", board="预女猎守", avatars=avatars)
    file = folder / "judge.html"
    file.write_text(judge_html(seed), encoding="utf-8")
    page.goto(file.as_uri())
    portraits = page.locator('.stage .ct-avatar[data-avatar-state="ready"]')
    expect(portraits).to_have_count(12)
    play(page, ("swap", 1), ("swap", 2))
    expect(portraits).to_have_count(12)
    expect(portraits.first).to_have_attribute("data-avatar", "fantasy_12")
    expect(portraits.nth(1)).to_have_attribute("data-avatar", "forest_01")
    expect(portraits.nth(3)).to_have_attribute("data-avatar", "neutral")
    assert portraits.nth(3).evaluate('el => getComputedStyle(el).backgroundImage.includes("image/svg+xml")')
    capture(page, "club-table-paper")
    page.evaluate("""() => {
      const draw = CanvasRenderingContext2D.prototype.drawImage;
      window.portraitDraws = 0;
      CanvasRenderingContext2D.prototype.drawImage = function(...args) {
        window.portraitDraws++; return draw.apply(this, args);
      };
      const seed = JSON.parse(document.querySelector("#club-seed").textContent);
      return window.clubImage({...seed, winner:'好人', timeline:[],
        players:seed.players.map(name => ({name,role:"平民"}))}, name => seed.avatars[name]);
    }""")
    assert page.evaluate("portraitDraws") == 13
    assert page.locator("dialog img").evaluate("async img => {await img.decode(); return img.naturalWidth === 720}")
    assert not errors and not requests, (errors, requests)
    page.close()
    print("PASS offline thumbnails, duplicate avatars, seat swap and PNG with 13 portrait draws")


def main():
    with TemporaryDirectory() as temp, socket.socket() as sock, sync_playwright() as pw:
        root = Path(temp)
        for package in ("agent", "engine", "service", "storage", "ui"):
            shutil.copytree(ROOT / package, root / package, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (root / "app.py").write_text(APP, encoding="utf-8")
        (root / ".streamlit").mkdir()
        shutil.copyfile(ROOT / ".streamlit/config.toml", root / ".streamlit/config.toml")
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        process = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py",
                                    "--server.address=127.0.0.1", f"--server.port={port}", "--server.headless=true",
                                    "--browser.gatherUsageStats=false", "--server.fileWatcherType=none"],
                                   cwd=root, env=dict(os.environ, HOME=temp, USERPROFILE=temp), stdout=subprocess.DEVNULL)
        try:
            wait_for_server(process, port)
            browser = pw.chromium.launch(channel=os.getenv("SWV_BROWSER_CHANNEL") or None)
            try:
                check_offline(browser, root)
                check_table(browser, f"http://127.0.0.1:{port}/")
            finally:
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=12)


if __name__ == "__main__":
    main()
    # Exercise the full four-session flow after the isolated projection checks.
    import run_club_journey_browser
    run_club_journey_browser.main()

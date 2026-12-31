"""Offline and embedded human-judge acceptance for the six trial presets.

Run with python tests/run_club_preset_judge_browser.py.
Only synthetic seats are used. Chrome is offline for the entire exercise.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile

from playwright.sync_api import sync_playwright

from run_club_judge_browser import ROOT, download_report, draft, play
from engine.club_boards import GUARD_ONLY, WHITE_GRAVE, WHITE_GUARD, roles_for, rules_for
from service.club_reports import parse_report
from ui.club_component import _judge_presets, _judge_source, judge_html


TRIALS = ((8, GUARD_ONLY), (9, GUARD_ONLY), (10, GUARD_ONLY),
          (11, WHITE_GUARD), (12, WHITE_GUARD), (12, WHITE_GRAVE))


def seed_for(count, board, election, digital):
    people = [f"席{i}" for i in range(1, count + 1)]
    seed = dict(players=people, board=board, judge="法官甲", election=election,
                event_id="a123456789abcdef")
    if digital:
        seed.update(round_id="9123456789abcdef", roles=roles_for(count, board))
    else:
        seed.update(attempt_id="7123456789abcdef")
    return seed


def load(page, folder, seed, snapshot=None):
    if "round_id" not in seed:
        path = folder / "paper.html"
        path.write_text(judge_html(seed), encoding="utf8")
        page.goto(path.as_uri())
        return
    page.set_content(_judge_source(seed, offline=False))
    page.evaluate("""snapshot => {
        window.manualClock = true;
        window.cues = [];
        window.result = null;
        window.saved = null;
        window.clubDraft = value => { saved = structuredClone(value); };
        window.clubFinish = value => { result = structuredClone(value); };
        window.addEventListener("club-cue", e => { if (!e.detail.paused) window.cues.push(e.detail); });
        window.clubRestore?.(snapshot);
    }""", snapshot)


def observe(page, digital):
    return page.evaluate("saved.state.state") if digital else draft(page)["state"]


def check_cues(page, roles, nights):
    calls = page.evaluate("cues")
    assert all(set(c) == {"phase", "paused", "breakPhase", "mechanical"} for c in calls)
    order = ["guard"] if "守卫" in roles else []
    order.extend(["wolf", "witch", "seer"])
    if "守墓人" in roles:
        order.append("grave")
    if "猎人" in roles:
        order.append("hunter")
    order.append("dawn")
    phases = [c["phase"] for c in calls if c["phase"] != "idle"]
    assert phases == order * nights, phases


def seats_for(cards, role):
    return [i for i, card in enumerate(cards, 1) if card == role]


def start(page, cards, digital):
    play(page, "start")
    if not digital and "白狼王" in cards:
        # A single pack call at night, no distinct public white king prompt.
        order = (["守卫"] if "守卫" in cards else []) + ["狼人", "白狼王", "女巫", "预言家"]
        if "守墓人" in cards:
            order.append("守墓人")
        for role in order + ["猎人"]:
            assert "登记" + role in page.locator("#page").inner_text()
            play(page, *seats_for(cards, role), "identify")


def night(page, cards, digital, number, *, grave=None, guard=0, knife=0, drug=()):
    first_registration = number == 1 and not digital and "白狼王" not in cards

    def actor(role):
        if first_registration:
            play(page, *seats_for(cards, role), "identify")
        assert role + "请睁眼" in page.locator("#page").inner_text()

    if "守卫" in cards:
        actor("守卫")
        last = observe(page, digital).get("lastGuard")
        if last:
            assert page.locator(f'[data-do="seat"][data-value="{last}"]').is_disabled()
        play(page, *([guard] if guard else []), "next")
    actor("狼人")
    state = observe(page, digital)
    wolves = [i for i, role in enumerate(cards, 1) if role in ("狼人", "白狼王")
              and (i not in state["dead"] or i == state.get("lastWolf"))]
    assert page.locator(".stage .pack").count() == len(wolves)
    if state.get("lastWolf"):
        assert "末刀" in page.locator(".stage .pack.dead").inner_text()
    play(page, *([knife] if knife else []), "next")
    actor("女巫")
    play(page, *drug, "next")
    actor("预言家")
    alive = [i for i in wolves if i not in state["dead"]]
    play(page, alive[-1])
    assert "狼人阵营" in page.locator(".judge-lamp strong").inner_text()
    play(page, "next")
    if "守墓人" in cards:
        actor("守墓人")
        body = page.locator(".stage-core").inner_text()
        if grave == "dead":
            assert "保持原有口令" in body and "阵营" not in body
        else:
            assert "守墓人已确认" in body
            assert (grave or ("首夜，没有放逐结果" if number == 1 else "昨日无人被放逐")) in body
        play(page, "next")
    if "猎人" in cards:
        actor("猎人")
        play(page, "next")
    assert observe(page, digital)["phase"] in ("morning", "election")


def cast(page, victim, voter):
    play(page, "ballots")
    assert not page.locator('[data-do="explode"],[data-do="pickVictim"]').count()
    if victim:
        play(page, ("target", victim), ("voter", voter))
    play(page, "tally")


def matrix(page, directory, count, board, election, digital):
    """Play to actual victory, no early adjudication, and validate the JSON."""
    seed = seed_for(count, board, election, digital)
    cards = roles_for(count, board)
    rules = rules_for(count, board)
    assert rules.wolves == (2 if count == 8 else 4 if count == 12 else 3)
    assert not rules.dual_guard
    load(page, directory, seed)
    assert board in page.locator("#page").inner_text()
    assert not page.locator("[data-config]").count()
    start(page, cards, digital)
    ordinary = seats_for(cards, "狼人")
    king = next(iter(seats_for(cards, "白狼王")), None)
    voter = seats_for(cards, "平民")[0]
    guard = next(iter(seats_for(cards, "守卫")), 0)
    night(page, cards, digital, 1, guard=guard)
    if election:
        play(page, king or voter, "elect")
    play(page, "next")
    assert not page.evaluate("window.result")
    if king and election:
        hunter = seats_for(cards, "猎人")[0]
        play(page, "explode", king, "pickVictim")
        assert page.locator(f'[data-do="seat"][data-value="{king}"]').is_disabled()
        play(page, hunter)
        call = page.locator(".stage-core section").inner_text()
        assert f"{king} 号白狼王自爆，带走 {hunter} 号。" in call and "猎人" not in call
        play(page, "confirmTake")
        assert observe(page, digital)["dead"] == [king, hunter]
        assert "猎人行动" in page.locator(".stage-core").inner_text()
        assert not page.locator('[data-do="explode"]').count()
        play(page, ordinary.pop(0), "next")
        assert "警徽移交" in page.locator(".stage-core").inner_text()
        play(page, voter, "next")
        assert observe(page, digital)["sheriff"] == voter
        previous = None
    else:
        previous = ordinary.pop(0)
        cast(page, previous, voter)
    number = 1
    while ordinary or (king and not election):
        number += 1
        expected = f"昨日放逐 {previous} 号 · 狼人阵营" if previous else None
        night(page, cards, digital, number, grave=expected)
        play(page, "next")
        if ordinary:
            previous = ordinary.pop(0)
            cast(page, previous, voter)
        else:
            # The last wolf's departure settles the game before any carry.
            play(page, "explode", king, "pickVictim", voter)
            call = page.locator(".stage-core section").inner_text()
            assert f"{king} 号白狼王自爆，游戏结束。" in call and f"{voter} 号" not in call
            play(page, "confirmTake")
            assert voter not in observe(page, digital)["dead"]
            break
    assert "好人阵营胜利" in page.locator("#page").inner_text()
    assert not page.evaluate("window.result")
    check_cues(page, cards, number)
    play(page, ("winner", "好人"), "finish")
    result = download_report(page)
    assert result["schema"] == 1 and result["winner"] == "好人"
    assert result["board"] == board and result.get("election", True) == election
    assert result["event_id"] == seed["event_id"] and result["judge"] == seed["judge"]
    assert Counter(p["role"] for p in result["players"]) == Counter(cards)
    assert [p["role"] for p in result["players"]] == list(cards)
    if digital:
        assert result == parse_report(page.evaluate("JSON.stringify(window.result)").encode())
    else:
        assert result["attempt_id"] == seed["attempt_id"]
    notes = "\n".join(result["timeline"])
    if king:
        assert ("白狼王带走" in notes) == election
        assert ("被猎人带走" in notes) == election
    else:
        assert "猎人" not in notes
    print(f"PASS {count} {board} election={election} digital={digital}: {number} nights")


def standalone_drafts(page, folder):
    page.goto((ROOT / "ui/club_judge/index.html").as_uri())
    assert json.loads(page.locator("#club-presets").text_content()) == json.loads(_judge_presets())
    select = page.locator('[data-config="board"]')
    select.select_option(value=WHITE_GRAVE)
    page.locator('[data-config="size"]').select_option("10")
    assert "请重新选择" in page.locator("#page").inner_text()
    assert not page.locator('[data-do="start"]').count()
    select.select_option(value=GUARD_ONLY)
    play(page, "start", 10, "identify", 10, "next")
    snapshot = draft(page)
    assert snapshot["version"] == 2 and snapshot["state"]["board"] == GUARD_ONLY
    page.reload()
    play(page, "unlock")
    assert "登记狼人" in page.locator("#page").inner_text()
    for change in ({"board": "其他板子"}, {"board": WHITE_GUARD}, {"board": "预女猎"},
                   {"phase": "shot", "after": "night"}, {"role": {"10": "猎人"}}):
        broken = deepcopy(snapshot)
        broken["state"].update(change)
        page.evaluate("d=>localStorage.setItem(localStorage.key(0), JSON.stringify(d))", broken)
        page.reload()
        assert "无法读取草稿" in page.locator("#notice").inner_text()
    # A legacy, untagged classic snapshot is still readable.
    page.evaluate("localStorage.clear()")
    page.reload()
    play(page, "start", 1, "identify")
    classic = draft(page)
    for s in [classic["state"], *classic["history"]]:
        s.pop("board", None)
    page.evaluate("d=>localStorage.setItem(localStorage.key(0), JSON.stringify(d))", classic)
    page.reload()
    play(page, "unlock")
    assert "守卫请睁眼" in page.locator("#page").inner_text()
    # Simulate an older catalogue receiving an event-specific trial seed.
    seed = seed_for(12, WHITE_GRAVE, True, False)
    path = folder / "old.html"
    old = [p for p in json.loads(_judge_presets()) if p["board"] != WHITE_GRAVE]
    path.write_text(judge_html(seed).replace(_judge_presets(), json.dumps(old)), encoding="utf8")
    page.goto(path.as_uri())
    assert "重新下载" in page.locator("#judge-app").inner_text()
    assert not page.locator('[data-do="start"]').count()


def king_recovery(page, folder):
    seed = seed_for(12, WHITE_GRAVE, False, True)
    cards = seed["roles"]
    load(page, folder, seed)
    start(page, cards, True)
    night(page, cards, True, 1, knife=6)
    play(page, "next", "ballots", ("target", 1), ("voter", 5),
         ("target", 2), ("voter", 7), "tally")
    assert "放逐 PK 发言" in page.locator("#page").inner_text()
    play(page, "explode", 4, "pickVictim", 5)
    assert page.locator('[data-do="seat"][data-value="6"]').is_disabled()
    saved = page.evaluate("saved")
    assert saved["state"]["state"]["phase"] == "take"
    for patch in ({"raceBoom": True}, {"selected": [4]}, {"selected": [6]}, {"selected": [1, 2]},
                  {"take": {"king": 1, "day": 1}}, {"take": {"king": 4, "day": 2}},
                  {"pending": ["shot"]}, {"board": WHITE_GUARD}):
        broken = deepcopy(saved)
        broken["state"]["state"].update(patch)
        load(page, folder, seed, broken)
        assert "无法读取草稿" in page.locator("#notice").inner_text(), patch
    load(page, folder, seed, saved)
    assert page.locator("#curtain").is_visible()
    play(page, "unlock")
    # Simulate a delayed click bound to the previously selected seat.
    page.evaluate("""() => {
        window.previous = document.querySelector('[data-do="confirmTake"]').cloneNode(true);
    }""")
    play(page, 7)
    page.evaluate("""() => {document.body.append(previous); previous.click(); previous.remove();}""")
    assert observe(page, True)["phase"] == "take" and observe(page, True)["dead"] == [6]
    play(page, "confirmTake")
    assert observe(page, True)["dead"] == [6, 4, 7]
    night(page, cards, True, 2)
    assert not any("昨日放逐" in line for line in observe(page, True)["timeline"])


def grave_history(page, folder):
    seed = seed_for(12, WHITE_GRAVE, False, False)
    cards = roles_for(12, WHITE_GRAVE)
    load(page, folder, seed)
    start(page, cards, False)
    night(page, cards, False, 1)
    play(page, "next")
    cast(page, 5, 3)
    # A suspended assistant restores the private result and requests confirmation.
    play(page, "next", "next", 4, "next")
    page.reload()
    assert page.locator("#curtain").is_visible()
    assert "昨日放逐" not in page.locator("body").inner_text()
    play(page, "unlock")
    assert "昨日放逐 5 号 · 好人阵营" in page.locator(".stage-core").inner_text()
    play(page, "next", "next", "next")
    cast(page, 0, 0)
    night(page, cards, False, 3)
    # A second tie exiles no one either. Night deaths never count as exiles.
    play(page, "next", "ballots", ("target", 2), ("voter", 3), ("target", 3),
         ("voter", 6), "tally", "next", "next", ("target", 2), ("voter", 1),
         ("target", 3), ("voter", 6), "tally")
    night(page, cards, False, 4, knife=12)
    assert draft(page)["state"]["dead"] == [5, 12]
    play(page, "next")
    cast(page, 1, 3)
    night(page, cards, False, 5, grave="dead")
    # The public phase carries no private clue, even after the gravedigger dies.
    assert all(set(c) == {"phase", "paused", "breakPhase", "mechanical"} for c in page.evaluate("cues"))
    assert [c["phase"] for c in page.evaluate("cues") if c["phase"] != "idle"][-5:] == [
        "witch", "seer", "grave", "hunter", "dawn"]


def race_limits(page, folder):
    for count in (11, 12):
        seed = seed_for(count, WHITE_GUARD, True, True)
        cards = seed["roles"]
        king = seats_for(cards, "白狼王")[0]
        load(page, folder, seed)
        start(page, cards, True)
        night(page, cards, True, 1, knife=5)
        play(page, "raceBoom", king)
        assert not page.locator('[data-do="pickVictim"]').count()
        play(page, "applyDay")
        assert "自爆狼人遗言" in page.locator("#page").inner_text()
        assert "5号出局" not in page.locator("#page").inner_text()
        assert observe(page, True)["reelect"] == (count == 12)
        play(page, "next")
        assert "5号出局" in page.locator("#page").inner_text()
        play(page, "next")
        assert "首夜出局者遗言" in page.locator("#page").inner_text()
        play(page, "next")
        night(page, cards, True, 2)
        assert observe(page, True)["phase"] == ("election" if count == 12 else "morning")
        if count == 12:
            play(page, "raceBoom", 1, "applyDay")
            assert not observe(page, True)["reelect"]
            assert "双爆吞警徽" in observe(page, True)["timeline"][-1]


def no_passive_carry(page, folder):
    for cause in ("knife", "poison", "vote"):
        seed = seed_for(11, WHITE_GUARD, False, True)
        cards = seed["roles"]
        load(page, folder, seed)
        start(page, cards, True)
        night(page, cards, True, 1, knife=3 if cause == "knife" else 0,
              drug=(("drug", "poison"), 3) if cause == "poison" else ())
        play(page, "next")
        if cause == "vote":
            cast(page, 3, 7)
        state = observe(page, True)
        assert state["dead"] == [3] and state["phase"] in ("action", "discussion")
        assert not page.locator('[data-do="pickVictim"],[data-do="confirmTake"]').count()


def guard_drugs(page, folder):
    for drug in ("save", "poison"):
        seed = seed_for(8, GUARD_ONLY, False, True)
        cards = seed["roles"]
        load(page, folder, seed)
        start(page, cards, True)
        night(page, cards, True, 1, guard=8, knife=8 if drug == "save" else 0,
              drug=(("drug", drug),) if drug == "save" else (("drug", drug), 8))
        assert observe(page, True)["dead"] == [8]
        play(page, "next")
        assert "白天讨论" in page.locator("#page").inner_text()
        check_cues(page, cards, 1)


def voice_script(page, folder):
    """Capture the public bridge at the mixer boundary, with no OS speech."""
    page.set_content('<div id="judge-audio"></div>')
    page.evaluate("""() => {
        Object.defineProperty(window, "speechSynthesis", {value:{getVoices: () => []}});
        window.turns = [];
        window.mount = () => ({update: data => turns.push(structuredClone(data)), destroy: () => {}});
    }""")
    page.add_script_tag(content=(ROOT / "ui/club_table_widgets/judge_voice.js").read_text(encoding="utf8"))
    page.evaluate("""() => {
        clubSound({clips: {dark: [4,2]}});
        for (const phase of ["wolf", "witch", "seer", "grave", "hunter", "dawn", "idle", "guard",
                             "wolf", "witch", "seer", "dawn"]) {
            dispatchEvent(new CustomEvent("club-cue", {detail:{phase, paused:false, breakPhase:"live",
                mechanical:false, private:"阵营、座号、出局信息"}}));
        }
    }""")
    turns = page.evaluate("turns")
    assert [t["turn"] for t in turns[3:6]] == ["grave", "hunter", "dawn"]
    assert [line["text"] for line in turns[3]["lines"]] == ["预言家请闭眼。", "守墓人请睁眼，确认放逐结果。"]
    assert [line["clips"][0] for line in turns[4]["lines"]] == ["graveOff", "hunter"]
    assert turns[4]["clips"]["graveOff"] == turns[4]["clips"]["dark"]
    assert [line["clips"][0] for line in turns[-1]["lines"]] == ["seerOff", "dawn"]
    assert "阵营" not in json.dumps(turns, ensure_ascii=False)


def seed_contract(page, folder):
    for n, board in TRIALS:
        seed = seed_for(n, board, True, True)
        seed.pop("election")
        load(page, folder, seed)
        assert ("无警长" in page.locator("#page").inner_text()) == (n < 10)
        # A compatible classic deck has the same number of seats, not the same roles.
        load(page, folder, {**seed, "roles": roles_for(n)})
        assert "电子牌信息不完整" in page.locator("#judge-app").inner_text()
        assert not page.locator('[data-do="start"]').count()
    for n, board in ((8, WHITE_GUARD), (11, WHITE_GRAVE), (12, GUARD_ONLY)):
        seed = seed_for(n, None, True, True)
        load(page, folder, {**seed, "board": board})
        assert "电子牌信息不完整" in page.locator("#judge-app").inner_text()


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
        channel = os.getenv("SWV_BROWSER_CHANNEL", "chromium")
        browser = playwright.chromium.launch(channel=None if channel == "chromium" else channel)
        directory = Path(folder)
        errors, requests = [], []

        def exercise(check, *args):
            page = browser.new_page(viewport={"width": 320, "height": 816},
                                    is_mobile=True, has_touch=True, offline=True)
            page.set_default_timeout(14_000)
            page.clock.install()
            page.add_init_script("""
                window.manualClock = true;
                window.cues = [];
                window.addEventListener("club-cue", e => { if (!e.detail.paused) window.cues.push(e.detail); });
            """)
            page.on("pageerror", errors.append)
            page.on("request", lambda req: requests.append(req.url.split(":")[0]))
            try:
                check(page, directory, *args)
                assert not errors, errors
                assert not ({"http", "https"} & set(requests)), requests
            finally:
                page.close()

        try:
            for check in (standalone_drafts, king_recovery, grave_history, race_limits,
                          no_passive_carry, guard_drugs, voice_script, seed_contract):
                exercise(check)
                print(f"PASS {check.__name__}")
            for count, board in TRIALS:
                for election in (False, True):
                    for digital in (False, True):
                        exercise(matrix, count, board, election, digital)
        finally:
            browser.close()


if __name__ == "__main__":
    main()

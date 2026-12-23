"""Issue #53 local browser regression. Only synthetic data, never a hosted game."""
from __future__ import annotations

import multiprocessing
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from storage.save_package import MAX_SAVE_PACKAGE_BYTES, validate_save_payload
from compare_v6_saves import differences
from test_save_package import encoded, valid_payload


CANARY = "offline-credential-must-not-be-saved"
PRIVATE = "守卫行动已记录：守护5号。"


def guard_save():
    data = valid_payload()
    engine = data["engine"]
    engine.update(day=1, phase="第1天", human_seat=12, human_private_messages=[PRIVATE])
    engine["role_skills"]["12"] = {"last": 5, "history": [[1, 5]]}
    engine["role_skills"]["11"] = {"can_shoot": True, "shot": None}
    engine["players"]["8"]["alive"] = engine["published_alive"]["8"] = False
    data["meta"].update(day=1, phase=engine["phase"], alive=11)
    data["manager"]["agent_memory"]["1"]["summary"] = "synthetic memory"
    for memory in data["manager"]["agent_memory"].values():
        memory.pop("_action_context")
    return data


def serve(port, folder):
    # This process serves only the temporary test instance. No real SDK client.
    tempfile.tempdir = folder
    os.chdir(folder)
    from unittest.mock import patch
    from streamlit.web import cli
    from engine import config
    config.LOG_FILE = str(Path(folder) / "runtime.log")

    def forbidden(*args, **kwargs):
        Path("unexpected-model-call").touch()
        raise AssertionError("No model calls allowed")

    sys.argv = ["streamlit", "run", str(ROOT / "app.py"), "--server.address=127.0.0.1",
                f"--server.port={port}", "--server.headless=true",
                "--browser.gatherUsageStats=false", "--server.fileWatcherType=none"]
    with patch("agent.ai_agent.OpenAI") as client, patch(
        "agent.ai_agent.AgentManager._execute_response", return_value={"speech": "offline"}
    ):
        client.return_value.chat.completions.create.side_effect = forbidden
        cli.main()


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def expand_saves(page):
    panel = page.locator("details").filter(has_text="💾 存档 / 读档")
    panel.wait_for(state="attached")
    if panel.get_attribute("open") is None:
        panel.locator("summary").click()
    expect(panel.locator('input[type="file"]')).to_be_attached()


def upload(page, name, raw):
    uploader = page.locator('[data-testid="stFileUploader"]').filter(has_text="导入私密进度存档")
    submit = button(page, "📥 导入存档到本会话")
    # A replacement filename is visible before a large upload reaches Python.
    # Force a disabled -> enabled transition so we never submit the prior file.
    if submit.is_enabled():
        uploader.get_by_role("button", name=re.compile("^Remove ")).click()
    expect(submit).to_be_disabled()
    uploader.locator('input[type="file"]').set_input_files(
        {"name": name, "mimeType": "application/json", "buffer": raw}
    )
    expect(uploader).to_contain_text(name)
    expect(submit).to_be_enabled()
    submit.click()


def restore(page, url, raw):
    page.set_default_timeout(12000)
    page.goto(url)
    page.get_by_text("部署验收标记：SWV-20261202-PR48-SAVE-READY-V1").wait_for()
    page.get_by_test_id("stExpandSidebarButton").click()
    page.get_by_text("🔁 自动推演", exact=True).click()
    expect(page.get_by_role("checkbox", name="🔁 自动推演")).not_to_be_checked()
    key = page.get_by_label("DeepSeek API Key", exact=True)
    key.fill(CANARY)
    key.press("Enter")
    expand_saves(page)
    expect(page.get_by_text("（暂无存档）")).to_be_visible()
    expect(button(page, "📂 读取存档")).to_have_count(0)
    upload(page, "guard.json", raw)
    button(page, "📂 读取存档").click()
    expect(page.get_by_text("已暂停 · 已读档，将从第2夜继续")).to_be_visible()
    expect(page.get_by_text("当前实际对局：真人入座模式，12 号为真人。")).to_be_visible()
    expect(page.get_by_text(PRIVATE, exact=True)).to_be_visible()
    expand_saves(page)


def save_and_download(page):
    button(page, "💾 保存当前进度").click()
    success = page.get_by_text("已存档：save_D1_")
    expect(success).to_be_visible()
    filename = success.inner_text().split("：", 1)[1].strip()
    pick = page.get_by_role("combobox", name=re.compile("选择存档读取"))
    expect(pick).to_have_accessible_name(re.compile(re.escape(filename)))
    with page.expect_download() as result:
        button(page, "📤 下载所选私密进度存档").click()
    download = result.value
    assert download.suggested_filename == filename, "Downloaded a different save"
    raw = download.path().read_bytes()
    assert CANARY.encode() not in raw
    return raw


def check_state(raw, before):
    saved = validate_save_payload(raw)
    failed = differences(before, saved)
    assert not failed, failed
    assert saved["manager"]["agent_memory"] == before["manager"]["agent_memory"]


def check_rejections(page, pick, selected_name):
    cases = [
        ("broken", b"{", "无法解析 JSON 存档"),
        ("legacy", b'{"version":"v5"}', "不支持的存档版本"),
        ("incomplete", b'{"version":"v6"}', "存档结构无效"),
        ("oversized", b" " * (MAX_SAVE_PACKAGE_BYTES + 1), "存档超过 16 MiB 上限"),
    ]
    for name, raw, reason in cases:
        upload(page, f"{name}.json", raw)
        expect(page.get_by_text("导入失败：" + reason)).to_be_visible()
        expect(pick).to_have_accessible_name(re.compile(re.escape(selected_name)))
        expect(page.get_by_text(PRIVATE, exact=True)).to_be_visible()
        expect(page.get_by_text("已暂停 · 已读档，将从第2夜继续")).to_be_visible()
        print(f"Rejected {name} while paused", flush=True)


def check_next_night(page):
    step = button(page, "⏭️ 单步")
    step.click()
    expect(page.get_by_text("读档恢复（第2夜起）")).to_be_visible()
    # Run through memory maintenance, then wait at the first human action.
    page.get_by_text("🔁 自动推演", exact=True).click()
    expect(page.get_by_role("checkbox", name="🔁 自动推演")).to_be_checked()
    button(page, "▶️ 继续").click()
    expect(page.get_by_text("🎮 轮到你行动")).to_be_visible()
    expect(page.get_by_text("D2 夜晚 · 第2夜 · 12 号")).to_be_visible()
    for control in (step, button(page, "▶️ 继续"), button(page, "💾 保存当前进度")):
        expect(control).to_be_disabled()
    page.get_by_text("🔁 自动推演", exact=True).click()
    expect(page.get_by_role("checkbox", name="🔁 自动推演")).not_to_be_checked()
    page.get_by_role("combobox", name=re.compile("守护目标")).click()
    # Streamlit virtualizes the list. Check the visible range around both gaps.
    options = page.get_by_role("option")
    expect(page.get_by_role("option", name="9 号", exact=True)).to_be_attached()
    labels = [item.strip() for item in options.all_inner_texts()]
    assert labels[:8] == ["空守", "1 号", "2 号", "3 号", "4 号", "6 号", "7 号", "9 号"], labels
    page.get_by_role("option", name="6 号", exact=True).click()
    button(page, "提交行动").click()
    expect(button(page, "提交行动")).to_have_count(0)
    # Streamlit can briefly retain the previous disabled controls during a rerun.
    # Require a unique button before checking its state, never choose a duplicate.
    expect(step).to_have_count(1)
    expect(step).to_be_enabled()
    step.click()
    expect(page.get_by_text("守卫行动已记录：守护6号。", exact=True)).to_be_visible()


def exercise(browser, url):
    expect.set_options(timeout=15000)
    original = guard_save()
    first = browser.new_context()
    page = first.new_page()
    restore(page, url, encoded(original))
    raw = save_and_download(page)
    # Import with a local save already selected. Sorted order puts save_ before portable_.
    upload(page, "another.json", raw)
    imported = page.get_by_text("已安全导入：portable_D1_")
    expect(imported).to_be_visible()
    name = imported.inner_text().split("：", 1)[1].split("。", 1)[0]
    pick = page.get_by_role("combobox", name=re.compile("选择存档读取"))
    expect(pick).to_have_accessible_name(re.compile(re.escape(name)))
    # With only one save, resetting the selection to the first option would go unnoticed.
    check_rejections(page, pick, name)
    pick.click()
    page.get_by_role("option", name=re.compile("^save_D1_")).click()
    expect(pick).to_have_accessible_name(re.compile("save_D1_"))
    check_state(save_and_download(page), original)
    first.close()
    check_state(raw, original)
    print("Session A saved and downloaded a validated v6 package", flush=True)
    second = browser.new_context()
    page = second.new_page()
    restore(page, url, raw)
    check_state(save_and_download(page), validate_save_payload(raw))
    check_next_night(page)
    second.close()


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="swv-guard-") as folder:
        server = multiprocessing.Process(target=serve, args=(port, folder))
        server.start()
        try:
            deadline = time.monotonic() + 35
            local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            while server.is_alive() and time.monotonic() < deadline:
                try:
                    with local.open(url + "/_stcore/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.3)
            else:
                raise RuntimeError("Test Streamlit server failed to start")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel=os.getenv("SWV_BROWSER_CHANNEL"))
                exercise(browser, url)
                browser.close()
            assert not (Path(folder) / "unexpected-model-call").exists()
        finally:
            server.terminate()
            server.join(timeout=15)
    print("PASS: local browser v6 recovery and guard action, no model calls")


if __name__ == "__main__":
    main()

"""Exercise the real hosted entry on loopback, never the production site."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import traceback

from playwright.sync_api import sync_playwright

from run_local_browser import ROOT, browser_channels, exercise, see, wait_for_server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--long-recovery", action="store_true",
                        help="Exercise spectator turnover and two real three-minute disconnections.")
    args = parser.parse_args()
    # Keep the Streamlit config and entire application copy isolated from private user files.
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        root = Path(folder)
        for package in ("engine", "service", "agent", "ui", "storage"):
            shutil.copytree(ROOT / package, root / package,
                            ignore=lambda _, names: [name for name in names if not name.endswith(".py")])
        shutil.copytree(ROOT / "ui" / "assets", root / "ui" / "assets")
        shutil.copyfile(ROOT / "app.py", root / "app.py")
        key = secrets.token_urlsafe(32)
        (root / ".streamlit").mkdir()
        (root / ".streamlit" / "secrets.toml").write_text(f'SWV_REMOTE_HOST_KEY = "{key}"\n', encoding="utf8")
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        url = f"http://127.0.0.1:{port}/"
        # Pin only the offline board seed in this subprocess. No production configuration hook.
        script = """
import secrets
import sys
from unittest.mock import patch
from streamlit.web import cli
import service.remote_game as game

sys.argv = ["streamlit", "run", "app.py", "--server.address=127.0.0.1",
            "--server.port=%d", "--server.headless=true", "--server.fileWatcherType=none",
            "--browser.gatherUsageStats=false", "--client.showErrorDetails=none"]
with patch.object(game, "secrets", wraps=secrets) as source:
    source.randbits.return_value = 4
    cli.main()
""" % port
        process = subprocess.Popen([sys.executable, "-c", script], cwd=root,
                                   env=dict(os.environ, HOME=folder, USERPROFILE=folder),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_for_server(process, port)
            with sync_playwright() as pw:
                browsers = []
                try:
                    for channel in browser_channels():
                        browsers.append(pw.chromium.launch(channel=channel))
                    credentials = exercise(browsers, url + "?play=remote", remote_key=key,
                                           long_recovery=args.long_recovery)
                    assert not any(root.rglob("runtime.log*"))
                    assert not any((root / name).exists() for name in ("saves", "replays"))
                    for file in root.rglob("*"):
                        if file.is_file() and file.name != "secrets.toml":
                            data = file.read_bytes()
                            assert not any(value.encode() in data for value in credentials)
                    page = browsers[0].new_page()
                    page.goto(url)
                    see(page, "查看示例")
                    entry = page.get_by_role("link", name="远程联机")
                    assert entry.get_attribute("href") == "https://siliconwolfvillage.streamlit.app/?play=remote"
                    assert not any(value in page.locator("body").inner_text() for value in credentials)
                    print("PASS no remote files, logs or credentials in the main workspace")
                finally:
                    for browser in browsers:
                        browser.close()
        finally:
            process.terminate()
            process.wait(timeout=20)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # No Playwright trace, URL, DOM, form values or subprocess logs in test output.
        frame = next((f for f in reversed(traceback.extract_tb(exc.__traceback__))
                      if f.name != "see" and Path(f.filename).name in {"run_remote_browser.py", "run_local_browser.py"}), None)
        where = f"{Path(frame.filename).name} line {frame.lineno}" if frame else "browser runner"
        raise SystemExit(f"FAIL {type(exc).__name__} at {where}") from None

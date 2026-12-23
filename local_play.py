"""Opt in to a separate loopback-only Streamlit table. Never imported by app.py."""
import argparse
from pathlib import Path
import sys


def launch(port, *, root=None, seed=None, heartbeat=30):
    from streamlit.web import cli
    from service import local_game

    base = Path(__file__).resolve().parent
    local_game.enable_local(root or base / "replays" / "local_tables", seed=seed, heartbeat=heartbeat)
    sys.argv = [
        "streamlit", "run", str(base / "ui" / "local_table.py"),
        "--server.address=127.0.0.1", f"--server.port={port}", "--server.headless=true",
        "--server.enableCORS=true", "--server.enableXsrfProtection=true",
        "--server.enableStaticServing=false", "--server.fileWatcherType=none",
        "--client.showErrorDetails=none", "--browser.gatherUsageStats=false",
    ]
    cli.main()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="硅基狼村 · 本机多人桌")
    parser.add_argument("--port", type=int, default=8502)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("请选择 1024 到 65535 之间的本机端口")
    launch(args.port)

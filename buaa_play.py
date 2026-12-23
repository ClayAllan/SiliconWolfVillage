"""Run the main game on loopback with the BUAA gateway as its only model service."""
import argparse
from pathlib import Path
import sys


def launch(port, *, disable_ds_thinking=False):
    from streamlit.web import cli
    from agent import buaa

    buaa.enabled = True
    buaa.disable_ds_thinking = disable_ds_thinking
    sys.argv = [
        "streamlit", "run", str(Path(__file__).with_name("app.py")),
        "--server.address=127.0.0.1", f"--server.port={port}", "--server.headless=true",
        "--server.enableCORS=true", "--server.enableXsrfProtection=true",
        "--server.enableStaticServing=false", "--server.fileWatcherType=none",
        "--client.showErrorDetails=none", "--browser.gatherUsageStats=false",
    ]
    print(f"北航校园版 · 请在本机打开 http://127.0.0.1:{port}", flush=True)
    cli.main()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="硅基狼村 · 北航校园版")
    parser.add_argument("--port", type=int, default=8504)
    parser.add_argument("--disable-ds-thinking", action="store_true",
                        help="仅对北航 deepseek-v4-flash-0731 显式关闭隐式思考")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("请选择 1024 到 65535 之间的本机端口")
    launch(args.port, disable_ds_thinking=args.disable_ds_thinking)

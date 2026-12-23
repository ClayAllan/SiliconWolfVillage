"""Explicit Windows campus-only measurement. Never persist headers, prompts or outputs."""

from contextlib import closing
import http.client
import json
import logging
import os
from pathlib import Path
import socket
import sqlite3
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent import buaa

OUT = ROOT / "benchmarks" / "buaa"
OUT.mkdir(parents=True, exist_ok=True)
HOST, PORT = "10.212.82.50", 3000
URL = f"http://{HOST}:{PORT}/v1"
if buaa.BASE_URL != URL:
    raise RuntimeError("Unexpected gateway")
os.environ["SWV_MAX_CONCURRENT_MODEL_REQUESTS"] = "4"
logging.disable(logging.CRITICAL)


def sdk_httpx():
    """Use the HTTP implementation accepted by the installed OpenAI client."""
    try:
        import httpx2
        from openai import DefaultHttpxClient
    except ImportError:
        pass
    else:
        if issubclass(DefaultHttpxClient, httpx2.Client):
            return httpx2
    import httpx
    return httpx


def _credential():
    key = os.getenv("BUAA_API_KEY", "").strip()
    if key:
        if not key.isascii() or not key.isprintable():
            raise RuntimeError("Invalid campus credential")
        return key
    home = Path.home()
    cfg = json.loads((home / ".config/opencode/opencode.json").read_text("utf-8-sig"))
    if cfg["providers"]["buaa"]["settings"]["baseURL"].rstrip("/") != URL:
        raise RuntimeError("Wrong campus provider")
    with closing(
        sqlite3.connect((home / ".local/share/opencode/opencode.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        rows = db.execute(
            "SELECT value FROM credential WHERE integration_id='buaa' AND active=1"
        ).fetchall()
    if len(rows) != 1:
        raise RuntimeError("No unique campus credential")
    key = json.loads(rows[0][0])["key"].strip()
    if not key or not key.isascii() or not key.isprintable():
        raise RuntimeError("Invalid campus credential")
    return key


def wifi():
    cmd = r"""$p=@(Get-NetConnectionProfile | Where-Object {$_.Name -match '^BUAA(?:[-_ ].*)?$'})
    if ($p.Count -ne 1) {exit 1}
    $i=$p[0].InterfaceIndex
    if ((Get-NetAdapter -InterfaceIndex $i -Physical).Status -ne 'Up') {exit 2}
    $a=(Get-NetIPAddress -InterfaceIndex $i -AddressFamily IPv4).IPAddress
    if ($a -notmatch '^10\.') {exit 3}
    Write-Output "$i $a" """
    i, addr = (
        subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", cmd], stderr=subprocess.DEVNULL, timeout=12
        )
        .decode()
        .split()
    )
    return int(i), addr


class Direct(http.client.HTTPConnection):
    def __init__(self, route, timeout=15):
        super().__init__(HOST, PORT, timeout=timeout)
        self.route = route

    def connect(self):
        from network import connected

        i, addr = self.route
        if not connected(i):
            raise RuntimeError("Disconnected from campus Wi-Fi")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.setsockopt(socket.IPPROTO_IP, 31, struct.pack("!I", i))  # Windows IP_UNICAST_IF
        self.sock.bind((addr, 0))
        self.sock.connect((HOST, PORT))


def preflight(*, before_request=None, on_status=None):
    if os.environ.get("SWV_CONFIRMED_FREE_BUAA") != "yes":
        raise RuntimeError("Confirm free campus quota first")
    route = wifi()
    key = _credential()
    info = {}
    for path in ["/v1/models", "/api/usage/token/"]:
        with closing(Direct(route)) as c:
            start = time.perf_counter()
            c.connect()
            if before_request:
                before_request()
            c.request("GET", path, headers={"Authorization": "Bearer " + key})
            with closing(c.getresponse()) as r:
                if on_status:
                    on_status(r.status)
                if r.status != 200:
                    raise RuntimeError("Campus preflight failed")
                data = r.read()
                info[path] = [r.status, round(1000 * (time.perf_counter() - start), 2)]
        if path == "/v1/models":
            ids = {m["id"] for m in json.loads(data)["data"]}
            info["available"] = [m for m in buaa.MODELS if m in ids]
        elif data.lstrip().startswith(b"{"):
            d = json.loads(data)
            info["quota_fields"] = [
                k
                for k in (d.get("data") or {})
                if k
                in ("total_available", "total_granted", "total_used", "unlimited_quota", "remain_quota")
            ]
            info["quota_ok"] = d.get("data", {}).get("object") == "token_usage" and bool(
                d["data"].get("unlimited_quota") or d["data"].get("total_available", 0) > 0
            )
    (OUT / "preflight.json").write_text(json.dumps(info, indent=2), encoding="utf8")
    if not info.get("quota_ok") or len(info["available"]) != 5:
        raise RuntimeError("Check quota or model access")
    return route, key


if __name__ == "__main__":
    try:
        preflight()
    except Exception as e:
        print(type(e).__name__, e.returncode if isinstance(e, subprocess.CalledProcessError) else "")
        sys.exit(1)

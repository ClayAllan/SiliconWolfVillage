from contextlib import contextmanager, closing, suppress
import json
import os
import socket
import sqlite3
import threading
import time
from campus import OUT, Direct, preflight, buaa

LIMIT = 2_000_000
DB = OUT / "meter.sqlite"
clock = time.perf_counter


@contextmanager
def ledger():
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        yield db


def quota(db):
    configured = db.execute(
        "select 1 from sqlite_master where type='table' and name='round_limit'"
    ).fetchone()
    return db.execute("select tokens from round_limit").fetchone()[0] if configured else LIMIT


def used(db):
    total = db.execute("select coalesce(sum(charge),0) from calls").fetchone()[0]
    if db.execute("select 1 from sqlite_master where type='table' and name='settled'").fetchone():
        total += db.execute("select coalesce(sum(charge),0) from settled").fetchone()[0]
    return total


def setup():
    if os.getenv("SWV_CONFIRMED_FREE_BUAA") != "yes":
        raise RuntimeError("Confirm free campus quota first")
    with ledger() as db:
        db.execute("create table if not exists budget(deadline real, stopped text)")
        db.execute(
            "create table if not exists calls(id integer primary key, tag text, charge integer, data text)"
        )
        db.execute(
            "insert into budget select ?,'' where not exists(select * from budget)",
            (min(time.time(), float(os.getenv("SWV_ROUND_START", time.time()))) + 10800,),
        )
    check()
    return preflight(before_request=check, on_status=stop_on_refusal)


def check():
    with ledger() as db:
        deadline, stop = db.execute("select * from budget").fetchone()
        if stop or deadline - time.time() < 3:
            raise RuntimeError("Round stopped")
        return deadline


def reserve(tag, n):
    with ledger() as db:
        db.execute("begin immediate")
        check()
        total = used(db)
        active = db.execute("select count(*) from calls where data is null").fetchone()[0]
        if not 0 < n <= quota(db) - total or active >= 4:
            raise RuntimeError("Capacity reached")
        return db.execute("insert into calls(tag,charge) values(?,?)", (tag, n)).lastrowid


def terminal_status(status):
    return status in (401, 402, 403) or 300 <= status < 400


def stop_on_refusal(status):
    # Publish the stop before waiting for a potentially slow error body.
    if terminal_status(status):
        with ledger() as db:
            db.execute("update budget set stopped='check service'")


def finish(idx, row):
    with ledger() as db:
        db.execute("begin immediate")
        charge = db.execute("select charge from calls where id=?", (idx,)).fetchone()[0]
        actual = row.get("tokens", 0)
        row["charged"] = actual or charge
        db.execute("update calls set data=?,charge=? where id=?", (json.dumps(row), row["charged"], idx))
        last = [
            json.loads(r[0])["status"]
            for r in db.execute("select data from calls where data is not null order by id desc limit 3")
        ]
        if (
            actual > charge
            or terminal_status(row["status"])
            or (len(last) == 3 and all(s == 429 or s >= 500 or not s for s in last))
        ):
            db.execute("update budget set stopped='check service'")


def rows():
    with ledger() as db:
        db.execute("begin")
        sql = "select * from calls"
        if db.execute("select 1 from sqlite_master where type='table' and name='settled'").fetchone():
            sql += " union all select * from settled"
        return [
            dict(json.loads(d or "{}"), tag=t, charged=n, id=i)
            for i, t, n, d in db.execute(sql + " order by id")
        ]


def send(route, key, tag, body, timeout=60):
    model = body["model"]
    if os.environ.get("SWV_CONFIRMED_FREE_BUAA") != "yes":
        raise RuntimeError("Confirm free campus quota first")
    if model not in buaa.MODELS or not 0 < body["max_tokens"] <= 12288:
        raise ValueError("Unexpected request")
    wire = json.dumps(body, ensure_ascii=False).encode()
    bound = len(wire) + 4096 + body["max_tokens"] + 32 * len(body["messages"])
    from network import connected

    if not connected(route[0]):
        raise RuntimeError("Network changed")
    end = check()
    idx = reserve(tag, bound)
    row = dict(model=model, status=0, bytes=len(wire), cap=body["max_tokens"])
    start = clock()
    deadline = min(end - time.time() - 1, timeout)
    c = Direct(route, deadline)
    alarm = r = None
    try:
        if deadline <= 0:
            raise TimeoutError()
        c.connect()
        # Per-read timeouts do not bound trickling headers, bodies or SSE lines.
        # Keep the socket even when HTTPConnection hands it off to a closing response.
        sock = c.sock

        def interrupt():
            with suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)

        remaining = deadline - (clock() - start)
        if remaining <= 0:
            raise TimeoutError()
        alarm = threading.Timer(remaining, interrupt)
        alarm.daemon = True
        alarm.start()
        # Another process may have received a refusal while we connected.
        check()
        if clock() - start >= deadline:
            raise TimeoutError()
        c.request(
            "POST",
            "/v1/chat/completions",
            wire,
            {"Authorization": "Bearer " + key, "Content-Type": "application/json", "Connection": "close"},
        )
        r = c.getresponse()
        row.update(status=r.status, headers_ms=round(1000 * (clock() - start), 2))
        stop_on_refusal(r.status)
        if clock() - start >= deadline:
            raise TimeoutError()
        result, usage, content = {}, {}, ""
        if r.status != 200:
            # Map known error hints to fixed categories; never log response text.
            sample = r.read(8192).decode("utf-8", "ignore").lower()
            for category, hints in {
                "quota": ("quota", "余额", "额度", "insufficient"),
                "auth": ("permission", "disabled", "expired", "权限", "无权", "认证"),
                "filter": ("content_filter", "sensitive", "敏感", "审核", "安全策略"),
                "rate": ("rate_limit", "限流", "频率"),
                "context": ("context_length", "上下文长度"),
            }.items():
                if any(h in sample for h in hints):
                    row["hint"] = category
                    break
            return row, {}
        if body.get("stream"):
            for line in r:
                if clock() - start > deadline:
                    raise TimeoutError()
                if not line.startswith(b"data:"):
                    continue
                if line[5:].strip() == b"[DONE]":
                    break
                chunk = json.loads(line[5:])
                usage = chunk.get("usage") or usage
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {})
                    if any(delta.get(k) for k in ("content", "reasoning_content", "reasoning")):
                        row.setdefault("first_ms", round(1000 * (clock() - start), 2))
                    if delta.get("content"):
                        row.setdefault("text_ms", round(1000 * (clock() - start), 2))
                        content += delta["content"]
                    if choice.get("finish_reason") == "length":
                        row["length"] = True
        else:
            result = json.loads(r.read())
            usage = result.get("usage") or {}
            content = result["choices"][0]["message"].get("content") or ""
            row["length"] = result["choices"][0].get("finish_reason") == "length"
        # Shutdown may surface as plain EOF instead of an exception.
        if clock() - start >= deadline:
            raise TimeoutError()
        if usage:
            p, o = usage["prompt_tokens"], usage["completion_tokens"]
            if type(p) == type(o) == int and p > 0 and o >= 0:
                row.update(prompt=p, output=o, tokens=max(p + o, usage.get("total_tokens") or 0))
        try:
            data = json.loads(content)
            row["json"] = isinstance(data, dict)
            allowed = (7, 8, 9) if tag.startswith("compact-") else (2, 3)
            row["vote"] = (
                row["json"] and type(data.get("vote_target")) is int and data["vote_target"] in allowed
            )
        except (ValueError, TypeError):
            row.update(json=False, vote=False)
        return row, result
    except Exception as e:
        # A failed body read must not erase a refusal or redirect already received.
        # Only a broken success response counts as a transport failure here.
        if row["status"] == 200:
            row["status"] = 0
        row["error"] = type(e).__name__
        return row, {}
    finally:
        if alarm is not None:
            alarm.cancel()
        if r is not None:
            with suppress(OSError):
                r.close()
        with suppress(OSError):
            c.close()
        row["ms"] = round(1000 * (clock() - start), 2)
        finish(idx, row)

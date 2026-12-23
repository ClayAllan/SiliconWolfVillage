"""Offline paired clock test, no API. Match future completion instants across scheduler versions."""

from concurrent.futures import Future
import json
import tempfile
import threading
import time
from campus import OUT
from agent.ai_agent import AgentManager
from engine.game_engine import GameEngine
from service.game_service import GameService


def once(delay, optimized):
    manager = object.__new__(AgentManager)
    manager.provider = "buaa"
    manager._pending_lock = threading.Lock()
    future = Future()
    manager._pending = {"test": {"future": future}}
    manager._compression_pending = {}
    manager.cancel_all_pending = lambda *_: None
    manager.shutdown = lambda: None
    if not optimized:
        manager.when_ready = None
    engine = GameEngine(manager)
    engine._active_request_id = "test"
    captured = threading.Event()
    ready = threading.Event()
    stamps = {}

    def generate():
        ready.set()
        while not future.done():
            yield {"type": "waiting", "status": ""}
        stamps["collected"] = time.perf_counter()
        captured.set()
        yield {"type": "done", "status": ""}

    with tempfile.TemporaryDirectory() as tmp:
        svc = GameService(engine, tmp, generator=generate(), turbo=True, delay=0)
        svc._archive_locked = lambda *_: None
        try:
            svc.play()
            assert ready.wait(3)
            time.sleep(delay)
            stamps["ready"] = time.perf_counter()
            future.set_result(True)
            assert captured.wait(5)
            return round(1000 * (stamps["collected"] - stamps["ready"]), 3)
        finally:
            svc.close()


if __name__ == "__main__":
    results = []
    for i, delay in enumerate([0.12, 0.48, 0.94, 1.29, 0.37, 0.74]):
        row = {"delay": delay}
        for opt in [i % 2, 1 - i % 2]:
            row[["before", "after"][opt]] = once(delay, opt)
        results.append(row)
        print(row, flush=True)
    (OUT / "scheduler.json").write_text(json.dumps(results, indent=2), "utf8")

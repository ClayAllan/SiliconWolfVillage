#!/usr/bin/env python3
"""Offline benchmark for multi-audience display replay capture.

Measures first capture, unchanged publication, one-event incremental publication,
and a small disk-backed publication. No model API or real player data is used.
"""
from __future__ import annotations

import argparse
import gc
import json
from pathlib import Path
import platform
import sys
import tempfile
import time
import tracemalloc
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchmarks.snapshot_baseline import fixture, stats
from storage.immutable_log import freeze_log_row
from storage.replay_frames import (
    DisplayReplay, _project_public_log, _project_public_log_row, _project_reasoning_row,
)


def append_event(engine, index: int) -> None:
    seat = index % 12 + 1
    engine.public_log.append(freeze_log_row({
        "kind": "player",
        "game_id": engine.game_id,
        "event_seq": len(engine.public_log) + 1,
        "phase": engine.phase,
        "seat": seat,
        "text": f"[incremental-{index:04d}] 新增公开事件",
    }))
    engine.reasoning_log[seat].append(freeze_log_row({
        "label": f"D{engine.day} 增量思考",
        "reasoning": f"增量推理记录 {index}",
        "speech": f"增量发言 {index}",
        "actor_source": "ai",
    }))
    engine.current_speaker = seat


def measure(callback, repeats: int) -> dict:
    for _ in range(2):
        callback()
    gc.collect()
    samples = []
    for _ in range(repeats):
        started = time.perf_counter_ns()
        callback()
        samples.append((time.perf_counter_ns() - started) / 1_000_000)
    return stats(samples)


def peak_allocated_mib(callback) -> float:
    gc.collect()
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        callback()
        _current, peak = tracemalloc.get_traced_memory()
        return round(peak / (1024 * 1024), 3)
    finally:
        tracemalloc.stop()


def prepared_replay(history_rows: int, directory=None):
    engine, _human_seat = fixture(history_rows)
    replay = DisplayReplay(engine.game_id, directory)
    return engine, replay


def measure_first_capture(history_rows: int, repeats: int) -> dict:
    for _ in range(2):
        engine, replay = prepared_replay(history_rows)
        replay.capture(engine)
    gc.collect()
    samples = []
    for _ in range(repeats):
        engine, replay = prepared_replay(history_rows)
        started = time.perf_counter_ns()
        replay.capture(engine)
        samples.append((time.perf_counter_ns() - started) / 1_000_000)
    return stats(samples)


def measure_noop_capture(history_rows: int, repeats: int) -> dict:
    engine, replay = prepared_replay(history_rows)
    replay.capture(engine)
    return measure(lambda: replay.capture(engine), repeats)


def measure_append_capture(history_rows: int, repeats: int) -> dict:
    engine, replay = prepared_replay(history_rows)
    replay.capture(engine)
    counter = 0

    def append_and_capture():
        nonlocal counter
        counter += 1
        append_event(engine, counter)
        replay.capture(engine)

    return measure(append_and_capture, repeats)


def measure_disk_append(history_rows: int, repeats: int) -> dict:
    with tempfile.TemporaryDirectory(prefix="swv-display-replay-") as directory:
        engine, replay = prepared_replay(history_rows, directory)
        replay.capture(engine)
        counter = 0

        def append_and_capture():
            nonlocal counter
            counter += 1
            append_event(engine, counter)
            replay.capture(engine)

        return measure(append_and_capture, repeats)


def measure_append_peak(history_rows: int) -> float:
    engine, replay = prepared_replay(history_rows)
    replay.capture(engine)
    append_event(engine, 1)
    return peak_allocated_mib(lambda: replay.capture(engine))


def projection_scan_counts(history_rows: int) -> dict:
    engine, replay = prepared_replay(history_rows)
    with (
        patch("storage.replay_frames._project_public_log", wraps=_project_public_log) as full,
        patch("storage.replay_frames._project_public_log_row", wraps=_project_public_log_row) as public_row,
        patch("storage.replay_frames._project_reasoning_row", wraps=_project_reasoning_row) as reasoning_row,
    ):
        replay.capture(engine)
        first_full = full.call_count
        full.reset_mock()
        public_row.reset_mock()
        reasoning_row.reset_mock()

        replay.capture(engine)
        unchanged_full = full.call_count
        unchanged_public = public_row.call_count
        unchanged_reasoning = reasoning_row.call_count
        full.reset_mock()
        public_row.reset_mock()
        reasoning_row.reset_mock()

        append_event(engine, 1)
        replay.capture(engine)
        append_full = full.call_count
        append_public = public_row.call_count
        append_reasoning = reasoning_row.call_count

    return {
        "first_capture_full_projection_calls": first_full,
        "unchanged_capture_full_projection_calls": unchanged_full,
        "unchanged_public_row_transforms": unchanged_public,
        "unchanged_reasoning_row_transforms": unchanged_reasoning,
        "append_capture_full_projection_calls": append_full,
        "append_public_row_transforms": append_public,
        "append_reasoning_row_transforms": append_reasoning,
    }


def run_case(history_rows: int, repeats: int) -> dict:
    engine, replay = prepared_replay(history_rows)
    replay.capture(engine)
    return {
        "public_events": history_rows,
        "reasoning_events": sum(len(rows) for rows in engine.reasoning_log.values()),
        "audience_timelines": len(replay.timelines),
        "first_capture": measure_first_capture(history_rows, repeats),
        "unchanged_capture": measure_noop_capture(history_rows, repeats),
        "append_one_capture": measure_append_capture(history_rows, repeats),
        "append_peak_allocated_mib": measure_append_peak(history_rows),
        "projection_scan_counts": projection_scan_counts(history_rows),
        "items_after_initial_capture": len(replay.items),
        "frames_after_initial_capture": replay.frames,
    }


def render_markdown(payload: dict) -> str:
    lines = [
        "# Display replay multi-audience baseline",
        "",
        f"- Commit: {payload['commit']}",
        f"- Python: {payload['python']}",
        f"- Platform: {payload['platform']}",
        f"- Logical CPUs: {payload['logical_cpus']}",
        f"- Repeats: {payload['repeats']}",
        "- Data: deterministic synthetic event histories; offline manager; no model API.",
        "- Audiences: public + 12 seat timelines + omniscient = 14.",
        "",
        "## In-memory capture cost",
        "",
        "| Public events | Reasoning events | First capture P50/P95 ms | No-change capture P50/P95 ms | Append-one capture P50/P95 ms | Append peak MiB | Full scans: first/no-op/append | Suffix transforms: public/reasoning |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for case in payload["cases"]:
        def fmt(name):
            row = case[name]
            return f"{row['median_ms']:.3f}/{row['p95_ms']:.3f}"
        counts = case["projection_scan_counts"]
        lines.append(
            f"| {case['public_events']} | {case['reasoning_events']} | "
            f"{fmt('first_capture')} | {fmt('unchanged_capture')} | "
            f"{fmt('append_one_capture')} | {case['append_peak_allocated_mib']:.3f} | "
            f"{counts['first_capture_full_projection_calls']}/{counts['unchanged_capture_full_projection_calls']}/{counts['append_capture_full_projection_calls']} | "
            f"{counts['append_public_row_transforms']}/{counts['append_reasoning_row_transforms']} |"
        )
    lines += ["", "## Disk-backed append capture", "",
              "| Public events | Append-one capture P50/P95 ms |", "|---:|---:|"]
    for size, row in sorted(payload["disk_append"].items(), key=lambda item: int(item[0])):
        lines.append(f"| {size} | {row['median_ms']:.3f}/{row['p95_ms']:.3f} |")
    lines += [
        "",
        "## Interpretation boundary",
        "",
        "This benchmark measures DisplayReplay.capture and its in-memory/disk recording work. It does not include Streamlit rendering, browser transport, or model latency. Compare runs only with the same synthetic workload and runner class.",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", default="100,1000,5000,15000")
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--disk-sizes", default="100,1000")
    parser.add_argument("--output-dir", default="benchmark-results")
    args = parser.parse_args()
    sizes = [int(item) for item in args.sizes.split(",") if item.strip()]
    disk_sizes = [int(item) for item in args.disk_sizes.split(",") if item.strip()]
    if not sizes or args.repeats < 3 or any(size < 1 for size in sizes + disk_sizes):
        raise SystemExit("sizes must be positive and repeats must be at least 3")

    cases = [run_case(size, args.repeats) for size in sizes]
    disk_append = {
        str(size): measure_disk_append(size, max(3, min(args.repeats, 5)))
        for size in disk_sizes
    }
    payload = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "logical_cpus": __import__("os").cpu_count(),
        "commit": __import__("os").environ.get("GITHUB_SHA", "local"),
        "repeats": args.repeats,
        "cases": cases,
        "disk_append": disk_append,
    }
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "display-replay-baseline.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    report = render_markdown(payload)
    (output / "display-replay-baseline.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()

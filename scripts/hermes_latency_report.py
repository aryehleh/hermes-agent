#!/usr/bin/env python3
"""Read-only Hermes gateway latency report."""

from __future__ import annotations

import argparse
import json
import re
import statistics
from pathlib import Path
from typing import Iterable


DEFAULT_LOG = Path.home() / ".hermes" / "logs" / "gateway.log"
SPAN_RE = re.compile(r"latency spans:\s*(\{.*\})")
READY_RE = re.compile(
    r"response ready:\s+platform=(?P<platform>\S+)\s+chat=(?P<chat>\S+)\s+"
    r"time=(?P<seconds>[0-9.]+)s\s+api_calls=(?P<api_calls>\d+)"
)


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    ordered = sorted(values)
    rank = (len(ordered) - 1) * pct
    lower = int(rank)
    upper = min(lower + 1, len(ordered) - 1)
    weight = rank - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def iter_rows(path: Path) -> Iterable[dict]:
    for line in path.read_text(errors="replace").splitlines():
        span_match = SPAN_RE.search(line)
        if span_match:
            try:
                row = json.loads(span_match.group(1))
                row.setdefault("source", "latency_spans")
                yield row
                continue
            except Exception:
                pass
        ready_match = READY_RE.search(line)
        if ready_match:
            yield {
                "source": "response_ready",
                "platform": ready_match.group("platform"),
                "chat_id": ready_match.group("chat"),
                "total_seconds": float(ready_match.group("seconds")),
                "api_calls": int(ready_match.group("api_calls")),
                "route": "unknown",
            }


def summarize(label: str, rows: list[dict]) -> list[str]:
    seconds = [float(row.get("total_seconds") or 0.0) for row in rows if row.get("total_seconds") is not None]
    if not seconds:
        return [f"{label}: no rows"]
    api_calls = [int(row.get("api_calls") or 0) for row in rows]
    tool_events = sum(len(row.get("tool_events") or []) for row in rows)
    compressed = sum(1 for row in rows if row.get("hygiene_compression_blocked"))
    return [
        f"{label}: n={len(rows)} p50={statistics.median(seconds):.1f}s "
        f"p95={percentile(seconds, 0.95):.1f}s max={max(seconds):.1f}s "
        f"avg={statistics.mean(seconds):.1f}s api_avg={statistics.mean(api_calls):.1f} "
        f"tool_events={tool_events} compression_blocked={compressed}",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", default=str(DEFAULT_LOG), help="gateway log path")
    parser.add_argument("--platform", default="", help="optional platform filter, e.g. whatsapp")
    parser.add_argument("--tail", type=int, default=5000, help="read only the last N parsed rows")
    args = parser.parse_args()

    path = Path(args.log).expanduser()
    if not path.exists():
        raise SystemExit(f"log not found: {path}")

    rows = list(iter_rows(path))
    if args.platform:
        rows = [row for row in rows if str(row.get("platform") or "").lower() == args.platform.lower()]
    if args.tail > 0:
        rows = rows[-args.tail:]

    print(f"log={path}")
    print(f"rows={len(rows)}")
    for line in summarize("all", rows):
        print(line)
    for route in sorted({str(row.get("route") or "unknown") for row in rows}):
        route_rows = [row for row in rows if str(row.get("route") or "unknown") == route]
        for line in summarize(f"route={route}", route_rows):
            print(line)

    simple = [row for row in rows if str(row.get("route") or "") == "simple_answer"]
    if simple:
        simple_seconds = [float(row.get("total_seconds") or 0.0) for row in simple]
        print(
            "balanced_target_simple="
            f"p50<=15:{statistics.median(simple_seconds) <= 15} "
            f"p95<=30:{percentile(simple_seconds, 0.95) <= 30}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Compare headless runs before and after a change.

compare.py --before a.json b.json c.json --after d.json e.json f.json

Each file is the output of `claude -p ... --output-format json`.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

MIN_RUNS = 3
USAGE_FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")
METRICS = ("total_cost_usd", "num_turns", *USAGE_FIELDS)


@dataclass(frozen=True)
class Side:
    label: str
    runs: tuple[dict[str, float], ...]

    def values(self, metric: str) -> list[float]:
        return [run[metric] for run in self.runs]

    def median(self, metric: str) -> float:
        return statistics.median(self.values(metric))

    def spread(self, metric: str) -> float:
        values = self.values(metric)
        return max(values) - min(values)


def load_run(path: Path) -> dict[str, float]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"compare.py: {path} is not JSON: {error.msg}") from error
    if "total_cost_usd" not in result:
        raise SystemExit(f"compare.py: {path} has no total_cost_usd; was it run with --output-format json?")
    usage = result.get("usage", {})
    return {
        "total_cost_usd": float(result["total_cost_usd"]),
        "num_turns": float(result.get("num_turns", 0)),
        **{field: float(usage.get(field, 0)) for field in USAGE_FIELDS},
    }


def verdict(before: Side, after: Side, metric: str) -> str:
    change = after.median(metric) - before.median(metric)
    noise = max(before.spread(metric), after.spread(metric))
    if change == 0:
        return "no change"
    return "beyond spread" if abs(change) > noise else "within spread: noise"


def percent(before: float, after: float) -> str:
    return f"{(after - before) / before * 100:+.1f}%" if before else "n/a"


def report(before: Side, after: Side) -> None:
    print(f"runs: before {len(before.runs)}, after {len(after.runs)} (medians)")
    for side in (before, after):
        if len(side.runs) < MIN_RUNS:
            print(f"warning: {side.label} has fewer than {MIN_RUNS} runs; the spread check is weak")
    print(f"{'metric':<28}{'before':>14}{'after':>14}{'change':>10}  verdict")
    for metric in METRICS:
        old, new = before.median(metric), after.median(metric)
        print(f"{metric:<28}{old:>14.4f}{new:>14.4f}{percent(old, new):>10}  {verdict(before, after, metric)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare headless runs before and after a change.")
    parser.add_argument("--before", nargs="+", type=Path, required=True)
    parser.add_argument("--after", nargs="+", type=Path, required=True)
    args = parser.parse_args()

    before = Side("before", tuple(load_run(path) for path in args.before))
    after = Side("after", tuple(load_run(path) for path in args.after))
    report(before, after)
    return 0


if __name__ == "__main__":
    sys.exit(main())

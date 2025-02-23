"""Compare warmed ONNX CPU runs under a backlog and small waves of arrivals."""

import argparse
import asyncio
import json
import platform
from dataclasses import asdict
from pathlib import Path

import numpy
import onnxruntime

from .measure import Trial, measure
from .rows import backend
from .workload import LOADS, POLICIES, SEED, Load, Policy


def recording(load: Load, policy: Policy, trials: list[Trial]) -> dict:
    summaries = [trial.summary() for trial in trials]
    order = sorted(range(len(trials)), key=lambda i: summaries[i]["elapsedMs"])
    selected = order[len(order) // 2]
    trial = trials[selected]
    return {
        "load": asdict(load),
        "policy": asdict(policy),
        "selected": selected,
        "runs": summaries,
        "rows": [asdict(row) for row in trial.rows],
        "spans": [asdict(span) for span in trial.calls],
    }


async def benchmark(repeats: int = 5) -> dict:
    if repeats < 1 or repeats % 2 == 0:
        raise ValueError("Choose a positive odd repeat count")
    cpu = backend()
    # Exclude model creation, first graph execution and thread-pool startup.
    await measure(cpu, Load("warmup", 64, 64, 0), POLICIES[1])
    recordings = []
    for load in LOADS:
        samples: dict[str, list[Trial]] = {p.name: [] for p in POLICIES}
        for turn in range(repeats):
            shift = turn % len(POLICIES)
            for policy in POLICIES[shift:] + POLICIES[:shift]:
                samples[policy.name].append(await measure(cpu, load, policy))
        for policy in POLICIES:
            recordings.append(recording(load, policy, samples[policy.name]))
    return {
        "environment": {
            "python": platform.python_version(),
            "os": platform.system(),
            "machine": platform.machine(),
            "numpy": numpy.__version__,
            "runtime": onnxruntime.__version__,
            "provider": cpu.session.get_providers()[0],
            "threads": 1,
        },
        "seed": SEED,
        "recordings": recordings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--write", type=Path, help="Save the static lab's data file")
    parser.add_argument("--json", type=Path, help="Save standalone observations and summaries")
    args = parser.parse_args()
    if args.repeats < 1 or args.repeats % 2 == 0:
        parser.error("--repeats must be a positive odd integer")
    report = asyncio.run(benchmark(args.repeats))
    print(report["environment"])
    print("load     policy      calls      rows/s   p50 ms   p95 ms   padding")
    for record in report["recordings"]:
        stats = record["runs"][record["selected"]]
        print(
            f"{record['load']['name']:8} {record['policy']['name']:10} {stats['calls']:6d}"
            f" {stats['rowsPerSecond']:11.1f} {stats['p50Ms']:8.3f} {stats['p95Ms']:8.3f}"
            f" {stats['paddingPct']:8.2f}%"
        )
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.write:
        data = json.dumps(report, separators=(",", ":"))
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(f"window.BATCH_LANE = {data};\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

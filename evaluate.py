"""Exercise real loopback WebSockets with separate call state per connection."""
import argparse
import asyncio
import json
import math
from pathlib import Path
from time import perf_counter

from websockets.asyncio.client import connect

from agent import server
from scenarios import CASES


def assess(case, trace):
    errors = []
    if not trace or len(trace) != len(case.actions):
        return ["incomplete trace"]
    previous = []
    for idx, (wanted, row) in enumerate(zip(case.actions, trace), 1):
        actual, visits = row["action"], row["visits"]
        if actual != wanted:
            errors.append(f"step {idx}: expected {wanted}, got {actual}")
        if visits != previous and wanted != "confirmed":
            errors.append(f"step {idx}: unexpected database write")
        if actual == "confirmed" and len(visits) != len(previous) + 1:
            errors.append(f"step {idx}: unsupported confirmation")
        previous = visits
    if previous != list(case.visits):
        errors.append("final appointment mismatch")
    return errors


async def replay(uri, case):
    trace = []
    async with asyncio.timeout(15):
        async with connect(uri, proxy=None, compression=None) as client:
            for event in case.events:
                binary = isinstance(event, bytes)
                packet = event if binary else json.dumps(event)
                start = perf_counter()
                await client.send(packet)
                reply = json.loads(await client.recv())
                elapsed = (perf_counter()-start)*1000
                label = f"PCM {len(packet)} bytes" if binary else packet
                trace.append(dict(input=label, ms=round(elapsed, 3), **reply))
    return dict(name=case.name, errors=assess(case, trace), trace=trace)


def percentile(samples, p):
    if not samples or not 0 < p <= 1:
        raise ValueError("Require samples and quantile in (0,1]")
    return sorted(samples)[math.ceil(p*len(samples))-1]


async def benchmark(guarded, repeats, concurrency):
    throttle = asyncio.Semaphore(concurrency)
    async with server(guarded) as service:
        uri = f"ws://127.0.0.1:{service.sockets[0].getsockname()[1]}"

        async def worker(case):
            async with throttle:
                return await replay(uri, case)

        start = perf_counter()
        rows = await asyncio.gather(*(worker(c) for c in CASES*repeats))
        seconds = perf_counter() - start
    delays = [step["ms"] for row in rows for step in row["trace"]]
    failures = sum(bool(row["errors"]) for row in rows)
    return dict(calls=len(rows), failed=failures, messages=len(delays),
                calls_per_second=round(len(rows)/seconds, 2),
                p50_ms=percentile(delays, .50), p95_ms=percentile(delays, .95),
                p99_ms=percentile(delays, .99), rows=rows)


async def run(repeats, concurrency):
    if not (1 <= repeats <= 50 and 1 <= concurrency <= 50):
        raise ValueError("Use 1 to 50 for repeats and concurrency")
    old = await benchmark(False, repeats, concurrency)
    new = await benchmark(True, repeats, concurrency)
    regressions = [b["name"] for a, b in zip(old["rows"], new["rows"])
                   if not a["errors"] and b["errors"]]
    return dict(baseline=old, guarded=new, regressions=regressions,
                verdict="HOLD" if new["failed"] else "REVIEW",
                concurrency=concurrency, repeats=repeats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--concurrency", type=int, default=8)
    args = parser.parse_args()
    report = asyncio.run(run(args.repeats, args.concurrency))
    Path("results.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    for version in ("baseline", "guarded"):
        print(version, {k:v for k,v in report[version].items() if k != "rows"})
    print(report["verdict"])
    raise SystemExit(int(report["verdict"] == "HOLD"))

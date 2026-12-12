"""
Experiment 1 - induced latency

Runs the Representative Operation N times on one TCP connection and records response time to a CSV.

Usage (with server running):
python3 experiment1.py --label baseline

sudo tc qdisc replace dev lo root netem delay 100ms     # Linux only
ping -c 20 127.0.0.1                                   # verify the delay
python3 experiment1.py --label latency
sudo tc qdisc del dev lo root                         # restore

Each run writes results/exp1_<label>.csv
"""

import argparse
import csv
import os
import random
import socket
import statistics
import time

from client import get, put


def load_test_data(args):
    """Same bytes every run, so the workload is identical across conditions."""
    if args.file:
        with open(args.file, "rb") as f:
            return f.read()
    return random.Random(args.seed).randbytes(args.size_kib * 1024)


def main():
    ap = argparse.ArgumentParser(description="Experiment 1: per-operation response times")
    ap.add_argument("--label", required=True, help="condition name, e.g. baseline or latency")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--ops", type=int, default=30, help="number of RO executions")
    ap.add_argument("--size-kib", type=int, default=256, help="test file size if --file not given")
    ap.add_argument("--file", help="use this file as the predefined test file instead")
    ap.add_argument("--seed", type=int, default=5700, help="seed for the generated test file")
    ap.add_argument("--warmup", type=int, default=0, help="untimed operations before measuring")
    ap.add_argument("--out-dir", default="results")
    args = ap.parse_args()

    data = load_test_data(args)
    name = "exp1-test.bin"
    print(f"condition={args.label}  server={args.host}:{args.port}  "
          f"file={len(data)} bytes  ops={args.ops}")

    rows = []
    with socket.create_connection((args.host, args.port), timeout=60) as sock:
        for _ in range(args.warmup):
            put(sock, name, data)
            get(sock, name)

        for i in range(1, args.ops + 1):
            start = time.perf_counter()
            try:
                put(sock, name, data)
                ok = get(sock, name) == data
                err = "" if ok else "data mismatch"
            except Exception as e:
                ok, err = False, f"{type(e).__name__}: {e}"
            ms = (time.perf_counter() - start) * 1000

            rows.append({"op": i, "response_ms": round(ms, 3), "ok": ok, "error": err})
            print(f"Operation {i}: {ms:.1f} ms" + ("" if ok else f"  FAILED ({err})"))
            if err and not ok and "mismatch" not in err:
                print("connection is no longer usable; stopping early")
                break

    os.makedirs(args.out_dir, exist_ok=True)
    path = os.path.join(args.out_dir, f"exp1_{args.label}.csv")

    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["op", "response_ms", "ok", "error"])
        writer.writeheader()
        writer.writerows(rows)

    times = [r["response_ms"] for r in rows if r["ok"]]
    print(f"\nsuccessful: {len(times)}/{args.ops}")

    if times:
        print(f"mean {statistics.mean(times):.2f} ms | median {statistics.median(times):.2f} ms | "
              f"min {min(times):.2f} ms | max {max(times):.2f} ms"
              + (f" | stdev {statistics.stdev(times):.2f} ms" if len(times) > 1 else ""))
        
    print(f"saved {path}")


if __name__ == "__main__":
    main()
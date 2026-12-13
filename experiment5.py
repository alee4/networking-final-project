"""
Experiment 5 for System Improvement - server failure with automatic reconnection

Same as Experiment 4, 20 ROs, 1 s apart, kill -9 the server partway
through, restart it about 3 s later, but each RO runs through
client.RetryingConnection, so the client reconnects and retries instead of
staying failed.

Usage:
terminal 1:  python3 server.py --port 9000
terminal 2:  python3 experiment5.py --label reconnect
terminal 3:  (after about 6 successful ops)
            date +%T.%3N; kill -9 $(pgrep -f server.py)
            then restart the server in terminal 1 about 3 s later

Recovery time = end of the first successful RO after the outage (printed)
minus the server's restart time (its "listening on" log line).

Writes results/exp5_<label>.csv
"""

import argparse
import csv
import os
import random
import time
from datetime import datetime

from client import RetryingConnection, get, put


def now():
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def main():
    ap = argparse.ArgumentParser(description="Experiment 5: server failure with automatic reconnection")
    ap.add_argument("--label", default="reconnect")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--ops", type=int, default=20, help="number of RO attempts")
    ap.add_argument("--interval", type=float, default=1.0, help="seconds between RO attempts")
    ap.add_argument("--size-kib", type=int, default=256)
    ap.add_argument("--seed", type=int, default=5700)
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--out-dir", default="results")
    args = ap.parse_args()

    data = random.Random(args.seed).randbytes(args.size_kib * 1024)
    name = "exp4-test.bin"

    print(f"{now()} {args.ops} ROs, {args.interval}s apart, {args.size_kib} KiB file")
    conn = RetryingConnection(args.host, args.port, timeout=args.timeout)
    rows = []

    def ro(sock):
        """Representative Operation, same as Experiment 4: upload, download, compare."""
        put(sock, name, data)
        return get(sock, name) == data

    for i in range(1, args.ops + 1):
        start_wall, t0 = now(), time.perf_counter()
        retries_before = conn.retry_count

        try:
            ok = conn.run(ro)
            err = "" if ok else "data mismatch"
        except Exception as e:
            ok, err = False, f"{type(e).__name__}: {e}"

        ms = (time.perf_counter() - t0) * 1000
        retries = conn.retry_count - retries_before
        rows.append({"op": i, "start": start_wall, "end": now(), "duration_ms": round(ms, 2),
                     "ok": ok, "retries": retries, "error": err})

        status = "OK" if ok else f"FAILED  {err}"
        print(f"{rows[-1]['end']} op {i:2d}: {status} ({ms:.1f} ms, {retries} retries)")
        time.sleep(args.interval)

    conn.close()

    os.makedirs(args.out_dir, exist_ok=True)
    path = os.path.join(args.out_dir, f"exp5_{args.label}.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print(f"\nsuccessful ROs: {sum(r['ok'] for r in rows)}/{args.ops}")

    # the first op that needed a retry is the one the outage interrupted
    hit = next((r for r in rows if r["retries"] or not r["ok"]), None)
    if hit:
        after = [r for r in rows if r["op"] > hit["op"]]
        first_ok = next((r for r in [hit] + after if r["ok"]), None)
        print(f"interrupted op: {hit['op']} ({hit['retries']} retries, {hit['duration_ms']} ms)")
        print(f"ROs after it: {sum(r['ok'] for r in after)}/{len(after)} OK")
        if first_ok:
            print(f"first successful RO after the outage ended at {first_ok['end']}")

    print(f"saved {path}")


if __name__ == "__main__":
    main()
"""
Experiment 4 - server failure

Runs the Representative Operation repeatedly on one connection, with a pause
between operations, while you kill and restart the server partway through.

it does not reconnect, once the connection fails, it stays
failed, so every later operation is counted as failed.

Records for every operation: wall clock start/end (ms precision), duration,
success, and the exact exception. 
At the end it opens one fresh connection to check whether the restarted 
server is reachable again.

Usage:
terminal 1:  python3 server.py --port 9000
terminal 2:  python3 experiment4.py --label failure
terminal 3:  (after a few successful ops)
            date +%T.%3N; kill -9 $(pgrep -f server.py)
            then restart the server in terminal 1 a few seconds later

Detection delay = time of the first failure (printed) minus the kill time
(printed by date). 

Writes results/exp4_<label>.csv
"""

import argparse
import csv
import os
import random
import socket
import time
from datetime import datetime

from client import get, put


def now():
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def main():
    ap = argparse.ArgumentParser(description="Experiment 4: server failure during normal use")
    ap.add_argument("--label", default="failure")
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

    print(f"{now()} connecting to {args.host}:{args.port}  "
          f"({args.ops} ROs, {args.interval}s apart, {args.size_kib} KiB file)")
    
    sock = socket.create_connection((args.host, args.port), timeout=args.timeout)

    rows, first_failure = [], None

    for i in range(1, args.ops + 1):
        start_wall, t0 = now(), time.perf_counter()

        if sock is None:
            ok, err = False, "connection already failed; client does not reconnect"

        else:
            try:
                put(sock, name, data)
                ok = get(sock, name) == data
                err = "" if ok else "data mismatch"

            except Exception as e:
                ok, err = False, f"{type(e).__name__}: {e}"
                sock.close()
                sock = None

        ms = (time.perf_counter() - t0) * 1000
        end_wall = now()

        rows.append({"op": i, "start": start_wall, "end": end_wall,
                     "duration_ms": round(ms, 2), "ok": ok, "error": err})
        
        if ok:
            print(f"{end_wall} op {i:2d}: OK ({ms:.1f} ms)")

        else:
            print(f"{end_wall} op {i:2d}: FAILED  {err}")
            if first_failure is None:
                first_failure = rows[-1]

        time.sleep(args.interval)

    if sock is not None:
        sock.close()

    # check if server is back. (diagnostic: a new connection, not part of the workload)
    try:
        with socket.create_connection((args.host, args.port), timeout=5) as s:
            put(s, name, data)
            back = "yes: a NEW connection completed a full RO"

    except Exception as e:
        back = f"no ({type(e).__name__}: {e})"

    os.makedirs(args.out_dir, exist_ok=True)
    path = os.path.join(args.out_dir, f"exp4_{args.label}.csv")

    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    ok_count = sum(r["ok"] for r in rows)
    print(f"\nsuccessful ROs: {ok_count}/{args.ops}   failed: {args.ops - ok_count}/{args.ops}")

    if first_failure:
        print(f"first failure: op {first_failure['op']} at {first_failure['end']} "
              f"(op started {first_failure['start']}, failed after "
              f"{first_failure['duration_ms']} ms)")
        
        print(f"  error: {first_failure['error']}")

    print(f"server reachable at end of run: {back}")
    print(f"saved {path}")


if __name__ == "__main__":
    main()
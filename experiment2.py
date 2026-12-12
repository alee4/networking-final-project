"""
Experiment 2 - TCP under packet loss

Workload: 
one large Representative Operation per run, upload a predefined
test file, download it again, and verify the bytes match. The same
file is used for every run.

Records per run: 
upload time, download time, total completion time, and the change in the 
kernel's TCP retransmission counter (linux only) as a
cross check for the Wireshark count.

Usage (server running):

    sudo tcpdump -i lo port 9000 -s 128 -w baseline-loss-test.pcap
    python3 experiment2.py --label baseline
    # Ctrl+C tcpdump

    sudo tc qdisc replace dev lo root netem loss 5%
    tc qdisc show dev lo                                 # verify
    sudo tcpdump -i lo port 9000 -s 128 -w loss.pcap
    python3 experiment2.py --label loss
    # Ctrl+C tcpdump
    sudo tc qdisc del dev lo root                     # restore

Count retransmissions in Wireshark with the display filter:
tcp.analysis.retransmission

Writes to results/exp2_<label>.csv
"""

import argparse
import csv
import os
import random
import socket
import statistics
import time

from client import get, put


def read_retrans_segs():
    """System wide count of retransmitted TCP segments, Linux only, else None

    Both client and server run on this machine, so the change across a run
    covers retransmissions in both directions. Other TCP traffic on the
    machine also counts, so keep the machine otherwise quiet.
    """
    try:
        with open("/proc/net/snmp") as f:
            tcp = [line.split() for line in f if line.startswith("Tcp:")]
        header, values = tcp[0], tcp[1]
        return int(values[header.index("RetransSegs")])
    except (OSError, IndexError, ValueError):
        return None


def load_test_data(args):
    if args.file:
        with open(args.file, "rb") as f:
            return f.read()
    return random.Random(args.seed).randbytes(args.size_mib * 1024 * 1024)


def main():
    ap = argparse.ArgumentParser(description="Experiment 2: large transfer under packet loss")
    ap.add_argument("--label", required=True, help="condition name, e.g. baseline or loss")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--runs", type=int, default=3, help="repetitions of the workload")
    ap.add_argument("--size-mib", type=int, default=8, help="test file size if --file not given")
    ap.add_argument("--file", help="use this file as the predefined test file instead")
    ap.add_argument("--seed", type=int, default=5700, help="seed for the generated test file")
    ap.add_argument("--timeout", type=float, default=120.0, help="socket timeout in seconds")
    ap.add_argument("--out-dir", default="results")
    args = ap.parse_args()

    data = load_test_data(args)
    name = "exp2-test.bin"

    print(f"condition={args.label}  server={args.host}:{args.port}  "
          f"file={len(data)} bytes ({len(data) / 2**20:.1f} MiB)  runs={args.runs}")
    
    if read_retrans_segs() is None:
        print("(kernel retransmission counter not available on this OS; use Wireshark)")

    rows = []

    for run in range(1, args.runs + 1):
        row = {"run": run, "upload_ms": "", "download_ms": "", "total_ms": "",
               "ok": False, "kernel_retrans": "", "error": ""}
        
        try:
            # Connect before timing, so the handshake isnt part of the measurement
            with socket.create_connection((args.host, args.port), timeout=args.timeout) as sock:
                r0 = read_retrans_segs()
                t0 = time.perf_counter()
                put(sock, name, data)
                t1 = time.perf_counter()
                got = get(sock, name)
                t2 = time.perf_counter()
                r1 = read_retrans_segs()

            row.update(upload_ms=round((t1 - t0) * 1000, 1),
                       download_ms=round((t2 - t1) * 1000, 1),
                       total_ms=round((t2 - t0) * 1000, 1),
                       ok=(got == data))
            
            if not row["ok"]:
                row["error"] = "data mismatch"

            if r0 is not None and r1 is not None:
                row["kernel_retrans"] = r1 - r0

        except Exception as e:
            row["error"] = f"{type(e).__name__}: {e}"

        rows.append(row)

        if row["ok"]:
            retrans = (f", kernel retransmissions {row['kernel_retrans']}"
                       if row["kernel_retrans"] != "" else "")
            
            print(f"Run {run}: total {row['total_ms']} ms "
                  f"(upload {row['upload_ms']} ms, download {row['download_ms']} ms){retrans}")
            
        else:
            print(f"Run {run}: FAILED ({row['error']})")

    os.makedirs(args.out_dir, exist_ok=True)
    path = os.path.join(args.out_dir, f"exp2_{args.label}.csv")

    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    ok = [r for r in rows if r["ok"]]
    print(f"\nsuccessful: {len(ok)}/{args.runs}")

    if ok:
        totals = [r["total_ms"] for r in ok]
        mib = len(data) / 2**20
        mean_s = statistics.mean(totals) / 1000

        print(f"completion time: mean {statistics.mean(totals):.1f} ms, "
              f"min {min(totals):.1f} ms, max {max(totals):.1f} ms")
        
        print(f"effective throughput: {2 * mib / mean_s:.1f} MiB/s (upload + download)")

        if all(r["kernel_retrans"] != "" for r in ok):
            print(f"kernel retransmissions: total {sum(r['kernel_retrans'] for r in ok)} "
                  f"across {len(ok)} run(s)")
            
    print(f"saved {path}")


if __name__ == "__main__":
    main()
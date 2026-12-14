# Networked File-Storage Service over TCP

CS 5700 final project

A client/server file-storage service built with TCP sockets. 
Clients can upload, download, list, and delete files of any type. The server handles many clients concurrently, with one thread per connection, and verifies every transfer with SHA-256.

## Files

| Path | Purpose |
|---|---|
| `protocol.py` | Message types, error codes, and framing (`send_msg`, `recv_msg`, `recv_exact`) |
| `server.py` | Threaded TCP server, stores files under `storage/` |
| `client.py` | Command line client |
| `loadtest.py` | Experiment 3: concurrent clients |
| `experiment1.py` | Experiment 1: induced latency (per operation response times) |
| `experiment2.py` | Experiment 2: large transfer under packet loss |
| `experiment4.py` | Experiment 4: server failure, original client (no reconnection) |
| `experiment5.py` | System improvement: same as Experiment 4, with automatic reconnection |
| `plot_exp1.py` | Generates the Experiment 1 graph |
| `saved_results/` | All measurement output CSVs from my own experiments |
| `saved_captures/` | All packet captures (`.pcap`) from my own experiments |
| `figures/` | Generated graphs |

## Setup

My environment: Ubuntu 26.04 LTS VM (4 cores, 8 GB RAM), Python 3.14.
The client and server both run on the same machine and communicate over
`127.0.0.1:9000`.

```bash
sudo apt update
sudo apt install -y iproute2 iputils-ping tcpdump    # tc/netem, ping, tcpdump
git clone https://github.com/alee4/networking-final-project.git
cd networking-final-project
mkdir -p results captures figures
```

The client, server, and experiment scripts use only the Python standard library.
`plot_exp1.py` also needs matplotlib:

```bash
sudo apt install -y python3-matplotlib
```

Packet captures were analyzed in Wireshark (any recent version).

## Starting the server

```bash
python3 server.py                     # listens on 0.0.0.0:9000, stores files in ./storage
python3 server.py --port 9001         # different port
python3 server.py --root ./mystore    # different storage directory than default ./storage
```

On startup the server deletes any partial uploads left in `storage/tmp/` by a
crash and rebuilds its file index from `storage/files/`. Stop it with Ctrl+C.

## Starting a client

Global options (`--host`, `--port`, `--delay`) go before the command

```bash
python3 client.py put report.pdf                  # upload
python3 client.py put report.pdf --name copy.pdf  # upload under another name
python3 client.py get report.pdf -o out.pdf       # download, SHA-256 verified
python3 client.py list                            # list stored files
python3 client.py delete copy.pdf                 # delete
python3 client.py roundtrip report.pdf            # Full Representative Operation
```

A test file for manual runs:

```bash
head -c 8M /dev/urandom > big.bin
```

## Launching multiple clients

Several independent client processes:

```bash
for i in 1 2 3 4 5; do python3 client.py roundtrip big.bin & done; wait
```

Or the load-test script, which starts N clients at the same moment, each on its
own connection. This script is also used for Experiment 3:

```bash
python3 loadtest.py --clients 5 --ops 20 --size-kib 4096
```

## Representative Operation 

**Upload a predefined test file, download it again, and verify the bytes match**
(one PUT followed by one GET on the same connection). Storing and retrieving
files is the core purpose of the service, and the operation has both transfer
directions plus the integrity check.

- Manual: `python3 client.py roundtrip <file>`
- Experiment scripts: the test file is generated from a fixed seed (`--seed 5700`
  by default), so every run and every condition uses identical bytes.
- Timing (`time.perf_counter`, client side) runs from just before PUT_BEGIN to
  just after the final OK of the GET. Connections are opened before timing
  starts, so the TCP handshake is not included.

## Protocol and TCP message framing

TCP delivers a reliable, ordered byte stream but does not preserve message
boundaries, so every message is length prefixed, type (1B) + payload length (4B) + payload (length B)

The receiver reads exactly 5 header bytes, then exactly L payload bytes. Payloads larger than
1 MiB are rejected and the connection is closed. File data travels in 64 KiB
chunks.

| Type | ID | Direction | Payload |
|---|---|---|---|
| PUT_BEGIN | 1 | C→S | size (u64), SHA-256 (32 B), filename |
| PUT_CHUNK | 2 | C→S | raw file bytes |
| PUT_END | 3 | C→S | empty |
| GET | 4 | C→S | filename |
| DATA | 5 | S→C | raw file bytes |
| LIST | 6 | C→S | empty |
| LIST_RESP | 7 | S→C | repeated: name length (u16), name, size (u64), SHA-256 |
| DELETE | 8 | C→S | filename |
| OK | 9 | S→C | short text, or size + SHA-256 after a GET |
| ERR | 10 | S→C | error code (u16), message |

Upload: `PUT_BEGIN → OK → PUT_CHUNK × N → PUT_END → OK | ERR`
Download: `GET → DATA × N → OK (size, SHA-256) | ERR`

## Reproducing the experiments

Run each experiment from a clean state, in separate terminals for the server,
the experiment script, and (where used) `tcpdump`:

```bash
rm -rf storage && python3 server.py --port 9000
```

Before every baseline, make sure no network impairment is active:

```bash
sudo tc qdisc del dev lo root
tc qdisc show dev lo  # must not show netem
```

Add `-Z $USER` to `tcpdump` so the capture files are owned by you (otherwise
`sudo chown $USER captures/*.pcap` afterwards).

### Experiment 1: Induced latency, 30 operations per condition, 256 KiB file

```bash
ping -c 20 127.0.0.1                                        # baseline RTT
sudo tcpdump -i lo port 9000 -s 128 -Z $USER -w captures/exp1_baseline.pcap
python3 experiment1.py --label baseline                     # -> results saved to results/exp1_baseline.csv

sudo tc qdisc replace dev lo root netem delay 100ms
ping -c 20 127.0.0.1                                        # verify: ~200 ms RTT
sudo tcpdump -i lo port 9000 -s 128 -Z $USER -w captures/exp1_latency.pcap
python3 experiment1.py --label latency                      # -> results saved to results/exp1_latency.csv
sudo tc qdisc del dev lo root
```

### Experiment 2: TCP under packet loss, one 8 MiB operation per run, 5 runs per condition

```bash
sudo tcpdump -i lo port 9000 -s 128 -Z $USER -w captures/exp2_baseline.pcap
python3 experiment2.py --label baseline --runs 5            # -> results/exp2_baseline.csv

sudo tc qdisc replace dev lo root netem loss 5%
tc qdisc show dev lo                                        # verify netem loss 5%
sudo tcpdump -i lo port 9000 -s 128 -Z $USER -w captures/exp2_loss.pcap
python3 experiment2.py --label loss --runs 5                # -> results/exp2_loss.csv
sudo tc qdisc del dev lo root
```

### Experiment 3: Concurrent clients, 20 operations per client, 4 MiB file

```bash
python3 loadtest.py --clients 1 --ops 20 --size-kib 4096
python3 loadtest.py --clients 3 --ops 20 --size-kib 4096
python3 loadtest.py --clients 5 --ops 20 --size-kib 4096
```

### Experiment 4: Server failure, 20 operations, 1 s apart, 256 KiB file

```bash
sudo tcpdump -i lo port 9000 -s 128 -Z $USER -w captures/exp4_failure.pcap
python3 experiment4.py --label failure                      # -> results/exp4_failure.csv
```

After about 6 successful operations, kill the server and restart it 3 s later from
another terminal

```bash
date +%T.%3N; kill -9 $(pgrep -f server.py); sleep 3; date +%T.%3N; python3 server.py --port 9000
```

### System improvement: automatic reconnection (same workload as Experiment 4)

```bash
python3 experiment5.py --label reconnect                    # -> results/exp5_reconnect.csv
# after about 6 successful operations run the same kill/restart command as Experiment 4
```
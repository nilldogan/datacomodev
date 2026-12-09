"""Run the assignment's Part 5 measurements and save CSV data and plots."""
import argparse
import csv
import random
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from plotting import line_plot

SUMMARY = re.compile(r"bytes=(\d+) time=([0-9.]+) throughput_kbps=([0-9.]+) sent=(\d+) retx=(\d+)")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]



def estimate_stopwait_rtt(log_path):
    samples = []
    pending = None
    retransmitted = False
    for line in log_path.read_text().splitlines():
        fields = line.split()
        if len(fields) < 4:
            continue
        timestamp, event, kind, seq = fields[:4]
        if kind != "DATA":
            if event == "RECV" and kind == "ACK" and pending is not None:
                if seq == pending[1] and not retransmitted:
                    samples.append(float(timestamp) - pending[0])
                pending = None
                retransmitted = False
            continue
        if event == "SEND":
            pending = (float(timestamp), seq)
        elif event == "RESEND" or event == "TIMEOUT":
            retransmitted = True
    return sum(samples) / len(samples) if samples else None

def run_one(root, outdir, source, proto, window, loss, seed, run_id):
    port = free_port()
    received = outdir / f"received_{run_id}.bin"
    sender_log = outdir / f"sender_{run_id}.log"
    receiver_log = outdir / f"receiver_{run_id}.log"
    received.unlink(missing_ok=True)
    sender_log.unlink(missing_ok=True)
    receiver_log.unlink(missing_ok=True)
    receiver = subprocess.Popen([
        sys.executable, str(root / "receiver.py"), "--proto", proto,
        "--port", str(port), "--out", str(received), "--window", str(window),
        "--loss", str(loss), "--delay", "20", "--seed", str(seed),
        "--log", str(receiver_log)
    ])
    try:
        time.sleep(0.15)
        result = subprocess.run([
            sys.executable, str(root / "sender.py"), "--proto", proto,
            "--host", "127.0.0.1", "--port", str(port), "--file", str(source),
            "--window", str(window), "--timeout", "0.2", "--loss", str(loss),
            "--delay", "20", "--seed", str(seed), "--log", str(sender_log)
        ], check=True, capture_output=True, text=True)
        receiver.wait(timeout=5)
        match = SUMMARY.search(result.stdout)
        if not match:
            raise RuntimeError("sender did not print its summary")
        size, elapsed, throughput, sent, retx = match.groups()
        if source.read_bytes() != received.read_bytes():
            raise RuntimeError(f"byte comparison failed: {run_id}")
        packets = (int(size) + 999) // 1000
        mean_rtt = estimate_stopwait_rtt(sender_log) if proto == "sw" else None
        row = {
            "proto": proto, "window": window, "loss": loss, "seed": seed,
            "bytes": int(size), "time_seconds": float(elapsed),
            "throughput_kbps": float(throughput), "sent": int(sent),
            "retransmissions": int(retx),
            "retx_per_delivered_packet": int(retx) / max(1, packets),
            "mean_rtt_seconds": mean_rtt
        }
        received.unlink(missing_ok=True)
        sender_log.unlink(missing_ok=True)
        receiver_log.unlink(missing_ok=True)
        return row
    except Exception:
        receiver.terminate()
        receiver.wait()
        raise


def plot_loss(rows, path):
    ps = [0, 0.01, 0.05, 0.1, 0.2]
    series = []
    for proto in ("sw", "gbn", "sr"):
        points = []
        for p in ps:
            values = [r["throughput_kbps"] for r in rows
                      if r["proto"] == proto and r["loss"] == p and
                      (proto == "sw" or r["window"] == 16)]
            points.append((p, sum(values) / len(values) if values else None))
        series.append((proto.upper(), points))
    line_plot(path, "Throughput versus loss", "Loss probability on each side",
              "Mean throughput (kbps)", series, [(p, p) for p in ps])


def plot_window(rows, path):
    windows = [1, 2, 4, 8, 16, 32, 64]
    series = []
    for proto in ("gbn", "sr"):
        points = []
        for window in windows:
            values = [r["throughput_kbps"] for r in rows
                      if r["proto"] == proto and r["loss"] == 0.05 and
                      r["window"] == window]
            points.append((window, sum(values) / len(values) if values else None))
        series.append((proto.upper(), points))
    line_plot(path, "Throughput versus window size (p=0.05)", "Window size N",
              "Mean throughput (kbps)", series, [(n, n) for n in windows], "log2")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", default="results")
    parser.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    parser.add_argument("--resume", action="store_true", help="continue from an existing measurements.csv")
    args = parser.parse_args()
    root = Path(__file__).parent
    outdir = Path(args.outdir)
    if not outdir.is_absolute():
        outdir = root / outdir
    outdir.mkdir(parents=True, exist_ok=True)
    source = outdir / "random_2mb.bin"
    rng = random.Random(78123)
    source.write_bytes(rng.randbytes(2_000_000))

    csv_path = outdir / "measurements.csv"
    rows = []
    if args.resume and csv_path.exists():
        with csv_path.open(newline="") as f:
            for row in csv.DictReader(f):
                row["window"] = int(row["window"])
                row["loss"] = float(row["loss"])
                row["seed"] = int(row["seed"])
                for name in ("bytes", "sent", "retransmissions"):
                    row[name] = int(row[name])
                for name in ("time_seconds", "throughput_kbps", "retx_per_delivered_packet"):
                    row[name] = float(row[name])
                if row.get("mean_rtt_seconds"):
                    row["mean_rtt_seconds"] = float(row["mean_rtt_seconds"])
                else:
                    row["mean_rtt_seconds"] = None
                rows.append(row)
    completed = {(r["proto"], r["window"], r["loss"], r["seed"]) for r in rows}

    def checkpoint():
        if not rows:
            return
        with csv_path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    for loss in [0, 0.01, 0.05, 0.1, 0.2]:
        for proto in ("sw", "gbn", "sr"):
            for seed in args.seeds:
                window = 16
                if (proto, window, loss, seed) in completed:
                    continue
                row = run_one(root, outdir, source, proto, window, loss, seed,
                              f"loss_{proto}_{loss}_{seed}")
                rows.append(row)
                completed.add((proto, window, loss, seed))
                checkpoint()
                print(row)
    for window in [1, 2, 4, 8, 16, 32, 64]:
        for proto in ("gbn", "sr"):
            for seed in args.seeds:
                if (proto, window, 0.05, seed) in completed:
                    continue
                row = run_one(root, outdir, source, proto, window, 0.05, seed,
                              f"window_{proto}_{window}_{seed}")
                rows.append(row)
                completed.add((proto, window, 0.05, seed))
                checkpoint()
                print(row)

    checkpoint()
    plot_loss(rows, outdir / "throughput_vs_loss.svg")
    plot_window(rows, outdir / "throughput_vs_window.svg")
    print(f"Saved measurements and plots in {outdir}")


if __name__ == "__main__":
    main()

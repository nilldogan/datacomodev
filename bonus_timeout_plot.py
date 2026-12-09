"""Run GBN with adaptive timeout at several delays and plot the measured RTO."""
import argparse
import csv
import subprocess
import sys
import time
from pathlib import Path

from plotting import line_plot

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--delays", nargs="+", type=int, default=[0, 10, 20, 40])
    parser.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    parser.add_argument("--port", type=int, default=19010)
    parser.add_argument("--window", type=int, default=1)
    args = parser.parse_args()
    root = Path(__file__).parent
    points = []
    run_number = 0
    for delay in args.delays:
        for seed in args.seeds:
            port = args.port + run_number
            log = root / f"bonus_gbn_{delay}_{seed}.log"
            output = root / f"bonus_received_{delay}_{seed}.bin"
            log.unlink(missing_ok=True)
            Path(str(log) + ".trace.csv").unlink(missing_ok=True)
            output.unlink(missing_ok=True)
            receiver_log = root / "bonus_receiver.log"
            receiver_log.unlink(missing_ok=True)
            receiver = subprocess.Popen([
                sys.executable, str(root / "receiver.py"), "--proto", "gbn",
                "--port", str(port), "--out", str(output), "--seed", str(seed),
                "--delay", str(delay), "--log", str(receiver_log)
            ])
            time.sleep(0.2)
            result = subprocess.run([
                sys.executable, str(root / "sender.py"), "--proto", "gbn",
                "--host", "127.0.0.1", "--port", str(port), "--file", args.file,
                "--window", str(args.window), "--adaptive-timeout", "--seed", str(seed),
                "--delay", str(delay), "--log", str(log)
            ], check=True, capture_output=True, text=True)
            receiver.wait(timeout=5)
            if Path(args.file).read_bytes() != output.read_bytes():
                raise RuntimeError(f"transfer failed for delay={delay}, seed={seed}")
            print(result.stdout.strip())
            trace = Path(str(log) + ".trace.csv")
            with trace.open(newline="") as f:
                for row in csv.DictReader(f):
                    points.append((delay, seed, int(row["sample"]),
                                   float(row["rtt_seconds"]),
                                   float(row["timeout_seconds"])))
            run_number += 1

    with (root / "bonus_timeout.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["delay_ms", "seed", "sample", "rtt_seconds", "timeout_seconds"])
        writer.writerows(points)
    series = []
    sample_ticks = None
    for delay in args.delays:
        selected = [p for p in points if p[0] == delay]
        for measure_index, measure_name in ((3, "RTT"), (4, "RTO")):
            series.append((f"delay={delay} ms {measure_name}",
                           [(i, p[measure_index]) for i, p in enumerate(selected)]))
        sample_ticks = [(i, str(i+1)) for i in range(max((len(s[1]) for s in series), default=0))]
    line_plot(root / "bonus_timeout.svg", "Adaptive timeout follows measured RTT",
              "Acknowledged packet sample", "Seconds", series, sample_ticks or [(0, "1")])


if __name__ == "__main__":
    main()

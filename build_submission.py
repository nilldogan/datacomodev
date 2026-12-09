"""Make the requested group ZIP after names and measurements are supplied."""
import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--student1", required=True)
    parser.add_argument("--id1", required=True)
    parser.add_argument("--student2", required=True)
    parser.add_argument("--id2", required=True)
    args = parser.parse_args()
    required = [
        ROOT / "results/measurements.csv",
        ROOT / "results/throughput_vs_loss.svg",
        ROOT / "results/throughput_vs_window.svg",
        ROOT / "bonus_timeout.csv",
        ROOT / "bonus_timeout.svg",
    ]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.is_file()]
    if missing:
        raise SystemExit("Missing experiment outputs: " + ", ".join(missing))

    py = sys.executable
    subprocess.run([py, str(ROOT / "make_report.py"),
                    "--student1", args.student1, "--id1", args.id1,
                    "--student2", args.student2, "--id2", args.id2],
                   cwd=ROOT, check=True)
    members = [
        ("sender.py", "sender.py"), ("receiver.py", "receiver.py"),
        ("packet.py", "packet.py"), ("channel.py", "channel.py"),
        ("rdt_common.py", "rdt_common.py"),
        ("window_protocols.py", "window_protocols.py"),
        ("test_packet.py", "test_packet.py"),
        ("run_experiments.py", "run_experiments.py"),
        ("bonus_timeout_plot.py", "bonus_timeout_plot.py"),
        ("plotting.py", "plotting.py"), ("README.txt", "README.txt"),
        ("output/pdf/report.pdf", "report.pdf"),
        ("results/measurements.csv", "results/measurements.csv"),
        ("results/throughput_vs_loss.svg", "results/throughput_vs_loss.svg"),
        ("results/throughput_vs_window.svg", "results/throughput_vs_window.svg"),
        ("bonus_timeout.csv", "bonus_timeout.csv"), ("bonus_timeout.svg", "bonus_timeout.svg"),
        ("evidence/sw_sender.log", "evidence/sw_sender.log"),
        ("evidence/sw_receiver.log", "evidence/sw_receiver.log"),
        ("evidence/sr_w5_sender.log", "evidence/sr_w5_sender.log"),
        ("evidence/sr_w5_receiver.log", "evidence/sr_w5_receiver.log"),
        ("evidence/transfer_checks.txt", "evidence/transfer_checks.txt"),
    ]
    safe1 = args.student1.strip().replace("/", "_")
    safe2 = args.student2.strip().replace("/", "_")
    archive = ROOT / "output" / f"rdt {safe1} {safe2}.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for source_name, archive_name in members:
            path = ROOT / source_name
            if not path.is_file():
                raise SystemExit(f"Required submission file missing: {source_name}")
            zf.write(path, arcname=archive_name)
    print(archive)


if __name__ == "__main__":
    main()

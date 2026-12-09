Reliable Data Transfer over UDP - Programming Assignment 1

Requirements
- Python 3.10 or newer
- No third-party packages are needed for the programs or plots

Part 1 checks
From this folder, run:
  python3 -m unittest -v test_packet.py

Create the same 1 MiB input file for the three transfer examples:
  python3 -c "from pathlib import Path; Path('input.bin').write_bytes(bytes(range(256))*4096)"

For each protocol, use two terminals. Start the receiver in terminal 1, then run
its matching sender command in terminal 2. The receiver exits two seconds after
sending FINACK.

Stop-and-Wait
Terminal 1:
  python3 receiver.py --proto sw --port 9000 --out received_sw.bin
Terminal 2:
  python3 sender.py --proto sw --host 127.0.0.1 --port 9000 --file input.bin

Go-Back-N
Terminal 1:
  python3 receiver.py --proto gbn --port 9001 --out received_gbn.bin --window 8 --seqbits 8
Terminal 2:
  python3 sender.py --proto gbn --host 127.0.0.1 --port 9001 --file input.bin --window 8 --seqbits 8

Selective Repeat
Terminal 1:
  python3 receiver.py --proto sr --port 9002 --out received_sr.bin --window 8 --seqbits 8
Terminal 2:
  python3 sender.py --proto sr --host 127.0.0.1 --port 9002 --file input.bin --window 8 --seqbits 8

Compare each received file with the input:
  python3 -c "from pathlib import Path; import hashlib; a=Path('input.bin').read_bytes(); b=Path('received_sw.bin').read_bytes(); print(len(a)==len(b) and hashlib.sha256(a).digest()==hashlib.sha256(b).digest())"
Use the corresponding received_gbn.bin or received_sr.bin name for the other
protocols. A successful comparison prints True.

Part 5 measurements
The full experiment takes a while because Stop-and-Wait waits for an ACK for
every packet and each configuration is repeated with three seeds. Run:
  python3 run_experiments.py --outdir results --seeds 1 2 3
If interrupted after results.csv has started, add --resume to continue:
  python3 run_experiments.py --outdir results --seeds 1 2 3 --resume
It creates a seeded 2 MB test file, checks every received file byte-for-byte,
and writes measurements.csv plus throughput_vs_loss.svg and
throughput_vs_window.svg in results/.

Bonus
Create a 200 KB probe file, then run with a one-packet GBN window so RTT
samples are clear across the delay settings:
  python3 -c "from pathlib import Path; Path('timeout_probe.bin').write_bytes(bytes(range(256))*781 + b'x'*64)"
  python3 bonus_timeout_plot.py --file timeout_probe.bin --delays 0 10 20 40 --seeds 1 2
This creates bonus_timeout.csv and bonus_timeout.svg. It also keeps each sender
log and RTT/timeout trace CSV so the adaptive timeout can be inspected.

Command-line options and log event names follow the assignment handout.

Build the ZIP after the measurement and bonus runs (the report generator uses
ReportLab only when creating the PDF):
  python3 build_submission.py --student1 "Full Name 1" --id1 123456 --student2 "Full Name 2" --id2 654321

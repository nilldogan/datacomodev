"""Reliable file sender. Stop-and-Wait is implemented first."""
import argparse
import os
import random
import socket
import time

from channel import unreliable_send
from packet import ACK, DATA, FIN, FINACK, MAX_PAYLOAD, make_packet, parse_packet
from rdt_common import log_event, log_send
from window_protocols import send_window


def send_stop_and_wait(args):
    rng = random.Random(args.seed)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    address = (args.host, args.port)
    started = time.monotonic()
    sent = retx = 0
    try:
        with open(args.file, "rb") as source, open(args.log, "a") as log:
            seq = 0
            while True:
                payload = source.read(MAX_PAYLOAD)
                if not payload:
                    break
                packet = make_packet(DATA, seq, payload)
                attempt = 0
                while True:
                    transmitted = unreliable_send(sock, packet, address, args.loss,
                                                  args.corrupt, args.delay, rng)
                    sent += 1
                    log_send(log, started, "SEND" if attempt == 0 else "RESEND",
                             DATA, seq, transmitted)
                    deadline = time.monotonic() + args.timeout
                    acknowledged = False
                    while time.monotonic() < deadline:
                        sock.settimeout(max(0.001, deadline - time.monotonic()))
                        try:
                            raw, _ = sock.recvfrom(2048)
                        except socket.timeout:
                            break
                        try:
                            response = parse_packet(raw)
                        except ValueError:
                            log_event(log, started, "RECV CORRUPT")
                            continue
                        if response.type == ACK:
                            log_event(log, started, "RECV", ACK, response.seq)
                            if response.seq == seq:
                                acknowledged = True
                                break
                    if acknowledged:
                        break
                    log_event(log, started, "TIMEOUT", DATA, seq)
                    retx += 1
                    attempt += 1
                seq ^= 1

            fin = make_packet(FIN, seq)
            finished = False
            for attempt in range(10):
                transmitted = unreliable_send(sock, fin, address, args.loss,
                                              args.corrupt, args.delay, rng)
                log_send(log, started, "SEND" if attempt == 0 else "RESEND",
                         FIN, seq, transmitted)
                deadline = time.monotonic() + args.timeout
                while time.monotonic() < deadline:
                    sock.settimeout(max(0.001, deadline - time.monotonic()))
                    try:
                        raw, _ = sock.recvfrom(2048)
                    except socket.timeout:
                        break
                    try:
                        response = parse_packet(raw)
                    except ValueError:
                        log_event(log, started, "RECV CORRUPT")
                        continue
                    if response.type == FINACK and response.seq == seq:
                        log_event(log, started, "RECV", FINACK, seq)
                        finished = True
                        break
                if finished:
                    break
                log_event(log, started, "TIMEOUT", FIN, seq)
            if not finished:
                raise RuntimeError("FIN was not acknowledged after 10 attempts")

        elapsed = time.monotonic() - started
        byte_count = os.path.getsize(args.file)
        throughput = (byte_count * 8 / elapsed / 1000) if elapsed else 0.0
        print(f"SUMMARY bytes={byte_count} time={elapsed:.3f} "
              f"throughput_kbps={throughput:.3f} sent={sent} retx={retx}")
    finally:
        sock.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--proto", choices=("sw", "gbn", "sr"), required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--window", type=int, default=8)
    parser.add_argument("--seqbits", type=int, default=8)
    parser.add_argument("--timeout", type=float, default=0.2)
    parser.add_argument("--adaptive-timeout", action="store_true", help="enable the TCP-style bonus for GBN")
    parser.add_argument("--loss", type=float, default=0)
    parser.add_argument("--corrupt", type=float, default=0)
    parser.add_argument("--delay", type=int, default=0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--log", default="sender.log")
    args = parser.parse_args()
    if not 1 <= args.seqbits <= 16:
        parser.error("--seqbits must be between 1 and 16")
    if args.window < 1:
        parser.error("--window must be positive")
    modulus = 1 << args.seqbits
    if args.proto == "gbn" and args.window > modulus - 1:
        parser.error("Go-Back-N requires window <= 2**seqbits - 1")
    if args.proto == "sr" and args.window > modulus:
        parser.error("Selective Repeat window cannot exceed the sequence space")
    if not 0 <= args.loss <= 1 or not 0 <= args.corrupt <= 1:
        parser.error("--loss and --corrupt must be between 0 and 1")
    if args.delay < 0 or args.timeout <= 0:
        parser.error("--delay must be non-negative and --timeout must be positive")
    if args.proto == "sw":
        send_stop_and_wait(args)
    else:
        send_window(args, args.proto)


if __name__ == "__main__":
    main()

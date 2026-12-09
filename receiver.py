"""Reliable file receiver. Stop-and-Wait is implemented first."""
import argparse
import random
import socket
import time

from channel import unreliable_send
from packet import ACK, DATA, FIN, FINACK, make_packet, parse_packet
from rdt_common import log_event, log_send
from window_protocols import receive_window


def receive_stop_and_wait(args):
    rng = random.Random(args.seed)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", args.port))
    started = time.monotonic()
    expected = 0
    try:
        with open(args.out, "wb") as output, open(args.log, "a") as log:
            while True:
                raw, address = sock.recvfrom(2048)
                try:
                    packet = parse_packet(raw)
                except ValueError:
                    log_event(log, started, "RECV CORRUPT")
                    continue
                log_event(log, started, "RECV", packet.type, packet.seq)

                if packet.type == DATA:
                    if packet.seq == expected:
                        output.write(packet.payload)
                        output.flush()
                        log_event(log, started, "DELIVER", DATA, packet.seq)
                        expected ^= 1
                    # A duplicate still needs an ACK so the sender can move on.
                    ack = make_packet(ACK, packet.seq)
                    transmitted = unreliable_send(sock, ack, address, args.loss, args.corrupt,
                                                  args.delay, rng)
                    log_send(log, started, "SEND", ACK, packet.seq, transmitted)
                elif packet.type == FIN:
                    finack = make_packet(FINACK, packet.seq)
                    transmitted = unreliable_send(sock, finack, address, args.loss, args.corrupt,
                                                  args.delay, rng)
                    log_send(log, started, "SEND", FINACK, packet.seq, transmitted)
                    # Stay briefly available in case that FINACK is lost.
                    until = time.monotonic() + 2.0
                    sock.settimeout(0.2)
                    while time.monotonic() < until:
                        try:
                            retry_raw, retry_address = sock.recvfrom(2048)
                        except socket.timeout:
                            continue
                        try:
                            retry = parse_packet(retry_raw)
                        except ValueError:
                            log_event(log, started, "RECV CORRUPT")
                            continue
                        if retry.type == FIN:
                            log_event(log, started, "RECV", FIN, retry.seq)
                            again = make_packet(FINACK, retry.seq)
                            transmitted = unreliable_send(sock, again, retry_address, args.loss,
                                                          args.corrupt, args.delay, rng)
                            log_send(log, started, "SEND", FINACK, retry.seq, transmitted)
                    return
    finally:
        sock.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--proto", choices=("sw", "gbn", "sr"), required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--window", type=int, default=8)
    parser.add_argument("--seqbits", type=int, default=8)
    parser.add_argument("--loss", type=float, default=0)
    parser.add_argument("--corrupt", type=float, default=0)
    parser.add_argument("--delay", type=int, default=0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--log", default="receiver.log")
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
    if args.delay < 0:
        parser.error("--delay must be non-negative")
    if args.proto == "sw":
        receive_stop_and_wait(args)
    else:
        receive_window(args, args.proto)


if __name__ == "__main__":
    main()

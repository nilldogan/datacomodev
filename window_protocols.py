"""Go-Back-N and Selective Repeat routines used by sender.py and receiver.py."""
import os
import random
import socket
import time

from channel import unreliable_send
from packet import ACK, DATA, FIN, FINACK, MAX_PAYLOAD, make_packet, parse_packet
from rdt_common import log_event, log_send


def _read_chunks(path):
    with open(path, "rb") as f:
        return [f.read(MAX_PAYLOAD) for _ in range((os.path.getsize(path) + MAX_PAYLOAD - 1) // MAX_PAYLOAD)]


def send_window(args, proto):
    data = _read_chunks(args.file)
    rng = random.Random(args.seed)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    address = (args.host, args.port)
    started = time.monotonic()
    sent = retx = 0
    modulus = 1 << args.seqbits
    adaptive = proto == "gbn" and args.adaptive_timeout
    estimated = deviation = None
    rto = args.timeout
    # Absolute packet indexes avoid confusion when the wire sequence number wraps.
    base = next_to_send = 0
    last_sent = {}
    was_retransmitted = set()
    sample_index = 1
    acked = set()
    packets = [make_packet(DATA, i % modulus, chunk) for i, chunk in enumerate(data)]
    trace = open(args.log + ".trace.csv", "w") if adaptive else None
    if trace:
        trace.write("sample,rtt_seconds,timeout_seconds\n")
    try:
        with open(args.log, "a") as log:
            while base < len(packets):
                while next_to_send < len(packets) and next_to_send < base + args.window:
                    packet = packets[next_to_send]
                    ok = unreliable_send(sock, packet, address, args.loss, args.corrupt,
                                         args.delay, rng)
                    log_send(log, started, "SEND", DATA, next_to_send % modulus, ok)
                    sent += 1
                    last_sent[next_to_send] = time.monotonic()
                    next_to_send += 1

                now = time.monotonic()
                if proto == "gbn":
                    wait_for = max(0.001, last_sent.get(base, now) + rto - now)
                else:
                    active = [i for i in range(base, next_to_send) if i not in acked]
                    wait_for = max(0.001, min(last_sent[i] + args.timeout for i in active) - now)
                sock.settimeout(wait_for)
                try:
                    raw, _ = sock.recvfrom(2048)
                except socket.timeout:
                    now = time.monotonic()
                    if proto == "gbn":
                        log_event(log, started, "TIMEOUT", DATA, base % modulus)
                        for i in range(base, next_to_send):
                            if i not in acked:
                                ok = unreliable_send(sock, packets[i], address, args.loss,
                                                     args.corrupt, args.delay, rng)
                                log_send(log, started, "RESEND", DATA, i % modulus, ok)
                                sent += 1
                                retx += 1
                                was_retransmitted.add(i)
                                last_sent[i] = now
                        rto = min(rto * 2, 5.0) if adaptive else args.timeout
                    else:
                        expired = [i for i in range(base, next_to_send)
                                   if i not in acked and now - last_sent[i] >= args.timeout]
                        for i in expired:
                            log_event(log, started, "TIMEOUT", DATA, i % modulus)
                            ok = unreliable_send(sock, packets[i], address, args.loss,
                                                 args.corrupt, args.delay, rng)
                            log_send(log, started, "RESEND", DATA, i % modulus, ok)
                            sent += 1
                            retx += 1
                            was_retransmitted.add(i)
                            last_sent[i] = now
                    continue

                try:
                    ack = parse_packet(raw)
                except ValueError:
                    log_event(log, started, "RECV CORRUPT")
                    continue
                if ack.type != ACK:
                    continue
                log_event(log, started, "RECV", ACK, ack.seq)
                offset = (ack.seq - (base % modulus)) % modulus
                if proto == "gbn":
                    # GBN ACK says last in-order packet; offset zero may be the
                    # duplicate ACK for the packet immediately before base.
                    advance = (ack.seq - ((base - 1) % modulus)) % modulus
                    if 0 < advance <= next_to_send - base:
                        acknowledged = base + advance - 1
                        if adaptive and acknowledged not in was_retransmitted:
                            sample = time.monotonic() - last_sent[acknowledged]
                            if estimated is None:
                                estimated, deviation = sample, sample / 2
                            else:
                                old_estimate = estimated
                                estimated = 0.875 * estimated + 0.125 * sample
                                deviation = 0.75 * deviation + 0.25 * abs(sample - old_estimate)
                            rto = max(0.01, min(5.0, estimated + 4 * deviation))
                            trace.write(f"{sample_index},{sample:.6f},{rto:.6f}\n")
                            trace.flush()
                            sample_index += 1
                        base += advance
                else:
                    if offset < next_to_send - base:
                        acknowledged = base + offset
                        acked.add(acknowledged)
                        while base in acked:
                            acked.remove(base)
                            base += 1

            # Once all data is acknowledged, use the assignment's FIN exchange.
            fin_seq = len(data) % modulus
            fin = make_packet(FIN, fin_seq)
            sock.settimeout(rto if adaptive else args.timeout)
            for attempt in range(10):
                ok = unreliable_send(sock, fin, address, args.loss, args.corrupt,
                                     args.delay, rng)
                log_send(log, started, "SEND" if attempt == 0 else "RESEND",
                         FIN, fin_seq, ok)
                try:
                    raw, _ = sock.recvfrom(2048)
                except socket.timeout:
                    log_event(log, started, "TIMEOUT", FIN, fin_seq)
                    continue
                try:
                    response = parse_packet(raw)
                except ValueError:
                    log_event(log, started, "RECV CORRUPT")
                    continue
                if response.type == FINACK and response.seq == fin_seq:
                    log_event(log, started, "RECV", FINACK, fin_seq)
                    break
            else:
                raise RuntimeError("FIN was not acknowledged after 10 attempts")
        elapsed = time.monotonic() - started
        byte_count = os.path.getsize(args.file)
        throughput = byte_count * 8 / elapsed / 1000 if elapsed else 0
        print(f"SUMMARY bytes={byte_count} time={elapsed:.3f} "
              f"throughput_kbps={throughput:.3f} sent={sent} retx={retx}")
    finally:
        if trace:
            trace.close()
        sock.close()


def receive_window(args, proto):
    rng = random.Random(args.seed)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", args.port))
    modulus = 1 << args.seqbits
    base = 0
    buffer = {}
    started = time.monotonic()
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
                    if proto == "gbn":
                        if packet.seq == base:
                            output.write(packet.payload)
                            output.flush()
                            log_event(log, started, "DELIVER", DATA, packet.seq)
                            base = (base + 1) % modulus
                        ack_seq = (base - 1) % modulus
                        ok = unreliable_send(sock, make_packet(ACK, ack_seq), address,
                                             args.loss, args.corrupt, args.delay, rng)
                        log_send(log, started, "SEND", ACK, ack_seq, ok)
                    else:
                        distance = (packet.seq - base) % modulus
                        if distance < args.window:
                            if packet.seq not in buffer:
                                buffer[packet.seq] = packet.payload
                                if distance > 0:
                                    log_event(log, started, "BUFFER", DATA, packet.seq)
                            ok = unreliable_send(sock, make_packet(ACK, packet.seq), address,
                                                 args.loss, args.corrupt, args.delay, rng)
                            log_send(log, started, "SEND", ACK, packet.seq, ok)
                            while base in buffer:
                                output.write(buffer.pop(base))
                                output.flush()
                                log_event(log, started, "DELIVER", DATA, base)
                                base = (base + 1) % modulus
                        elif (base - packet.seq) % modulus <= args.window:
                            # ACK duplicates from the just-completed window.
                            ok = unreliable_send(sock, make_packet(ACK, packet.seq), address,
                                                 args.loss, args.corrupt, args.delay, rng)
                            log_send(log, started, "SEND", ACK, packet.seq, ok)
                elif packet.type == FIN:
                    finack = make_packet(FINACK, packet.seq)
                    ok = unreliable_send(sock, finack, address, args.loss,
                                         args.corrupt, args.delay, rng)
                    log_send(log, started, "SEND", FINACK, packet.seq, ok)
                    until = time.monotonic() + 2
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
                            ok = unreliable_send(sock, make_packet(FINACK, retry.seq),
                                                 retry_address, args.loss, args.corrupt,
                                                 args.delay, rng)
                            log_send(log, started, "SEND", FINACK, retry.seq, ok)
                    return
    finally:
        sock.close()

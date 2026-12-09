"""A reproducible, non-blocking unreliable UDP channel."""
import random
import threading


def unreliable_send(sock, packet: bytes, addr, loss: float, corrupt: float,
                    delay_ms: int, rng: random.Random) -> bool:
    """Drop, corrupt, and/or delay a datagram before sending it with UDP.

    A Timer keeps the calling protocol loop from blocking while modeling delay.
    Pass a seeded random.Random instance so the impairment pattern is repeatable.
    """
    if not 0 <= loss <= 1 or not 0 <= corrupt <= 1:
        raise ValueError("loss and corrupt probabilities must be in [0, 1]")
    if delay_ms < 0:
        raise ValueError("delay_ms must be non-negative")
    if rng.random() < loss:
        return False

    outgoing = packet
    if outgoing and rng.random() < corrupt:
        changed = bytearray(outgoing)
        bit = rng.randrange(len(changed) * 8)
        changed[bit // 8] ^= 1 << (bit % 8)
        outgoing = bytes(changed)

    delay_seconds = rng.uniform(0, delay_ms) / 1000.0
    if delay_seconds == 0:
        sock.sendto(outgoing, addr)
    else:
        timer = threading.Timer(delay_seconds, sock.sendto, args=(outgoing, addr))
        timer.daemon = True
        timer.start()
    return True

"""Small helpers shared by the sender and receiver."""
import time


def log_event(file, started, event, packet_type=None, seq=None):
    fields = [f"{time.monotonic() - started:.3f}", event]
    if packet_type is not None:
        names = {0: "DATA", 1: "ACK", 2: "FIN", 3: "FINACK"}
        fields.extend((names[packet_type], str(seq)))
    file.write(" ".join(fields) + "\n")
    file.flush()


def log_send(file, started, event, packet_type, seq, transmitted):
    """Log the send attempt and separately note if the channel dropped it."""
    log_event(file, started, event, packet_type, seq)
    if not transmitted:
        log_event(file, started, "DROP", packet_type, seq)

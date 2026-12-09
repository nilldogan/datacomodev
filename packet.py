"""Packet construction and validation for the RDT-over-UDP assignment."""
from dataclasses import dataclass
import struct

HEADER_FORMAT = "!BBHHHH"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  # 10 bytes
MAX_PAYLOAD = 1000
DATA, ACK, FIN, FINACK = 0, 1, 2, 3
VALID_TYPES = {DATA, ACK, FIN, FINACK}


@dataclass(frozen=True)
class Packet:
    type: int
    flags: int
    seq: int
    length: int
    checksum: int
    reserved: int
    payload: bytes


def checksum(data: bytes) -> int:
    """Return the 16-bit one's-complement Internet checksum of data."""
    if len(data) % 2:
        data += b"\x00"
    total = sum((data[i] << 8) | data[i + 1] for i in range(0, len(data), 2))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def make_packet(packet_type: int, seq: int, payload: bytes = b"") -> bytes:
    """Serialize one assignment-format packet and calculate its checksum."""
    if packet_type not in VALID_TYPES:
        raise ValueError(f"unknown packet type: {packet_type}")
    if not 0 <= seq <= 0xFFFF:
        raise ValueError("sequence number must fit in 16 bits")
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"payload exceeds {MAX_PAYLOAD} bytes")
    header = struct.pack(HEADER_FORMAT, packet_type, 0, seq, len(payload), 0, 0)
    raw = header + payload
    check = checksum(raw)
    return struct.pack(HEADER_FORMAT, packet_type, 0, seq, len(payload), check, 0) + payload


def parse_packet(raw: bytes) -> Packet:
    """Validate a datagram and return its fields; malformed/corrupt packets raise ValueError."""
    if len(raw) < HEADER_SIZE:
        raise ValueError("packet shorter than header")
    packet_type, flags, seq, length, check, reserved = struct.unpack(
        HEADER_FORMAT, raw[:HEADER_SIZE]
    )
    if packet_type not in VALID_TYPES:
        raise ValueError("invalid packet type")
    if flags != 0 or reserved != 0:
        raise ValueError("reserved header fields must be zero")
    if length > MAX_PAYLOAD or len(raw) != HEADER_SIZE + length:
        raise ValueError("invalid payload length")
    if checksum(raw) != 0:
        raise ValueError("checksum mismatch")
    return Packet(packet_type, flags, seq, length, check, reserved, raw[HEADER_SIZE:])

"""Focused checks required by Part 1 of the assignment."""
import random
import unittest

from channel import unreliable_send
from packet import DATA, parse_packet, make_packet


class PacketTests(unittest.TestCase):
    def test_pack_then_parse_preserves_fields(self):
        payload = b"RDT packet payload"
        packet = parse_packet(make_packet(DATA, 17, payload))
        self.assertEqual((packet.type, packet.flags, packet.seq), (DATA, 0, 17))
        self.assertEqual((packet.length, packet.reserved, packet.payload),
                         (len(payload), 0, payload))

    def test_every_single_bit_flip_is_detected(self):
        original = make_packet(DATA, 17, b"checksum covers header and body")
        for bit in range(len(original) * 8):
            changed = bytearray(original)
            changed[bit // 8] ^= 1 << (bit % 8)
            with self.subTest(bit=bit):
                with self.assertRaises(ValueError):
                    parse_packet(bytes(changed))

    def test_channel_drops_roughly_twenty_percent(self):
        class FakeSocket:
            def __init__(self):
                self.sent = 0

            def sendto(self, packet, addr):
                self.sent += 1

        sock = FakeSocket()
        rng = random.Random(1)
        for _ in range(10_000):
            unreliable_send(sock, b"test", ("127.0.0.1", 9000),
                            loss=0.2, corrupt=0, delay_ms=0, rng=rng)
        dropped = 10_000 - sock.sent
        self.assertTrue(1800 <= dropped <= 2200, f"observed {dropped} drops")


if __name__ == "__main__":
    unittest.main()

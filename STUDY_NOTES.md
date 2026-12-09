# Short explanation for the demo

## Packet and checksum

- `packet.py` makes the fixed 10-byte header with `struct.pack("!BBHHHH", ...)`.
- The checksum field is zero while calculating the checksum. The receiver checks the whole datagram, including the filled checksum; a valid packet gives a one's-complement sum of `0xFFFF` (the helper returns zero for that valid result).
- The channel is called for outgoing data and ACK/FIN packets. It makes loss and corruption reproducible from the seed. A timer delays the actual `sendto` without pausing the protocol loop.

## Stop-and-Wait

There is only one unacknowledged data packet. After sending sequence `s`, the sender waits for ACK `s`; a timeout resends the same packet. The receiver writes only the expected sequence, then toggles its expectation. If it sees the prior sequence again, it sends the ACK again without writing the payload again. The alternating bit distinguishes a new packet from one retry.

## Go-Back-N

`base` and `next_to_send` are absolute packet indexes in the sender. Their sequence numbers on the wire are each index modulo `2**seqbits`. The receiver only writes its next expected packet and replies with the last in-order sequence number. One timer follows `base`; a timeout resends every packet from `base` through `next_to_send - 1`. Because a delayed/lost packet makes the receiver discard later packets, this can create many retransmissions.

## Selective Repeat

The sender tracks each outstanding packet separately and retransmits only a packet whose own timer expires. The receiver ACKs each in-window packet, stores out-of-order payloads by sequence number, and writes them after earlier missing data arrives. The sequence space must be at least twice the window: otherwise an old packet can use a sequence number that is also inside the current receive window.

For the failing `seqbits=3, window=5` case, the receiver has advanced to sequence 5. Its current window is 5,6,7,0,1. An old retry of sequence 0 is therefore treated as a new in-window packet. With `window=4`, current and prior windows do not overlap.

## Adaptive timeout bonus

Only an ACK for a packet that was never retransmitted provides an unambiguous RTT sample. EstimatedRTT uses `0.875 * old + 0.125 * sample`; DevRTT uses `0.75 * old + 0.25 * abs(sample - old EstimatedRTT)`. Timeout is `EstimatedRTT + 4 * DevRTT`. The code also backs off after a timeout. Trace data is written to a separate CSV so the assignment event log keeps its required format.

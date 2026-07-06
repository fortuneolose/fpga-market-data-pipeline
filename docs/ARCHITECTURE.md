# Architecture

The input uses a 64-bit AXI-stream-style ready/valid interface. Byte lane zero
contains the earliest byte in the frame. The last beat uses contiguous
least-significant `tkeep` bits.

```text
64-bit packet stream
  → fixed-offset Ethernet/IPv4/UDP parser and checksum accumulator
  → validation and configuration snapshot
  → symbol comparison
  → registered multiplier operands
  → 32 × 32-bit DSP multiplication
  → threshold comparison
  → decision stream
```

The five decision stages are elastic. Each valid bit advances only when its
destination stage can accept data, so output backpressure preserves every
message and keeps output fields stable.

Latency is measured from acceptance of the first packet beat until the decision
becomes valid. With a contiguous frame and an always-ready output, the measured
value is 14 cycles. Input gaps increase this value; waiting for the consumer
after `m_decision_valid` does not.

The Ethernet MAC, PHY, FCS checking and configuration bus are intentionally
outside the core. A board wrapper should connect a MAC receive AXI stream to
this module and expose configuration/statistics through AXI-Lite, UART or JTAG.

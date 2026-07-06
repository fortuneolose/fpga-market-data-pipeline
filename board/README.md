# Board integration status

The processing core has been synthesized, placed and routed out-of-context for
the Artix-7 `xc7a100tcsg324-1`, the device used by the Arty A7-100T. A physical
board was not available in this environment, so no bitstream or hardware
measurement is claimed.

Deployment requires a board-specific wrapper providing:

1. Ethernet MAC/PHY receive stream with FCS removed.
2. A 100 MHz core clock and synchronized reset release.
3. Configuration registers for symbol, threshold and UDP port.
4. UART, AXI-Lite or JTAG access to decision and statistics outputs.

The timing-closed 100 MHz core has 6.4 Gbit/s of raw input-bus capacity, well
above the Arty A7's 10/100 Ethernet interface.

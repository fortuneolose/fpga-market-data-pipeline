# LinkedIn post

## Ready-to-publish version

I built an FPGA UDP market-data processing pipeline that turns raw
Ethernet/IPv4/UDP bytes into a validated decision signal.

The datapath is written in synthesizable SystemVerilog and uses a 64-bit
ready/valid streaming interface:

**packet parser → validator → market-message decoder → symbol filter → price ×
quantity → threshold decision**

The part I found most valuable was treating verification and measurement as
first-class parts of the design rather than stopping once a valid packet worked.

The repository includes:

- A cycle-independent Python golden model.
- A cocotb scoreboard checking decoded fields, arithmetic, ordering and
  decisions.
- 300 deterministic randomized packets with random input gaps.
- Random output backpressure to stall the full elastic pipeline.
- 18 malformed-packet cases covering truncation, checksums, fragmentation,
  lengths, ports and message headers.
- SVA properties for ready/valid stability and decision invariants.
- A real GTKWave-compatible simulation trace.
- Vivado post-route timing and utilization evidence.

Current Artix-7 implementation results:

- **14-cycle** nominal first-byte-to-decision latency.
- **100 MHz** timing closure with **+0.316 ns WNS**.
- **2,879 LUTs**, **1,960 registers**, **4 DSP48s**, and **0 BRAM**.
- **3/3 RTL regressions passing**.

At the timing-closed clock, the measured core latency is **140 ns**. The
implementation is currently an out-of-context processing core; I have
documented the remaining MAC/PHY and board-wrapper work rather than claiming a
physical deployment that has not yet been performed.

This project brought together packet protocols, timing-oriented RTL,
backpressure-safe streaming, randomized verification, assertions, waveform
analysis and implementation reporting—the same disciplines that matter in
low-latency hardware systems.

Repository and 60-second walkthrough:

https://github.com/fortuneolose/fpga-market-data-pipeline

#FPGA #SystemVerilog #RTL #Cocotb #Verification #DigitalDesign
#LowLatency #MarketData #Vivado #HardwareEngineering

## Shorter alternative

I built a ready/valid FPGA UDP market-data pipeline in SystemVerilog:

**Ethernet/IPv4/UDP parser → validation → decode → symbol filter → notional
calculation → decision**

Highlights:

- 14-cycle nominal latency.
- 100 MHz Artix-7 timing closure, +0.316 ns WNS.
- 2,879 LUTs, 1,960 registers and 4 DSP48s.
- Python golden model and cocotb scoreboard.
- 300 randomized packets with input gaps and output backpressure.
- 18 malformed-packet cases plus SVA properties.
- Checked-in waveform, implementation reports and MP4 walkthrough.

The board wrapper remains clearly documented as future work; the published
numbers are for the routed processing core.

https://github.com/fortuneolose/fpga-market-data-pipeline

#FPGA #SystemVerilog #Cocotb #RTL #Verification #LowLatency

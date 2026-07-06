# FPGA UDP Market-Data Pipeline

<p align="center">
  <img src="docs/media/showcase-cover.png" alt="FPGA UDP market-data pipeline showcase" width="900">
</p>

<p align="center">
  <a href="docs/media/fpga-market-data-pipeline-showcase.mp4"><strong>▶ Watch the 60-second project walkthrough (MP4)</strong></a>
</p>

<p align="center">
  SystemVerilog RTL · ready/valid streaming · cocotb scoreboarding · randomized packets · SVA · Vivado post-route evidence
</p>

## Overview

This project implements a hardware-independent FPGA processing core that turns a
64-bit Ethernet-style packet stream into a validated market-data decision:

```text
Ethernet / IPv4 / UDP
        → header validation
        → market-message decoding
        → symbol filtering
        → price × quantity
        → threshold decision
```

It is deliberately more than a parser demo. The repository includes an elastic
ready/valid datapath, a cycle-independent Python golden model, cocotb
scoreboarding, deterministic randomized traffic, malformed-packet tests, SVA
properties, a local observation application, real simulation waveforms and
checked-in post-route implementation reports.

The supported protocol is intentionally narrow and explicit. Unsupported packet
forms are rejected rather than silently interpreted. This makes the design
reviewable, testable and suitable as a portfolio reference for low-latency
stream-processing techniques.

## Measured results

| Metric | Result |
|---|---:|
| Nominal first-byte-to-decision latency | **14 cycles** |
| Timing-closed clock | **100 MHz** |
| Nominal latency at the closed clock | **140 ns** |
| Post-route WNS at 100 MHz | **+0.316 ns** |
| Closed-build critical-path estimate | **103.3 MHz** |
| Slice LUTs | **2,879 / 63,400 (4.54%)** |
| Slice registers | **1,960 / 126,800 (1.55%)** |
| DSP48 blocks | **4 / 240 (1.67%)** |
| BRAM tiles | **0** |
| Randomized packets in the seeded regression | **300** |
| Directed malformed cases | **18** |
| RTL regression result | **3 / 3 passing** |

The implementation target is the Artix-7 `xc7a100tcsg324-1`. Results were
generated with Vivado 2025.1 from the final RTL. The core is implemented
out-of-context, so the numbers exclude an Ethernet MAC, PHY and board control
wrapper.

Full evidence:

- [Post-route timing summary](reports/vivado_100mhz/timing_summary.rpt)
- [Post-route utilization report](reports/vivado_100mhz/utilization_post_route.rpt)
- [Machine-readable timing metrics](reports/vivado_100mhz/timing_metrics.json)
- [Results and interpretation](docs/RESULTS.md)

## Architecture

<p align="center">
  <img src="docs/media/architecture.png" alt="Market-data pipeline architecture" width="900">
</p>

The parser accepts an AXI-stream-style interface:

```systemverilog
s_axis_tdata   // 64 data bits; earliest packet byte is in lane zero
s_axis_tkeep   // contiguous valid-byte mask on the final beat
s_axis_tvalid
s_axis_tready
s_axis_tlast
```

After packet validation, five elastic decision stages carry the decoded
transaction:

1. Decode and snapshot configuration.
2. Compare the eight-byte symbol.
3. Isolate registered multiplier operands.
4. Calculate the 64-bit `price × quantity` product.
5. Compare against the configured threshold and emit the decision.

Each stage has independent valid state and only advances when the destination
can accept data. Output fields therefore remain stable during backpressure and
no accepted message is overwritten.

The decision rule is intentionally easy to audit:

```text
notional = price × quantity
symbol_match = decoded_symbol == configured_symbol
decision = symbol_match && notional >= configured_threshold
```

See [the architecture document](docs/ARCHITECTURE.md) for the interface and
latency definition.

## Supported packet format

The first complete implementation accepts a fixed 66-byte frame without the
Ethernet FCS. All multi-byte values use network byte order.

| Offset | Size | Field | Required value |
|---:|---:|---|---|
| 0 | 6 | Destination MAC | Any |
| 6 | 6 | Source MAC | Any |
| 12 | 2 | EtherType | IPv4 (`0x0800`) |
| 14 | 1 | IPv4 version/IHL | `0x45` |
| 16 | 2 | IPv4 total length | 52 |
| 20 | 2 | Flags/fragment offset | DF allowed; MF and nonzero offsets rejected |
| 23 | 1 | IP protocol | UDP (`17`) |
| 24 | 2 | IPv4 checksum | Valid RFC 1071 checksum |
| 36 | 2 | UDP destination port | Configured value; default 18000 |
| 38 | 2 | UDP length | 32 |
| 40 | 2 | UDP checksum | Zero |
| 42 | 2 | Market magic | ASCII `MD` |
| 44 | 1 | Version | 1 |
| 45 | 1 | Message type | Trade (`1`) |
| 46 | 4 | Sequence number | Unsigned 32-bit |
| 50 | 8 | Symbol | Space-padded ASCII |
| 58 | 4 | Price | Unsigned fixed-point integer |
| 62 | 4 | Quantity | Unsigned integer |

VLAN tags, IPv4 options, fragments, nonzero UDP checksums and unknown message
types are explicit rejection cases. The complete contract is in
[docs/PROTOCOL.md](docs/PROTOCOL.md).

## Verification strategy

The Python reference model independently builds, parses and evaluates packets.
cocotb drives those raw bytes into the RTL and compares each output transaction
against the model in order.

### Directed behavior

The compact directed test sends three packets:

| Sequence | Symbol | Notional | Expected result |
|---:|---|---:|---|
| 1 | AAPL | 200,000,000 | Decision asserted |
| 2 | AAPL | 50,000,000 | Below threshold |
| 3 | MSFT | 500,000,000 | Symbol mismatch |

### Randomized behavior

The seeded regression generates 300 packets with randomized symbols, prices and
quantities. It also inserts random input gaps and drives output readiness low
approximately 30% of the time. This exercises parser pauses, full-pipeline
stalls and ordered recovery from backpressure.

```python
stimulus_rng = random.Random(0x5EED)
ready_rng = random.Random(0xBACC)

packet = build_packet(
    sequence=sequence,
    symbol=stimulus_rng.choice(symbols),
    price=stimulus_rng.randrange(1, 5_000_001),
    quantity=stimulus_rng.randrange(1, 10_001),
)
```

### Malformed traffic

The malformed corpus covers:

- Truncation at several byte positions.
- Wrong EtherType or IP header length.
- Invalid IP length, fragmentation or protocol.
- Corrupted IPv4 checksum.
- Wrong UDP destination or length.
- Unsupported nonzero UDP checksum.
- Invalid market magic, version or message type.
- Oversized frames.

Malformed packets increment `stat_malformed_packets` and must never produce an
output decision.

### Assertions

The SVA checker covers:

- Stable input payload while the source is stalled.
- Stable decision output while the consumer is stalled.
- Nonzero `tkeep` on accepted beats.
- Malformed metadata is never pushed into the decision pipeline.
- Valid metadata is forwarded.
- A positive decision always requires a symbol match.

Assertion-enabled Verilator lint is part of the documented verification flow.

## Waveform walkthrough

<p align="center">
  <img src="docs/media/directed-waveform.png" alt="Directed cocotb waveform" width="1000">
</p>

Generate the waveform:

```bash
make wave
gtkwave sim/sim_build/udp_market_pipeline.fst
```

Useful signal groups:

- Input handshake: `s_axis_tvalid`, `s_axis_tready`, `s_axis_tlast`.
- Parser: `byte_count`, `parser_meta_valid`, `parser_good`, decoded `p_*` fields.
- Elastic pipeline: `v0` through `v4` and `r0` through `r4`.
- Arithmetic: `price*`, `qty*`, `product3`, `product4`.
- Output: `m_decision_valid`, `m_decision`, `m_notional`,
  `m_latency_cycles`.

The waveform uses a 4 ns functional-simulation clock, where 14 cycles appear as
56 ns. The supported post-route build runs at 100 MHz, where the same 14-cycle
latency is 140 ns.

## Run the project

Linux or WSL prerequisites:

- Python 3.11 or newer.
- Icarus Verilog.
- Verilator.
- GNU Make.
- GTKWave for interactive waveform viewing.

```bash
git clone https://github.com/fortuneolose/fpga-market-data-pipeline.git
cd fpga-market-data-pipeline

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

PYTHONPATH=python pytest -q
make test
make lint
make wave
```

Run assertion-enabled lint:

```bash
verilator --lint-only --timing --assert -Wall -Wno-fatal \
  -DENABLE_SVA \
  sva/udp_market_pipeline_sva.sv \
  rtl/udp_market_pipeline.sv \
  --top-module udp_market_pipeline
```

## Local observation application

The local Python application uses the same wire contract and golden model as the
testbench. It can generate packets, inspect hexadecimal frames and run a
deterministic traffic demonstration.

```bash
PYTHONPATH=python python app/market_monitor.py demo \
  --count 1000 \
  --symbol AAPL \
  --threshold 100000000 \
  --output artifacts/host_demo.json
```

Generate or inspect one frame:

```bash
PYTHONPATH=python python app/market_monitor.py generate --symbol AAPL
PYTHONPATH=python python app/market_monitor.py inspect <packet-hex>
```

## Reproduce the FPGA implementation

On Windows with Vivado 2025.1:

```powershell
.\synthesis\run_vivado.ps1 -PeriodNs 10.0
python .\tools\summarize_vivado.py .\build\vivado_10ns
```

The batch flow runs synthesis, optimization, placement, physical optimization
and routing before writing utilization and timing reports.

## Repository layout

```text
rtl/           Synthesizable SystemVerilog core
sva/           Streaming and decision properties
sim/           cocotb driver, randomized tests and scoreboard
tests/         Python reference-model unit tests
python/        Packet builder and golden model
app/           Local packet and decision observation CLI
constraints/   Out-of-context timing constraint
synthesis/     Reproducible Vivado batch flow
reports/       Checked-in post-route evidence
docs/media/    Architecture, waveform and MP4 showcase
board/         Physical integration boundary and status
tools/         Report and showcase generation utilities
```

## Board deployment status

The core has been synthesized, placed and routed for the Artix-7 device used by
the Arty A7-100T. A physical FPGA board was not connected in the development
environment, so this repository does **not** claim a programmed bitstream or
hardware measurement.

The remaining wrapper must provide the MAC/PHY stream, clock/reset integration,
configuration registers and a UART, AXI-Lite or JTAG observation path. See
[board/README.md](board/README.md).

## Current limitations and next steps

- Replace the fixed market message with a documented exchange-protocol subset.
- Add VLAN and variable IPv4-header support.
- Parallelize the IPv4 checksum accumulation to raise Fmax.
- Add a board-specific Ethernet MAC and control wrapper.
- Compare hardware timestamps against software packet-capture timestamps.
- Expand the symbol filter from one configured symbol to a small table.

## Portfolio post

A ready-to-publish technical summary is available in
[docs/LINKEDIN_POST.md](docs/LINKEDIN_POST.md).

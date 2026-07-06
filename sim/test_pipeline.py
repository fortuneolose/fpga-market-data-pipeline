from __future__ import annotations

import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, with_timeout

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from market_pipeline.protocol import build_packet, encode_symbol, evaluate_packet


def symbol_value(symbol: str) -> int:
    return int.from_bytes(encode_symbol(symbol), "big")


async def reset_dut(dut) -> None:
    dut.rst_n.value = 0
    dut.s_axis_tvalid.value = 0
    dut.s_axis_tdata.value = 0
    dut.s_axis_tkeep.value = 0
    dut.s_axis_tlast.value = 0
    dut.m_decision_ready.value = 1
    dut.cfg_symbol.value = symbol_value("AAPL")
    dut.cfg_notional_threshold.value = 100_000_000
    dut.cfg_udp_dst_port.value = 18_000
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)


async def send_packet(dut, packet: bytes, rng: random.Random | None = None) -> None:
    for offset in range(0, len(packet), 8):
        if rng is not None:
            for _ in range(rng.randrange(0, 3)):
                dut.s_axis_tvalid.value = 0
                await RisingEdge(dut.clk)

        chunk = packet[offset : offset + 8]
        dut.s_axis_tdata.value = int.from_bytes(chunk.ljust(8, b"\0"), "little")
        dut.s_axis_tkeep.value = (1 << len(chunk)) - 1
        dut.s_axis_tlast.value = offset + len(chunk) == len(packet)
        dut.s_axis_tvalid.value = 1
        while True:
            await RisingEdge(dut.clk)
            if dut.s_axis_tready.value:
                break

    dut.s_axis_tvalid.value = 0
    dut.s_axis_tlast.value = 0
    dut.s_axis_tkeep.value = 0


async def collect_outputs(dut, count: int) -> list[dict[str, int]]:
    outputs: list[dict[str, int]] = []
    while len(outputs) < count:
        await RisingEdge(dut.clk)
        if dut.m_decision_valid.value and dut.m_decision_ready.value:
            outputs.append(
                {
                    "sequence": int(dut.m_sequence.value),
                    "symbol": int(dut.m_symbol.value),
                    "price": int(dut.m_price.value),
                    "quantity": int(dut.m_quantity.value),
                    "notional": int(dut.m_notional.value),
                    "match": int(dut.m_symbol_match.value),
                    "decision": int(dut.m_decision.value),
                    "latency": int(dut.m_latency_cycles.value),
                }
            )
    return outputs


async def random_ready(dut, rng: random.Random) -> None:
    while True:
        dut.m_decision_ready.value = rng.random() >= 0.30
        await RisingEdge(dut.clk)


def assert_output_matches(actual: dict[str, int], expected) -> None:
    assert actual["sequence"] == expected.sequence
    assert actual["symbol"] == int.from_bytes(expected.symbol, "big")
    assert actual["price"] == expected.price
    assert actual["quantity"] == expected.quantity
    assert actual["notional"] == expected.notional
    assert actual["match"] == expected.symbol_match
    assert actual["decision"] == expected.decision
    assert actual["latency"] >= 13


@cocotb.test()
async def directed_pipeline_and_latency(dut):
    cocotb.start_soon(Clock(dut.clk, 4, unit="ns").start())
    await reset_dut(dut)

    packets = [
        build_packet(sequence=1, symbol="AAPL", price=2_000_000, quantity=100),
        build_packet(sequence=2, symbol="AAPL", price=500_000, quantity=100),
        build_packet(sequence=3, symbol="MSFT", price=5_000_000, quantity=100),
    ]
    expected = [
        evaluate_packet(
            p, configured_symbol="AAPL", notional_threshold=100_000_000
        )
        for p in packets
    ]
    monitor = cocotb.start_soon(collect_outputs(dut, len(expected)))
    for packet in packets:
        await send_packet(dut, packet)

    outputs = await with_timeout(monitor, 20, "us")
    for actual, reference in zip(outputs, expected, strict=True):
        assert reference is not None
        assert_output_matches(actual, reference)
    assert [o["decision"] for o in outputs] == [1, 0, 0]
    assert int(dut.stat_packets.value) == 3
    assert int(dut.stat_messages.value) == 3
    assert int(dut.stat_malformed_packets.value) == 0


@cocotb.test()
async def randomized_packets_with_backpressure(dut):
    cocotb.start_soon(Clock(dut.clk, 4, unit="ns").start())
    await reset_dut(dut)
    stimulus_rng = random.Random(0x5EED)
    ready_rng = random.Random(0xBACC)
    ready_task = cocotb.start_soon(random_ready(dut, ready_rng))

    packets: list[bytes] = []
    expected = []
    symbols = ["AAPL", "MSFT", "NVDA", "AAPL", "AMD"]
    for sequence in range(1, 301):
        packet = build_packet(
            sequence=sequence,
            symbol=stimulus_rng.choice(symbols),
            price=stimulus_rng.randrange(1, 5_000_001),
            quantity=stimulus_rng.randrange(1, 10_001),
        )
        packets.append(packet)
        result = evaluate_packet(
            packet,
            configured_symbol="AAPL",
            notional_threshold=100_000_000,
        )
        assert result is not None
        expected.append(result)

    monitor = cocotb.start_soon(collect_outputs(dut, len(expected)))
    for packet in packets:
        await send_packet(dut, packet, stimulus_rng)

    outputs = await with_timeout(monitor, 500, "us")
    ready_task.cancel()
    for actual, reference in zip(outputs, expected, strict=True):
        assert_output_matches(actual, reference)
    # The monitor returns on the handshake edge; allow nonblocking statistics
    # updates from that edge to become observable before sampling counters.
    await RisingEdge(dut.clk)
    assert int(dut.stat_packets.value) == len(packets)
    assert int(dut.stat_messages.value) == len(packets)
    assert int(dut.stat_decisions.value) == sum(item.decision for item in expected)


def malformed_corpus() -> list[bytes]:
    valid = build_packet(sequence=99, symbol="AAPL", price=1_000_000, quantity=1000)
    corpus: list[bytes] = [valid[:n] for n in (1, 13, 14, 41, 65)]

    for offset, value in (
        (12, 0x86),  # EtherType
        (14, 0x46),  # IPv4 IHL
        (17, 0x35),  # total length
        (20, 0x20),  # more fragments
        (23, 0x06),  # TCP protocol
        (24, valid[24] ^ 1),  # corrupt a checksummed header byte
        (37, 0x51),  # wrong UDP destination
        (39, 0x21),  # wrong UDP length
        (41, 0x01),  # unsupported nonzero UDP checksum
        (42, 0x58),  # magic
        (44, 0x02),  # version
        (45, 0x7F),  # message type
    ):
        mutated = bytearray(valid)
        mutated[offset] = value
        corpus.append(bytes(mutated))
    corpus.append(valid + b"\0")
    return corpus


@cocotb.test()
async def malformed_packets_are_dropped(dut):
    cocotb.start_soon(Clock(dut.clk, 4, unit="ns").start())
    await reset_dut(dut)
    corpus = malformed_corpus()
    for packet in corpus:
        await send_packet(dut, packet)
    await ClockCycles(dut.clk, 30)
    assert not dut.m_decision_valid.value
    assert int(dut.stat_packets.value) == len(corpus)
    assert int(dut.stat_messages.value) == 0
    assert int(dut.stat_malformed_packets.value) == len(corpus)

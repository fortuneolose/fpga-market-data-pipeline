"""Packet construction and reference model for the FPGA market pipeline."""

from .protocol import (
    Decision,
    MarketMessage,
    build_packet,
    decode_symbol,
    encode_symbol,
    evaluate_packet,
    ipv4_checksum,
)

__all__ = [
    "Decision",
    "MarketMessage",
    "build_packet",
    "decode_symbol",
    "encode_symbol",
    "evaluate_packet",
    "ipv4_checksum",
]

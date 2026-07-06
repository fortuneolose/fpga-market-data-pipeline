"""Wire-format helpers and the cycle-independent golden reference model."""

from __future__ import annotations

import ipaddress
import struct
from dataclasses import dataclass

ETHERTYPE_IPV4 = 0x0800
IP_PROTOCOL_UDP = 17
DEFAULT_UDP_PORT = 18_000
MARKET_MAGIC = b"MD"
MARKET_VERSION = 1
MESSAGE_TRADE = 1

ETHERNET_SIZE = 14
IPV4_SIZE = 20
UDP_SIZE = 8
MARKET_SIZE = 24
FRAME_SIZE = ETHERNET_SIZE + IPV4_SIZE + UDP_SIZE + MARKET_SIZE

_MARKET = struct.Struct("!2sBBI8sII")


@dataclass(frozen=True)
class MarketMessage:
    sequence: int
    symbol: bytes
    price: int
    quantity: int

    def __post_init__(self) -> None:
        if len(self.symbol) != 8:
            raise ValueError("symbol must be exactly 8 wire bytes")
        for name, value, bits in (
            ("sequence", self.sequence, 32),
            ("price", self.price, 32),
            ("quantity", self.quantity, 32),
        ):
            if not 0 <= value < (1 << bits):
                raise ValueError(f"{name} does not fit in {bits} bits")


@dataclass(frozen=True)
class Decision:
    sequence: int
    symbol: bytes
    price: int
    quantity: int
    notional: int
    symbol_match: bool
    decision: bool


def encode_symbol(symbol: str | bytes) -> bytes:
    raw = symbol.encode("ascii") if isinstance(symbol, str) else bytes(symbol)
    if len(raw) > 8:
        raise ValueError("symbols are limited to eight ASCII bytes")
    try:
        raw.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError("symbol must be ASCII") from exc
    return raw.ljust(8, b" ")


def decode_symbol(symbol: bytes) -> str:
    if len(symbol) != 8:
        raise ValueError("wire symbol must be eight bytes")
    return symbol.rstrip(b" ").decode("ascii")


def ipv4_checksum(header: bytes) -> int:
    """Return the RFC 1071 checksum for an even-sized IPv4 header."""
    if len(header) % 2:
        raise ValueError("checksum input must contain an even number of bytes")
    total = sum(struct.unpack(f"!{len(header) // 2}H", header))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def build_packet(
    *,
    sequence: int,
    symbol: str | bytes,
    price: int,
    quantity: int,
    udp_dst_port: int = DEFAULT_UDP_PORT,
    udp_src_port: int = 40_000,
    src_mac: bytes = bytes.fromhex("020000000001"),
    dst_mac: bytes = bytes.fromhex("020000000002"),
    src_ip: str = "192.0.2.1",
    dst_ip: str = "239.1.1.1",
) -> bytes:
    """Build one complete Ethernet/IPv4/UDP/market-data frame without FCS."""
    message = MarketMessage(
        sequence=sequence,
        symbol=encode_symbol(symbol),
        price=price,
        quantity=quantity,
    )
    if len(src_mac) != 6 or len(dst_mac) != 6:
        raise ValueError("MAC addresses must contain six bytes")
    if not 0 <= udp_dst_port <= 0xFFFF or not 0 <= udp_src_port <= 0xFFFF:
        raise ValueError("UDP ports must fit in 16 bits")

    payload = _MARKET.pack(
        MARKET_MAGIC,
        MARKET_VERSION,
        MESSAGE_TRADE,
        message.sequence,
        message.symbol,
        message.price,
        message.quantity,
    )
    udp_length = UDP_SIZE + len(payload)
    udp = struct.pack("!HHHH", udp_src_port, udp_dst_port, udp_length, 0)

    src_ip_bytes = ipaddress.IPv4Address(src_ip).packed
    dst_ip_bytes = ipaddress.IPv4Address(dst_ip).packed
    ip_without_checksum = struct.pack(
        "!BBHHHBBH4s4s",
        0x45,
        0,
        IPV4_SIZE + udp_length,
        sequence & 0xFFFF,
        0x4000,
        64,
        IP_PROTOCOL_UDP,
        0,
        src_ip_bytes,
        dst_ip_bytes,
    )
    checksum = ipv4_checksum(ip_without_checksum)
    ip_header = ip_without_checksum[:10] + struct.pack("!H", checksum) + ip_without_checksum[12:]
    ethernet = dst_mac + src_mac + struct.pack("!H", ETHERTYPE_IPV4)
    packet = ethernet + ip_header + udp + payload
    assert len(packet) == FRAME_SIZE
    return packet


def evaluate_packet(
    packet: bytes,
    *,
    configured_symbol: str | bytes,
    notional_threshold: int,
    udp_dst_port: int = DEFAULT_UDP_PORT,
) -> Decision | None:
    """Validate and evaluate a packet exactly as the initial RTL contract does."""
    if len(packet) != FRAME_SIZE:
        return None
    if struct.unpack_from("!H", packet, 12)[0] != ETHERTYPE_IPV4:
        return None

    ip = packet[ETHERNET_SIZE : ETHERNET_SIZE + IPV4_SIZE]
    version_ihl, _, total_length, _, flags_fragment, _, protocol, _, _, _ = (
        struct.unpack("!BBHHHBBH4s4s", ip)
    )
    if (
        version_ihl != 0x45
        or total_length != IPV4_SIZE + UDP_SIZE + MARKET_SIZE
        or flags_fragment & 0x3FFF
        or protocol != IP_PROTOCOL_UDP
        or ipv4_checksum(ip) != 0
    ):
        return None

    udp_offset = ETHERNET_SIZE + IPV4_SIZE
    _, actual_dst_port, udp_length, udp_checksum = struct.unpack_from(
        "!HHHH", packet, udp_offset
    )
    if (
        actual_dst_port != udp_dst_port
        or udp_length != UDP_SIZE + MARKET_SIZE
        or udp_checksum != 0
    ):
        return None

    payload_offset = udp_offset + UDP_SIZE
    magic, version, message_type, sequence, symbol, price, quantity = _MARKET.unpack_from(
        packet, payload_offset
    )
    if (
        magic != MARKET_MAGIC
        or version != MARKET_VERSION
        or message_type != MESSAGE_TRADE
    ):
        return None

    target = encode_symbol(configured_symbol)
    notional = price * quantity
    match = symbol == target
    return Decision(
        sequence=sequence,
        symbol=symbol,
        price=price,
        quantity=quantity,
        notional=notional,
        symbol_match=match,
        decision=match and notional >= notional_threshold,
    )

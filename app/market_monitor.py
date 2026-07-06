"""Local CLI for generating traffic and observing pipeline decisions."""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from market_pipeline.protocol import (
    build_packet,
    decode_symbol,
    evaluate_packet,
)


def command_generate(args: argparse.Namespace) -> None:
    packet = build_packet(
        sequence=args.sequence,
        symbol=args.symbol,
        price=args.price,
        quantity=args.quantity,
        udp_dst_port=args.port,
    )
    print(packet.hex())


def command_inspect(args: argparse.Namespace) -> None:
    packet = bytes.fromhex(args.packet_hex)
    result = evaluate_packet(
        packet,
        configured_symbol=args.symbol,
        notional_threshold=args.threshold,
        udp_dst_port=args.port,
    )
    if result is None:
        print("malformed_or_unsupported=true")
        raise SystemExit(2)
    print(json.dumps({
        "sequence": result.sequence,
        "symbol": decode_symbol(result.symbol),
        "price": result.price,
        "quantity": result.quantity,
        "notional": result.notional,
        "symbol_match": result.symbol_match,
        "decision": result.decision,
    }, indent=2))


def command_demo(args: argparse.Namespace) -> None:
    rng = random.Random(args.seed)
    symbols = [args.symbol, "MSFT", "NVDA", "AMD", "META"]
    accepted = decisions = malformed = 0
    recent: list[dict[str, int | str | bool]] = []
    started = time.perf_counter()

    for sequence in range(1, args.count + 1):
        packet = build_packet(
            sequence=sequence,
            symbol=rng.choice(symbols),
            price=rng.randrange(1, 5_000_001),
            quantity=rng.randrange(1, 10_001),
            udp_dst_port=args.port,
        )
        result = evaluate_packet(
            packet,
            configured_symbol=args.symbol,
            notional_threshold=args.threshold,
            udp_dst_port=args.port,
        )
        if result is None:
            malformed += 1
            continue
        accepted += 1
        decisions += result.decision
        if result.symbol_match:
            recent.append({
                "sequence": result.sequence,
                "symbol": decode_symbol(result.symbol),
                "notional": result.notional,
                "decision": result.decision,
            })
            recent = recent[-10:]

    elapsed = time.perf_counter() - started
    report = {
        "seed": args.seed,
        "packets": args.count,
        "accepted": accepted,
        "malformed": malformed,
        "positive_decisions": decisions,
        "decision_rate": decisions / accepted if accepted else 0,
        "host_reference_packets_per_second": accepted / elapsed if elapsed else 0,
        "configured_symbol": args.symbol,
        "notional_threshold": args.threshold,
        "recent_symbol_matches": recent,
    }
    print(json.dumps(report, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    sub = result.add_subparsers(required=True)

    generate = sub.add_parser("generate", help="generate one packet as hex")
    generate.add_argument("--sequence", type=int, default=1)
    generate.add_argument("--symbol", default="AAPL")
    generate.add_argument("--price", type=int, default=2_000_000)
    generate.add_argument("--quantity", type=int, default=100)
    generate.add_argument("--port", type=int, default=18_000)
    generate.set_defaults(func=command_generate)

    inspect = sub.add_parser("inspect", help="evaluate a hexadecimal frame")
    inspect.add_argument("packet_hex")
    inspect.add_argument("--symbol", default="AAPL")
    inspect.add_argument("--threshold", type=int, default=100_000_000)
    inspect.add_argument("--port", type=int, default=18_000)
    inspect.set_defaults(func=command_inspect)

    demo = sub.add_parser("demo", help="run a deterministic local traffic demo")
    demo.add_argument("--count", type=int, default=1_000)
    demo.add_argument("--seed", type=int, default=0x5EED)
    demo.add_argument("--symbol", default="AAPL")
    demo.add_argument("--threshold", type=int, default=100_000_000)
    demo.add_argument("--port", type=int, default=18_000)
    demo.add_argument("--output", type=Path)
    demo.set_defaults(func=command_demo)
    return result


if __name__ == "__main__":
    args = parser().parse_args()
    args.func(args)

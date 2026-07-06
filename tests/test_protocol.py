from market_pipeline.protocol import (
    FRAME_SIZE,
    build_packet,
    encode_symbol,
    evaluate_packet,
)


def test_reference_model_accepts_valid_packet():
    packet = build_packet(
        sequence=17,
        symbol="AAPL",
        price=1_895_000,
        quantity=100,
    )
    assert len(packet) == FRAME_SIZE
    result = evaluate_packet(
        packet,
        configured_symbol="AAPL",
        notional_threshold=100_000_000,
    )
    assert result is not None
    assert result.symbol == encode_symbol("AAPL")
    assert result.notional == 189_500_000
    assert result.decision


def test_reference_model_rejects_corrupt_ipv4_checksum():
    packet = bytearray(
        build_packet(sequence=1, symbol="MSFT", price=100, quantity=20)
    )
    packet[24] ^= 1
    assert (
        evaluate_packet(
            bytes(packet),
            configured_symbol="MSFT",
            notional_threshold=1,
        )
        is None
    )


def test_nonmatching_symbol_is_a_valid_negative_decision():
    packet = build_packet(sequence=2, symbol="NVDA", price=500, quantity=10)
    result = evaluate_packet(
        packet,
        configured_symbol="AAPL",
        notional_threshold=1,
    )
    assert result is not None
    assert not result.symbol_match
    assert not result.decision

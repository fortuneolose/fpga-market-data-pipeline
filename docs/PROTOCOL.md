# Supported wire format

The first implementation accepts one fixed 66-byte Ethernet frame without FCS.
All multi-byte fields are in network byte order.

| Offset | Size | Field | Required value |
|---:|---:|---|---|
| 0 | 6 | Destination MAC | Any |
| 6 | 6 | Source MAC | Any |
| 12 | 2 | EtherType | `0x0800` |
| 14 | 1 | IPv4 version/IHL | `0x45` |
| 16 | 2 | IPv4 total length | 52 |
| 20 | 2 | Flags/fragment | DF permitted; MF and offset rejected |
| 23 | 1 | IP protocol | UDP (`17`) |
| 24 | 2 | IPv4 checksum | Valid RFC 1071 checksum |
| 36 | 2 | UDP destination | Configured port, default 18000 |
| 38 | 2 | UDP length | 32 |
| 40 | 2 | UDP checksum | Zero |
| 42 | 2 | Market magic | ASCII `MD` |
| 44 | 1 | Version | 1 |
| 45 | 1 | Message type | Trade (`1`) |
| 46 | 4 | Sequence | Unsigned 32-bit |
| 50 | 8 | Symbol | Space-padded ASCII |
| 58 | 4 | Price | Unsigned fixed-point integer |
| 62 | 4 | Quantity | Unsigned integer |

The decision rule is:

```text
notional = price × quantity
decision = (symbol == configured_symbol) && (notional >= threshold)
```

VLAN, IPv4 options, fragments, nonzero UDP checksums and additional message
types are deliberately rejected rather than silently misparsed.

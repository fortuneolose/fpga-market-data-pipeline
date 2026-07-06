"""Print a concise summary from the generated Vivado reports."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

PATTERNS = {
    "slice_luts": r"^\|\s*Slice LUTs\s*\|\s*([0-9,]+)",
    "slice_registers": r"^\|\s*Slice Registers\s*\|\s*([0-9,]+)",
    "block_ram_tiles": r"^\|\s*Block RAM Tile\s*\|\s*([0-9.,]+)",
    "dsp_blocks": r"^\|\s*DSPs\s*\|\s*([0-9,]+)",
}


def number(text: str) -> int | float:
    text = text.replace(",", "")
    return float(text) if "." in text else int(text)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("report_directory", type=Path)
    args = parser.parse_args()
    directory = args.report_directory.resolve()
    timing = json.loads((directory / "timing_metrics.json").read_text())
    utilization = (directory / "utilization_post_route.rpt").read_text(
        errors="replace"
    )
    resources = {}
    for key, pattern in PATTERNS.items():
        match = re.search(pattern, utilization, re.MULTILINE)
        resources[key] = number(match.group(1)) if match else None
    print(json.dumps({**timing, "resources": resources}, indent=2))


if __name__ == "__main__":
    main()

"""Render README visuals and an MP4 walkthrough from real project artifacts."""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
VCD = ROOT / "artifacts" / "directed_waveform.vcd"
METRICS = ROOT / "reports" / "vivado_100mhz" / "timing_metrics.json"
MEDIA = ROOT / "docs" / "media"
VIDEO = MEDIA / "fpga-market-data-pipeline-showcase.mp4"

WIDTH, HEIGHT = 1280, 720
FPS = 24
BG = "#07111f"
PANEL = "#0d1d30"
PANEL_2 = "#102943"
TEXT = "#f2f7ff"
MUTED = "#91a8c3"
CYAN = "#32d6ff"
GREEN = "#56e39f"
AMBER = "#ffcc66"
RED = "#ff6b7a"
PURPLE = "#ad8cff"
BLUE = "#4d8dff"

def available_font(*candidates: str) -> Path:
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return path
    raise FileNotFoundError(f"No supported font found in {candidates}")


FONT_REGULAR = available_font("C:/Windows/Fonts/segoeui.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
FONT_SEMIBOLD = available_font("C:/Windows/Fonts/seguisb.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
FONT_MONO = available_font("C:/Windows/Fonts/consola.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")


@lru_cache(maxsize=None)
def font(size: int, mono: bool = False, semibold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_MONO if mono else FONT_SEMIBOLD if semibold else FONT_REGULAR
    return ImageFont.truetype(str(path), size)


def rounded(draw: ImageDraw.ImageDraw, box, radius=18, fill=PANEL, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def background() -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    for x in range(24, WIDTH, 32):
        for y in range(24, HEIGHT, 32):
            draw.ellipse((x, y, x + 2, y + 2), fill="#10243a")
    draw.rectangle((0, 0, WIDTH, 7), fill=CYAN)
    return image


def label(draw, xy, value, size=20, color=TEXT, mono=False, semibold=False, anchor=None):
    draw.text(xy, value, font=font(size, mono, semibold), fill=color, anchor=anchor)


def multiline(draw, xy, value, size=20, color=TEXT, spacing=7, mono=False):
    draw.multiline_text(xy, value, font=font(size, mono), fill=color, spacing=spacing)


def arrow(draw, start, end, color=CYAN, width=4):
    draw.line((start, end), fill=color, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    length = 13
    for delta in (2.55, -2.55):
        point = (
            end[0] + length * math.cos(angle + delta),
            end[1] + length * math.sin(angle + delta),
        )
        draw.line((end, point), fill=color, width=width)


def title(draw, heading, subtitle):
    label(draw, (64, 47), heading, 38, TEXT, semibold=True)
    label(draw, (66, 98), subtitle, 19, MUTED)


def chip(draw, x, y, text, color=CYAN):
    width = draw.textlength(text, font=font(16, semibold=True)) + 28
    rounded(draw, (x, y, x + width, y + 34), 17, "#10263b", color)
    label(draw, (x + 14, y + 17), text, 16, color, semibold=True, anchor="lm")
    return x + width + 10


def parse_vcd(path: Path):
    id_to_name: dict[str, str] = {}
    changes: dict[str, list[tuple[int, str]]] = {}
    current_time = 0
    last_time = 0
    in_definitions = True
    var_re = re.compile(r"\$var\s+\S+\s+\d+\s+(\S+)\s+(\S+)")

    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        if in_definitions:
            match = var_re.match(line)
            if match:
                identifier, name = match.groups()
                if name not in changes:
                    id_to_name[identifier] = name
                    changes[name] = []
            if line == "$enddefinitions $end":
                in_definitions = False
            continue
        if line.startswith("#"):
            current_time = int(line[1:])
            last_time = max(last_time, current_time)
        elif line.startswith("b"):
            value, identifier = line[1:].split(maxsplit=1)
            name = id_to_name.get(identifier)
            if name:
                changes[name].append((current_time, value))
        elif line and line[0] in "01xz":
            identifier = line[1:]
            name = id_to_name.get(identifier)
            if name:
                changes[name].append((current_time, line[0]))
    return changes, last_time


WAVES, LAST_TIME = parse_vcd(VCD)


def value_at(name: str, timestamp: int) -> str:
    result = "x"
    for when, value in WAVES.get(name, []):
        if when > timestamp:
            break
        result = value
    return result


def draw_waveform(draw: ImageDraw.ImageDraw, box, cursor: float | None = None):
    x0, y0, x1, y1 = box
    signals = [
        ("s_axis_tvalid", CYAN),
        ("s_axis_tlast", AMBER),
        ("parser_meta_valid", PURPLE),
        ("v0", "#76c7ff"),
        ("v1", "#68b9ff"),
        ("v2", "#5aaaff"),
        ("v3", "#4d9cff"),
        ("v4", "#408eff"),
        ("m_decision_valid", GREEN),
        ("m_decision", AMBER),
    ]
    rounded(draw, box, 14, "#081725", "#24445f")
    left = x0 + 165
    right = x1 - 18
    top = y0 + 25
    row_h = (y1 - y0 - 48) / len(signals)
    time_max = max(LAST_TIME, 1)

    for index, (name, color) in enumerate(signals):
        center = top + index * row_h + row_h / 2
        label(draw, (x0 + 16, center), name, 14, MUTED, mono=True, anchor="lm")
        draw.line((left, center + 10, right, center + 10), fill="#17314a", width=1)
        transitions = WAVES.get(name, [])
        current = "0"
        previous_x = left
        previous_y = center + 10
        for when, value in transitions:
            x = left + (right - left) * when / time_max
            high = value == "1"
            y = center - 10 if high else center + 10
            draw.line((previous_x, previous_y, x, previous_y), fill=color, width=2)
            draw.line((x, previous_y, x, y), fill=color, width=2)
            previous_x, previous_y, current = x, y, value
        draw.line((previous_x, previous_y, right, previous_y), fill=color, width=2)

    for tick in range(0, 181, 20):
        x = left + (right - left) * (tick * 1000) / time_max
        draw.line((x, y0 + 8, x, y1 - 12), fill="#112b43", width=1)
        label(draw, (x, y1 - 8), f"{tick}ns", 12, MUTED, anchor="ms")
    if cursor is not None:
        x = left + (right - left) * max(0, min(1, cursor))
        draw.line((x, y0 + 8, x, y1 - 12), fill=RED, width=3)


def architecture_image() -> Image.Image:
    image = background()
    draw = ImageDraw.Draw(image)
    title(draw, "Wire-to-decision architecture", "One packet stream, explicit validation, five elastic decision stages")
    names = [
        ("Ethernet\nIPv4 / UDP", CYAN),
        ("Header\nvalidator", PURPLE),
        ("Market\nmessage", BLUE),
        ("Symbol\nfilter", GREEN),
        ("Price ×\nquantity", AMBER),
        ("Decision\nsignal", RED),
    ]
    x_positions = [45, 250, 455, 660, 865, 1070]
    for index, ((name, color), x) in enumerate(zip(names, x_positions)):
        rounded(draw, (x, 255, x + 160, 390), 18, PANEL, color, 2)
        multiline(draw, (x + 80, 300), name, 22, TEXT, spacing=5)
        if index < len(names) - 1:
            arrow(draw, (x + 165, 322), (x_positions[index + 1] - 8, 322), color)
    label(draw, (640, 190), "64-bit ready / valid stream", 19, CYAN, semibold=True, anchor="mm")
    rounded(draw, (155, 475, 1125, 620), 22, "#0b1b2c", "#24445f")
    label(draw, (185, 505), "What makes the datapath interesting", 22, TEXT, semibold=True)
    items = [
        ("Backpressure-safe", "Every stage holds payload stable while stalled"),
        ("Cycle measured", "14 cycles from first accepted byte to decision"),
        ("Defensive parsing", "Length, protocol, fragmentation and checksum checks"),
    ]
    for index, (head, body) in enumerate(items):
        x = 185 + index * 310
        label(draw, (x, 548), head, 18, GREEN, semibold=True)
        multiline(draw, (x, 577), body, 15, MUTED, spacing=4)
    return image


def waveform_image(cursor: float | None = None) -> Image.Image:
    image = background()
    draw = ImageDraw.Draw(image)
    title(draw, "Real cocotb waveform", "Directed traffic: positive decision, below threshold, symbol mismatch")
    draw_waveform(draw, (42, 140, 1238, 650), cursor)
    return image


def cover_image() -> Image.Image:
    image = background()
    draw = ImageDraw.Draw(image)
    label(draw, (640, 110), "FPGA UDP", 58, CYAN, semibold=True, anchor="mm")
    label(draw, (640, 178), "MARKET-DATA PIPELINE", 48, TEXT, semibold=True, anchor="mm")
    label(draw, (640, 228), "From Ethernet bytes to a cycle-measured decision", 22, MUTED, anchor="mm")
    nodes = ["PARSE", "VALIDATE", "DECODE", "FILTER", "MULTIPLY", "DECIDE"]
    for index, name in enumerate(nodes):
        x = 90 + index * 195
        rounded(draw, (x, 325, x + 150, 405), 14, PANEL, CYAN if index < 3 else GREEN, 2)
        label(draw, (x + 75, 365), name, 18, TEXT, semibold=True, anchor="mm")
        if index < len(nodes) - 1:
            arrow(draw, (x + 154, 365), (x + 188, 365), MUTED, 3)
    rounded(draw, (510, 488, 770, 590), 52, "#102b40", CYAN, 3)
    draw.polygon([(610, 514), (610, 564), (658, 539)], fill=TEXT)
    label(draw, (682, 539), "WATCH", 22, TEXT, semibold=True, anchor="lm")
    x = 386
    for text_value, color in [
        ("14 cycles", GREEN),
        ("100 MHz closed", CYAN),
        ("300 randomized", PURPLE),
    ]:
        x = chip(draw, x, 632, text_value, color)
    return image


def scene_intro(t: float) -> Image.Image:
    image = cover_image()
    draw = ImageDraw.Draw(image)
    progress = min(1, t / 5.5)
    draw.rectangle((0, 701, WIDTH * progress, 720), fill=CYAN)
    return image


def scene_architecture(t: float) -> Image.Image:
    image = architecture_image()
    draw = ImageDraw.Draw(image)
    index = min(5, int(t / 1.1))
    x = 45 + index * 205
    draw.rounded_rectangle((x - 5, 250, x + 165, 395), radius=20, outline=TEXT, width=4)
    return image


def scene_protocol(t: float) -> Image.Image:
    image = background()
    draw = ImageDraw.Draw(image)
    title(draw, "Defensive packet parsing", "A fixed 66-byte frame makes every supported assumption reviewable and testable")
    fields = [
        ("Ethernet", 14, CYAN),
        ("IPv4", 20, PURPLE),
        ("UDP", 8, BLUE),
        ("Market message", 24, GREEN),
    ]
    x = 70
    total_width = 1140
    for name, length, color in fields:
        width = total_width * length / 66
        draw.rectangle((x, 190, x + width, 300), fill=color)
        label(draw, (x + width / 2, 235), name, 18, BG, semibold=True, anchor="mm")
        label(draw, (x + width / 2, 271), f"{length} B", 15, BG, anchor="mm")
        x += width
    checks = [
        ("IPv4 checksum", "RFC 1071 fold and compare"),
        ("Fragment policy", "DF permitted; MF and offsets rejected"),
        ("UDP framing", "Destination port and length checked"),
        ("Message contract", "Magic, version and type validated"),
    ]
    visible = min(len(checks), 1 + int(t / 1.4))
    for index, (head, body) in enumerate(checks[:visible]):
        col, row = index % 2, index // 2
        left = 95 + col * 575
        top = 370 + row * 118
        rounded(draw, (left, top, left + 520, top + 88), 15, PANEL, "#24445f")
        draw.ellipse((left + 22, top + 27, left + 54, top + 59), fill=GREEN)
        label(draw, (left + 38, top + 43), "✓", 20, BG, semibold=True, anchor="mm")
        label(draw, (left + 72, top + 24), head, 19, TEXT, semibold=True)
        label(draw, (left + 72, top + 55), body, 15, MUTED)
    return image


def scene_verification(t: float) -> Image.Image:
    image = background()
    draw = ImageDraw.Draw(image)
    title(draw, "Verification is part of the design", "Python reference model + cocotb driver + ordered scoreboard")
    cards = [
        ("300", "seeded randomized packets", PURPLE),
        ("18", "malformed packet cases", RED),
        ("30%", "random output backpressure", AMBER),
        ("3 / 3", "RTL regressions passing", GREEN),
    ]
    for index, (number, caption, color) in enumerate(cards):
        x = 55 + index * 302
        top = 160
        rounded(draw, (x, top, x + 270, top + 155), 18, PANEL, color, 2)
        label(draw, (x + 28, top + 31), number, 42, color, semibold=True)
        multiline(draw, (x + 28, top + 90), caption, 17, TEXT, spacing=4)
    rounded(draw, (55, 360, 1225, 650), 18, "#081725", "#24445f")
    label(draw, (80, 386), "Scoreboard contract", 20, CYAN, semibold=True)
    code = (
        "expected = evaluate_packet(packet, configured_symbol=\"AAPL\", ...)\n"
        "await send_packet(dut, packet, stimulus_rng)  # random input gaps\n"
        "actual = await collect_outputs(dut, len(expected))\n"
        "assert actual[\"notional\"] == expected.price * expected.quantity"
    )
    lines = code.splitlines()
    visible = min(len(lines), 1 + int(t / 1.2))
    for index, line in enumerate(lines[:visible]):
        label(draw, (84, 435 + index * 46), line, 17, TEXT, mono=True)
    label(draw, (1045, 616), "seed = 0x5EED", 15, MUTED, mono=True)
    return image


def scene_waveform(t: float) -> Image.Image:
    cursor = min(1, max(0, t / 9.0))
    image = waveform_image(cursor)
    draw = ImageDraw.Draw(image)
    if t > 5.8:
        rounded(draw, (845, 86, 1232, 132), 12, "#153021", GREEN)
        label(draw, (1038, 109), "decision valid • latency = 14 cycles", 16, TEXT, anchor="mm")
    return image


def scene_results(t: float) -> Image.Image:
    metrics = json.loads(METRICS.read_text())
    image = background()
    draw = ImageDraw.Draw(image)
    title(draw, "Post-route evidence, not estimates alone", "Vivado 2025.1 • Artix-7 XC7A100T • out-of-context core")
    main = [
        ("100 MHz", "timing closed", CYAN),
        (f"+{metrics['wns_ns']:.3f} ns", "worst negative slack", GREEN),
        ("14 cycles", "nominal latency", AMBER),
        (f"{metrics['estimated_fmax_mhz']:.1f} MHz", "closed-build path estimate", PURPLE),
    ]
    for index, (number, caption, color) in enumerate(main):
        x = 55 + index * 302
        rounded(draw, (x, 160, x + 270, 300), 18, PANEL, color, 2)
        label(draw, (x + 28, 192), number, 34, color, semibold=True)
        label(draw, (x + 28, 250), caption, 16, TEXT)
    resources = [
        ("Slice LUTs", 2879, 63400, CYAN),
        ("Registers", 1960, 126800, GREEN),
        ("DSP48", 4, 240, AMBER),
        ("BRAM", 0, 135, PURPLE),
    ]
    for index, (name, used, total, color) in enumerate(resources):
        y = 365 + index * 66
        label(draw, (70, y), name, 17, TEXT, semibold=True)
        ratio = used / total if total else 0
        draw.rounded_rectangle((240, y, 1060, y + 22), radius=11, fill="#12283d")
        draw.rounded_rectangle((240, y, 240 + max(2, 820 * ratio), y + 22), radius=11, fill=color)
        label(draw, (1085, y + 10), f"{used:,} / {total:,} ({ratio*100:.2f}%)", 15, MUTED, anchor="lm")
    return image


def scene_reproduce(t: float) -> Image.Image:
    image = background()
    draw = ImageDraw.Draw(image)
    title(draw, "Reproducible from packets to reports", "One repository contains RTL, verification, host tooling and implementation evidence")
    rounded(draw, (65, 160, 765, 600), 18, "#081725", "#24445f")
    commands = [
        "$ make -C sim",
        "TESTS=3  PASS=3  FAIL=0",
        "",
        "$ make wave",
        "dumpfile: udp_market_pipeline.fst",
        "",
        "$ python app/market_monitor.py demo --count 1000",
        '\"accepted\": 1000,  \"positive_decisions\": 198',
        "",
        "$ ./synthesis/run_vivado.ps1 -PeriodNs 10.0",
        "WNS=+0.316 ns  LUT=2879  DSP=4",
    ]
    visible = min(len(commands), 2 + int(t * 1.7))
    for index, line in enumerate(commands[:visible]):
        color = GREEN if line.startswith("$") else MUTED
        label(draw, (92, 188 + index * 34), line, 16, color, mono=True)
    sections = [
        ("rtl/", "Synthesizable SystemVerilog"),
        ("sim/", "Randomized cocotb scoreboard"),
        ("sva/", "Streaming assertions"),
        ("reports/", "Checked-in implementation evidence"),
    ]
    for index, (path, caption) in enumerate(sections):
        y = 180 + index * 100
        rounded(draw, (825, y, 1210, y + 72), 14, PANEL, "#24445f")
        label(draw, (850, y + 15), path, 19, CYAN, mono=True)
        label(draw, (850, y + 45), caption, 15, TEXT)
    return image


def scene_close(t: float) -> Image.Image:
    image = background()
    draw = ImageDraw.Draw(image)
    label(draw, (640, 170), "FROM WIRE BYTES", 43, CYAN, semibold=True, anchor="mm")
    label(draw, (640, 227), "TO A VERIFIED DECISION", 43, TEXT, semibold=True, anchor="mm")
    label(draw, (640, 305), "SystemVerilog • cocotb • SVA • Vivado • Python", 22, MUTED, anchor="mm")
    rounded(draw, (255, 385, 1025, 475), 20, PANEL, CYAN, 2)
    label(draw, (640, 430), "github.com/fortuneolose/fpga-market-data-pipeline", 23, TEXT, mono=True, anchor="mm")
    x = 390
    for text_value, color in [
        ("ready / valid", GREEN),
        ("cycle measured", AMBER),
        ("post-route proven", PURPLE),
    ]:
        x = chip(draw, x, 540, text_value, color)
    label(draw, (640, 640), "Physical board integration is documented and intentionally not over-claimed.", 16, MUTED, anchor="mm")
    return image


SCENES = [
    (scene_intro, 6.0),
    (scene_architecture, 7.0),
    (scene_protocol, 7.0),
    (scene_verification, 8.0),
    (scene_waveform, 10.0),
    (scene_results, 8.0),
    (scene_reproduce, 8.0),
    (scene_close, 6.0),
]


def add_fade(image: Image.Image, local_time: float, duration: float) -> Image.Image:
    opacity = 0.0
    if local_time < 0.35:
        opacity = 1 - local_time / 0.35
    elif local_time > duration - 0.35:
        opacity = (local_time - duration + 0.35) / 0.35
    if opacity <= 0:
        return image
    overlay = Image.new("RGB", image.size, "black")
    return Image.blend(image, overlay, min(1, opacity))


def render_video() -> None:
    MEDIA.mkdir(parents=True, exist_ok=True)
    cover_image().save(MEDIA / "showcase-cover.png", optimize=True)
    architecture_image().save(MEDIA / "architecture.png", optimize=True)
    waveform_image().save(MEDIA / "directed-waveform.png", optimize=True)

    writer = imageio_ffmpeg.write_frames(
        str(VIDEO),
        (WIDTH, HEIGHT),
        fps=FPS,
        codec="libx264",
        pix_fmt_in="rgb24",
        output_params=["-crf", "20", "-preset", "medium", "-movflags", "+faststart"],
    )
    writer.send(None)
    try:
        for renderer, duration in SCENES:
            frame_count = round(duration * FPS)
            for frame_index in range(frame_count):
                local_time = frame_index / FPS
                image = add_fade(renderer(local_time), local_time, duration)
                writer.send(np.asarray(image, dtype=np.uint8).tobytes())
    finally:
        writer.close()


if __name__ == "__main__":
    render_video()
    print(VIDEO)

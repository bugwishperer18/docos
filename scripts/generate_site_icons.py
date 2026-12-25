#!/usr/bin/env python3
"""Generate browser-compatible DocOS icon assets from the canonical mark."""

from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
BLUE = "#2857b8"
MINT = "#69ded2"
WHITE = "#ffffff"


def make_icon(size: int) -> Image.Image:
    scale = size / 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=14 * scale, fill=BLUE)

    stroke = max(2, round(5 * scale))
    document = [
        (18 * scale, 13 * scale),
        (32 * scale, 13 * scale),
        (43 * scale, 14.5 * scale),
        (50 * scale, 24 * scale),
        (50 * scale, 32 * scale),
        (50 * scale, 40 * scale),
        (43 * scale, 49.5 * scale),
        (32 * scale, 51 * scale),
        (18 * scale, 51 * scale),
        (18 * scale, 13 * scale),
    ]
    draw.line(document, fill=WHITE, width=stroke, joint="curve")

    line_width = max(2, round(4 * scale))
    for y, end_x in ((24, 37), (32, 39), (40, 35)):
        draw.line(
            (27 * scale, y * scale, end_x * scale, y * scale),
            fill=MINT,
            width=line_width,
        )
    return image


def main() -> None:
    outputs = {
        "favicon-32.png": 32,
        "apple-touch-icon.png": 180,
        "icon-192.png": 192,
        "icon-512.png": 512,
    }
    for filename, size in outputs.items():
        make_icon(size).save(STATIC / filename, optimize=True)

    make_icon(256).save(
        STATIC / "favicon.ico",
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


if __name__ == "__main__":
    main()

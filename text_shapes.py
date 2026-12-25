"""Draw text as shaped outlines, for scripts that the built-in PDF fonts cannot show.

Devanagari letters join and change order, so drawing one character at a time is wrong.
HarfBuzz picks and places the letter forms, and each form is drawn as a vector shape.
"""

import re
from functools import lru_cache
from pathlib import Path

import uharfbuzz as hb
from reportlab.pdfbase import pdfmetrics

FONT_DIR = Path(__file__).resolve().parent / "fonts"
REGULAR = "Mukta-Regular.ttf"
BOLD = "Mukta-Bold.ttf"
HANDWRITING = "Kalam-Regular.ttf"

# Each script needs its own shaping rules, so mixed text is shaped one script at a time.
_SCRIPT_RUNS = re.compile("[\u0900-\u097f\u200c\u200d]+|[^\u0900-\u097f\u200c\u200d]+")


class MissingShapesError(ValueError):
    """Some characters are in neither the built-in fonts nor the bundled ones."""

    def __init__(self, characters):
        super().__init__(f"DocOS has no letter shapes for: {characters}. Remove them, or upload an image instead.")
        self.characters = characters


def standard_font_covers(text, font_name):
    """Tell whether a built-in PDF font, or its symbol fonts, has every character."""
    font = pdfmetrics.getFont(font_name)
    fonts = [font, *font.substitutionFonts]

    def covered(character):
        for candidate in fonts:
            try:
                character.encode(candidate.encName)
                return True
            except UnicodeEncodeError:
                continue
        return False

    return all(covered(character) for character in text)


@lru_cache(maxsize=None)
def _font(name):
    return hb.Font(hb.Face(hb.Blob.from_file_path(str(FONT_DIR / name))))


class _Outline:
    """Collect drawing commands, tracking the area they cover."""

    def __init__(self):
        self.commands = []
        self.origin = (0, 0)
        self.current = (0, 0)
        self.left = self.bottom = float("inf")
        self.right = self.top = float("-inf")

    def _place(self, *points):
        placed = [(x + self.origin[0], y + self.origin[1]) for x, y in points]
        for x, y in placed:
            self.left, self.right = min(self.left, x), max(self.right, x)
            self.bottom, self.top = min(self.bottom, y), max(self.top, y)
        self.current = points[-1]
        return [value for point in placed for value in point]

    def move(self, x, y):
        self.commands.append(("moveTo", self._place((x, y))))

    def line(self, x, y):
        self.commands.append(("lineTo", self._place((x, y))))

    def cubic(self, x1, y1, x2, y2, x, y):
        self.commands.append(("curveTo", self._place((x1, y1), (x2, y2), (x, y))))

    def quadratic(self, cx, cy, x, y):
        # PDF has only cubic curves.
        x0, y0 = self.current
        self.cubic(
            x0 + 2 / 3 * (cx - x0), y0 + 2 / 3 * (cy - y0), x + 2 / 3 * (cx - x), y + 2 / 3 * (cy - y), x, y
        )

    def close(self):
        self.commands.append(("close", []))


@lru_cache(maxsize=1)
def _draw_functions():
    functions = hb.DrawFuncs()
    functions.set_move_to_func(lambda x, y, outline: outline.move(x, y))
    functions.set_line_to_func(lambda x, y, outline: outline.line(x, y))
    functions.set_quadratic_to_func(lambda cx, cy, x, y, outline: outline.quadratic(cx, cy, x, y))
    functions.set_cubic_to_func(lambda x1, y1, x2, y2, x, y, outline: outline.cubic(x1, y1, x2, y2, x, y))
    functions.set_close_path_func(lambda outline: outline.close())
    return functions


class ShapedText:
    """One line of shaped text. Sizes are in font units; scale by size / units_per_em."""

    def __init__(self, text, font_name):
        font = _font(font_name)
        self.units_per_em = font.face.upem
        self.outline = _Outline()
        self.glyph_names = []
        missing = []
        pen_x = 0
        for run in _SCRIPT_RUNS.findall(text):
            buffer = hb.Buffer()
            buffer.add_str(run)
            buffer.guess_segment_properties()
            if "\u0900" <= run.strip("\u200c\u200d")[:1] <= "\u097f":
                buffer.language = "ne"
            hb.shape(font, buffer)
            for info, position in zip(buffer.glyph_infos, buffer.glyph_positions, strict=True):
                if info.codepoint == 0:
                    missing.append(run[info.cluster])
                self.glyph_names.append(font.glyph_to_string(info.codepoint))
                self.outline.origin = (pen_x + position.x_offset, position.y_offset)
                font.draw_glyph(info.codepoint, _draw_functions(), self.outline)
                pen_x += position.x_advance
        if missing:
            characters = " ".join(dict.fromkeys(missing))
            raise MissingShapesError(characters)
        self.width = pen_x

    @property
    def ink_box(self):
        """Left, bottom, right and top of the visible shapes, or None for blank text."""
        if not self.outline.commands:
            return None
        return self.outline.left, self.outline.bottom, self.outline.right, self.outline.top

    def draw(self, canvas, x, y, scale):
        """Fill the text with its baseline starting at x, y."""
        path = canvas.beginPath()
        for name, values in self.outline.commands:
            placed = [value * scale + (y if index % 2 else x) for index, value in enumerate(values)]
            getattr(path, name)(*placed)
        # Nonzero winding keeps overlapping strokes solid.
        canvas.drawPath(path, stroke=0, fill=1, fillMode=1)

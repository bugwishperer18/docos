"""Orderly: combine PDFs into one file with a header on every page and optional contents pages."""

import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import ArrayObject, BooleanObject, DictionaryObject, IndirectObject, NameObject
from reportlab.lib.colors import Color, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as rl_canvas

from pdf_pages import (
    append_pdf_pages,
    measured_text,
    resolved,
    use_direct_destinations,
    visible_page_geometry,
    write_pdf,
)
from text_shapes import BOLD, REGULAR, MissingShapesError, standard_font_covers

INK = Color(0.08, 0.1, 0.13)
FAINT = Color(0.62, 0.65, 0.7)
ELLIPSIS = "\u2026"
VIRAMA = "\u094d"
JOINERS = "\u200c\u200d"
# No page is wide enough to need more, and shaping very long text is slow.
MAX_DRAWN_CHARACTERS = 500

# Header box, in points or as a share of the header size.
HEADER_INSET = (18, 12)
HEADER_PADDING = 3
HEADER_ASCENT = 0.98
HEADER_DESCENT = 0.36

CONTENTS_TITLE = "Table of Contents"
CONTENTS_MARGIN = 60
CONTENTS_TITLE_SIZE = 20
CONTENTS_TITLE_SPACE = 52
CONTENTS_TEXT_SIZE = 11
CONTENTS_LINE_HEIGHT = 21


@dataclass(frozen=True)
class BundleItem:
    """One source document: an unlocked reader, and the text that names it."""

    reader: PdfReader
    header: str


def combine_documents(items, *, contents=False, header_size=9):
    """Return one PDF holding ``items`` in order. The readers are changed and cannot be reused."""
    items = [BundleItem(item.reader, _single_line(item.header)) for item in items]
    _check_headers(items)

    writer = PdfWriter()
    if contents:
        contents_pdf = _contents_pdf([(item.header, len(item.reader.pages)) for item in items])
        writer.append(contents_pdf, import_outline=False)
    for item in items:
        start = len(writer.pages)
        with unreadable_pdf_errors():
            _append_document(writer, item)
            _draw_headers(writer.pages[start:], item.header, header_size)
    return write_pdf(writer)


@contextmanager
def unreadable_pdf_errors():
    """Report any failure to follow a PDF's structure as an invalid PDF."""
    try:
        yield
    except MemoryError:
        raise
    except Exception as exc:
        raise ValueError("This file is damaged and does not look like a valid PDF.") from exc


# Text


def _single_line(text):
    text = " ".join(text.split())
    return "".join(character for character in text if unicodedata.category(character) != "Cc")


def _check_headers(items):
    for number, item in enumerate(items, start=1):
        try:
            measured_text(item.header[:MAX_DRAWN_CHARACTERS], "Helvetica", REGULAR, 1)
        except MissingShapesError as exc:
            raise ValueError(
                f"The header of document {number} has characters that DocOS cannot draw: {exc.characters}. "
                "Change that header and try again."
            ) from exc


def _can_cut_before(text, index):
    """Tell whether ``text`` can end before ``index`` without splitting a joined letter."""
    following, previous = text[index], text[index - 1]
    return not (
        unicodedata.category(following).startswith("M")
        or following in JOINERS
        or previous in JOINERS
        or previous == VIRAMA
    )


def _shortened(text, room, size):
    """Return ``text``, cut with an ellipsis if it is wider than ``room``."""

    def width(value):
        return measured_text(value, "Helvetica", REGULAR, size)[0]

    if len(text) <= MAX_DRAWN_CHARACTERS and width(text) <= room:
        return text
    text = text[: MAX_DRAWN_CHARACTERS + 1]
    cuts = [index for index in range(1, len(text)) if _can_cut_before(text, index)]
    low, high = 0, len(cuts)
    while low < high:
        middle = (low + high + 1) // 2
        if width(text[: cuts[middle - 1]].rstrip() + ELLIPSIS) <= room:
            low = middle
        else:
            high = middle - 1
    return (text[: cuts[low - 1]].rstrip() if low else "") + ELLIPSIS


# Source documents


def _append_document(writer, item):
    use_direct_destinations(item.reader)
    form = _source_form(item.reader)
    if form is not None:
        _keep_field_defaults(form)
    append_pdf_pages(writer, item.reader, outline_title=item.header)
    if form is not None:
        _share_form_resources(writer, form)


def _source_form(reader):
    form = resolved(reader.root_object.get("/AcroForm"))
    return form if isinstance(form, DictionaryObject) else None


def _keep_field_defaults(form):
    """Store form-wide text settings on the fields, since a bundle has only one form."""
    for reference in resolved(form.get("/Fields")) or ():
        field = resolved(reference)
        for key in ("/DA", "/Q"):
            if key in form and key not in field:
                field[NameObject(key)] = form[key]


def _share_form_resources(writer, form):
    """Add the fonts that this document's fields name to the form of the bundle."""
    target = resolved(writer.root_object.get("/AcroForm"))
    if target is None:
        return
    if resolved(form.get("/NeedAppearances")) == BooleanObject(True):
        target[NameObject("/NeedAppearances")] = BooleanObject(True)
    source_resources = resolved(form.get("/DR"))
    if not isinstance(source_resources, DictionaryObject):
        return
    target_resources = resolved(target.setdefault(NameObject("/DR"), DictionaryObject()))
    for kind, entries in source_resources.items():
        entries = resolved(entries)
        if not isinstance(entries, DictionaryObject):
            continue
        shared = resolved(target_resources.setdefault(NameObject(kind), DictionaryObject()))
        for name in entries:
            if name not in shared:
                entry = entries.raw_get(name)
                copy = entry.clone(writer)
                shared[NameObject(name)] = copy.indirect_reference if isinstance(entry, IndirectObject) else copy


# Page headers


def _draw_headers(pages, header, size):
    """Draw every header into one overlay file, so its fonts and shapes are stored once."""
    overlay = BytesIO()
    canvas = rl_canvas.Canvas(overlay)
    labels = {}
    matrices = []
    for number, page in enumerate(pages, start=1):
        width, height, matrix = visible_page_geometry(page)
        matrices.append(matrix)
        canvas.setPageSize((width, height))
        _draw_header(canvas, width, height, header, size, number, len(pages), labels)
        canvas.showPage()
    canvas.save()

    for page, drawn, matrix in zip(pages, PdfReader(overlay).pages, matrices, strict=True):
        page.merge_transformed_page(drawn, Transformation(matrix))
        # Merging leaves the page text uncompressed.
        page.compress_content_streams()


def _draw_header(canvas, width, height, header, size, number, total, labels):
    def measure(text):
        return measured_text(text, "Helvetica", REGULAR, size)

    inset_x = min(HEADER_INSET[0], width * 0.05)
    inset_y = min(HEADER_INSET[1], height * 0.05)
    count = f" (Page {number} of {total})" if total > 1 else ""
    room = width - 2 * inset_x - 2 * HEADER_PADDING
    # Every page of a document gets the same wording, so leave room for the longest count.
    label_room = room - (measure(f" (Page {total} of {total})")[0] if total > 1 else 0)
    if label_room not in labels:
        text = _shortened(header, label_room, size)
        labels[label_room] = text, _shared_label(canvas, text, size, len(labels))
    label, shared_label = labels[label_room]

    if shared_label:
        label_width = measure(label)[0]
        text_width = label_width + measure(count)[0]
    else:
        text_width, draw_text = measure(label + count)
    box_width = text_width + 2 * HEADER_PADDING
    box_height = size * (HEADER_ASCENT + HEADER_DESCENT)
    scale = min(1, (width - 2 * inset_x) / box_width, (height - 2 * inset_y) / box_height)

    canvas.saveState()
    canvas.translate(width - inset_x - box_width * scale, height - inset_y - box_height * scale)
    canvas.scale(scale, scale)
    canvas.setFillColor(white)
    canvas.rect(0, 0, box_width, box_height, stroke=0, fill=1)
    canvas.setFillColor(INK)
    baseline = size * HEADER_DESCENT
    if shared_label:
        canvas.saveState()
        canvas.translate(HEADER_PADDING, baseline)
        canvas.doForm(shared_label)
        canvas.restoreState()
        measure(count)[1](canvas, HEADER_PADDING + label_width, baseline)
    else:
        draw_text(canvas, HEADER_PADDING, baseline)
    canvas.restoreState()


def _shared_label(canvas, text, size, index):
    """Store an outlined label once for all pages. Return None for text that a built-in font can show."""
    if standard_font_covers(text, "Helvetica"):
        return None
    name = f"label{index}"
    width, draw = measured_text(text, "Helvetica", REGULAR, size)
    canvas.beginForm(name, -size, -size, width + size, 2 * size)
    canvas.setFillColor(INK)
    draw(canvas, 0, 0)
    canvas.endForm()
    return name


# Contents pages


def _contents_pages(lines):
    """Split ``lines`` into pages. The first page is shorter, because it has the title."""
    space = A4[1] - 2 * CONTENTS_MARGIN
    first = int((space - CONTENTS_TITLE_SPACE) // CONTENTS_LINE_HEIGHT)
    later = int(space // CONTENTS_LINE_HEIGHT)
    return [lines[:first]] + [lines[start : start + later] for start in range(first, len(lines), later)]


def _contents_pdf(documents):
    """List each (header, page count) pair with the page where it starts in the bundle."""
    page = 1 + len(_contents_pages(documents))
    lines = []
    for header, page_count in documents:
        lines.append((header, page))
        page += page_count

    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=A4)
    for index, page_lines in enumerate(_contents_pages(lines)):
        y = A4[1] - CONTENTS_MARGIN
        canvas.setFillColor(INK)
        if index == 0:
            title = measured_text(CONTENTS_TITLE, "Helvetica-Bold", BOLD, CONTENTS_TITLE_SIZE)[1]
            title(canvas, CONTENTS_MARGIN, y - CONTENTS_TITLE_SIZE)
            y -= CONTENTS_TITLE_SPACE
        for header, start_page in page_lines:
            y -= CONTENTS_LINE_HEIGHT
            _draw_contents_line(canvas, y, header, str(start_page))
        canvas.showPage()
    canvas.save()
    output.seek(0)
    return output


def _draw_contents_line(canvas, y, header, page_number):
    size = CONTENTS_TEXT_SIZE
    right = A4[0] - CONTENTS_MARGIN
    number_width, draw_number = measured_text(page_number, "Helvetica", REGULAR, size)
    # Four digits of space keeps the ends of long headers in line.
    number_space = max(number_width, measured_text("0000", "Helvetica", REGULAR, size)[0]) + size
    label = _shortened(header, right - number_space - CONTENTS_MARGIN, size)
    label_width, draw_label = measured_text(label, "Helvetica", REGULAR, size)
    draw_label(canvas, CONTENTS_MARGIN, y)
    draw_number(canvas, right - number_width, y)

    leader_start = CONTENTS_MARGIN + label_width + size / 2
    leader_end = right - number_space + size / 2
    if leader_end - leader_start > size:
        canvas.saveState()
        canvas.setStrokeColor(FAINT)
        canvas.setLineWidth(0.8)
        canvas.setLineCap(1)
        canvas.setDash(0, 4)
        # Starting from the right lines the dots up from row to row.
        canvas.line(leader_end, y + 1, leader_start, y + 1)
        canvas.restoreState()

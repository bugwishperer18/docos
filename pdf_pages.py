"""Copy, export and draw on PDF pages without losing what they hold."""

from io import BytesIO

from pypdf import PdfReader, Transformation
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NameObject, TextStringObject
from reportlab.pdfbase.pdfmetrics import stringWidth

from text_shapes import ShapedText, standard_font_covers


def _reachable_dictionaries(writer):
    seen = set()
    pending = [writer.root_object]
    while pending:
        item = pending.pop()
        if isinstance(item, IndirectObject):
            if item.idnum in seen:
                continue
            seen.add(item.idnum)
            item = item.get_object()
        if isinstance(item, DictionaryObject):
            yield item
            pending.extend(item.values())
        elif isinstance(item, ArrayObject):
            pending.extend(item)


def _drop_omitted_content(writer):
    """Blank any page or form field that was copied only through a reference.

    A calculation order or button action can point at a page the user left out,
    which would carry that page's content into the new file.
    """
    page_ids = {page.indirect_reference.idnum for page in writer.pages}
    widget_ids = {
        annotation.idnum
        for page in writer.pages
        for annotation in page.get("/Annots", ArrayObject()).get_object()
        if isinstance(annotation, IndirectObject)
    }
    visited = set()

    def keep_field(reference):
        if not isinstance(reference, IndirectObject) or reference.idnum in visited:
            return False
        visited.add(reference.idnum)
        field = reference.get_object()
        kids = [kid for kid in field.get("/Kids", ArrayObject()).get_object() if keep_field(kid)]
        if kids:
            field[NameObject("/Kids")] = ArrayObject(kids)
        elif reference.idnum not in widget_ids:
            field.clear()
            return False
        return True

    acro_form = writer.root_object.get("/AcroForm")
    if acro_form is not None:
        acro_form = acro_form.get_object()
        fields = ArrayObject(item for item in acro_form.get("/Fields", ArrayObject()).get_object() if keep_field(item))
        acro_form[NameObject("/Fields")] = fields
        # XFA describes the source document as a whole, so it no longer matches.
        acro_form.pop("/XFA", None)
        if "/CO" in acro_form:
            acro_form[NameObject("/CO")] = ArrayObject(item for item in acro_form["/CO"].get_object() if item.get_object())
        if not fields:
            del writer.root_object["/AcroForm"]

    omitted = [
        item
        for item in _reachable_dictionaries(writer)
        if item.get("/Type") == "/Page" and item.indirect_reference.idnum not in page_ids
    ]
    for page in omitted:
        page.clear()


def use_direct_destinations(reader):
    """Point links and bookmarks straight at pages.

    Two documents can use one name for different places, and a combined file has
    a single list of names, so the names are resolved and then left behind.
    """
    places = {str(name): place.dest_array for name, place in reader.named_destinations.items()}
    if places:
        seen = set()
        for page in reader.pages:
            annotations = resolved(page.get("/Annots"))
            for annotation in annotations if isinstance(annotations, ArrayObject) else ():
                _resolve_destinations(resolved(annotation), places, seen)
        for bookmark in _bookmark_nodes(reader):
            _resolve_destinations(bookmark, places, seen)

    root = reader.root_object
    root.pop("/Dests", None)
    names = resolved(root.get("/Names"))
    if isinstance(names, DictionaryObject):
        names.pop("/Dests", None)
    # The reader keeps the names it has read, and pypdf would copy them from there.
    reader.named_destinations.clear()


def resolved(value):
    return value.get_object() if value is not None else None


def _resolve_destinations(holder, places, seen):
    """Replace names in ``holder``, which is an annotation, a bookmark, or an action."""
    pending = [holder]
    while pending:
        item = resolved(pending.pop())
        if isinstance(item, ArrayObject):
            pending.extend(item)
            continue
        if not isinstance(item, DictionaryObject) or id(item) in seen:
            continue
        seen.add(id(item))
        key = "/D" if item.get("/S") == "/GoTo" else "/Dest"
        name = resolved(item.get(key))
        if isinstance(name, str) and str(name) in places:
            item[NameObject(key)] = ArrayObject(places[str(name)])
        pending.append(item.get("/A"))
        # In a bookmark, /Next is the next bookmark. In an action, it is the next action.
        if "/Title" not in item:
            pending.append(item.get("/Next"))
        extra_actions = resolved(item.get("/AA"))
        if isinstance(extra_actions, DictionaryObject):
            pending.extend(extra_actions.values())


def _bookmark_nodes(reader):
    seen = set()
    pending = [reader.root_object.get("/Outlines")]
    while pending:
        node = resolved(pending.pop())
        if not isinstance(node, DictionaryObject) or id(node) in seen:
            continue
        seen.add(id(node))
        if "/Title" in node:
            yield node
        pending.extend((node.get("/Next"), node.get("/First")))


def append_pdf_pages(writer, reader, page_order=None, excluded_fields=("/B",), outline_title=None):
    """Copy pages with their form fields, bookmarks and links.

    Pages may repeat. Repeated pages share form fields with the first copy.
    With ``outline_title``, the copied bookmarks are nested under a new one with that name.
    """
    if page_order is None:
        page_order = range(len(reader.pages))
    acro_form = writer.root_object.get("/AcroForm")
    existing = list(acro_form.get_object().get("/Fields", ())) if acro_form else []
    used_names = {str(field.get_object().get("/T", "")) for field in existing}

    start = len(writer.pages)
    writer.append(
        reader, outline_item=outline_title, pages=list(dict.fromkeys(page_order)), excluded_fields=excluded_fields
    )
    first_copies = {}
    for offset, page_index in enumerate(page_order):
        position = start + offset
        if page_index not in first_copies:
            first_copies[page_index] = writer.pages[position]
            continue
        copy = writer.insert_page(reader.pages[page_index], position, excluded_keys=("/Annots", "/B"))
        annotations = first_copies[page_index].get("/Annots")
        if annotations is not None:
            copy[NameObject("/Annots")] = ArrayObject(annotations.get_object())

    _drop_omitted_content(writer)

    acro_form = writer.root_object.get("/AcroForm")
    if acro_form is None:
        return
    # Fields that share a name also share a value, so two documents must not clash.
    for field in acro_form.get_object()["/Fields"][len(existing):]:
        field = field.get_object()
        name = str(field.get("/T", ""))
        if not name:
            continue
        unique_name = name
        number = 2
        while unique_name in used_names:
            unique_name = f"{name}_{number}"
            number += 1
        used_names.add(unique_name)
        if unique_name != name:
            field[NameObject("/T")] = TextStringObject(unique_name)


def write_pdf(writer):
    # Objects that were removed or left behind must not stay hidden in the file.
    writer.compress_identical_objects(remove_duplicates=False, remove_unreferenced=True)
    output = BytesIO()
    writer.write(output)
    output.seek(0)
    return output


def visible_page_geometry(page):
    """Describe a page the way a reader sees it.

    Returns the visible width and height, and the matrix that maps a point
    measured from the visible bottom-left corner to page coordinates.
    """
    media = page.mediabox
    crop = page.cropbox
    left = max(float(media.left), float(crop.left))
    bottom = max(float(media.bottom), float(crop.bottom))
    right = min(float(media.right), float(crop.right))
    top = min(float(media.top), float(crop.top))
    if right <= left or top <= bottom:
        left, bottom, right, top = (float(value) for value in (media.left, media.bottom, media.right, media.top))
    width = right - left
    height = top - bottom
    rotation = page.rotation % 360
    if rotation == 90:
        return height, width, (0, 1, -1, 0, right, bottom)
    if rotation == 180:
        return width, height, (-1, 0, 0, -1, right, top)
    if rotation == 270:
        return height, width, (0, -1, 1, 0, left, top)
    return width, height, (1, 0, 0, 1, left, bottom)


def merge_visible_overlay(page, overlay_factory):
    width, height, matrix = visible_page_geometry(page)
    overlay = PdfReader(overlay_factory(width, height))
    page.merge_transformed_page(overlay.pages[0], Transformation(matrix))


def measured_text(text, font_name, shaped_font, size):
    """Return the text width and a function that draws it from a baseline point.

    Text that the built-in fonts cover stays selectable. Other text, such as Nepali, becomes outlines.
    """
    if standard_font_covers(text, font_name):

        def draw(canvas, x, y):
            canvas.setFont(font_name, size)
            canvas.drawString(x, y, text)

        return stringWidth(text, font_name, size), draw

    shaped = ShapedText(text, shaped_font)
    scale = size / shaped.units_per_em
    return shaped.width * scale, lambda canvas, x, y: shaped.draw(canvas, x, y, scale)

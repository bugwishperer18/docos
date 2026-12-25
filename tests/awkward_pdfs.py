"""Builders for PDFs that commonly break document tools."""

from io import BytesIO

from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, RectangleObject
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas

NEPALI_TITLE = "नेपाली कागजात"
PAGE_SIZE = (612, 792)


def _rewrite(data, change):
    writer = PdfWriter(clone_from=PdfReader(BytesIO(data)))
    change(writer)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def text_pdf(pages=3, label="PAGE"):
    """Each page holds a unique word, a bookmark, and a link to page 1."""
    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=PAGE_SIZE)
    canvas.setTitle("Private title")
    for number in range(1, pages + 1):
        canvas.bookmarkPage(f"{label}-{number}")
        canvas.addOutlineEntry(f"{label} {number}", f"{label}-{number}")
        canvas.drawString(72, 700, f"{label}{number}")
        canvas.linkRect("", f"{label}-1", (72, 650, 200, 670))
        canvas.showPage()
    canvas.save()
    return output.getvalue()


def form_pdf(value="", field="full_name", pages=1):
    """One text field per page: ``field`` on page 1, then ``field_2`` and so on."""
    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=PAGE_SIZE)
    for number in range(1, pages + 1):
        name = field if number == 1 else f"{field}_{number}"
        canvas.acroForm.textfield(name=name, x=72, y=600, width=300, height=30, value=value, borderWidth=0)
        canvas.showPage()
    canvas.save()
    return output.getvalue()


def calculated_form_pdf():
    """A two-page form whose calculation order and page 1 button refer to page 2."""

    def change(writer):
        acro_form = writer.root_object["/AcroForm"]
        acro_form[NameObject("/CO")] = ArrayObject(acro_form["/Fields"])
        reset = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Link"),
                NameObject("/Rect"): RectangleObject((72, 500, 200, 520)),
                NameObject("/A"): DictionaryObject(
                    {
                        NameObject("/S"): NameObject("/ResetForm"),
                        NameObject("/Fields"): ArrayObject([acro_form["/Fields"][1]]),
                    }
                ),
            }
        )
        writer.pages[0]["/Annots"].append(writer._add_object(reset))

    return _rewrite(form_pdf(pages=2), change)


def rotated_pdf(degrees):
    return _rewrite(text_pdf(1), lambda writer: writer.pages[0].rotate(degrees))


def shifted_pdf(degrees=0):
    """The page origin is (100, 200) instead of (0, 0)."""

    def change(writer):
        page = writer.pages[0]
        page.mediabox = RectangleObject((100, 200, 712, 992))
        page.cropbox = RectangleObject((100, 200, 712, 992))
        page.rotate(degrees)

    return _rewrite(text_pdf(1), change)


def encrypted_pdf(password="open-sesame", algorithm="AES-256", source=None):
    return _rewrite(source or text_pdf(1), lambda writer: writer.encrypt(password, algorithm=algorithm))


def scanned_pdf():
    image = Image.new("RGB", (850, 1100), "white")
    ImageDraw.Draw(image).rectangle((100, 100, 400, 160), fill="black")
    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=PAGE_SIZE)
    canvas.drawImage(ImageReader(image), 0, 0, *PAGE_SIZE)
    canvas.save()
    return output.getvalue()


def nepali_pdf():
    """Devanagari in the bookmark, title and form value."""

    def change(writer):
        writer.add_outline_item(title=NEPALI_TITLE, page_number=0)
        writer.add_metadata({"/Title": NEPALI_TITLE})
        writer.update_page_form_field_values(writer.pages[0], {"full_name": NEPALI_TITLE})

    return _rewrite(form_pdf(), change)

"""Write the PDFs that the Android tests open. Run from the repository: python3 android/app/src/androidTest/make_fixtures.py"""

import sys
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tests"))

import awkward_pdfs as awkward  # noqa: E402
from pypdf import PdfReader, PdfWriter  # noqa: E402
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject, StreamObject, TextStringObject  # noqa: E402
from reportlab.pdfgen import canvas as rl_canvas  # noqa: E402


def every_field():
    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=awkward.PAGE_SIZE)
    form = canvas.acroForm
    form.textfield(name="full_name", tooltip="Full name", x=72, y=640, width=300, height=30, borderWidth=0)
    form.textfield(name="address", x=72, y=540, width=300, height=80, fieldFlags="multiline", borderWidth=0)
    form.checkbox(name="agree", x=72, y=500, size=20)
    form.choice(name="district", value="Kaski", options=["Kaski", "Lalitpur", "Morang"], x=72, y=440, width=200, height=30)
    form.radio(name="size", value="small", selected=False, x=72, y=400, size=20)
    form.radio(name="size", value="large", selected=False, x=120, y=400, size=20)
    canvas.showPage()
    canvas.save()
    return output.getvalue()


def loaded():
    """Holds a script, an attachment, a comment, XMP and an outline."""
    writer = PdfWriter(clone_from=PdfReader(BytesIO(awkward.text_pdf(2))))
    script = {"/S": NameObject("/JavaScript"), "/JS": TextStringObject("app.alert('SCRIPT-SECRET')")}
    writer.root_object[NameObject("/OpenAction")] = DictionaryObject({NameObject(key): value for key, value in script.items()})
    writer.add_attachment("notes.txt", b"ATTACHMENT-SECRET")
    writer.add_metadata({"/Author": "AUTHOR-SECRET"})
    note = DictionaryObject()
    for key, value in (("/Type", "/Annot"), ("/Subtype", "/Text")):
        note[NameObject(key)] = NameObject(value)
    note[NameObject("/Rect")] = ArrayObject([FloatObject(value) for value in (300, 600, 320, 620)])
    note[NameObject("/Contents")] = TextStringObject("COMMENT-SECRET")
    page = writer.pages[0]
    page["/Annots"].append(writer._add_object(note))

    # A file can also hang on a note, whose window leads back to it, or on a page.
    def attached(data):
        stream = StreamObject()
        stream.set_data(data)
        files = DictionaryObject({NameObject("/F"): writer._add_object(stream)})
        return writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Filespec"), NameObject("/EF"): files}))

    pin = DictionaryObject({NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/FileAttachment")})
    pin[NameObject("/Rect")] = ArrayObject([FloatObject(value) for value in (340, 600, 360, 620)])
    pin[NameObject("/FS")] = attached(b"PINNED-SECRET")
    pin = writer._add_object(pin)
    window = DictionaryObject({NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Popup"), NameObject("/Parent"): pin})
    window[NameObject("/Rect")] = ArrayObject([FloatObject(value) for value in (360, 500, 460, 600)])
    page["/Annots"].extend([pin, writer._add_object(window)])
    page[NameObject("/AF")] = ArrayObject([attached(b"PAGE-FILE-SECRET")])
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def owner_only():
    writer = PdfWriter(clone_from=PdfReader(BytesIO(awkward.text_pdf(1))))
    writer.encrypt("", owner_password="open-sesame", algorithm="AES-256")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def turned_fields():
    """A landscape form stored as a turned page, with codes behind the words of its list."""
    writer = PdfWriter(clone_from=PdfReader(BytesIO(every_field())))
    writer.pages[0].rotation = 90
    for item in writer.pages[0]["/Annots"]:
        field = item.get_object()
        field.setdefault(NameObject("/MK"), DictionaryObject()).get_object()[NameObject("/R")] = NumberObject(90)
        if field.get("/T") == "district":
            pairs = [("KA", "Kaski"), ("LA", "Lalitpur"), ("MO", "Morang")]
            field[NameObject("/Opt")] = ArrayObject([ArrayObject(map(TextStringObject, pair)) for pair in pairs])
            field[NameObject("/V")] = TextStringObject("KA")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


FILES = {
    "text": awkward.text_pdf(5),
    "other": awkward.text_pdf(2, "OTHER"),
    "form": awkward.form_pdf(value="FORM-SECRET", pages=2),
    "calculated": awkward.calculated_form_pdf(),
    "fields": every_field(),
    "turned-fields": turned_fields(),
    "nepali": awkward.nepali_pdf(),
    "rotated90": awkward.rotated_pdf(90),
    "shifted270": awkward.shifted_pdf(270),
    "encrypted": awkward.encrypted_pdf(),
    "encrypted-rc4": awkward.encrypted_pdf(algorithm="RC4-128"),
    "owner-only": owner_only(),
    "scan": awkward.scanned_pdf(),
    "loaded": loaded(),
    "damaged": b"%PDF-1.7\nthis is not a document",
}

if __name__ == "__main__":
    folder = Path(__file__).parent / "assets"
    for name, data in FILES.items():
        (folder / f"{name}.pdf").write_bytes(data)
        print(name, len(data))

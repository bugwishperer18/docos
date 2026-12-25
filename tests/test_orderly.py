"""Orderly must keep every document intact and label every page where the reader can see it."""

import contextlib
import io
import re
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from unittest import TestCase, main
from unittest.mock import patch

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    RectangleObject,
    TextStringObject,
)
from reportlab.pdfgen import canvas as rl_canvas

import awkward_pdfs as pdfs
import orderly_bundle
import test_document_safety
from test_app import docos
from test_document_safety import dark_pixels, raw_objects, read

NEPALI = "अनुसूची क - नेपाली कागजात"
LONG = "Agreement between the first party and the second party about everything " * 5
INVALID = b"could not be read as a valid PDF"


def rendered(data, page=0, scale=2):
    document = pdfium.PdfDocument(data)
    document.init_forms()
    return document[page].render(scale=scale).to_pil().convert("RGB")


def ink_box(image):
    """Left, top, right and bottom of everything that is not white."""
    return image.convert("L").point(lambda value: 255 if value < 200 else 0).getbbox()


def blank_pdf(width=612, height=792, pages=1, rotate=0, origin=(0, 0), crop=None):
    writer = PdfWriter()
    left, bottom = origin
    for _ in range(pages):
        page = writer.add_blank_page(width, height)
        page.mediabox = RectangleObject((left, bottom, left + width, bottom + height))
        page.cropbox = RectangleObject(crop or tuple(page.mediabox))
        page.rotate(rotate)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def dark_pdf(pages=1):
    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=pdfs.PAGE_SIZE)
    for _ in range(pages):
        canvas.rect(0, 0, *pdfs.PAGE_SIZE, stroke=0, fill=1)
        canvas.showPage()
    canvas.save()
    return output.getvalue()


def named_link_pdf(target, link_name="place", pages=3):
    """Page 1 links by name, in both ways PDF allows, to page number ``target``."""

    def change(writer):
        writer.add_named_destination(link_name, target - 1)
        rect = RectangleObject((72, 500, 200, 520))
        kind = {NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Link")}
        name = TextStringObject(link_name)
        action = DictionaryObject({NameObject("/S"): NameObject("/GoTo"), NameObject("/D"): name})
        for extra in ({NameObject("/Dest"): name}, {NameObject("/A"): action}):
            link = DictionaryObject({**kind, NameObject("/Rect"): rect, **extra})
            page = writer.pages[0]
            page.setdefault(NameObject("/Annots"), ArrayObject()).append(writer._add_object(link))
        bookmark = writer.add_outline_item(title="By name", page_number=0).get_object()
        bookmark.pop("/A", None)
        bookmark[NameObject("/Dest")] = name

    return pdfs._rewrite(blank_pdf(pages=pages), change)


def link_targets(reader, page_index):
    numbers = {page.indirect_reference.idnum: index for index, page in enumerate(reader.pages)}
    targets = []
    for annotation in reader.pages[page_index].get("/Annots", ()):
        annotation = annotation.get_object()
        if annotation.get("/Subtype") == "/Link":
            place = annotation.get("/Dest") or annotation["/A"]["/D"]
            targets.append(numbers[place[0].idnum])
    return targets


def outline(reader, items=None):
    """Bookmarks as (title, page index, children)."""
    result = []
    for item in reader.outline if items is None else items:
        if isinstance(item, list):
            result[-1] = (*result[-1][:2], outline(reader, item))
        else:
            result.append((item.title, reader.get_destination_page_number(item), []))
    return result


def contents_rows(reader, pages):
    """Read (header, page number) rows from the first ``pages`` pages."""
    text = "\n".join(reader.pages[index].extract_text() for index in range(pages))
    return re.findall(r"(Doc \d+)\s+(\d+)\b", text)


class OrderlyTestCase(TestCase):
    setUp = test_document_safety.DocumentSafetyTests.setUp
    post = test_document_safety.DocumentSafetyTests.post

    def build(self, files, status=200, order=None, headers=(), **form):
        """Send files, in the listed order unless ``order`` is given."""
        form["order[]"] = [name for name, _ in files] if order is None else order
        form["header[]"] = list(headers)
        return self.post("/orderly/build", files, status=status, **form)

    def bundle(self, *sources, headers=(), **form):
        files = [(f"file {number}.pdf", data) for number, data in enumerate(sources, start=1)]
        return self.build(files, headers=headers, **form).data


class OrderTests(OrderlyTestCase):
    def words(self, response):
        return [re.search(r"[A-Z]{3,}\d", page.extract_text()).group() for page in read(response).pages]

    def test_order_unlisted_and_unknown_names(self):
        files = [(f"{name}.pdf", pdfs.text_pdf(2, name)) for name in ("ONE", "TWO", "THREE", "FOUR")]
        response = self.build(files, order=["THREE.pdf", "missing.pdf", "ONE.pdf"], headers=["Third", "Nobody", "First"])
        self.assertEqual(self.words(response), ["THREE1", "THREE2", "ONE1", "ONE2", "TWO1", "TWO2", "FOUR1", "FOUR2"])
        text = "".join(page.extract_text() for page in read(response).pages)
        self.assertNotIn("Nobody", text)
        self.assertIn("First (Page 2 of 2)", text)

    def test_same_names_keep_their_own_headers(self):
        files = [("scan.pdf", pdfs.text_pdf(1, "FIRST")), ("a.pdf", pdfs.text_pdf(1, "MID")), ("scan.pdf", pdfs.text_pdf(1, "LAST"))]
        response = self.build(files, order=["scan.pdf", "scan.pdf", "a.pdf"], headers=["Alpha", "Beta", "Gamma"])
        self.assertEqual(self.words(response), ["FIRST1", "LAST1", "MID1"])
        for page, header in zip(read(response).pages, ("Alpha", "Beta", "Gamma"), strict=True):
            self.assertIn(header, page.extract_text())

    def test_nepali_and_spaced_names(self):
        files = [("मेरो कागज.pdf", pdfs.text_pdf(1, "NEPALI")), ("two words.pdf", pdfs.text_pdf(1, "SPACED"))]
        response = self.build(files, order=["two words.pdf", "मेरो कागज.pdf"], headers=["", "Named"])
        self.assertEqual(self.words(response), ["SPACED1", "NEPALI1"])
        self.assertIn("Annexure A - Two Words", read(response).pages[0].extract_text())
        self.assertIn("Named", read(response).pages[1].extract_text())

    def test_default_headers_use_numbers_after_z(self):
        reader = PdfReader(BytesIO(self.bundle(*[blank_pdf()] * 27)))
        self.assertIn("Annexure Z - File 26", reader.pages[25].extract_text())
        self.assertIn("Annexure 27 - File 27", reader.pages[26].extract_text())

    def test_output_names(self):
        for given, expected in (("", "orderly-bundle.pdf"), ("../../a b", "a b.pdf"), ("कागज.pdf", "%E0%A4%95")):
            with self.subTest(given):
                response = self.build([("a.pdf", blank_pdf())], output_filename=given)
                self.assertIn(expected, response.headers["Content-Disposition"])
                self.assertIn("attachment", response.headers["Content-Disposition"])


class HeaderTests(OrderlyTestCase):
    def test_counts_restart_and_single_pages_have_none(self):
        reader = PdfReader(BytesIO(self.bundle(blank_pdf(pages=2), blank_pdf(), headers=["Alpha", "Beta"])))
        texts = [page.extract_text().strip() for page in reader.pages]
        self.assertEqual(texts, ["Alpha (Page 1 of 2)", "Alpha (Page 2 of 2)", "Beta"])

    def test_header_looks_the_same_on_rotated_and_shifted_pages(self):
        expected = rendered(self.bundle(blank_pdf(), headers=["Alpha"]))
        self.assertGreater(ink_box(expected)[0], 1100)
        self.assertLess(ink_box(expected)[3], 60)
        for degrees in (0, 90, 180, 270):
            # Swap the sides so that every rotated page is displayed at the same size.
            size = (612, 792) if degrees % 180 == 0 else (792, 612)
            crop = (150, 260, 150 + size[0], 260 + size[1])
            sources = {
                "rotated": blank_pdf(*size, rotate=degrees),
                "shifted": blank_pdf(*size, rotate=degrees, origin=(100, 200)),
                "cropped": blank_pdf(1000, 1100, rotate=degrees, crop=crop),
            }
            for name, source in sources.items():
                with self.subTest(name, degrees=degrees):
                    actual = rendered(self.bundle(source, headers=["Alpha"]))
                    self.assertEqual(actual.size, expected.size)
                    for found, wanted in zip(ink_box(actual), ink_box(expected), strict=True):
                        self.assertAlmostEqual(found, wanted, delta=1)
                    # The letters must match too, or an upside-down header could pass.
                    box = ink_box(expected)
                    pairs = zip(actual.crop(box).convert("L").tobytes(), expected.crop(box).convert("L").tobytes())
                    differing = sum(abs(a - b) > 128 for a, b in pairs)
                    self.assertLess(differing, 20)

    def test_nepali_header_is_drawn_with_letters(self):
        image = rendered(self.bundle(blank_pdf(pages=2), headers=[NEPALI]))
        left, top, right, bottom = ink_box(image)
        self.assertGreater(right - left, 200)
        self.assertLess(bottom, 60)
        # Black boxes would fill most of the area. Letters leave most of it white.
        area = image.crop((left, top, right, bottom)).convert("L")
        self.assertLess(sum(area.histogram()[:128]) / (area.width * area.height), 0.35)

    def test_nepali_shapes_are_stored_once(self):
        size = {pages: len(self.bundle(blank_pdf(pages=pages), headers=[NEPALI])) for pages in (10, 110)}
        self.assertLess(size[110] - size[10], 100 * 1500)

    def test_long_headers_stay_inside_and_keep_the_count(self):
        for header in (LONG, NEPALI * 12, "W" * 3000):
            for width in (612, 200):
                with self.subTest(header[:5], width=width):
                    data = self.bundle(blank_pdf(width, 400, pages=2), headers=[header])
                    left, _, right, _ = ink_box(rendered(data))
                    self.assertGreater(left, 8)
                    self.assertLess(right, 2 * width - 8)
                    self.assertIn("(Page 2 of 2)", PdfReader(BytesIO(data)).pages[1].extract_text())

    def test_shortening_never_splits_a_joined_letter(self):
        text = "क्षेत्रीय श्रीमती"
        for room in range(5, 80, 3):
            short = orderly_bundle._shortened(text, room, 10)
            kept = short.removesuffix(orderly_bundle.ELLIPSIS)
            self.assertNotEqual(kept[-1:], orderly_bundle.VIRAMA)
            rest = text[len(kept) :].lstrip()
            self.assertFalse(rest and "\u093e" <= rest[0] <= "\u094d", short)

    def test_tiny_pages(self):
        for size in ((3, 3), (20, 20), (20, 700), (700, 8)):
            with self.subTest(size):
                data = self.bundle(blank_pdf(*size, pages=12), headers=["Alpha"], font_size="16")
                reader = PdfReader(BytesIO(data))
                self.assertIn("(Page 12 of 12)", reader.pages[11].extract_text())
                left, top, right, bottom = ink_box(rendered(data, scale=8))
                self.assertGreater(left, 0)
                self.assertLess(right, size[0] * 8)
                self.assertLess(bottom, size[1] * 8)

    def test_header_is_readable_on_a_dark_page(self):
        image = rendered(self.bundle(dark_pdf(), headers=["Alpha"])).convert("L")
        light = image.point(lambda value: 255 if value > 128 else 0)
        left, top, right, bottom = light.getbbox()
        self.assertGreater(left, image.width * 0.9)
        self.assertLess(bottom, image.height * 0.05)
        inside = image.crop((left, top, right, bottom))
        self.assertGreater(sum(inside.histogram()[:128]), 100)
        self.assertGreater(sum(inside.histogram()[200:]), sum(inside.histogram()[:128]))

    def test_header_size(self):
        def height(**form):
            left, top, right, bottom = ink_box(rendered(self.bundle(blank_pdf(), headers=["H"], **form), scale=8))
            return bottom - top

        heights = {size: height(font_size=size) for size in ("", "1", "6", "9", "16", "400")}
        self.assertEqual(heights[""], heights["9"])
        self.assertEqual(heights[""], height())
        self.assertEqual(heights["1"], heights["6"])
        self.assertEqual(heights["400"], heights["16"])
        self.assertLess(heights["6"], heights["9"])
        self.assertLess(heights["9"], heights["16"])
        response = self.build([("a.pdf", blank_pdf())], status=400, font_size="large")
        self.assertIn(b"Enter a valid value for font size.", response.data)

    def test_characters_without_shapes_get_a_clear_message(self):
        files = [("a.pdf", blank_pdf()), ("b.pdf", blank_pdf())]
        response = self.build(files, status=400, headers=["Fine", "报告"])
        self.assertIn("header of document 2 has characters that DocOS cannot draw: 报 告".encode(), response.data)

    def test_line_breaks_and_control_characters_are_dropped(self):
        reader = PdfReader(BytesIO(self.bundle(blank_pdf(), headers=["Two\r\n lines\x07"])))
        self.assertEqual(reader.pages[0].extract_text().strip(), "Two lines")


class ContentsTests(OrderlyTestCase):
    def test_only_when_requested(self):
        source = pdfs.text_pdf(1)
        self.assertNotIn("Table of Contents", read(self.build([("a.pdf", source)])).pages[0].extract_text())
        page = read(self.build([("a.pdf", source)], toc="on", headers=["Alpha"])).pages[0]
        text = page.extract_text()
        self.assertEqual(text.split("\n")[0].strip(), "Table of Contents")
        self.assertNotIn("Page 1", text)
        self.assertAlmostEqual(float(page.mediabox.width), 595.28, places=1)
        self.assertAlmostEqual(float(page.mediabox.height), 841.89, places=1)

    def test_page_numbers_match_the_pages(self):
        first_page = {}
        for count in (1, 3, 31, 32, 33, 34, 80):
            with self.subTest(count):
                sources = [blank_pdf(pages=1 + number % 3) for number in range(count)]
                reader = PdfReader(
                    BytesIO(self.bundle(*sources, headers=[f"Doc {number}" for number in range(count)], toc="on"))
                )
                contents_pages = len(reader.pages) - sum(1 + number % 3 for number in range(count))
                first_page[count] = contents_pages + 1
                rows = contents_rows(reader, contents_pages)
                self.assertEqual([title for title, _ in rows], [f"Doc {number}" for number in range(count)])
                for title, page in rows:
                    text = reader.pages[int(page) - 1].extract_text().strip()
                    self.assertRegex(text, rf"^{title}( \(Page 1 of \d\))?$")
        self.assertEqual(first_page[1], 2)
        self.assertGreater(first_page[80], 3)

    def test_long_and_nepali_lines_keep_clear_of_the_number(self):
        for header in (LONG, NEPALI * 12):
            with self.subTest(header[:5]):
                image = rendered(self.bundle(blank_pdf(), headers=[header], toc="on")).convert("L")
                ink = image.point(lambda value: 255 if value < 160 else 0)
                left, top, right, bottom = ink.getbbox()
                self.assertGreater(left, 80)
                self.assertLess(right, image.width - 80)
                # Look left of the one-digit page number for a clear gap.
                line = ink.crop((0, bottom - 34, image.width, bottom))
                columns = [bool(line.crop((x, 0, x + 1, line.height)).getbbox()) for x in range(right)]
                end_of_number = max(x for x, dark in enumerate(columns) if dark)
                gap = columns[end_of_number - 40 : end_of_number - 12]
                self.assertFalse(any(gap))

    def test_nepali_line_is_drawn_with_letters(self):
        image = rendered(self.bundle(blank_pdf(), headers=[NEPALI], toc="on")).convert("L")
        row = image.crop((100, 230, 500, 400))
        box = ink_box(row)
        self.assertGreater(box[2] - box[0], 200)
        area = row.crop(box)
        self.assertLess(sum(area.histogram()[:128]) / (area.width * area.height), 0.35)


class DocumentContentTests(OrderlyTestCase):
    def test_page_size_rotation_and_text_are_kept(self):
        reader = PdfReader(BytesIO(self.bundle(pdfs.rotated_pdf(90), pdfs.shifted_pdf(180), pdfs.scanned_pdf())))
        self.assertEqual([page.rotation for page in reader.pages], [90, 180, 0])
        self.assertEqual([float(value) for value in reader.pages[1].mediabox], [100, 200, 712, 992])
        self.assertIn("PAGE1", reader.pages[0].extract_text())
        self.assertEqual(len(reader.pages[2].images), 1)

    def test_other_annotations_are_kept(self):
        def add_note(writer):
            note = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Annot"),
                    NameObject("/Subtype"): NameObject("/Text"),
                    NameObject("/Rect"): ArrayObject(FloatObject(value) for value in (50, 50, 70, 70)),
                    NameObject("/Contents"): TextStringObject("Check this"),
                }
            )
            writer.pages[0][NameObject("/Annots")] = ArrayObject([writer._add_object(note)])

        reader = PdfReader(BytesIO(self.bundle(pdfs._rewrite(blank_pdf(), add_note))))
        self.assertEqual([item.get_object()["/Contents"] for item in reader.pages[0]["/Annots"]], ["Check this"])

    def test_links_with_the_same_names_stay_in_their_document(self):
        data = self.bundle(named_link_pdf(2), named_link_pdf(3), pdfs.text_pdf(2), pdfs.text_pdf(2), toc="on")
        reader = PdfReader(BytesIO(data))
        self.assertEqual(link_targets(reader, 1), [2, 2])
        self.assertEqual(link_targets(reader, 4), [6, 6])
        # These use the older way to store names.
        self.assertEqual(link_targets(reader, 8), [7])
        self.assertEqual(link_targets(reader, 10), [9])

    def test_links_by_page_reference(self):
        def add_link(writer):
            link = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Annot"),
                    NameObject("/Subtype"): NameObject("/Link"),
                    NameObject("/Rect"): RectangleObject((10, 10, 20, 20)),
                    NameObject("/Dest"): ArrayObject([writer.pages[1].indirect_reference, NameObject("/Fit")]),
                }
            )
            writer.pages[0][NameObject("/Annots")] = ArrayObject([writer._add_object(link)])

        source = pdfs._rewrite(blank_pdf(pages=2), add_link)
        reader = PdfReader(BytesIO(self.bundle(source, source)))
        self.assertEqual(link_targets(reader, 2), [3])

    def test_bookmarks_are_nested_under_the_header(self):
        def add_bookmarks(writer):
            chapter = writer.add_outline_item(title=pdfs.NEPALI_TITLE, page_number=0)
            section = writer.add_outline_item(title="Section", page_number=1, parent=chapter)
            writer.add_outline_item(title="Detail", page_number=2, parent=section)
            writer.add_outline_item(title="Last", page_number=2)

        nested = pdfs._rewrite(blank_pdf(pages=3), add_bookmarks)
        data = self.bundle(nested, blank_pdf(), named_link_pdf(2), named_link_pdf(3), headers=[NEPALI, "B", "C", "D"], toc="on")
        self.assertEqual(
            outline(PdfReader(BytesIO(data))),
            [
                (NEPALI, 1, [(pdfs.NEPALI_TITLE, 1, [("Section", 2, [("Detail", 3, [])])]), ("Last", 3, [])]),
                ("B", 4, []),
                ("C", 5, [("By name", 6, [])]),
                ("D", 8, [("By name", 10, [])]),
            ],
        )

    def test_fields_stay_fillable_visible_and_separate(self):
        def filled(value):
            def change(writer):
                writer.update_page_form_field_values(writer.pages[0], {"full_name": value})

            return pdfs._rewrite(pdfs.form_pdf(), change)

        data = self.bundle(filled("Sita"), filled("Ram"), toc="on")
        reader = PdfReader(BytesIO(data))
        values = {name: field["/V"] for name, field in reader.get_fields().items()}
        self.assertEqual(values, {"full_name": "Sita", "full_name_2": "Ram"})
        box = (72, 160, 372, 194)
        for page in (1, 2):
            self.assertGreater(dark_pixels(data, box, page), 20)

        writer = PdfWriter(clone_from=reader)
        writer.update_page_form_field_values(writer.pages[2], {"full_name_2": "Changed"})
        self.assertEqual(writer.get_fields()["full_name_2"]["/V"], "Changed")
        self.assertEqual(writer.get_fields()["full_name"]["/V"], "Sita")

    def test_form_fonts_and_text_settings_survive(self):
        def change(writer):
            form = writer.root_object["/AcroForm"]
            fonts = form["/DR"]["/Font"]
            fonts[NameObject("/Special")] = next(iter(fonts.values()))
            form[NameObject("/DA")] = TextStringObject("/Special 11 Tf 0 g")
            for field in form["/Fields"]:
                field.get_object().pop("/DA", None)

        data = self.bundle(pdfs.form_pdf("one"), pdfs._rewrite(pdfs.form_pdf("two"), change))
        form = PdfReader(BytesIO(data)).root_object["/AcroForm"]
        self.assertIn("/Special", form["/DR"]["/Font"])
        self.assertEqual(form["/Fields"][1].get_object()["/DA"], "/Special 11 Tf 0 g")

    def test_source_properties_are_left_out(self):
        data = self.bundle(pdfs.text_pdf(1), pdfs.nepali_pdf())
        self.assertNotIn("/Author", PdfReader(BytesIO(data)).metadata or {})
        self.assertNotIn("/Title", PdfReader(BytesIO(data)).metadata or {})
        self.assertNotIn("Private title", raw_objects(data))


class InputTests(OrderlyTestCase):
    def test_passwords(self):
        files = [("plain.pdf", pdfs.text_pdf(1)), ("locked.pdf", pdfs.encrypted_pdf("open-sesame", source=pdfs.form_pdf("Sita")))]
        reader = read(self.build(files, password="open-sesame"))
        self.assertFalse(reader.is_encrypted)
        self.assertEqual(reader.get_fields()["full_name"]["/V"], "Sita")
        for password in ("", "wrong"):
            with self.subTest(password):
                response = self.build(files, status=400, password=password)
                joined = self.post("/join/build", files, status=400, password=password)
                message = re.search(rb"locked\.pdf: [^<]+", response.data).group()
                self.assertIn(message, joined.data)

    def test_page_limit_applies_to_each_file(self):
        with patch.object(docos, "MAX_PDF_PAGES", 3):
            self.assertEqual(len(PdfReader(BytesIO(self.bundle(*[blank_pdf(pages=3)] * 2))).pages), 6)
            files = [("small.pdf", blank_pdf()), ("big.pdf", blank_pdf(pages=4))]
            response = self.build(files, status=400)
        self.assertIn(b"big.pdf: DocOS supports up to 3 pages per PDF", response.data)

    def test_two_300_page_files(self):
        data = self.bundle(pdfs.text_pdf(300, "LEFT"), pdfs.text_pdf(300, "RIGHT"), headers=["Alpha", NEPALI], toc="on")
        reader = PdfReader(BytesIO(data))
        self.assertEqual(len(reader.pages), 601)
        self.assertIn("RIGHT300", reader.pages[600].extract_text())
        self.assertIn("(Page 300 of 300)", reader.pages[600].extract_text())

    def test_unusable_uploads(self):
        whole = pdfs.text_pdf(3)
        cases = {
            "empty": (("a.pdf", b""), INVALID),
            "text": (("a.pdf", b"plain words"), INVALID),
            "only a start": (("a.pdf", b"%PDF-1.7\n"), INVALID),
            "cut short": (("a.pdf", whole[: len(whole) // 3]), INVALID),
            "garbage": (("a.pdf", b"%PDF-1.7\n" + bytes(range(256)) * 20), INVALID),
            "no pages": (("a.pdf", blank_pdf().replace(b"/Count 1", b"/Count 0").replace(b"/Kids [", b"/Nope [")), INVALID),
            "wrong name": (("a.txt", whole), b"a.txt is not a PDF"),
        }
        for name, (upload, message) in cases.items():
            with self.subTest(name):
                response = self.build([("fine.pdf", whole), upload], status=400)
                self.assertIn(message, response.data)
                self.assertIn(b"Orderly", response.data)
        response = self.client.post("/orderly/build", data={}, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Upload at least one PDF.", response.data)

    def test_failures_while_copying_get_a_readable_message(self):
        with patch.object(orderly_bundle, "append_pdf_pages", side_effect=KeyError("/Secret")):
            response = self.build([("a.pdf", blank_pdf())], status=400)
        self.assertIn(INVALID, response.data)
        self.assertNotIn(b"Secret", response.data)

    def test_builds_at_the_same_time_do_not_mix(self):
        def build(label):
            source = pdfs.text_pdf(5, label)
            items = [
                orderly_bundle.BundleItem(PdfReader(BytesIO(source)), f"{label} {NEPALI if number % 2 else ''}")
                for number in range(4)
            ]
            return orderly_bundle.combine_documents(items, contents=True).getvalue()

        labels = [f"BUILD{letter}" for letter in "ABCDEF"]
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(build, labels))
        for label, data in zip(labels, results, strict=True):
            text = "".join(page.extract_text() for page in PdfReader(BytesIO(data)).pages)
            self.assertEqual(set(re.findall(r"BUILD[A-F]", text)), {label})

    def test_nothing_is_printed_or_logged(self):
        # The wrong offset makes the PDF library report a repair.
        damaged = re.sub(rb"startxref\s+\d+", b"startxref\n7", pdfs.text_pdf(1))
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.build([("Secret name.pdf", damaged)], headers=["Secret header"], toc="on")
            self.build([("Secret name.pdf", b"%PDF-1.7 broken")], status=400, headers=["Secret header"])
        self.assertEqual(output.getvalue(), "")


if __name__ == "__main__":
    main()

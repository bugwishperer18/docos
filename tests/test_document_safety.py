"""Tools must not lose, hide or misplace what is inside a document."""

import json
import zipfile
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter

import awkward_pdfs as pdfs
from test_app import docos

PASSWORD = "open-sesame"
BOX = json.dumps([{"page": 1, "x": 1, "y": 95, "width": 2, "height": 2}])


def read(response):
    return PdfReader(BytesIO(response.data))


def bookmarks(reader):
    return [item.title for item in reader.outline if not isinstance(item, list)]


def texts(reader):
    return [page.extract_text().split()[0] for page in reader.pages]


def dark_pixels(data, box, page=0):
    """Count dark pixels inside ``box`` (left, top, right, bottom) of the page as displayed."""
    document = pdfium.PdfDocument(data)
    document.init_forms()
    image = document[page].render(scale=1).to_pil().convert("L").crop(box)
    return sum(image.histogram()[:128])


def raw_objects(data):
    """Everything stored in a file, including objects no page refers to."""
    reader = PdfReader(BytesIO(data))
    found = []
    for generation in reader.xref.values():
        for number in generation:
            found.append(reader.get_object(number))
    for number in reader.xref_objStm:
        found.append(reader.get_object(number))
    return "\n".join(
        str(item) + (item.get_data().decode("latin-1") if hasattr(item, "get_data") else "") for item in found
    )


class DocumentSafetyTests(TestCase):
    def setUp(self):
        docos.app.config.update(TESTING=True)
        limit = patch.object(docos, "RATE_LIMIT_REQUESTS", 100_000)
        limit.start()
        self.addCleanup(limit.stop)
        self.client = docos.app.test_client()

    def post(self, path, source, status=200, name="sample.pdf", **form):
        if isinstance(source, list):
            form["pdfs"] = [(BytesIO(data), filename) for filename, data in source]
        else:
            form["pdf"] = (BytesIO(source), name)
        response = self.client.post(path, data=form, content_type="multipart/form-data")
        self.assertEqual(response.status_code, status, path)
        return response

    def pro_token(self):
        key = docos._create_license(email="safety@example.com")
        return docos._verify_license_key(key, "safety@example.com")["token"]

    # Files that share a name

    def test_orderly_keeps_both_files_that_share_a_name(self):
        files = [("scan.pdf", pdfs.text_pdf(1, "FIRST")), ("scan.pdf", pdfs.text_pdf(1, "SECOND"))]
        response = self.post(
            "/orderly/build", files, **{"order[]": ["scan.pdf", "scan.pdf"], "header[]": ["Alpha", "Beta"]}
        )
        first, second = (page.extract_text() for page in read(response).pages)
        self.assertIn("FIRST1", first)
        self.assertIn("Alpha", first)
        self.assertIn("SECOND1", second)
        self.assertIn("Beta", second)

    def test_orderly_matches_names_with_spaces_and_drops_nothing(self):
        files = [
            ("my scan.pdf", pdfs.text_pdf(1, "SPACED")),
            ("plain.pdf", pdfs.text_pdf(1, "PLAIN")),
            ("extra.pdf", pdfs.text_pdf(1, "EXTRA")),
        ]
        response = self.post(
            "/orderly/build", files, **{"order[]": ["plain.pdf", "my scan.pdf"], "header[]": ["Alpha", "Beta"]}
        )
        pages = [page.extract_text() for page in read(response).pages]
        self.assertEqual(len(pages), 3)
        for text, word, header in zip(pages, ("PLAIN1", "SPACED1", "EXTRA1"), ("Alpha", "Beta", "Extra"), strict=True):
            self.assertIn(word, text)
            self.assertIn(header, text)

    def test_batch_gives_files_that_share_a_name_separate_entries(self):
        files = [
            ("scan.pdf", pdfs.text_pdf(1, "FIRST")),
            ("SCAN.pdf", pdfs.text_pdf(1, "SECOND")),
            ("scan-2.pdf", pdfs.text_pdf(1, "THIRD")),
        ]
        response = self.post("/batch/organize", files, entitlement_token=self.pro_token())
        with zipfile.ZipFile(BytesIO(response.data)) as archive:
            names = [name for name in archive.namelist() if name.endswith(".pdf")]
            words = {texts(PdfReader(BytesIO(archive.read(name))))[0] for name in names}
        self.assertEqual(len({name.lower() for name in names}), 3)
        self.assertEqual(words, {"FIRST1", "SECOND1", "THIRD1"})

    def test_watch_folder_names_stay_unique(self):
        with TemporaryDirectory() as folder:
            Path(folder, "a b.pdf").write_bytes(pdfs.text_pdf(1))
            Path(folder, "a_b.pdf").write_bytes(pdfs.text_pdf(1))
            _source, items = docos._watch_pdf_items(folder)
        self.assertEqual(len({name for name, _data in items}), 2)

    def test_split_gives_repeated_ranges_separate_entries(self):
        response = self.post("/split/build", pdfs.text_pdf(), ranges="1, 1-2, 1")
        with zipfile.ZipFile(BytesIO(response.data)) as archive:
            names = archive.namelist()
        self.assertEqual(names, ["split-1.pdf", "split-1-2.pdf", "split-1-copy-2.pdf"])

    def test_nepali_filename_is_accepted(self):
        self.post("/rotate/build", pdfs.text_pdf(1), name="नेपाल.pdf")
        self.post("/join/build", [("नेपाल.pdf", pdfs.text_pdf(1)), ("कागज.pdf", pdfs.text_pdf(1))])

    # Forms, bookmarks and links

    PAGE_TOOLS = {
        "/rotate/build": {},
        "/organize/build": {},
        "/crop/build": {"margin": "10"},
        "/metadata/build": {"title": "New"},
        "/clean/build": {},
        "/lock/build": {"password": "long-enough", "confirm_password": "long-enough"},
    }

    def tool_outputs(self, source):
        for path, form in self.PAGE_TOOLS.items():
            reader = read(self.post(path, source, **form))
            if reader.is_encrypted:
                reader.decrypt("long-enough")
            yield path, reader
        yield "/join/build", read(self.post("/join/build", [("a.pdf", source)]))
        locked = pdfs.encrypted_pdf(PASSWORD, source=source)
        yield "/unlock/build", read(self.post("/unlock/build", locked, password=PASSWORD))
        archive = zipfile.ZipFile(BytesIO(self.post("/split/build", source, ranges="1-3").data))
        yield "/split/build", PdfReader(BytesIO(archive.read(archive.namelist()[0])))

    def test_tools_keep_form_fields_and_values(self):
        for path, reader in self.tool_outputs(pdfs.form_pdf("Kept value", pages=3)):
            with self.subTest(path):
                fields = reader.get_fields() or {}
                self.assertEqual(set(fields), {"full_name", "full_name_2", "full_name_3"})
                self.assertEqual(fields["full_name"]["/V"], "Kept value")

    def test_tools_keep_bookmarks_and_links(self):
        for path, reader in self.tool_outputs(pdfs.text_pdf()):
            with self.subTest(path):
                self.assertEqual(bookmarks(reader), ["PAGE 1", "PAGE 2", "PAGE 3"])
                self.assertEqual([len(page.get("/Annots", [])) for page in reader.pages], [1, 1, 1])
                self.assertEqual(reader.get_destination_page_number(reader.outline[2]), 2)

    def test_tools_keep_nepali_text(self):
        source = pdfs.nepali_pdf()
        for path in ("/rotate/build", "/organize/build", "/crop/build"):
            with self.subTest(path):
                reader = read(self.post(path, source, margin="10"))
                self.assertEqual(bookmarks(reader), [pdfs.NEPALI_TITLE])
                self.assertEqual(reader.metadata.title, pdfs.NEPALI_TITLE)
                self.assertEqual(reader.get_fields()["full_name"]["/V"], pdfs.NEPALI_TITLE)

    def test_join_keeps_values_of_fields_that_share_a_name(self):
        files = [("a.pdf", pdfs.form_pdf("Asha")), ("b.pdf", pdfs.form_pdf("Bikash"))]
        fields = read(self.post("/join/build", files)).get_fields()
        self.assertEqual({name: field["/V"] for name, field in fields.items()}, {"full_name": "Asha", "full_name_2": "Bikash"})

    def test_organize_repeats_a_page_with_its_form_field(self):
        response = self.post("/organize/build", pdfs.form_pdf("Twice", pages=2), page_order="1,1,2")
        reader = read(response)
        self.assertEqual([len(page["/Annots"]) for page in reader.pages], [1, 1, 1])
        for page in (0, 1, 2):
            self.assertGreater(dark_pixels(response.data, (72, 160, 372, 192), page), 20)

    def test_removed_pages_leave_no_content_behind(self):
        cases = {
            "text": (pdfs.text_pdf(2), "PAGE2", "PAGE1"),
            "calculated form": (pdfs.calculated_form_pdf(), "full_name_2", "full_name"),
        }
        for name, (source, removed, kept) in cases.items():
            with self.subTest(name):
                stored = raw_objects(self.post("/organize/build", source, remove_pages="2").data)
                self.assertNotIn(removed, stored)
                self.assertIn(kept, stored)

    def test_filled_values_stay_visible_when_pages_become_images(self):
        source = pdfs.form_pdf("MMMMMMMM")
        box = (72, 160, 372, 192)
        self.assertGreater(dark_pixels(source, box), 50)
        cases = {
            "/flatten/build": {},
            "/redact/build": {"redactions": BOX},
            "/crop/build": {"margin": "1", "crop_mode": "permanent"},
        }
        for path, form in cases.items():
            with self.subTest(path):
                self.assertGreater(dark_pixels(self.post(path, source, **form).data, box), 50)
        with self.subTest("compress"):
            self.assertGreater(dark_pixels(docos._rasterized_pdf_bytes(source, 1.6, 72), box), 50)

    # Hidden data

    def test_clean_removes_hidden_document_data(self):
        writer = PdfWriter(clone_from=PdfReader(BytesIO(pdfs.text_pdf(1))))
        writer.add_attachment("hidden.txt", b"HIDDENATTACHMENT")
        writer.xmp_metadata = b'<x:xmpmeta xmlns:x="adobe:ns:meta/">HIDDENXMP</x:xmpmeta>'
        source = BytesIO()
        writer.write(source)
        self.assertIn("HIDDENATTACHMENT", raw_objects(source.getvalue()))
        stored = raw_objects(self.post("/clean/build", source.getvalue()).data)
        for hidden in ("HIDDENATTACHMENT", "hidden.txt", "HIDDENXMP", "Private title"):
            self.assertNotIn(hidden, stored)

    def test_clean_removes_annotations_and_their_fields(self):
        response = self.post("/clean/build", pdfs.form_pdf("Private"), remove_annotations="on")
        self.assertFalse(read(response).get_fields())
        self.assertNotIn("Private", raw_objects(response.data))

    def test_metadata_edit_leaves_no_old_title(self):
        response = self.post("/metadata/build", pdfs.text_pdf(1), title="New", clear_empty="on")
        self.assertEqual(read(response).metadata.title, "New")
        self.assertNotIn("Private title", raw_objects(response.data))

    def test_crop_hides_by_default_and_can_remove_permanently(self):
        hidden = self.post("/crop/build", pdfs.text_pdf(1), margin="150")
        self.assertIn("PAGE1", read(hidden).pages[0].extract_text())
        removed = self.post("/crop/build", pdfs.text_pdf(1), margin="150", crop_mode="permanent")
        page = read(removed).pages[0]
        self.assertNotIn("PAGE1", raw_objects(removed.data))
        self.assertAlmostEqual(float(page.mediabox.width), 312, places=0)
        self.assertAlmostEqual(float(page.mediabox.height), 492, places=0)

    # Rotated and shifted pages

    def test_overlays_follow_the_visible_page(self):
        sources = {f"rotated {angle}": pdfs.rotated_pdf(angle) for angle in (0, 90, 180, 270)}
        sources |= {f"shifted {angle}": pdfs.shifted_pdf(angle) for angle in (0, 90)}
        tools = {
            "/number/build": {"placement": "bottom-left", "margin": "20", "font_size": "20"},
            "/stamp/build": {"placement": "bottom-left", "margin": "20", "font_size": "20", "opacity": "1", "stamp_text": "Page 1"},
        }
        for name, source in sources.items():
            width, height = pdfium.PdfDocument(source)[0].get_size()
            corner = (0, int(height) - 50, 120, int(height))
            self.assertEqual(dark_pixels(source, corner), 0)
            for path, form in tools.items():
                with self.subTest(name, tool=path):
                    self.assertGreater(dark_pixels(self.post(path, source, **form).data, corner), 50)

    def test_crop_margins_follow_the_visible_page(self):
        for angle in (90, 180, 270):
            for build in (pdfs.rotated_pdf, pdfs.shifted_pdf):
                with self.subTest(build.__name__, angle=angle):
                    source = build(angle)
                    before = pdfium.PdfDocument(source)[0].render(scale=1).to_pil().convert("RGB")
                    data = self.post("/crop/build", source, margin="0", left_margin="100", top_margin="30").data
                    after = pdfium.PdfDocument(data)[0].render(scale=1).to_pil().convert("RGB")
                    self.assertEqual(after.tobytes(), before.crop((100, 30, before.width, before.height)).tobytes())

    def test_organize_rotates_each_copy_of_a_page_once(self):
        reader = read(self.post("/organize/build", pdfs.text_pdf(), page_order="1,1,2", rotate_right="1"))
        self.assertEqual([page.rotation for page in reader.pages], [90, 90, 0])
        self.assertEqual(texts(reader), ["PAGE1", "PAGE1", "PAGE2"])

    # Passwords

    def test_every_pdf_tool_accepts_the_password(self):
        tools = {
            "/redact/build": {"redactions": BOX},
            "/redact/preview": {},
            "/pdf/preview-pages": {},
            "/flatten/build": {},
            "/sign/build": {"signature_mode": "type", "typed_signature": "Asha"},
            "/stamp/build": {"stamp_text": "Stamp"},
            "/number/build": {},
            "/compress/build": {},
            "/convert/pdf-to-jpg": {},
            "/convert/pdf-to-word": {},
            "/rotate/build": {},
        }
        for algorithm in ("AES-256", "RC4-128"):
            source = pdfs.encrypted_pdf(PASSWORD, algorithm)
            for path, form in tools.items():
                with self.subTest(path, algorithm=algorithm):
                    self.post(path, source, password=PASSWORD, **form)
                    self.assertIn(b"password", self.post(path, source, status=400, password="wrong", **form).data)
                    self.assertIn(b"password", self.post(path, source, status=400, **form).data)
            for path in ("/join/build", "/orderly/build"):
                with self.subTest(path, algorithm=algorithm):
                    files = [("plain.pdf", pdfs.text_pdf(1)), ("locked.pdf", source)]
                    self.assertEqual(len(read(self.post(path, files, password=PASSWORD)).pages), 2)
                    self.assertIn(b"locked.pdf", self.post(path, files, status=400).data)

    def test_lock_uses_aes_256_and_rejects_short_passwords(self):
        response = self.post("/lock/build", pdfs.text_pdf(1), password="long-enough", confirm_password="long-enough")
        reader = read(response)
        self.assertEqual(reader.trailer["/Encrypt"]["/V"], 5)
        self.assertEqual(reader.trailer["/Encrypt"]["/R"], 6)
        self.assertTrue(reader.decrypt("long-enough"))
        self.assertEqual(texts(reader), ["PAGE1"])
        short = self.post("/lock/build", pdfs.text_pdf(1), status=400, password="a", confirm_password="a")
        self.assertIn(b"at least 8 characters", short.data)

    def test_lock_replaces_an_existing_password(self):
        response = self.post(
            "/lock/build",
            pdfs.encrypted_pdf(PASSWORD),
            current_password=PASSWORD,
            password="replacement",
            confirm_password="replacement",
        )
        self.assertFalse(read(response).decrypt(PASSWORD))
        self.assertTrue(read(response).decrypt("replacement"))

    def test_scanned_page_survives_page_tools(self):
        source = pdfs.scanned_pdf()
        for path in ("/rotate/build", "/organize/build", "/flatten/build"):
            with self.subTest(path):
                data = self.post(path, source, degrees="180").data
                self.assertGreater(dark_pixels(data, (0, 0, 612, 792)), 5000)


if __name__ == "__main__":
    main()

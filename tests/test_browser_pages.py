"""The in-browser page tools must treat documents as carefully as the server tools do."""

import json
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main, skipUnless

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, TextStringObject

import awkward_pdfs as pdfs
from test_app import docos
from test_document_safety import PASSWORD, bookmarks, dark_pixels, raw_objects, texts

RUNNER = Path(__file__).with_name("run_pdf_pages.mjs")


@skipUnless(shutil.which("node"), "Node.js runs the browser code outside a browser")
class BrowserPageTests(TestCase):
    def run_tool(self, tool, *sources, **settings):
        with TemporaryDirectory() as folder:
            files = []
            for index, source in enumerate(sources):
                name, data = source if isinstance(source, tuple) else (f"file-{index}.pdf", source)
                path = Path(folder, f"source-{index}.pdf")
                path.write_bytes(data)
                files.append({"name": name, "path": str(path)})
            job = Path(folder, "job.json")
            job.write_text(json.dumps({"tool": tool, "sources": files, "settings": settings, "output": f"{folder}/out"}))
            done = subprocess.run(["node", str(RUNNER), str(job)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(done.returncode, 0, done.stderr)
            result = json.loads(done.stdout)
            if "error" in result:
                return result["error"]
            outputs = [Path(folder, f"out-{index}.pdf").read_bytes() for index in range(len(result["parts"]))]
        for data in outputs:
            pdfium.PdfDocument(data)[0].render(scale=0.2)
        return dict(zip(result["parts"], outputs, strict=True)) if tool == "split" else outputs[0]

    def read(self, data):
        self.assertIsInstance(data, bytes, data)
        return PdfReader(BytesIO(data))

    def outputs(self, source):
        yield "join", self.read(self.run_tool("join", source))
        yield "organize", self.read(self.run_tool("organize", source))
        yield "rotate", self.read(self.run_tool("rotate", source))
        yield "split", self.read(self.run_tool("split", source, ranges="1-3")["1-3"])

    def test_tools_keep_fields_bookmarks_and_links(self):
        for tool, reader in self.outputs(pdfs.form_pdf("Kept value", pages=3)):
            with self.subTest(tool):
                fields = reader.get_fields() or {}
                self.assertEqual(set(fields), {"full_name", "full_name_2", "full_name_3"})
                self.assertEqual(fields["full_name"]["/V"], "Kept value")
        for tool, reader in self.outputs(pdfs.text_pdf()):
            with self.subTest(tool):
                self.assertEqual(texts(reader), ["PAGE1", "PAGE2", "PAGE3"])
                self.assertEqual(bookmarks(reader), ["PAGE 1", "PAGE 2", "PAGE 3"])
                self.assertEqual([len(page.get("/Annots", [])) for page in reader.pages], [1, 1, 1])
                self.assertEqual(reader.get_destination_page_number(reader.outline[2]), 2)

    def test_nepali_text_survives(self):
        reader = self.read(self.run_tool("organize", pdfs.nepali_pdf()))
        self.assertEqual(bookmarks(reader), [pdfs.NEPALI_TITLE])
        self.assertEqual(reader.metadata.title, pdfs.NEPALI_TITLE)
        self.assertEqual(reader.get_fields()["full_name"]["/V"], pdfs.NEPALI_TITLE)

    def test_join_keeps_order_bookmarks_and_clashing_fields(self):
        reader = self.read(self.run_tool("join", pdfs.text_pdf(2, "B"), pdfs.text_pdf(1, "A")))
        self.assertEqual(texts(reader), ["B1", "B2", "A1"])
        self.assertEqual(bookmarks(reader), ["B 1", "B 2", "A 1"])
        self.assertEqual(reader.get_destination_page_number(reader.outline[2]), 2)
        self.assertFalse(reader.metadata and reader.metadata.title)
        reader = self.read(self.run_tool("join", pdfs.form_pdf("Asha"), pdfs.form_pdf("Bikash"), pdfs.form_pdf("Chandra")))
        values = {name: field["/V"] for name, field in reader.get_fields().items()}
        self.assertEqual(values, {"full_name": "Asha", "full_name_2": "Bikash", "full_name_3": "Chandra"})

    def test_organize_reorders_repeats_rotates_and_removes(self):
        reader = self.read(self.run_tool("organize", pdfs.text_pdf(4), page_order="4-3, 1, 1", remove_pages="3", rotate_left="1"))
        self.assertEqual(texts(reader), ["PAGE4", "PAGE1", "PAGE1"])
        self.assertEqual([page.rotation for page in reader.pages], [0, 270, 270])
        self.assertEqual(bookmarks(reader), ["PAGE 1", "PAGE 4"])
        data = self.run_tool("organize", pdfs.form_pdf("Twice", pages=2), page_order="1,1,2")
        for page in (0, 1, 2):
            self.assertGreater(dark_pixels(data, (72, 160, 372, 192), page), 20)

    def test_removed_pages_leave_no_content_behind(self):
        cases = {
            "text": (pdfs.text_pdf(2), "PAGE2", "PAGE1"),
            "calculated form": (pdfs.calculated_form_pdf(), "full_name_2", "full_name"),
        }
        for name, (source, removed, kept) in cases.items():
            for tool, settings in (("organize", {"remove_pages": "2"}), ("split", {"ranges": "1"})):
                with self.subTest(name, tool=tool):
                    data = self.run_tool(tool, source, **settings)
                    stored = raw_objects(data["1"] if tool == "split" else data)
                    self.assertNotIn(removed, stored)
                    self.assertIn(kept, stored)

    def test_removed_sibling_field_leaves_no_value_behind(self):
        def nest(writer):
            """Put both fields under one parent, as many form editors do."""
            form = writer.root_object["/AcroForm"]
            kids = ArrayObject(form["/Fields"])
            parent = writer._add_object(DictionaryObject({NameObject("/T"): TextStringObject("person"), NameObject("/Kids"): kids}))
            for index, kid in enumerate(kids):
                kid.get_object()[NameObject("/Parent")] = parent
                kid.get_object()[NameObject("/V")] = TextStringObject(f"VALUE{index}")
            form[NameObject("/Fields")] = ArrayObject([parent])

        data = self.run_tool("organize", pdfs._rewrite(pdfs.form_pdf(pages=2), nest), remove_pages="2")
        self.assertIn("VALUE0", raw_objects(data))
        self.assertNotIn("VALUE1", raw_objects(data))
        self.assertEqual(self.read(data).get_fields()["person.full_name"]["/V"], "VALUE0")

    def test_rotate_changes_only_chosen_pages_and_drops_deleted_content(self):
        source = PdfWriter(clone_from=PdfReader(BytesIO(pdfs.rotated_pdf(90))))
        source._add_object(TextStringObject("LEFTOVER"))
        output = BytesIO()
        source.write(output)
        self.assertIn("LEFTOVER", raw_objects(output.getvalue()))
        data = self.run_tool("rotate", output.getvalue(), degrees="270")
        self.assertEqual(self.read(data).pages[0].rotation, 0)
        self.assertNotIn("LEFTOVER", raw_objects(data))
        reader = self.read(self.run_tool("rotate", pdfs.text_pdf(), pages="2-3", degrees="90"))
        self.assertEqual([page.rotation for page in reader.pages], [0, 90, 90])

    def test_pages_keep_their_look(self):
        for name, source in {"shifted": pdfs.shifted_pdf(90), "scanned": pdfs.scanned_pdf(), "form": pdfs.form_pdf("Look")}.items():
            before = pdfium.PdfDocument(source)[0].render(scale=1).to_pil().tobytes()
            for tool in ("join", "organize"):
                with self.subTest(name, tool=tool):
                    after = pdfium.PdfDocument(self.run_tool(tool, source))[0].render(scale=1).to_pil().tobytes()
                    self.assertEqual(after, before)

    def test_inherited_page_settings_survive(self):
        def inherit(writer):
            tree = writer.root_object["/Pages"]
            for key in ("/Resources", "/MediaBox"):
                tree[NameObject(key)] = writer.pages[0][key]
                for page in writer.pages:
                    del page[key]
            for page in writer.pages:
                page.pop("/Rotate", None)
            tree[NameObject("/Rotate")] = NumberObject(90)

        source = pdfs._rewrite(pdfs.text_pdf(2), inherit)
        reader = self.read(self.run_tool("organize", source, page_order="2,1", rotate_right="1"))
        self.assertEqual([page.rotation for page in reader.pages], [90, 180])
        self.assertEqual(texts(reader), ["PAGE2", "PAGE1"])
        self.assertEqual(self.read(self.run_tool("rotate", source, pages="1")).pages[1].rotation, 90)

    def test_page_listed_twice_is_not_lost(self):
        def repeat(writer):
            tree = writer.root_object["/Pages"]
            tree["/Kids"].append(tree["/Kids"][0])
            tree[NameObject("/Count")] = NumberObject(3)

        source = pdfs._rewrite(pdfs.text_pdf(2), repeat)
        for tool, settings in (("join", {}), ("organize", {}), ("rotate", {})):
            with self.subTest(tool):
                reader = self.read(self.run_tool(tool, source, **settings))
                self.assertEqual(texts(reader), ["PAGE1", "PAGE2", "PAGE1"])
                self.assertEqual({page.rotation for page in reader.pages}, {90 if tool == "rotate" else 0})

    def test_archival_pdf_is_accepted(self):
        def mark(writer):
            writer.xmp_metadata = (
                b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
                b'<rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">'
                b"<pdfaid:part>1</pdfaid:part><pdfaid:conformance>B</pdfaid:conformance></rdf:Description></rdf:RDF></x:xmpmeta>"
            )

        source = pdfs._rewrite(pdfs.text_pdf(1), mark)
        for tool, reader in self.outputs(pdfs._rewrite(pdfs.text_pdf(3), mark)):
            with self.subTest(tool):
                self.assertEqual(len(reader.pages), 3)
        self.assertNotIn("pdfaid", raw_objects(self.run_tool("organize", source)))

    def test_nested_bookmarks_and_attachments_stay(self):
        def change(writer):
            parent = writer.add_outline_item(title="Part", page_number=0)
            writer.add_outline_item(title="Chapter", page_number=1, parent=parent)
            writer.add_attachment("नोट.txt", b"attached")

        source = pdfs._rewrite(pdfs.form_pdf(pages=2), change)
        reader = self.read(self.run_tool("organize", source, remove_pages="1"))
        self.assertEqual(reader.outline[0].title, "Part")
        self.assertEqual(reader.get_destination_page_number(reader.outline[1][0]), 0)
        self.assertEqual(reader.attachments, {"नोट.txt": [b"attached"]})
        self.assertEqual(len(self.read(self.run_tool("join", source, source)).attachments), 2)
        self.assertFalse(self.read(self.run_tool("split", source, ranges="1")["1"]).attachments)

    def test_hidden_layers_stay_hidden(self):
        def add_layer(writer):
            layer = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/OCG"), NameObject("/Name"): TextStringObject("Draft")}))
            page = writer.pages[0]
            page["/Resources"][NameObject("/Properties")] = DictionaryObject({NameObject("/L"): layer})
            content = page.get_contents()
            content.set_data(b"/OC /L BDC\n" + content.get_data() + b"\nEMC")
            page[NameObject("/Contents")] = writer._add_object(content)
            settings = DictionaryObject({NameObject("/OFF"): ArrayObject([layer])})
            writer.root_object[NameObject("/OCProperties")] = DictionaryObject(
                {NameObject("/OCGs"): ArrayObject([layer]), NameObject("/D"): settings}
            )

        source = pdfs._rewrite(pdfs.text_pdf(1), add_layer)
        self.assertEqual(dark_pixels(source, (0, 0, 612, 792)), 0)
        for tool in ("join", "organize"):
            with self.subTest(tool):
                self.assertEqual(dark_pixels(self.run_tool(tool, source), (0, 0, 612, 792)), 0)

    def test_passwords(self):
        for algorithm in ("AES-256", "AES-128", "RC4-128"):
            source = pdfs.encrypted_pdf(PASSWORD, algorithm)
            with self.subTest(algorithm):
                reader = self.read(self.run_tool("rotate", source, password=PASSWORD))
                self.assertFalse(reader.is_encrypted)
                self.assertEqual(texts(reader), ["PAGE1"])
                self.assertEqual(bookmarks(reader), ["PAGE 1"])
                self.assertIn("password", self.run_tool("rotate", source, password="wrong"))
                self.assertIn("Enter the current password", self.run_tool("rotate", source))
                joined = self.run_tool("join", pdfs.text_pdf(1), ("locked.pdf", source), password=PASSWORD)
                self.assertEqual(len(self.read(joined).pages), 2)
                self.assertIn("locked.pdf: ", self.run_tool("join", pdfs.text_pdf(1), ("locked.pdf", source)))

    def test_unusable_input_is_explained(self):
        self.assertIn("valid PDF", self.run_tool("rotate", b"not a pdf"))
        self.assertIn("valid PDF", self.run_tool("join", pdfs.text_pdf(1)[:300]))
        self.assertIn("outside", self.run_tool("organize", pdfs.text_pdf(2), page_order="3"))
        self.assertIn("Keep at least one", self.run_tool("organize", pdfs.text_pdf(2), remove_pages="1-2"))
        for ranges in ("", "2-1", "0", "all", "x"):
            with self.subTest(ranges):
                self.assertIsInstance(self.run_tool("split", pdfs.text_pdf(2), ranges=ranges), str)

    def test_pages_cannot_upload_before_the_browser_tool_is_ready(self):
        client = docos.app.test_client()
        in_browser = [tool for tool in docos.TOOL_REGISTRY if tool.get("runs_in_browser")]
        self.assertEqual({tool["name"] for tool in in_browser}, {"Join", "Split", "Rotate", "Organize"})
        for tool in in_browser:
            with self.subTest(tool["name"]):
                html = client.get(tool["slug"]).get_data(as_text=True)
                self.assertIn(f'data-local-tool="{tool["name"].lower()}"', html)
                self.assertRegex(html, r'type="submit" disabled')
                self.assertIn("is not uploaded", html)


if __name__ == "__main__":
    main()

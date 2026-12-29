"""Nepali text must be drawn with joined letters, and OCR must offer Nepali when it can run it."""

import os
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

import pypdfium2 as pdfium
from pypdf import PdfWriter

from test_app import docos
import test_document_safety
from test_document_safety import dark_pixels, read
from text_shapes import BOLD, HANDWRITING, REGULAR, ShapedText

PAGE = (0, 0, 612, 792)


def ink_width(data):
    """Width in points of everything dark on page 1."""
    image = pdfium.PdfDocument(data)[0].render(scale=1).to_pil().convert("L")
    box = image.point(lambda value: 255 if value < 200 else 0).getbbox()
    return box[2] - box[0] if box else 0


def blank_pdf():
    writer = PdfWriter()
    writer.add_blank_page(612, 792)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class NepaliTests(TestCase):
    setUp = test_document_safety.DocumentSafetyTests.setUp
    post = test_document_safety.DocumentSafetyTests.post

    def test_letters_join_and_reorder(self):
        self.assertEqual(ShapedText("श्री", BOLD).glyph_names, ["ShaRa.dv", "matraIi.dv"])
        self.assertEqual(ShapedText("कि", BOLD).glyph_names, ["matraI.dv", "Ka.dv"])
        # The Nepali part must be shaped by its own rules even when English comes first.
        self.assertEqual(ShapedText("Paid कि", REGULAR).glyph_names[-2:], ["matraI.dv", "Ka.dv"])

    def test_every_bundled_font_covers_nepali_and_english(self):
        sample = "अआइईउऊऋएऐओऔ कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह क्षत्रज्ञ ०१२३४५६७८९ ँंः। ABC xyz 0123456789 .,-"
        for font in (REGULAR, BOLD, HANDWRITING):
            with self.subTest(font):
                self.assertGreater(ShapedText(sample, font).width, 0)

    def test_stamp_draws_shaped_nepali(self):
        text = "स्वीकृत"
        response = self.post("/stamp/build", blank_pdf(), stamp_text=text, opacity="1", font_size="60")
        expected = ShapedText(text, BOLD).width * 60 / 1000
        self.assertAlmostEqual(ink_width(response.data), expected, delta=5)

    def test_english_stamp_stays_selectable(self):
        response = self.post("/stamp/build", blank_pdf(), stamp_text="Approved")
        self.assertIn("Approved", read(response).pages[0].extract_text())

    def test_typed_signature_is_readable_in_both_scripts(self):
        for name in ("Asha Thapa", "आशा थापा", "श्रीकृष्ण प्रसाद भट्टराई उपाध्याय"):
            with self.subTest(name):
                data = self.post(
                    "/sign/build", blank_pdf(), signature_mode="type", typed_signature=name, opacity="1", width_pct="40"
                ).data
                # 40% of the page is 245 points wide. The old fallback font drew names about 15 points wide.
                self.assertGreater(ink_width(data), 80)
                self.assertLessEqual(ink_width(data), 245)

    def test_page_number_prefix_can_be_nepali(self):
        data = self.post("/number/build", blank_pdf(), prefix="पृष्ठ ").data
        self.assertGreater(dark_pixels(data, PAGE), 20)

    def test_characters_without_shapes_are_refused(self):
        for path, form in (
            ("/stamp/build", {"stamp_text": "承認"}),
            ("/sign/build", {"signature_mode": "type", "typed_signature": "承認"}),
        ):
            with self.subTest(path):
                response = self.post(path, blank_pdf(), status=400, **form)
                self.assertIn("no letter shapes for: 承 認", response.get_data(as_text=True))

    def test_ocr_offers_only_installed_languages(self):
        cases = {
            ("eng",): ["eng"],
            ("eng", "nep"): ["eng", "nep", "nep+eng"],
            ("eng", "hin"): ["eng", "hin"],
            (): ["eng"],
        }
        for installed, expected in cases.items():
            with self.subTest(installed), patch.object(docos, "_installed_ocr_languages", return_value=installed):
                html = self.client.get("/ocr-pdf").get_data(as_text=True)
                select = re.search(r'<select name="language">.*?</select>', html, re.S).group()
                self.assertEqual(re.findall(r'value="([^"]+)"', select), expected)

    def test_ocr_explains_missing_nepali_data(self):
        with (
            patch.object(docos, "_installed_ocr_languages", return_value=("eng",)),
            patch.object(docos, "_ocrmypdf_path", return_value="/usr/bin/ocrmypdf"),
        ):
            response = self.post("/ocr/build", blank_pdf(), status=400, language="nep")
        self.assertIn("no OCR language data for Nepali", response.get_data(as_text=True))

    def test_photo_option_changes_ocr_only_when_chosen(self):
        def finish(command, timeout):
            Path(command[-1]).write_bytes(blank_pdf())
            return subprocess.CompletedProcess(command, 0, "", "")

        for fields, expected in (({}, False), ({"photo": "on"}, True)):
            with (
                self.subTest(fields),
                patch.object(docos, "_ocrmypdf_path", return_value="/usr/bin/ocrmypdf"),
                patch.object(docos, "_installed_ocr_languages", return_value=("eng",)),
                patch.object(docos, "_run_external_command", side_effect=finish) as run,
            ):
                self.post("/ocr/build", blank_pdf(), language="eng", **fields)
                self.assertEqual("sauvola" in run.call_args.args[0], expected)

    def test_ocr_reads_the_chosen_number_of_pages_at_once(self):
        for jobs, expected in ((1, "1"), (3, "3"), (0, None)):
            with (
                self.subTest(jobs),
                patch.object(docos, "OCR_JOBS", jobs),
                patch.object(docos, "_ocrmypdf_path", return_value="/usr/bin/ocrmypdf"),
                patch.object(docos, "_run_external_command", return_value=subprocess.CompletedProcess([], 0, "", "")) as run,
            ):
                docos._run_ocr("in.pdf", "out.pdf", {}, "skip-text", "eng", "1")
                command = run.call_args.args[0]
                self.assertEqual(command[command.index("--jobs") + 1] if "--jobs" in command else None, expected)
                # OCR on a public host runs in a child process, which gets only this environment.
                self.assertEqual(docos._processor_environment("/tmp/work")["DOCOS_OCR_JOBS"], str(jobs))

    def test_public_hosts_read_one_page_at_a_time(self):
        root = Path(docos.__file__).parent
        for settings, expected in (({"FLASK_ENV": "production"}, "1"), ({"FLASK_ENV": "production", "DOCOS_OCR_JOBS": "0"}, "0"), ({}, "0")):
            environment = {name: value for name, value in os.environ.items() if name not in {"FLASK_ENV", "RENDER", "RENDER_SERVICE_ID", "DOCOS_OCR_JOBS"}}
            environment.update(settings, DOCOS_SECRET_KEY="test")
            result = subprocess.run([sys.executable, "-c", "import app; print(app.OCR_JOBS)"], cwd=root, env=environment, capture_output=True, text=True)
            self.assertEqual(result.stdout.strip(), expected, result.stderr)

    def test_container_installs_nepali_ocr(self):
        self.assertIn("tesseract-ocr-nep", (Path(docos.__file__).parent / "Dockerfile").read_text())


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Check real OCR, Office conversion, and health under load inside a running DocOS container.

Run it with the container's own Python: docker exec -i CONTAINER python - < scripts/container_check.py
"""

import html
import os
import re
import threading
import time
import urllib.error
import urllib.request
from io import BytesIO

import pypdfium2 as pdfium
from docx import Document
from PIL import Image, ImageChops, ImageDraw, ImageFont
from pypdf import PdfReader
from reportlab.pdfgen import canvas as rl_canvas
from werkzeug.test import EnvironBuilder

from text_shapes import REGULAR, ShapedText

BASE_URL = f"http://127.0.0.1:{os.environ.get('PORT', '5001')}"


def call(path, data=None):
    headers = {}
    body = None
    if data is not None:
        form = EnvironBuilder(method="POST", data=data)
        environ = form.get_environ()
        body = environ["wsgi.input"].read()
        headers["Content-Type"] = environ["CONTENT_TYPE"]
        form.close()
    request = urllib.request.Request(BASE_URL + path, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=170) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def expect(condition, message):
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    print(f"ok: {message}")


def page_message(content):
    """Return the visible text of an error page, so a failure in CI explains itself."""
    text = re.sub(r"<(script|style|head|nav|header).*?</\1>|<[^>]+>", " ", content.decode("utf-8", "replace"), flags=re.DOTALL)
    return " ".join(html.unescape(text).split())[:600]


def expect_file(status, content, message):
    expect(status == 200, message if status == 200 else f"{message} (status {status}): {page_message(content)}")


def wait_until_ready():
    for _ in range(60):
        try:
            if call("/health")[0] == 200:
                return
        except OSError:
            pass
        time.sleep(1)
    raise SystemExit("FAILED: DocOS did not start")


def scanned_pdf(text, pages=1):
    page = Image.new("RGB", (1240, 1754), "white")
    ImageDraw.Draw(page).text((120, 200), text, fill="black", font=ImageFont.load_default(72))
    output = BytesIO()
    page.save(output, "PDF", resolution=150, save_all=True, append_images=[page] * (pages - 1))
    output.seek(0)
    return output


def scanned_nepali_pdf(text):
    source = BytesIO()
    canvas = rl_canvas.Canvas(source, pagesize=(595, 842))
    shaped = ShapedText(text, REGULAR)
    shaped.draw(canvas, 60, 700, 30 / shaped.units_per_em)
    canvas.save()
    page = pdfium.PdfDocument(source.getvalue())[0].render(scale=300 / 72).to_pil().convert("L")
    output = BytesIO()
    page.save(output, "PDF", resolution=300)
    output.seek(0)
    return output


def shadowed_pdf(text):
    page = Image.new("L", (1240, 1754), 235)
    draw = ImageDraw.Draw(page)
    for line in range(20):
        draw.text((120, 200 + line * 60), text, fill=40, font=ImageFont.load_default(34))
    shadow = Image.linear_gradient("L").rotate(90).resize(page.size).point(lambda value: 80 + value * 175 // 255)
    output = BytesIO()
    ImageChops.multiply(page, shadow).save(output, "PDF", resolution=150)
    output.seek(0)
    return output


def pdf_text(content):
    return " ".join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)


def main():
    wait_until_ready()

    status, content, headers = call("/ocr/build", {"pdf": (scanned_pdf("Invoice total"), "scan.pdf"), "language": "eng"})
    expect_file(status, content, "OCR returns a file")
    expect("invoice" in pdf_text(content).lower(), "OCR output contains the scanned words")
    expect(headers.get("X-DocOS-Processor-Isolation") == "process", "OCR ran in the isolated process")

    data = {"pdf": (scanned_nepali_pdf("नेपाल सरकार"), "nepali.pdf"), "language": "nep"}
    status, content, _headers = call("/ocr/build", data)
    expect(status == 200, f"Nepali OCR returns a file (status {status})")
    # Compare letters only, because text extraction may add spaces inside words.
    letters = "".join(pdf_text(content).split())
    expect("नेपाल" in letters and "सरकार" in letters, f"Nepali OCR finds the scanned words (read {letters!r})")

    data = {"pdf": (shadowed_pdf("Invoice total for the month of March"), "photo.pdf"), "language": "eng", "photo": "on"}
    status, content, _headers = call("/ocr/build", data)
    expect_file(status, content, "OCR of a shadowed photo returns a file")
    found = pdf_text(content).lower().count("invoice total for the month of march")
    expect(found >= 18, f"OCR reads a shadowed photo (read {found} of 20 lines)")

    document = Document()
    document.add_paragraph("Quarterly report")
    source = BytesIO()
    document.save(source)
    source.seek(0)
    status, content, _headers = call("/convert/word-to-pdf", {"document": (source, "report.docx")})
    expect_file(status, content, "Word converts to PDF")
    expect("Quarterly report" in pdf_text(content), "The converted PDF keeps the text")

    result = {}
    job = threading.Thread(
        target=lambda: result.update(status=call("/convert/pdf-to-jpg", {"pdf": (scanned_pdf("Load", 60), "load.pdf")})[0])
    )
    job.start()
    slowest = 0.0
    checks = 0
    while job.is_alive():
        started = time.monotonic()
        call("/health")
        slowest = max(slowest, time.monotonic() - started)
        checks += 1
        time.sleep(0.2)
    job.join()
    expect(result.get("status") == 200, "A 60-page conversion finishes")
    expect(checks >= 3 and slowest < 1, f"Health stays under 1 second during a job ({checks} checks, slowest {slowest:.2f}s)")


if __name__ == "__main__":
    main()

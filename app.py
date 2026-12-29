#!/usr/bin/env python3
"""Document tools UI."""

import os
import re
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import select
import shutil
import sqlite3
import smtplib
import ssl
import subprocess  # nosec B404
import signal
import sys
import tempfile
import threading
import time
import zipfile
import csv
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import date
from email.message import EmailMessage
from functools import lru_cache
from io import BytesIO, StringIO
from pathlib import Path
from urllib import error as url_error
from urllib import parse as url_parse
from urllib import request as url_request

try:
    import fcntl
except ImportError:  # Windows has no fcntl, so local copies there run without a job limit.
    fcntl = None

from docx import Document
from flask import Flask, abort, flash, g, jsonify, make_response, redirect, render_template, request, send_file, send_from_directory, session, url_for
from markupsafe import escape
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from PIL import Image, ImageDraw, ImageOps
import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import RectangleObject
from reportlab.lib.colors import Color
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas
from werkzeug.serving import WSGIRequestHandler
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix

import orderly_bundle
from pdf_pages import (
    append_pdf_pages as _append_pdf_pages,
    measured_text as _measured_text,
    merge_visible_overlay as _merge_visible_overlay,
    use_direct_destinations as _use_direct_destinations,
    visible_page_geometry as _visible_page_geometry,
    write_pdf as _write_pdf,
)
from text_shapes import BOLD, HANDWRITING, REGULAR, ShapedText


MAX_UPLOAD_MB = int(os.environ.get("DOCOS_MAX_UPLOAD_MB", "75"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
PDF_MIME_TYPE = "application/pdf"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
MIN_TARGET_BYTES = 40 * 1024
MAX_TARGET_BYTES = 100 * 1024 * 1024
LARGE_COMPRESSION_BYTES = 12 * 1024 * 1024
LARGE_COMPRESSION_PAGES = 60
MAX_PDF_PAGES = int(os.environ.get("DOCOS_MAX_PDF_PAGES", "500"))
MAX_PREVIEW_PAGES = int(os.environ.get("DOCOS_MAX_PREVIEW_PAGES", "80"))
PROCESSOR_TIMEOUT_SECONDS = int(os.environ.get("DOCOS_PROCESSOR_TIMEOUT_SECONDS", "165"))
PROCESSOR_MEMORY_MB = int(os.environ.get("DOCOS_PROCESSOR_MEMORY_MB", "512"))
PROCESSOR_CPU_SECONDS = int(os.environ.get("DOCOS_PROCESSOR_CPU_SECONDS", "150"))
PROCESSOR_MAX_OUTPUT_MB = int(os.environ.get("DOCOS_PROCESSOR_MAX_OUTPUT_MB", "200"))
WEB_WORKERS = int(os.environ.get("DOCOS_WEB_WORKERS", "2"))
# Each web worker handles one request at a time, so keep one free for pages and health checks.
MAX_CONCURRENT_JOBS = max(1, int(os.environ.get("DOCOS_MAX_CONCURRENT_JOBS", str(max(1, WEB_WORKERS - 1)))))
JOB_SLOT_DIR = os.environ.get("DOCOS_JOB_SLOT_DIR", str(Path(tempfile.gettempdir()) / "docos-job-slots"))
PDF_POINTS_PER_INCH = 72
TYPED_SIGNATURE_RATIO = 260 / 900
OCR_LANGUAGE_NAMES = {"eng": "English", "nep": "Nepali"}
# pypdf's warnings can quote names and text from the document it is reading.
logging.getLogger("pypdf").setLevel(logging.CRITICAL)
MIN_LOCK_PASSWORD_LENGTH = 8
MAX_IMAGE_PIXELS = int(os.environ.get("DOCOS_MAX_IMAGE_PIXELS", "40000000"))
RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("DOCOS_RATE_LIMIT_WINDOW_SECONDS", "60"))
RATE_LIMIT_REQUESTS = int(os.environ.get("DOCOS_RATE_LIMIT_REQUESTS", "120"))
AUTH_RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("DOCOS_AUTH_RATE_LIMIT_WINDOW_SECONDS", "900"))
AUTH_RATE_LIMIT_REQUESTS = int(os.environ.get("DOCOS_AUTH_RATE_LIMIT_REQUESTS", "5"))
RATE_LIMIT_DB_PATH = os.environ.get("DOCOS_RATE_LIMIT_DB", str(Path(tempfile.gettempdir()) / "docos-rate-limit.sqlite3"))
QUOTA_DB_PATH = os.environ.get("DOCOS_QUOTA_DB", str(Path(tempfile.gettempdir()) / "docos-quotas.sqlite3"))
FREE_EXPORTS_PER_DAY = int(os.environ.get("DOCOS_FREE_EXPORTS_PER_DAY", "10"))
# A browser that refuses the quota cookie looks new on every export, so one address may only bring this many a day.
FREE_BROWSERS_PER_ADDRESS = int(os.environ.get("DOCOS_FREE_BROWSERS_PER_ADDRESS", "20"))
# The last day on which Batch is open to everyone on a host with free limits. DOCOS_BATCH_FREE_UNTIL overrides it.
BATCH_FREE_UNTIL = "2027-03-31"
PRODUCTION_ENV_VALUES = {"production", "prod"}
ANALYTICS_DB_PATH = os.environ.get("DOCOS_ANALYTICS_DB", str(Path(tempfile.gettempdir()) / "docos-analytics.sqlite3"))
ANALYTICS_ROLLUP_DAYS = int(os.environ.get("DOCOS_ANALYTICS_ROLLUP_DAYS", "30"))
LICENSE_DB_PATH = os.environ.get("DOCOS_LICENSE_DB", str(Path(tempfile.gettempdir()) / "docos-licenses.sqlite3"))
LICENSE_TOKEN_TTL_DAYS = int(os.environ.get("DOCOS_LICENSE_TOKEN_TTL_DAYS", "365"))
LICENSE_RECOVERY_TTL_SECONDS = int(os.environ.get("DOCOS_LICENSE_RECOVERY_TTL_SECONDS", "1800"))
ADMIN_SESSION_TTL_SECONDS = int(os.environ.get("DOCOS_ADMIN_SESSION_TTL_SECONDS", "28800"))
STRIPE_WEBHOOK_TOLERANCE_SECONDS = int(os.environ.get("DOCOS_STRIPE_WEBHOOK_TOLERANCE_SECONDS", "300"))
LICENSE_KEY_RE = re.compile(r"^DOCOS-PRO-[A-Z0-9]{4}(?:-[A-Z0-9]{4}){2,6}$")
SEO_PAGES = {
    "/": (
        "DocOS - Private PDF tools",
        "Organize, convert, compress, sign, stamp, lock, unlock, merge, and split PDFs from one clean DocOS workspace.",
    ),
    "/orderly": (
        "Orderly - PDF bundle builder",
        "Build clean PDF bundles with labels, pagination, headers, and an optional table of contents.",
    ),
    "/merge-pdf": (
        "Merge PDF files online - DocOS Join",
        "Merge multiple PDFs in the order you choose and download one combined file.",
    ),
    "/split-pdf": (
        "Split PDF files online - DocOS Split",
        "Extract selected pages, page ranges, or sections from a PDF and download separate files.",
    ),
    "/compress-pdf": (
        "Compress PDF files online - DocOS Compress",
        "Reduce PDF file size with balanced, strong, or target-size compression.",
    ),
    "/organize-pdf": (
        "Organize PDF pages online - DocOS Organize",
        "Reorder, remove, and rotate PDF pages before exporting a clean organized copy.",
    ),
    "/rotate-pdf": (
        "Rotate PDF pages online - DocOS Rotate",
        "Rotate every PDF page or selected page ranges and download a corrected copy.",
    ),
    "/crop-pdf": (
        "Crop PDF pages online - DocOS Crop",
        "Trim PDF page margins on every page or selected page ranges and download a clean cropped copy.",
    ),
    "/metadata-pdf": (
        "Edit PDF metadata online - DocOS Metadata",
        "View and update PDF title, author, subject, keywords, creator, and producer fields.",
    ),
    "/page-numbers": (
        "Add page numbers to PDF files - DocOS Number",
        "Add clean page numbers to PDFs with position, starting number, and style controls.",
    ),
    "/clean-pdf": (
        "Clean PDF metadata and annotations - DocOS Clean",
        "Prepare PDFs for sharing by removing document metadata and optional page annotations.",
    ),
    "/pdf-to-text": (
        "Extract text from PDF files - DocOS Text",
        "Extract selectable text from PDFs and download a plain text file.",
    ),
    "/fill-pdf": (
        "Fill PDF forms - DocOS Forms",
        "Inspect fillable PDF fields, enter values, and download a completed copy.",
    ),
    "/ocr-pdf": (
        "OCR scanned PDFs - DocOS OCR",
        "Make scanned PDFs searchable with OCRmyPDF and Tesseract on your trusted host.",
    ),
    "/flatten-pdf": (
        "Flatten PDF files - DocOS Flatten",
        "Finalize forms, signatures, stamps, and annotations into a share-ready rasterized PDF.",
    ),
    "/redact-pdf": (
        "Redact PDF files safely - DocOS Redact",
        "Apply rasterized visual redactions so covered content is removed from the exported PDF.",
    ),
    "/pdf-converter": (
        "PDF converter - DocOS Convert",
        "Convert PDFs, images, Word files, and PowerPoint decks with open-source engines where available.",
    ),
    "/images-to-pdf": (
        "Images to PDF converter - DocOS Press",
        "Convert JPG, PNG, WebP, TIFF, and BMP images into compact PDF files.",
    ),
    "/jpg-to-pdf": (
        "JPG to PDF converter - DocOS Press",
        "Turn JPG and other image files into compact PDFs with target-size optimization.",
    ),
    "/sign-pdf": (
        "Sign PDF online - DocOS Sign",
        "Add a signature to a PDF by drawing, typing, or uploading an image.",
    ),
    "/watermark-pdf": (
        "Watermark PDF online - DocOS Stamp",
        "Add text or image watermarks and overlays to PDF files with placement and opacity controls.",
    ),
    "/protect-pdf": (
        "Password protect PDF - DocOS Lock",
        "Encrypt a PDF with a password and download a protected copy.",
    ),
    "/unlock-pdf": (
        "Unlock PDF files - DocOS Unlock",
        "Remove PDF password security after entering the correct password.",
    ),
    "/pro": (
        "DocOS Pro - Unlimited private PDF tools",
        "Activate DocOS Pro for unlimited exports, batch workflows, and local folder runs.",
    ),
    "/batch": (
        "Batch PDF workflows - DocOS",
        "Process multiple PDFs in one workflow for compression, stamping, conversion, organizing, locking, and OCR.",
    ),
    "/setup": (
        "DocOS setup status",
        "Check local engines, production security settings, checkout wiring, and Pro automation readiness for DocOS.",
    ),
    "/privacy": (
        "Privacy - DocOS",
        "Learn how DocOS handles documents, operational data, payments, and local-first processing.",
    ),
    "/terms": (
        "Terms - DocOS",
        "Review the permitted use, output responsibilities, availability, and Pro access terms for DocOS.",
    ),
    "/refunds": (
        "Refunds - DocOS",
        "Read the DocOS refund request and billing cancellation guidance.",
    ),
    "/contact": (
        "Contact - DocOS",
        "Find the safest way to request DocOS product, billing, deployment, or security support.",
    ),
}
SEO_CANONICALS = {
    "/join": "/merge-pdf",
    "/split": "/split-pdf",
    "/compress": "/compress-pdf",
    "/organize": "/organize-pdf",
    "/rotate": "/rotate-pdf",
    "/crop": "/crop-pdf",
    "/metadata": "/metadata-pdf",
    "/edit-metadata": "/metadata-pdf",
    "/number": "/page-numbers",
    "/number-pdf": "/page-numbers",
    "/add-page-numbers": "/page-numbers",
    "/clean": "/clean-pdf",
    "/sanitize-pdf": "/clean-pdf",
    "/remove-metadata": "/clean-pdf",
    "/text": "/pdf-to-text",
    "/extract-text": "/pdf-to-text",
    "/forms": "/fill-pdf",
    "/pdf-forms": "/fill-pdf",
    "/ocr": "/ocr-pdf",
    "/flatten": "/flatten-pdf",
    "/redact": "/redact-pdf",
    "/convert": "/pdf-converter",
    "/press": "/images-to-pdf",
    "/image-to-pdf": "/images-to-pdf",
    "/jpg-to-pdf": "/images-to-pdf",
    "/sign": "/sign-pdf",
    "/stamp": "/watermark-pdf",
    "/stamp-pdf": "/watermark-pdf",
    "/lock": "/protect-pdf",
    "/lock-pdf": "/protect-pdf",
    "/unlock": "/unlock-pdf",
    "/pdf-to-word": "/pdf-converter",
    "/pdf-to-jpg": "/pdf-converter",
    "/word-to-pdf": "/pdf-converter",
    "/powerpoint-to-pdf": "/pdf-converter",
    "/pricing": "/pro",
    "/batch-compress": "/batch",
    "/status": "/setup",
}
TOOL_REGISTRY = [
    {
        "name": "Orderly",
        "slug": "/orderly",
        "aliases": [],
        "category": "Organize",
        "description": "Build clean PDF bundles with labels, pagination, headers, and an optional table of contents.",
        "seo_title": SEO_PAGES["/orderly"][0],
        "seo_description": SEO_PAGES["/orderly"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Build an orderly bundle",
        "scene": "orderly",
        "caption": "A tidy bundle with a contents page.",
        "keywords": "bundle contents table annexure exhibit court merge label",
    },
    {
        "name": "Join",
        "slug": "/merge-pdf",
        "runs_in_browser": True,
        "aliases": ["/join"],
        "category": "Organize",
        "description": "Merge multiple PDFs in the order you choose.",
        "seo_title": SEO_PAGES["/merge-pdf"][0],
        "seo_description": SEO_PAGES["/merge-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Join PDFs",
        "scene": "join",
        "caption": "Two files become one.",
        "keywords": "merge combine append together",
    },
    {
        "name": "Split",
        "slug": "/split-pdf",
        "runs_in_browser": True,
        "aliases": ["/split"],
        "category": "Organize",
        "description": "Extract selected pages, page ranges, or sections from a PDF.",
        "seo_title": SEO_PAGES["/split-pdf"][0],
        "seo_description": SEO_PAGES["/split-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Split a PDF",
        "scene": "split",
        "caption": "One file becomes several.",
        "keywords": "extract separate pages pull out",
    },
    {
        "name": "Compress",
        "slug": "/compress-pdf",
        "aliases": ["/compress"],
        "category": "Convert",
        "description": "Reduce PDF file size with balanced, strong, or target-size compression.",
        "seo_title": SEO_PAGES["/compress-pdf"][0],
        "seo_description": SEO_PAGES["/compress-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Compress a PDF",
        "scene": "compress",
        "caption": "The same page in a smaller file.",
        "keywords": "shrink reduce smaller size email",
    },
    {
        "name": "Organize",
        "slug": "/organize-pdf",
        "runs_in_browser": True,
        "aliases": ["/organize"],
        "category": "Organize",
        "description": "Reorder, remove, and rotate PDF pages before exporting a clean copy.",
        "seo_title": SEO_PAGES["/organize-pdf"][0],
        "seo_description": SEO_PAGES["/organize-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Organize pages",
        "scene": "organize",
        "caption": "Put pages in the order you want.",
        "keywords": "reorder rearrange delete remove move sort pages",
    },
    {
        "name": "Rotate",
        "slug": "/rotate-pdf",
        "runs_in_browser": True,
        "aliases": ["/rotate"],
        "category": "Organize",
        "description": "Rotate every PDF page or selected page ranges.",
        "seo_title": SEO_PAGES["/rotate-pdf"][0],
        "seo_description": SEO_PAGES["/rotate-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Rotate pages",
        "scene": "rotate",
        "caption": "Turned, and it stays turned.",
        "keywords": "turn sideways upside down landscape",
    },
    {
        "name": "Crop",
        "slug": "/crop-pdf",
        "aliases": ["/crop"],
        "category": "Organize",
        "description": "Trim PDF page margins on every page or selected page ranges.",
        "seo_title": SEO_PAGES["/crop-pdf"][0],
        "seo_description": SEO_PAGES["/crop-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Crop a PDF",
        "scene": "crop",
        "caption": "Keep the part that matters.",
        "keywords": "trim margins cut edges border",
    },
    {
        "name": "Metadata",
        "slug": "/metadata-pdf",
        "aliases": ["/metadata", "/edit-metadata"],
        "category": "Organize",
        "description": "View and update PDF title, author, subject, keywords, creator, and producer fields.",
        "seo_title": SEO_PAGES["/metadata-pdf"][0],
        "seo_description": SEO_PAGES["/metadata-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Edit metadata",
        "scene": "metadata",
        "caption": "Fix the title and author.",
        "keywords": "title author properties details info keywords",
    },
    {
        "name": "Number",
        "slug": "/page-numbers",
        "aliases": ["/number", "/number-pdf", "/add-page-numbers"],
        "category": "Organize",
        "description": "Add clean page numbers to PDFs with position, starting number, and style controls.",
        "seo_title": SEO_PAGES["/page-numbers"][0],
        "seo_description": SEO_PAGES["/page-numbers"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Number pages",
        "scene": "number",
        "caption": "Page 1, wherever you want it.",
        "keywords": "page numbers pagination footer",
    },
    {
        "name": "Clean",
        "slug": "/clean-pdf",
        "aliases": ["/clean", "/sanitize-pdf", "/remove-metadata"],
        "category": "Protect",
        "description": "Prepare PDFs for sharing by removing document metadata and optional page annotations.",
        "seo_title": SEO_PAGES["/clean-pdf"][0],
        "seo_description": SEO_PAGES["/clean-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Clean a PDF",
        "scene": "clean",
        "caption": "Sent without the author's name.",
        "keywords": "sanitize hidden info comments remove author private",
    },
    {
        "name": "Text",
        "slug": "/pdf-to-text",
        "aliases": ["/text", "/extract-text"],
        "category": "Extract",
        "description": "Extract selectable text from PDFs and download a plain text file.",
        "seo_title": SEO_PAGES["/pdf-to-text"][0],
        "seo_description": SEO_PAGES["/pdf-to-text"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Extract the text",
        "scene": "text",
        "caption": "Only the words.",
        "keywords": "copy words txt extract",
    },
    {
        "name": "Forms",
        "slug": "/fill-pdf",
        "aliases": ["/forms", "/pdf-forms"],
        "category": "Organize",
        "description": "Inspect fillable PDF fields, enter values, and download a completed copy.",
        "seo_title": SEO_PAGES["/fill-pdf"][0],
        "seo_description": SEO_PAGES["/fill-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Fill a form",
        "scene": "forms",
        "caption": "Fill the blank and move on.",
        "keywords": "fill fields application blanks",
    },
    {
        "name": "OCR",
        "slug": "/ocr-pdf",
        "aliases": ["/ocr"],
        "category": "Extract",
        "description": "Make scanned PDFs searchable with OCRmyPDF and Tesseract on your trusted host.",
        "seo_title": SEO_PAGES["/ocr-pdf"][0],
        "seo_description": SEO_PAGES["/ocr-pdf"][1],
        "pro_required": False,
        "status": "requires-local-engine",
        "smoke_text": "Make a scan searchable",
        "scene": "ocr",
        "caption": "A scan you can search.",
        "keywords": "scan searchable recognize recognise nepali text",
    },
    {
        "name": "Flatten",
        "slug": "/flatten-pdf",
        "aliases": ["/flatten"],
        "category": "Protect",
        "description": "Finalize forms, signatures, stamps, and annotations into a share-ready rasterized PDF.",
        "seo_title": SEO_PAGES["/flatten-pdf"][0],
        "seo_description": SEO_PAGES["/flatten-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Flatten a PDF",
        "scene": "flatten",
        "caption": "Everything pressed into one layer.",
        "keywords": "fix forms annotations layers finalize",
    },
    {
        "name": "Redact",
        "slug": "/redact-pdf",
        "aliases": ["/redact"],
        "category": "Protect",
        "description": "Apply rasterized visual redactions so covered content is removed from the exported PDF.",
        "seo_title": SEO_PAGES["/redact-pdf"][0],
        "seo_description": SEO_PAGES["/redact-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Redact a PDF",
        "scene": "redact",
        "caption": "Gone from the file, not only covered.",
        "keywords": "black out hide censor remove private",
    },
    {
        "name": "Convert",
        "slug": "/pdf-converter",
        "aliases": ["/convert", "/pdf-to-word", "/pdf-to-jpg", "/word-to-pdf", "/powerpoint-to-pdf"],
        "category": "Convert",
        "description": "Convert PDFs, images, Word files, and PowerPoint decks with open-source engines where available.",
        "seo_title": SEO_PAGES["/pdf-converter"][0],
        "seo_description": SEO_PAGES["/pdf-converter"][1],
        "pro_required": False,
        "status": "mixed-support",
        "smoke_text": "Convert a PDF",
        "scene": "convert",
        "caption": "Out as a picture or a Word file.",
        "keywords": "word docx jpg jpeg picture image export",
    },
    {
        "name": "Press",
        "label": "Images to PDF",
        "slug": "/images-to-pdf",
        "aliases": ["/press", "/image-to-pdf", "/jpg-to-pdf"],
        "category": "Convert",
        "description": "Convert JPG, PNG, WebP, TIFF, and BMP images into compact PDF files.",
        "seo_title": SEO_PAGES["/images-to-pdf"][0],
        "seo_description": SEO_PAGES["/images-to-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Turn images into a PDF",
        "scene": "images",
        "caption": "A photo becomes a page.",
        "keywords": "photo jpg jpeg png picture scan press",
    },
    {
        "name": "Sign",
        "slug": "/sign-pdf",
        "aliases": ["/sign"],
        "category": "Sign",
        "description": "Add a signature to a PDF by drawing, typing, or uploading an image.",
        "seo_title": SEO_PAGES["/sign-pdf"][0],
        "seo_description": SEO_PAGES["/sign-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Sign a PDF",
        "scene": "sign",
        "caption": "Signed, without printing it.",
        "keywords": "signature esign autograph initials",
    },
    {
        "name": "Stamp",
        "slug": "/watermark-pdf",
        "aliases": ["/stamp", "/stamp-pdf"],
        "category": "Sign",
        "description": "Add text or image watermarks and overlays to PDF files with placement and opacity controls.",
        "seo_title": SEO_PAGES["/watermark-pdf"][0],
        "seo_description": SEO_PAGES["/watermark-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Stamp a PDF",
        "scene": "stamp",
        "caption": "Marked, so nobody mistakes it.",
        "keywords": "watermark overlay confidential draft logo",
    },
    {
        "name": "Lock",
        "slug": "/protect-pdf",
        "aliases": ["/lock", "/lock-pdf"],
        "category": "Protect",
        "description": "Encrypt a PDF with a password and download a protected copy.",
        "seo_title": SEO_PAGES["/protect-pdf"][0],
        "seo_description": SEO_PAGES["/protect-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Lock a PDF",
        "scene": "lock",
        "caption": "No password, no umbrella.",
        "keywords": "password protect encrypt secure",
    },
    {
        "name": "Unlock",
        "slug": "/unlock-pdf",
        "aliases": ["/unlock"],
        "category": "Protect",
        "description": "Remove PDF password security after entering the correct password.",
        "seo_title": SEO_PAGES["/unlock-pdf"][0],
        "seo_description": SEO_PAGES["/unlock-pdf"][1],
        "pro_required": False,
        "status": "ready",
        "smoke_text": "Unlock a PDF",
        "scene": "unlock",
        "caption": "Open it with the password you know.",
        "keywords": "password remove decrypt open",
    },
    {
        "name": "Batch",
        "slug": "/batch",
        "aliases": ["/batch-compress"],
        "category": "Pro",
        "description": "Process multiple PDFs in one workflow.",
        "seo_title": SEO_PAGES["/batch"][0],
        "seo_description": SEO_PAGES["/batch"][1],
        "pro_required": True,
        "status": "pro",
        "smoke_text": "Batch",
        "scene": "batch",
        "caption": "One job, up to 25 files.",
        "keywords": "many multiple bulk queue",
    },
]
# The front page lists every tool that is not Pro, in this order.
HOME_GROUPS = [
    ("Arrange pages", ["/merge-pdf", "/split-pdf", "/organize-pdf", "/rotate-pdf", "/crop-pdf", "/page-numbers", "/orderly"]),
    ("Change size or format", ["/compress-pdf", "/pdf-converter", "/images-to-pdf", "/pdf-to-text", "/ocr-pdf"]),
    ("Sign and fill", ["/sign-pdf", "/watermark-pdf", "/fill-pdf"]),
    ("Protect", ["/redact-pdf", "/protect-pdf", "/unlock-pdf", "/clean-pdf", "/flatten-pdf", "/metadata-pdf"]),
]
TOOL_REGISTRY_BY_SLUG = {tool["slug"]: tool for tool in TOOL_REGISTRY}
TOOL_ALIAS_MAP = {
    alias: tool["slug"]
    for tool in TOOL_REGISTRY
    for alias in tool["aliases"]
}
LEGAL_PAGES = {
    "privacy": {
        "title": "Privacy",
        "summary": "DocOS is designed to process documents for the current request without building a document history.",
        "sections": [
            ("Document handling", "Uploaded documents are processed only to perform the action you request. DocOS does not intentionally retain document contents or filenames after the request finishes."),
            ("Operational data", "A hosted deployment may keep aggregate tool counts, quota tokens, payment references, and license records. These records do not include document contents. To apply the daily export limit, it also counts the browsers that export from each network address. It stores a keyed code instead of the address, uses a new code each day, and deletes the old ones when the next day's first export arrives. Server logs may temporarily contain standard request metadata."),
            ("Payments and email", "Stripe processes checkout and billing information under its own privacy terms. DocOS stores only the identifiers needed to fulfill and manage Pro access. Recovery email is sent only when requested."),
            ("Your choices", "Use a trusted local installation for the strongest local-first workflow. Review downloaded files before sharing and avoid uploading documents to a deployment you do not trust."),
        ],
    },
    "terms": {
        "title": "Terms",
        "summary": "Use DocOS lawfully, review every output, and keep your original files until you confirm the result.",
        "sections": [
            ("Permitted use", "Only process documents you own or have permission to modify. Do not use DocOS to bypass access controls, violate privacy, or infringe intellectual property rights."),
            ("Output responsibility", "Document conversion, OCR, compression, signing, and redaction can change appearance or editability. You are responsible for reviewing the complete exported file before relying on or distributing it."),
            ("Availability", "DocOS is provided without a guarantee that every PDF or office document will process successfully. Engines, browser limits, hosting capacity, and third-party services can affect availability."),
            ("Pro access", "Paid access is tied to the plan and billing terms presented at checkout. License access may be revoked for fraud, chargebacks, or material misuse."),
        ],
    },
    "refunds": {
        "title": "Refunds",
        "summary": "Refund eligibility follows the terms shown at checkout and applicable consumer law.",
        "sections": [
            ("Before purchasing", "Try the free workflows first to confirm that DocOS fits your documents, browser, and quality requirements."),
            ("Requesting a refund", "Contact support with the email used at checkout, the purchase date, and a short description of the issue. Do not send the document itself or sensitive contents."),
            ("Billing changes", "Active Stripe customers can use the billing portal to update payment details or cancel future renewals. Cancellation does not automatically create a refund for an earlier billing period."),
        ],
    },
    "contact": {
        "title": "Contact",
        "summary": "Get help with a tool, Pro access, or running your own copy, without sharing sensitive files.",
        "sections": [
            ("Support", "Include the tool name, browser, approximate file size, and the exact error message. Never send passwords, license keys, or confidential documents."),
            ("Pro recovery", "Use Recover access on the Pro page for a secure, short-lived activation link. Support will never ask for your full payment card number."),
            ("Security reports", "Report a suspected vulnerability privately with reproduction steps and its potential impact. Do not access data that is not yours or disrupt the public service while testing."),
        ],
    },
}
DEFAULT_SOURCE_URL = "https://github.com/bugwishperer18/docos"
SITEMAP_PATHS = ["/", *[tool["slug"] for tool in TOOL_REGISTRY], "/pro", "/setup", *[f"/{slug}" for slug in LEGAL_PAGES]]
TOOL_ENDPOINTS = {
    "build": "Orderly",
    "build_image_pdf": "Press",
    "build_press_pdf": "Press",
    "build_compressed_pdf": "Compress",
    "build_organized_pdf": "Organize",
    "build_rotated_pdf": "Rotate",
    "build_cropped_pdf": "Crop",
    "build_metadata_pdf": "Metadata",
    "build_numbered_pdf": "Number",
    "build_cleaned_pdf": "Clean",
    "extract_pdf_text": "Text",
    "build_filled_pdf": "Forms",
    "build_ocr_pdf": "OCR",
    "build_flattened_pdf": "Flatten",
    "build_redacted_pdf": "Redact",
    "build_joined_pdf": "Join",
    "build_split_pdf": "Split",
    "build_locked_pdf": "Lock",
    "build_unlocked_pdf": "Unlock",
    "convert_pdf_images": "Convert",
    "convert_pdf_to_jpg": "Convert",
    "convert_pdf_to_word": "Convert",
    "convert_word_to_pdf": "Convert",
    "convert_powerpoint_to_pdf": "Convert",
    "build_signed_pdf": "Sign",
    "build_stamped_pdf": "Stamp",
    "build_batch_compress": "Batch",
    "build_batch_stamp": "Batch",
    "build_batch_convert": "Batch",
    "build_batch_organize": "Batch",
    "build_batch_lock": "Batch",
    "build_batch_ocr": "Batch",
    "build_batch_watch_folder": "Batch",
}
PRO_TOOL_ENDPOINTS = {
    "build_batch_compress",
    "build_batch_stamp",
    "build_batch_convert",
    "build_batch_organize",
    "build_batch_lock",
    "build_batch_ocr",
}
NON_ISOLATED_TOOL_ENDPOINTS = {"build_batch_watch_folder"}
# These read an uploaded document but are not exports, so they are isolated without using the export quota.
PREVIEW_ENDPOINTS = {"preview_pdf_pages", "inspect_metadata_pdf", "inspect_pdf_form", "preview_redaction_pdf"}
UPLOAD_IMAGE_FORMATS = ("JPEG", "PNG", "WEBP", "TIFF", "BMP")
OFFICE_PACKAGE_PARTS = {".docx": "word/document.xml", ".pptx": "ppt/presentation.xml"}
OLE_FILE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _is_production():
    return (
        os.environ.get("FLASK_ENV", "").lower() in PRODUCTION_ENV_VALUES
        or bool(os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"))
    )


# Pages OCR reads at once, or 0 to use every processor core. Each page needs its own memory,
# and small hosts report more cores than they give, so production reads one at a time.
OCR_JOBS = max(0, int(os.environ.get("DOCOS_OCR_JOBS") or (1 if _is_production() else 0)))


def _source_url():
    """Where visitors can get this copy's source code, as AGPL section 13 requires of modified copies."""
    configured = os.environ.get("DOCOS_SOURCE_URL", "").strip()
    return configured if re.match(r"https?://[^/\s]", configured) else DEFAULT_SOURCE_URL


def _env_flag(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _analytics_enabled():
    return _env_flag("DOCOS_ANALYTICS_ENABLED", True)


def _watch_folder_enabled():
    return _env_flag("DOCOS_ENABLE_WATCH_FOLDER", False)


def _payments_enabled():
    """Selling Pro is opt-in, so prices and checkout stay hidden until an operator turns them on."""
    return _env_flag("DOCOS_PAYMENTS_ENABLED", False)


def _server_quotas_enabled():
    return _env_flag("DOCOS_SERVER_QUOTAS_ENABLED", _is_production())


def _free_limits_enabled():
    """A copy people run for themselves has no daily limit and an open Batch. Public hosts keep both."""
    if _payments_enabled():
        return True
    return _env_flag("DOCOS_FREE_LIMITS", _is_production() or _server_quotas_enabled())


def _batch_offer_end():
    """Return the last day of the free Batch offer, or None when there is no offer.

    The offer is for hosts that limit free use but do not sell Pro. It never lifts the daily export limit.
    An empty or unreadable date means no offer, so a typing mistake cannot open Batch for good.
    """
    if not _free_limits_enabled() or _payments_enabled():
        return None
    try:
        last_day = date.fromisoformat(os.environ.get("DOCOS_BATCH_FREE_UNTIL", BATCH_FREE_UNTIL).strip())
    except ValueError:
        return None
    return last_day if date.today() <= last_day else None


def _batch_needs_pro():
    return _free_limits_enabled() and not _batch_offer_end()


def _batch_listed():
    """Batch leaves the menus while it is locked and Pro is not on sale. License holders can still open /batch."""
    return not _batch_needs_pro() or _payments_enabled()


def _long_date(day):
    return f"{day.day} {day:%B %Y}"


def _configured_public_url():
    value = (os.environ.get("DOCOS_PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    if not value:
        return ""
    parsed = url_parse.urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("DOCOS_PUBLIC_URL must be a valid HTTP or HTTPS origin.")
    if _is_production() and parsed.scheme != "https":
        raise ValueError("DOCOS_PUBLIC_URL must use HTTPS in production.")
    return f"{parsed.scheme}://{parsed.netloc}"


def _public_base_url():
    configured = _configured_public_url()
    if configured:
        return configured
    return request.url_root.rstrip("/")


def _admin_token():
    return os.environ.get("DOCOS_ADMIN_TOKEN") or os.environ.get("DOCOS_ANALYTICS_TOKEN")


def _safe_equal(provided, expected):
    """Compare secrets in constant time. compare_digest rejects non-ASCII text, so compare bytes."""
    return secrets.compare_digest(
        str(provided or "").encode("utf-8", "surrogatepass"),
        str(expected or "").encode("utf-8", "surrogatepass"),
    )


def _request_payload():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return request.form
    return {key: value if isinstance(value, str) else "" for key, value in payload.items()}


def _host_allowed(host):
    """Refuse unexpected host names so a hostile site cannot reach a local copy through DNS rebinding."""
    try:
        name = (url_parse.urlsplit(f"//{host}").hostname or "").rstrip(".").lower()
        public_name = url_parse.urlsplit(_configured_public_url()).hostname
    except ValueError:
        return False
    allowed = {item.strip().lower() for item in os.environ.get("DOCOS_ALLOWED_HOSTS", "").split(",") if item.strip()}
    if not allowed and _is_production():
        return True
    if public_name:
        allowed.add(public_name.lower())
    if name in allowed:
        return True
    # Rebinding needs a public DNS name. Addresses and local-only names cannot be rebound.
    if name.endswith((".localhost", ".local")) or (name and "." not in name and ":" not in name):
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


def _open_uploaded_image(stream):
    """Open only the offered formats. Pillow would otherwise accept EPS, which runs Ghostscript."""
    return Image.open(stream, formats=UPLOAD_IMAGE_FORMATS)


OUT_OF_MEMORY_MESSAGE = "This file needs more memory than this DocOS host allows for one job. Try fewer pages, a lower quality, or a smaller file."


def _friendly_error_message(error):
    if isinstance(error, MemoryError) or isinstance(error.__cause__, MemoryError):
        return OUT_OF_MEMORY_MESSAGE
    message = str(error) or "DocOS could not complete that request."
    lower = message.lower()
    if "encrypted" in lower or "password" in lower:
        return f"{message} Only process documents you own or have permission to modify."
    if "not look like a valid pdf" in lower or "eof marker" in lower or "damaged" in lower:
        return "This file could not be read as a valid PDF. Try opening and re-saving it, then upload the repaired copy."
    if "too large" in lower or "upload" in lower and "mb" in lower:
        return f"Upload is too large. Keep each request under {MAX_UPLOAD_MB} MB."
    if "libreoffice" in lower or "soffice" in lower:
        return "This conversion needs LibreOffice on the DocOS host. Install LibreOffice, then try again."
    if "ocrmypdf" in lower or "tesseract" in lower:
        return "This OCR workflow needs OCRmyPDF and Tesseract on the DocOS host. Install both engines, then try again."
    if "range" in lower or "page" in lower and "outside" in lower:
        return f"{message} Check the page count and use ranges like 1-3, 5, 8-10."
    if not isinstance(error, (ValueError, TimeoutError)):
        app.logger.error("unexpected_processing_error type=%s", type(error).__name__)
        return "DocOS could not complete that request. Check the file and settings, then try again."
    return message


def _canonical_path(path):
    return SEO_CANONICALS.get(path, path)


def _seo_for_path(path):
    canonical_path = _canonical_path(path)
    return SEO_PAGES.get(canonical_path) or SEO_PAGES.get(path)


def _seo_head_tags(path):
    seo = _seo_for_path(path)
    if not seo:
        return ""
    title, description = seo
    canonical_url = f"{_public_base_url()}{_canonical_path(path)}"
    return (
        f'<meta name="description" content="{description}">\n'
        f'    <link rel="canonical" href="{canonical_url}">\n'
        f'    <meta property="og:title" content="{title}">\n'
        f'    <meta property="og:description" content="{description}">\n'
        f'    <meta property="og:type" content="website">\n'
        f'    <meta property="og:url" content="{canonical_url}">\n'
        f'    <meta name="twitter:card" content="summary">'
    )


def _seo_body_section(path):
    canonical = _canonical_path(path)
    tool = TOOL_REGISTRY_BY_SLUG.get(canonical)
    if not tool:
        return ""
    limitations = {
        "Convert": "Office conversions require LibreOffice on the DocOS host. PDF to Word is text-first and works best with selectable text.",
        "OCR": "OCR quality depends on scan clarity, installed Tesseract languages, and OCRmyPDF availability.",
        "Redact": "Redact exports rasterized pages so covered content is removed. Always review the downloaded file before sharing.",
        "Lock": "Forgotten passwords cannot be recovered by DocOS.",
        "Unlock": "Only unlock PDFs you own or have permission to modify. DocOS requires the current password.",
        "Compress": "Strong compression can rasterize pages and may reduce editability or selectable text.",
    }
    handling = "Files exist only for the current request. Document contents are not intentionally stored."
    if tool.get("runs_in_browser"):
        handling = "Your browser does the work and the file is not uploaded, unless you choose to send a file it cannot handle to this DocOS host."
    if not _soffice_path():
        limitations["Convert"] = "PDF to Word is text-first and works best with selectable text."
    limitation = limitations.get(tool["name"], "Some PDFs may contain unusual structures, damaged data, or restrictions that affect processing.")
    return f"""
      <section class="seo-panel" aria-label="{tool['name']} details">
        <h2>About {tool.get('label', tool['name'])}</h2>
        <dl>
          <div><dt>Workflow</dt><dd>{_tool_description(tool)}</dd></div>
          <div><dt>File handling</dt><dd>{handling}</dd></div>
          <div><dt>What to expect</dt><dd>{limitation}</dd></div>
          <div><dt>Before sharing</dt><dd>Open the downloaded copy and check every page.</dd></div>
        </dl>
      </section>
    """


def _batch_context(**extra):
    context = {
        "ocr_available": bool(_ocrmypdf_path()),
        "watch_folder_enabled": _watch_folder_enabled(),
        "batch_needs_pro": _batch_needs_pro(),
        "daily_exports": FREE_EXPORTS_PER_DAY,
        "free_limits": _free_limits_enabled(),
        "payments_enabled": _payments_enabled(),
        "source_url": _source_url(),
    }
    context.update(extra)
    return context


def _render_batch(status=200, **extra):
    return render_template("batch.html", **_batch_context(**extra)), status


def _convert_context(**extra):
    soffice = _soffice_path()
    context = {
        "has_soffice": bool(soffice),
        "soffice_path": soffice or "",
        "ocr_available": bool(_ocrmypdf_path()),
    }
    context.update(extra)
    return context


def _render_convert(status=200, **extra):
    return render_template("convert.html", **_convert_context(**extra)), status


def _configured(name):
    return bool(os.environ.get(name, "").strip())


def _status_item(name, ready, detail, action=""):
    return {
        "name": name,
        "ready": bool(ready),
        "detail": detail,
        "action": action,
    }


def _git_output(*args):
    git_path = shutil.which("git")
    if not git_path or not (Path(__file__).resolve().parent / ".git").exists():
        return ""
    result = subprocess.run(
        [git_path, *args],
        cwd=Path(__file__).resolve().parent,
        capture_output=True,
        text=True,
        timeout=3,
        check=False,
    )  # nosec B603
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


_engine_groups = set()


def _kill_process_group(group_id):
    try:
        os.killpg(group_id, signal.SIGKILL)
    except ProcessLookupError:
        pass


def stop_running_engines():
    """Kill engines this process started. They have their own groups, so killing this process alone leaves them running."""
    for group_id in list(_engine_groups):
        _kill_process_group(group_id)


def _run_external_command(command, timeout, cwd=None):
    if _env_flag("DOCOS_PROCESSOR_CHILD"):
        # Finish before the parent's deadline so the user gets this clearer message.
        timeout = min(timeout, max(PROCESSOR_TIMEOUT_SECONDS - 10, 1))
    # OCRmyPDF may run on another Python version, which cannot load the libraries this app passes to its own child.
    environment = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    process = subprocess.Popen(  # nosec B603
        command,
        cwd=cwd,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    _engine_groups.add(process.pid)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        _kill_process_group(process.pid)
        stdout, stderr = process.communicate()
        raise TimeoutError("The local conversion engine exceeded its safe time limit.") from exc
    finally:
        _engine_groups.discard(process.pid)
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def _redact_remote_url(remote):
    return re.sub(r"https://[^/@]+:[^/@]+@", "https://", remote or "")


def _setup_context():
    soffice = _soffice_path()
    ocrmypdf = _ocrmypdf_path()
    checkout_configured = _configured("DOCOS_CHECKOUT_URL")
    monthly_price_configured = _configured("DOCOS_STRIPE_MONTHLY_PRICE_ID") or _configured("DOCOS_STRIPE_PRICE_ID")
    annual_price_configured = _configured("DOCOS_STRIPE_ANNUAL_PRICE_ID")
    stripe_checkout_configured = _configured("DOCOS_STRIPE_SECRET_KEY") and monthly_price_configured and _configured("DOCOS_PUBLIC_URL")
    stripe_portal_configured = (
        _env_flag("DOCOS_STRIPE_PORTAL_ENABLED", False)
        and _configured("DOCOS_STRIPE_SECRET_KEY")
        and _configured("DOCOS_PUBLIC_URL")
    )
    stripe_configured = _configured("DOCOS_STRIPE_WEBHOOK_SECRET")
    lemon_configured = _configured("DOCOS_LEMONSQUEEZY_WEBHOOK_SECRET")
    admin_configured = _configured("DOCOS_ADMIN_TOKEN")
    secret_configured = _configured("DOCOS_SECRET_KEY") or _configured("SECRET_KEY")
    support_configured = _configured("DOCOS_SUPPORT_EMAIL")
    production = _is_production()
    webhook_ready = stripe_configured or lemon_configured
    repo_root = Path(__file__).resolve().parent
    origin_remote = _redact_remote_url(_git_output("remote", "get-url", "origin"))
    clean_tree = not _git_output("status", "--short")
    engines = [
        _status_item("PDFium", True, "Ready for PDF page rendering through pypdfium2."),
        _status_item("python-docx", True, "Ready for text-first PDF to DOCX exports."),
        _status_item(
            "LibreOffice",
            soffice,
            f"Detected at {soffice}." if soffice else "Needed for Word to PDF and PowerPoint to PDF.",
            "Install LibreOffice and make sure soffice or libreoffice is on PATH.",
        ),
        _status_item(
            "OCRmyPDF",
            ocrmypdf,
            f"Detected at {ocrmypdf}." if ocrmypdf else "Needed for Batch OCR and OCR Watch Folder runs.",
            "Install OCRmyPDF with Tesseract language data.",
        ),
    ]
    production_items = [
        _status_item("Secret key", secret_configured, "Configured." if secret_configured else "Missing DOCOS_SECRET_KEY.", "Set DOCOS_SECRET_KEY before production deploy."),
        _status_item("Admin token", admin_configured, "Configured." if admin_configured else "Missing DOCOS_ADMIN_TOKEN.", "Set DOCOS_ADMIN_TOKEN for license and analytics admin pages."),
        _status_item("Secure cookies", app.config["SESSION_COOKIE_SECURE"], "Secure cookie flag is enabled." if app.config["SESSION_COOKIE_SECURE"] else "Secure cookie flag is off.", "Set DOCOS_COOKIE_SECURE=1 behind HTTPS."),
        _status_item("HSTS", _env_flag("DOCOS_FORCE_HSTS", False), "HSTS is enabled." if _env_flag("DOCOS_FORCE_HSTS", False) else "HSTS is not forced.", "Set DOCOS_FORCE_HSTS=1 when serving HTTPS."),
        _status_item("Production mode", production, "FLASK_ENV is production." if production else "Running in development mode.", "Use FLASK_ENV=production on a public host."),
        _status_item("Public URL", _configured("DOCOS_PUBLIC_URL"), "DOCOS_PUBLIC_URL is configured." if _configured("DOCOS_PUBLIC_URL") else "Missing DOCOS_PUBLIC_URL.", "Set DOCOS_PUBLIC_URL to your public HTTPS origin."),
        _status_item(
            "Process-isolated document jobs",
            _env_flag("DOCOS_ISOLATE_PROCESSING", production),
            "Document exports run in bounded child processes." if _env_flag("DOCOS_ISOLATE_PROCESSING", production) else "Document exports run inside the web worker.",
            "Set DOCOS_ISOLATE_PROCESSING=1 on public deployments.",
        ),
    ]
    commerce = [
        _status_item("Checkout URL fallback", checkout_configured, "Fallback checkout link is configured." if checkout_configured else "Fallback checkout link is not configured.", "Set DOCOS_CHECKOUT_URL only if Stripe API checkout is unavailable."),
        _status_item("Stripe Checkout", stripe_checkout_configured, "Stripe API checkout can create monthly sessions." if stripe_checkout_configured else "Stripe API checkout is not fully configured.", "Set DOCOS_STRIPE_SECRET_KEY, DOCOS_STRIPE_MONTHLY_PRICE_ID or DOCOS_STRIPE_PRICE_ID, and DOCOS_PUBLIC_URL."),
        _status_item("Monthly price", monthly_price_configured, "Monthly Stripe price is configured." if monthly_price_configured else "Monthly Stripe price is missing.", "Set DOCOS_STRIPE_MONTHLY_PRICE_ID, or keep DOCOS_STRIPE_PRICE_ID as the monthly fallback."),
        _status_item("Annual price", annual_price_configured, "Annual Stripe price is configured." if annual_price_configured else "Annual Stripe price is missing.", "Set DOCOS_STRIPE_ANNUAL_PRICE_ID before advertising annual billing."),
        _status_item("Stripe Billing Portal", stripe_portal_configured, "Stripe customer portal can create billing sessions." if stripe_portal_configured else "Stripe customer portal is not fully configured.", "Set DOCOS_STRIPE_PORTAL_ENABLED=1 with DOCOS_STRIPE_SECRET_KEY and DOCOS_PUBLIC_URL."),
        _status_item("Payment webhook", webhook_ready, "At least one webhook secret is configured." if webhook_ready else "No payment webhook secret configured.", "Set Stripe or Lemon Squeezy webhook secret."),
        _status_item("License database", True, f"Using {LICENSE_DB_PATH}.", "Use a persistent mounted path on hosted deployments."),
        _status_item("Analytics database", True, f"Using {ANALYTICS_DB_PATH}.", "Use a persistent mounted path on hosted deployments."),
        _status_item("Rate-limit database", not production or not str(RATE_LIMIT_DB_PATH).startswith(tempfile.gettempdir()), f"Using {RATE_LIMIT_DB_PATH}.", "Use a persistent mounted path so request limits are shared across workers."),
        _status_item("Export quota database", not production or not str(QUOTA_DB_PATH).startswith(tempfile.gettempdir()), f"Using {QUOTA_DB_PATH}.", "Use a persistent mounted path so export limits survive restarts and are shared across workers."),
        _status_item("Recovery email", _smtp_configured(), "SMTP is configured for recovery links." if _smtp_configured() else "SMTP is not configured.", "Configure SMTP so buyers can recover Pro access by email."),
        _status_item("Support email", support_configured, "Support email is configured." if support_configured else "Support email is missing.", "Set DOCOS_SUPPORT_EMAIL for billing, refunds, and setup questions."),
    ]
    automation = [
        _status_item("Watch Folder", _watch_folder_enabled(), "Enabled for trusted local runs." if _watch_folder_enabled() else "Disabled by default for safety.", "Set DOCOS_ENABLE_WATCH_FOLDER=1 only on a trusted local instance."),
        _status_item("Analytics", _analytics_enabled(), "Privacy-safe analytics are enabled." if _analytics_enabled() else "Analytics are disabled.", "Set DOCOS_ANALYTICS_ENABLED=1 if you want local usage rollups."),
        _status_item("Upload limit", True, f"Current request upload limit is {MAX_UPLOAD_MB} MB."),
        _status_item("Rate limit", True, f"Current limit is {RATE_LIMIT_REQUESTS} requests per {RATE_LIMIT_WINDOW_SECONDS} seconds."),
        _status_item(
            "Server export quotas",
            _server_quotas_enabled() or not _free_limits_enabled(),
            "This copy has no daily export limit, and Batch is open to everyone who can reach it." if not _free_limits_enabled()
            else f"Hosted free exports are capped at {FREE_EXPORTS_PER_DAY} per browser per day, for up to {FREE_BROWSERS_PER_ADDRESS} browsers per network address." if _server_quotas_enabled()
            else "Browser-local free export meter is active; hosted server quotas are off.",
            "Set DOCOS_FREE_LIMITS=1 and DOCOS_SERVER_QUOTAS_ENABLED=1 on shared public deployments.",
        ),
        _status_item("Sample files", True, "Demo PDFs are served from /samples/basic.pdf and /samples/form.pdf."),
    ]
    publish = [
        _status_item("Git repository", (repo_root / ".git").exists(), "Local Git history is initialized." if (repo_root / ".git").exists() else "No local Git repository detected.", "Run git init before publishing."),
        _status_item("GitHub remote", origin_remote, f"Origin is {origin_remote}." if origin_remote else "No origin remote is configured yet.", "Create a GitHub repo, then run git remote add origin https://github.com/YOUR_ACCOUNT/docos.git."),
        _status_item("CI workflow", (repo_root / ".github/workflows/ci.yml").exists(), "GitHub Actions CI is ready." if (repo_root / ".github/workflows/ci.yml").exists() else "No GitHub Actions workflow found.", "Add .github/workflows/ci.yml before public pushes."),
        _status_item("Preflight script", (repo_root / "scripts/preflight.sh").exists(), "Publish checks can run with scripts/preflight.sh." if (repo_root / "scripts/preflight.sh").exists() else "No publish preflight script found.", "Add scripts/preflight.sh before launch handoff."),
        _status_item("Publish script", (repo_root / "scripts/publish.sh").exists(), "GitHub push handoff can run with scripts/publish.sh." if (repo_root / "scripts/publish.sh").exists() else "No publish script found.", "Add scripts/publish.sh so a GitHub repo URL is the only missing input."),
        _status_item("Secret generator", (repo_root / "scripts/generate_secrets.sh").exists(), "Production tokens can be generated with scripts/generate_secrets.sh." if (repo_root / "scripts/generate_secrets.sh").exists() else "No secret generator found.", "Add scripts/generate_secrets.sh for production env setup."),
        _status_item("Clean working tree", clean_tree, "No uncommitted local changes." if clean_tree else "There are local changes that should be committed before pushing.", "Run tests, then commit the remaining changes."),
    ]
    readiness_items = [*engines, *production_items, *commerce, *automation, *publish]
    readiness_score = round(sum(1 for item in readiness_items if item["ready"]) / len(readiness_items) * 100)
    return {
        "readiness_score": readiness_score,
        "engines": engines,
        "production": production_items,
        "commerce": commerce,
        "automation": automation,
        "publish": publish,
    }

app = Flask(__name__)
if _env_flag("DOCOS_TRUST_PROXY", _is_production()):
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=_env_flag("DOCOS_COOKIE_SECURE", _is_production()),
)

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def _secret_key():
    configured = os.environ.get("DOCOS_SECRET_KEY") or os.environ.get("SECRET_KEY")
    if configured:
        return configured
    if _is_production():
        raise RuntimeError("Set DOCOS_SECRET_KEY before running DocOS in production.")
    return secrets.token_urlsafe(32)


app.secret_key = _secret_key()


def _operational_event(event, level="info", **fields):
    if not _env_flag("DOCOS_OPERATIONS_LOG", _is_production()):
        return
    allowed = {"endpoint", "status", "duration_ms", "error_type", "engine"}
    payload = {"event": event, **{key: value for key, value in fields.items() if key in allowed}}
    getattr(app.logger, level, app.logger.info)(json.dumps(payload, sort_keys=True, separators=(",", ":")))

_rate_lock = threading.Lock()
_rate_events = defaultdict(deque)
_rate_db_ready = False
_analytics_lock = threading.Lock()
_analytics_ready = False
_license_lock = threading.Lock()
_license_ready = False
_quota_lock = threading.Lock()
_quota_db_ready = False


def _license_serializer():
    return URLSafeTimedSerializer(app.secret_key, salt="docos-license")


def _recovery_serializer():
    return URLSafeTimedSerializer(app.secret_key, salt="docos-license-recovery")


def _quota_serializer():
    return URLSafeTimedSerializer(app.secret_key, salt="docos-quota")


def _quota_id_hash(quota_id):
    return hmac.new(app.secret_key.encode("utf-8"), quota_id.encode("utf-8"), hashlib.sha256).hexdigest()


def _ensure_quota_db():
    global _quota_db_ready
    if _quota_db_ready:
        return
    with _quota_lock:
        if _quota_db_ready:
            return
        with _sqlite_connection(QUOTA_DB_PATH) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS export_quotas (
                    day TEXT NOT NULL,
                    quota_id_hash TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL,
                    PRIMARY KEY(day, quota_id_hash)
                )
                """
            )
        _quota_db_ready = True


def _client_address():
    """The visitor's public address, or None when it cannot be told apart from a proxy or a private network."""
    address = request.remote_addr
    if os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"):
        # Render appends its own balancer to X-Forwarded-For, so remote_addr is shared by every visitor.
        # Its Cloudflare edge sets this header and refuses requests that bring their own. Other hosts do not.
        address = request.headers.get("CF-Connecting-IP")
    try:
        parsed = ipaddress.ip_address((address or "").strip())
    except ValueError:
        return None
    parsed = getattr(parsed, "ipv4_mapped", None) or parsed
    if not parsed.is_global:
        return None
    # One IPv6 connection usually has a whole /64 to pick addresses from.
    return str(parsed) if parsed.version == 4 else str(ipaddress.ip_network(f"{parsed}/64", strict=False))


def _quota_count(connection, day, key):
    row = connection.execute("SELECT count FROM export_quotas WHERE day = ? AND quota_id_hash = ?", (day, key)).fetchone()
    return row[0] if row else 0


def _reserve_export_quota(day, quota_id, address=None):
    """Count an export. Returns the outcome, and the address hash if this was the browser's first export today."""
    _ensure_quota_db()
    quota_hash = _quota_id_hash(quota_id)
    # The day is part of the hash, so an address cannot be followed from one day to the next.
    address_hash = _quota_id_hash(f"address:{day}:{address}") if address else None
    add_one = """
        INSERT INTO export_quotas(day, quota_id_hash, count, updated_at)
        VALUES (?, ?, 1, ?)
        ON CONFLICT(day, quota_id_hash) DO UPDATE SET
            count = count + 1,
            updated_at = excluded.updated_at
        """
    with _sqlite_connection(QUOTA_DB_PATH) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("DELETE FROM export_quotas WHERE day < ?", (day,))
        count = _quota_count(connection, day, quota_hash)
        if count >= FREE_EXPORTS_PER_DAY:
            return "browser_limit", None
        # A browser already exporting today is never held back by others at its address.
        if count:
            address_hash = None
        if address_hash and _quota_count(connection, day, address_hash) >= FREE_BROWSERS_PER_ADDRESS:
            return "address_limit", None
        for key in filter(None, (quota_hash, address_hash)):
            connection.execute(add_one, (day, key, int(time.time())))
    return "reserved", address_hash


def _release_export_quota(day, quota_id, address_hash=None):
    _ensure_quota_db()
    quota_hash = _quota_id_hash(quota_id)
    take_one = """
        UPDATE export_quotas
        SET count = CASE WHEN count > 0 THEN count - 1 ELSE 0 END,
            updated_at = ?
        WHERE day = ? AND quota_id_hash = ?
        """
    with _sqlite_connection(QUOTA_DB_PATH) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(take_one, (int(time.time()), day, quota_hash))
        # Give the address its place back only if this browser has no other export today. If two overlapping first exports
        # both fail, the place can stay taken until tomorrow. Avoiding that would mean storing which browser used which address.
        if address_hash and not _quota_count(connection, day, quota_hash):
            connection.execute(take_one, (int(time.time()), day, address_hash))


@contextmanager
def _sqlite_connection(database_path, timeout=5):
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=timeout)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _license_connect():
    return _sqlite_connection(LICENSE_DB_PATH)


def _ensure_licenses():
    global _license_ready
    if _license_ready:
        return
    with _license_lock:
        if _license_ready:
            return
        with _license_connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS licenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key_hash TEXT NOT NULL UNIQUE,
                    key_prefix TEXT NOT NULL,
                    email TEXT NOT NULL DEFAULT '',
                    plan TEXT NOT NULL DEFAULT 'pro',
                    status TEXT NOT NULL DEFAULT 'active',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    activated_at TEXT,
                    last_verified_at TEXT,
                    revoked_at TEXT
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_licenses_status ON licenses(status)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_licenses_email ON licenses(email)")
            license_columns = {row[1] for row in connection.execute("PRAGMA table_info(licenses)").fetchall()}
            if "recovery_nonce_hash" not in license_columns:
                connection.execute("ALTER TABLE licenses ADD COLUMN recovery_nonce_hash TEXT NOT NULL DEFAULT ''")
            if "recovery_issued_at" not in license_columns:
                connection.execute("ALTER TABLE licenses ADD COLUMN recovery_issued_at TEXT")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS payment_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    email TEXT NOT NULL DEFAULT '',
                    amount TEXT NOT NULL DEFAULT '',
                    currency TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending_license',
                    license_id INTEGER,
                    key_prefix TEXT NOT NULL DEFAULT '',
                    event_type TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    fulfilled_at TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    UNIQUE(provider, event_id)
                )
                """
            )
            columns = {row[1] for row in connection.execute("PRAGMA table_info(payment_events)").fetchall()}
            if "customer_id" not in columns:
                connection.execute("ALTER TABLE payment_events ADD COLUMN customer_id TEXT NOT NULL DEFAULT ''")
            if "subscription_id" not in columns:
                connection.execute("ALTER TABLE payment_events ADD COLUMN subscription_id TEXT NOT NULL DEFAULT ''")
            if "plan" not in columns:
                connection.execute("ALTER TABLE payment_events ADD COLUMN plan TEXT NOT NULL DEFAULT 'pro'")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_payment_events_status ON payment_events(status)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_payment_events_customer ON payment_events(customer_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_payment_events_license ON payment_events(license_id)")
        _license_ready = True


def _hash_license_key(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _normalize_license_key(value):
    key = re.sub(r"[^A-Za-z0-9]+", "-", (value or "").strip().upper()).strip("-")
    if not key.startswith("DOCOS-PRO-") and key:
        key = f"DOCOS-PRO-{key}"
    if not LICENSE_KEY_RE.fullmatch(key):
        raise ValueError("Enter a valid DocOS Pro license key.")
    return key


def _generate_license_key():
    groups = [secrets.token_hex(2).upper() for _ in range(4)]
    return f"DOCOS-PRO-{'-'.join(groups)}"


def _license_prefix(key):
    parts = key.split("-")
    return "-".join(parts[:3]) if len(parts) >= 3 else key[:14]


def _admin_allowed():
    token = _admin_token()
    if not token:
        return False
    provided = request.headers.get("X-DocOS-Admin-Token", "")
    if provided and _safe_equal(provided, token):
        return True
    authenticated_at = session.get("docos_admin_authenticated_at")
    if not authenticated_at or time.time() - authenticated_at > ADMIN_SESSION_TTL_SECONDS:
        return False
    return _safe_equal(session.get("docos_admin_token_mark", ""), _admin_token_mark(token))


def _admin_token_mark(token):
    """Tie a session to the current admin token, so changing the token signs every administrator out."""
    return hmac.new(app.secret_key.encode("utf-8"), f"admin-session:{token}".encode("utf-8"), hashlib.sha256).hexdigest()


def _setup_access_allowed():
    return not _is_production() or _env_flag("DOCOS_SETUP_PUBLIC", False) or _admin_allowed()


def _csrf_token():
    token = session.get("docos_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["docos_csrf_token"] = token
    return token


def _csrf_valid():
    expected = session.get("docos_csrf_token", "")
    provided = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
    return bool(expected and provided and _safe_equal(provided, expected))


def _admin_form_allowed():
    header_token = request.headers.get("X-DocOS-Admin-Token", "")
    if header_token and _admin_allowed():
        return True
    return _admin_allowed() and _csrf_valid()


def _create_license(email="", plan="pro", notes=""):
    _ensure_licenses()
    email = (email or "").strip().lower()[:254]
    plan = (plan or "pro").strip().lower()[:40] or "pro"
    notes = (notes or "").strip()[:500]
    for _attempt in range(8):
        key = _generate_license_key()
        try:
            with _license_lock:
                with _license_connect() as connection:
                    connection.execute(
                        """
                        INSERT INTO licenses(key_hash, key_prefix, email, plan, notes)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (_hash_license_key(key), _license_prefix(key), email, plan, notes),
                    )
            return key
        except sqlite3.IntegrityError:
            continue
    raise RuntimeError("Could not create a unique license key.")


def _verify_license_key(raw_key, email=""):
    key = _normalize_license_key(raw_key)
    email = (email or "").strip().lower()[:254]
    return _entitlement_for_license_hash(_hash_license_key(key), email=email)


def _entitlement_for_license_hash(key_hash, email=""):
    _ensure_licenses()
    with _license_lock:
        with _license_connect() as connection:
            connection.row_factory = sqlite3.Row
            license_row = connection.execute(
                """
                SELECT id, key_prefix, email, plan, status
                FROM licenses
                WHERE key_hash = ?
                """,
                (key_hash,),
            ).fetchone()
            if not license_row or license_row["status"] != "active":
                return None
            return _activate_license_row(connection, license_row, email=email)


def _activate_license_row(connection, license_row, email=""):
    email = (email or "").strip().lower()[:254]
    if license_row["email"] and email and license_row["email"] != email:
        return None
    if license_row["email"] and not email:
        raise ValueError("Enter the email address used for this purchase.")
    connection.execute(
        """
        UPDATE licenses
        SET activated_at = COALESCE(activated_at, CURRENT_TIMESTAMP),
            last_verified_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (license_row["id"],),
    )
    payload = {
        "license_id": license_row["id"],
        "plan": license_row["plan"],
        "key_prefix": license_row["key_prefix"],
        "issued_at": int(time.time()),
    }
    return {
        "token": _license_serializer().dumps(payload),
        "plan": license_row["plan"],
        "key_prefix": license_row["key_prefix"],
        "expires_days": LICENSE_TOKEN_TTL_DAYS,
    }


def _entitlement_for_license_id(license_id, email=""):
    try:
        license_id = int(license_id)
    except (TypeError, ValueError):
        return None
    _ensure_licenses()
    with _license_lock:
        with _license_connect() as connection:
            connection.row_factory = sqlite3.Row
            license_row = connection.execute(
                """
                SELECT id, key_prefix, email, plan, status
                FROM licenses
                WHERE id = ?
                """,
                (license_id,),
            ).fetchone()
            if not license_row or license_row["status"] != "active":
                return None
            return _activate_license_row(connection, license_row, email=email)


def _read_entitlement_token(token):
    if not token:
        return None
    try:
        payload = _license_serializer().loads(token, max_age=LICENSE_TOKEN_TTL_DAYS * 24 * 60 * 60)
    except (BadSignature, SignatureExpired):
        return None
    license_id = payload.get("license_id")
    if not license_id:
        return None
    _ensure_licenses()
    with _license_connect() as connection:
        status = connection.execute("SELECT status FROM licenses WHERE id = ?", (license_id,)).fetchone()
    if not status or status[0] != "active":
        return None
    return payload


def _require_batch_access(form):
    """Uploaded batches are open during the free offer. Watch Folder reads this host's disk, so it is not."""
    if _batch_offer_end():
        return {"plan": "free-offer"}
    return _require_pro_entitlement(form)


def _require_pro_entitlement(form):
    if _env_flag("DOCOS_PROCESSOR_CHILD"):
        return {"plan": "isolated-processor"}
    if not _free_limits_enabled():
        return {"plan": "self-hosted"}
    token = form.get("entitlement_token", "")
    entitlement = _read_entitlement_token(token)
    if not entitlement:
        raise ValueError("Activate DocOS Pro before running batch workflows.")
    return entitlement


def _quota_token():
    token = request.cookies.get("docos_quota", "")
    if token:
        try:
            payload = _quota_serializer().loads(token, max_age=90 * 24 * 60 * 60)
            if payload.get("id"):
                return token, payload["id"], False
        except (BadSignature, SignatureExpired):
            pass
    quota_id = secrets.token_urlsafe(18)
    return _quota_serializer().dumps({"id": quota_id, "issued_at": int(time.time())}), quota_id, True


def _license_rows(query="", status=""):
    _ensure_licenses()
    query = (query or "").strip().lower()[:120]
    status = (status or "").strip().lower()[:40]
    like = f"%{query}%"
    with _license_connect() as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            """
            SELECT id, key_prefix, email, plan, status, created_at, activated_at, last_verified_at, revoked_at, notes
            FROM licenses
            WHERE (? = '' OR LOWER(email) LIKE ? OR LOWER(key_prefix) LIKE ? OR LOWER(notes) LIKE ?)
              AND (? = '' OR status = ?)
            ORDER BY created_at DESC, id DESC
            LIMIT 200
            """,
            (query, like, like, like, status, status),
        ).fetchall()


def _payment_rows(query="", status="", provider=""):
    _ensure_licenses()
    query = (query or "").strip().lower()[:120]
    status = (status or "").strip().lower()[:40]
    provider = (provider or "").strip().lower()[:40]
    like = f"%{query}%"
    with _license_connect() as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            """
            SELECT id, provider, event_id, email, amount, currency, status, license_id, key_prefix,
                   event_type, created_at, fulfilled_at, notes, customer_id, subscription_id, plan
            FROM payment_events
            WHERE (? = '' OR LOWER(email) LIKE ? OR LOWER(key_prefix) LIKE ? OR LOWER(event_id) LIKE ? OR LOWER(customer_id) LIKE ? OR LOWER(subscription_id) LIKE ?)
              AND (? = '' OR status = ?)
              AND (? = '' OR provider = ?)
            ORDER BY created_at DESC, id DESC
            LIMIT 200
            """,
            (query, like, like, like, like, like, status, status, provider, provider),
        ).fetchall()


def _payment_event_by_provider_id(provider, event_id):
    _ensure_licenses()
    provider = (provider or "").strip().lower()[:40]
    event_id = (event_id or "").strip()[:180]
    if not provider or not event_id:
        return None
    with _license_connect() as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            """
            SELECT id, provider, event_id, email, status, license_id, key_prefix, customer_id, subscription_id, plan
            FROM payment_events
            WHERE provider = ? AND event_id = ?
            """,
            (provider, event_id),
        ).fetchone()


def _license_admin_summary():
    _ensure_licenses()
    with _license_connect() as connection:
        connection.row_factory = sqlite3.Row
        license_counts = {
            row["status"]: row["count"]
            for row in connection.execute(
                "SELECT status, COUNT(*) AS count FROM licenses GROUP BY status"
            ).fetchall()
        }
        payment_counts = {
            row["status"]: row["count"]
            for row in connection.execute(
                "SELECT status, COUNT(*) AS count FROM payment_events GROUP BY status"
            ).fetchall()
        }
    return {
        "active_licenses": license_counts.get("active", 0),
        "revoked_licenses": license_counts.get("revoked", 0),
        "fulfilled_payments": payment_counts.get("fulfilled", 0),
        "pending_payments": payment_counts.get("pending_license", 0),
        "email_errors": payment_counts.get("email_error", 0),
    }


def _smtp_configured():
    return bool(os.environ.get("DOCOS_SMTP_HOST") and os.environ.get("DOCOS_LICENSE_FROM_EMAIL"))


def _send_license_email(email, license_key):
    if not _smtp_configured():
        return False
    if not email:
        raise ValueError("Payment event did not include a customer email.")

    message = EmailMessage()
    sender = os.environ["DOCOS_LICENSE_FROM_EMAIL"]
    message["From"] = sender
    message["To"] = email
    message["Subject"] = "Your DocOS Pro license"
    message.set_content(
        "Thanks for purchasing DocOS Pro.\n\n"
        f"Your license key is:\n\n{license_key}\n\n"
        "Open DocOS Pro, paste the key, and activate Pro in your browser.\n"
    )

    host = os.environ["DOCOS_SMTP_HOST"]
    port = int(os.environ.get("DOCOS_SMTP_PORT", "587"))
    username = os.environ.get("DOCOS_SMTP_USERNAME", "")
    password = os.environ.get("DOCOS_SMTP_PASSWORD", "")
    use_ssl = _env_flag("DOCOS_SMTP_SSL")
    context = ssl.create_default_context()
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as server:
            if username or password:
                server.login(username, password)
            server.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls(context=context)
            if username or password:
                server.login(username, password)
            server.send_message(message)
    return True


def _send_recovery_email(email, activation_url):
    if not _smtp_configured():
        return False
    if not email:
        raise ValueError("Enter the email address used for Pro.")

    message = EmailMessage()
    sender = os.environ["DOCOS_LICENSE_FROM_EMAIL"]
    support = os.environ.get("DOCOS_SUPPORT_EMAIL", sender)
    message["From"] = sender
    message["To"] = email
    message["Subject"] = "Recover your DocOS Pro access"
    message.set_content(
        "Use this secure link to activate DocOS Pro in your browser:\n\n"
        f"{activation_url}\n\n"
        f"This link expires in {round(LICENSE_RECOVERY_TTL_SECONDS / 60)} minutes. "
        f"If you did not request it, you can ignore this email.\n\n"
        f"For billing help, contact {support}.\n"
    )

    host = os.environ["DOCOS_SMTP_HOST"]
    port = int(os.environ.get("DOCOS_SMTP_PORT", "587"))
    username = os.environ.get("DOCOS_SMTP_USERNAME", "")
    password = os.environ.get("DOCOS_SMTP_PASSWORD", "")
    use_ssl = _env_flag("DOCOS_SMTP_SSL")
    context = ssl.create_default_context()
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as server:
            if username or password:
                server.login(username, password)
            server.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls(context=context)
            if username or password:
                server.login(username, password)
            server.send_message(message)
    return True


def _find_active_license_for_email(email):
    _ensure_licenses()
    email = (email or "").strip().lower()[:254]
    if not email:
        return None
    with _license_connect() as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            """
            SELECT id, key_prefix, email, plan, status
            FROM licenses
            WHERE email = ? AND status = 'active'
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (email,),
        ).fetchone()


def _recovery_token_for_license(license_row):
    nonce = secrets.token_urlsafe(24)
    nonce_hash = hashlib.sha256(nonce.encode("utf-8")).hexdigest()
    _ensure_licenses()
    with _license_lock:
        with _license_connect() as connection:
            connection.execute(
                "UPDATE licenses SET recovery_nonce_hash = ?, recovery_issued_at = CURRENT_TIMESTAMP WHERE id = ? AND status = 'active'",
                (nonce_hash, license_row["id"]),
            )
    payload = {
        "license_id": license_row["id"],
        "email": license_row["email"],
        "key_prefix": license_row["key_prefix"],
        "nonce": nonce,
        "issued_at": int(time.time()),
    }
    return _recovery_serializer().dumps(payload)


def _redeem_recovery_token(token):
    if not token:
        raise ValueError("Recovery token is missing.")
    try:
        payload = _recovery_serializer().loads(token, max_age=LICENSE_RECOVERY_TTL_SECONDS)
    except SignatureExpired as exc:
        raise ValueError("This recovery link has expired. Request a new one from the Pro page.") from exc
    except BadSignature as exc:
        raise ValueError("This recovery link is invalid. Request a new one from the Pro page.") from exc
    nonce = payload.get("nonce", "")
    nonce_hash = hashlib.sha256(nonce.encode("utf-8")).hexdigest() if nonce else ""
    _ensure_licenses()
    with _license_lock:
        with _license_connect() as connection:
            connection.row_factory = sqlite3.Row
            license_row = connection.execute(
                "SELECT status, recovery_nonce_hash FROM licenses WHERE id = ?",
                (payload.get("license_id"),),
            ).fetchone()
            if (
                not license_row
                or license_row["status"] != "active"
                or not nonce_hash
                or not secrets.compare_digest(license_row["recovery_nonce_hash"] or "", nonce_hash)
            ):
                raise ValueError("This recovery link has already been used or replaced. Request a new one from the Pro page.")
            connection.execute(
                "UPDATE licenses SET recovery_nonce_hash = '', recovery_issued_at = NULL WHERE id = ? AND recovery_nonce_hash = ?",
                (payload.get("license_id"), nonce_hash),
            )
    entitlement = _entitlement_for_license_id(payload.get("license_id"), email=payload.get("email", ""))
    if not entitlement:
        raise ValueError("This recovery link could not activate Pro.")
    return entitlement


def _recovery_activation_url(token):
    public_url = _configured_public_url()
    if _is_production() and not public_url:
        raise ValueError("Set DOCOS_PUBLIC_URL before enabling recovery email in production.")
    base_url = public_url or request.url_root.rstrip("/")
    return f"{base_url}/pro#recovery_token={url_parse.quote(token)}"


def _insert_payment_event(
    provider,
    event_id,
    email="",
    amount="",
    currency="",
    event_type="",
    status="pending_license",
    notes="",
    customer_id="",
    subscription_id="",
    plan="pro",
):
    _ensure_licenses()
    provider = (provider or "").strip().lower()[:40]
    event_id = (event_id or "").strip()[:180]
    if not provider or not event_id:
        raise ValueError("Payment event is missing provider or event ID.")
    email = (email or "").strip().lower()[:254]
    amount = str(amount or "")[:80]
    currency = (currency or "").strip().upper()[:12]
    event_type = (event_type or "").strip()[:80]
    notes = (notes or "").strip()[:500]
    customer_id = (customer_id or "").strip()[:180]
    subscription_id = (subscription_id or "").strip()[:180]
    plan = (plan or "pro").strip().lower()[:40] or "pro"
    with _license_lock:
        with _license_connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO payment_events(provider, event_id, email, amount, currency, event_type, status, notes, customer_id, subscription_id, plan)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (provider, event_id, email, amount, currency, event_type, status, notes, customer_id, subscription_id, plan),
            )
            inserted = cursor.rowcount > 0
            if not inserted and (customer_id or subscription_id or plan):
                connection.execute(
                    """
                    UPDATE payment_events
                    SET customer_id = COALESCE(NULLIF(?, ''), customer_id),
                        subscription_id = COALESCE(NULLIF(?, ''), subscription_id),
                        plan = COALESCE(NULLIF(?, ''), plan)
                    WHERE provider = ? AND event_id = ?
                    """,
                    (customer_id, subscription_id, plan, provider, event_id),
                )
            row = connection.execute(
                "SELECT id, status, license_id FROM payment_events WHERE provider = ? AND event_id = ?",
                (provider, event_id),
            ).fetchone()
    return {"id": row[0], "status": row[1], "license_id": row[2], "inserted": inserted}


def _mark_payment_fulfilled(payment_id, license_id, key_prefix, status="fulfilled", notes=""):
    with _license_lock:
        with _license_connect() as connection:
            connection.execute(
                """
                UPDATE payment_events
                SET status = ?, license_id = ?, key_prefix = ?, fulfilled_at = CURRENT_TIMESTAMP, notes = COALESCE(NULLIF(?, ''), notes)
                WHERE id = ?
                """,
                (status, license_id, key_prefix, notes, payment_id),
            )


def _fulfill_payment_event(payment_id, *, send_email=False):
    _ensure_licenses()
    with _license_connect() as connection:
        connection.row_factory = sqlite3.Row
        payment = connection.execute("SELECT * FROM payment_events WHERE id = ?", (payment_id,)).fetchone()
    if not payment:
        raise ValueError("Payment event was not found.")
    if payment["license_id"]:
        raise ValueError("Payment event has already been fulfilled.")

    notes = f"{payment['provider']} payment {payment['event_id']}"
    license_key = _create_license(email=payment["email"], plan=payment["plan"] or "pro", notes=notes)
    with _license_connect() as connection:
        connection.row_factory = sqlite3.Row
        license_row = connection.execute(
            "SELECT id, key_prefix, email, plan, status FROM licenses WHERE key_hash = ?",
            (_hash_license_key(license_key),),
        ).fetchone()
    status = "fulfilled"
    delivery_note = notes
    if send_email:
        recovery_token = _recovery_token_for_license(license_row)
        _send_recovery_email(payment["email"], _recovery_activation_url(recovery_token))
        delivery_note = f"{notes}; activation link emailed"
    _mark_payment_fulfilled(payment["id"], license_row["id"], license_row["key_prefix"], status=status, notes=delivery_note)
    return license_key


def _webhook_secret(name):
    secret = os.environ.get(name, "")
    if not secret:
        raise ValueError(f"Set {name} before enabling payment webhooks.")
    return secret


def _verify_stripe_signature(raw_body):
    secret = _webhook_secret("DOCOS_STRIPE_WEBHOOK_SECRET")
    header = request.headers.get("Stripe-Signature", "")
    parts = {}
    for item in header.split(","):
        if "=" in item:
            key, value = item.split("=", 1)
            parts.setdefault(key, []).append(value)
    timestamp = (parts.get("t") or [""])[0]
    signatures = parts.get("v1") or []
    if not timestamp or not signatures:
        return False
    try:
        if abs(time.time() - int(timestamp)) > STRIPE_WEBHOOK_TOLERANCE_SECONDS:
            return False
    except ValueError:
        return False
    signed_payload = timestamp.encode("utf-8") + b"." + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return any(_safe_equal(signature, expected) for signature in signatures)


def _verify_lemonsqueezy_signature(raw_body):
    secret = _webhook_secret("DOCOS_LEMONSQUEEZY_WEBHOOK_SECRET")
    provided = request.headers.get("X-Signature", "")
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return _safe_equal(provided, expected)


def _maybe_auto_fulfill_payment(payment_id):
    try:
        return _fulfill_payment_event(payment_id, send_email=_smtp_configured())
    except Exception as exc:
        with _license_connect() as connection:
            connection.execute(
                "UPDATE payment_events SET status = 'email_error', notes = ? WHERE id = ?",
                (str(exc)[:500], payment_id),
            )
        return None


def _handle_completed_payment(
    provider,
    event_id,
    email="",
    amount="",
    currency="",
    event_type="",
    customer_id="",
    subscription_id="",
    plan="pro",
):
    payment = _insert_payment_event(
        provider=provider,
        event_id=event_id,
        email=email,
        amount=amount,
        currency=currency,
        event_type=event_type,
        customer_id=customer_id,
        subscription_id=subscription_id,
        plan=plan,
        status="pending_license",
        notes="Awaiting manual fulfillment" if not _smtp_configured() else "Awaiting email fulfillment",
    )
    if payment["inserted"]:
        _maybe_auto_fulfill_payment(payment["id"])
        with _license_connect() as connection:
            row = connection.execute(
                "SELECT id, status, license_id FROM payment_events WHERE id = ?",
                (payment["id"],),
            ).fetchone()
            payment = {"id": row[0], "status": row[1], "license_id": row[2], "inserted": True}
    return payment


def _analytics_connect():
    return _sqlite_connection(ANALYTICS_DB_PATH)


def _ensure_analytics():
    global _analytics_ready
    if _analytics_ready:
        return
    with _analytics_lock:
        if _analytics_ready:
            return
        with _analytics_connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS analytics_counts (
                    day TEXT NOT NULL,
                    event TEXT NOT NULL,
                    path TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day, event, path, tool)
                )
                """
            )
        _analytics_ready = True


def _track_analytics(event, path, tool=""):
    if not _analytics_enabled():
        return
    _ensure_analytics()
    clean_path = _canonical_path(path)
    with _analytics_lock:
        with _analytics_connect() as connection:
            connection.execute(
                """
                INSERT INTO analytics_counts(day, event, path, tool, count)
                VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(day, event, path, tool)
                DO UPDATE SET count = count + 1
                """,
                (date.today().isoformat(), event, clean_path, tool or ""),
            )


def _analytics_allowed():
    if _admin_allowed():
        return True
    token = os.environ.get("DOCOS_ANALYTICS_TOKEN")
    if token:
        provided = request.headers.get("X-DocOS-Analytics-Token")
        return _safe_equal(provided, token)
    return False


def _analytics_rows():
    if not _analytics_enabled():
        return [], [], []
    _ensure_analytics()
    with _analytics_connect() as connection:
        connection.row_factory = sqlite3.Row
        totals = connection.execute(
            """
            SELECT event, path, tool, SUM(count) AS total
            FROM analytics_counts
            WHERE day >= date('now', ?)
            GROUP BY event, path, tool
            ORDER BY total DESC, event, path, tool
            """,
            (f"-{ANALYTICS_ROLLUP_DAYS} days",),
        ).fetchall()
        daily = connection.execute(
            """
            SELECT day, SUM(count) AS total
            FROM analytics_counts
            WHERE day >= date('now', ?)
            GROUP BY day
            ORDER BY day DESC
            """,
            (f"-{ANALYTICS_ROLLUP_DAYS} days",),
        ).fetchall()
        tools = connection.execute(
            """
            SELECT tool, event, SUM(count) AS total
            FROM analytics_counts
            WHERE day >= date('now', ?) AND tool != ''
            GROUP BY tool, event
            ORDER BY total DESC, tool, event
            """,
            (f"-{ANALYTICS_ROLLUP_DAYS} days",),
        ).fetchall()
    return totals, daily, tools


def _analytics_csv_response():
    if not _analytics_enabled():
        rows = []
    else:
        _ensure_analytics()
        with _analytics_connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT day, event, path, tool, count
                FROM analytics_counts
                WHERE day >= date('now', ?)
                ORDER BY day DESC, event, path, tool
                """,
                (f"-{ANALYTICS_ROLLUP_DAYS} days",),
            ).fetchall()

    csv_output = StringIO()
    writer = csv.writer(csv_output)
    writer.writerow(["day", "event", "path", "tool", "count"])
    for row in rows:
        writer.writerow([row["day"], row["event"], row["path"], row["tool"], row["count"]])
    response = make_response(csv_output.getvalue())
    response.mimetype = "text/csv"
    response.headers["Content-Disposition"] = "attachment; filename=docos-analytics.csv"
    return response


def _stripe_price_for_plan(plan):
    plan = (plan or "monthly").strip().lower()
    if plan == "annual":
        return os.environ.get("DOCOS_STRIPE_ANNUAL_PRICE_ID", "").strip(), "annual"
    return (
        os.environ.get("DOCOS_STRIPE_MONTHLY_PRICE_ID", "").strip()
        or os.environ.get("DOCOS_STRIPE_PRICE_ID", "").strip(),
        "monthly",
    )


def _stripe_checkout_session(plan="monthly"):
    secret_key = os.environ.get("DOCOS_STRIPE_SECRET_KEY", "").strip()
    price_id, normalized_plan = _stripe_price_for_plan(plan)
    public_url = _configured_public_url()
    if not (secret_key and price_id and public_url):
        return None

    payload = url_parse.urlencode(
        {
            "mode": "subscription",
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": "1",
            "metadata[docos_plan]": normalized_plan,
            "subscription_data[metadata][docos_plan]": normalized_plan,
            "success_url": f"{public_url}/pro#checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
            "cancel_url": f"{public_url}/pro#checkout=cancelled",
            "allow_promotion_codes": "true",
        }
    ).encode("utf-8")
    request_object = url_request.Request(
        "https://api.stripe.com/v1/checkout/sessions",
        data=payload,
        headers={
            "Authorization": f"Bearer {secret_key}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with url_request.urlopen(request_object, timeout=15) as response:  # nosec B310
            data = json.loads(response.read().decode("utf-8"))
    except url_error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")
        raise ValueError(f"Stripe checkout failed: {detail or exc.reason}") from exc
    except url_error.URLError as exc:
        raise ValueError(f"Stripe checkout failed: {exc.reason}") from exc
    checkout_url = data.get("url")
    if not checkout_url:
        raise ValueError("Stripe did not return a checkout URL.")
    return checkout_url


def _stripe_billing_portal_session(customer_id):
    if not _env_flag("DOCOS_STRIPE_PORTAL_ENABLED", False):
        raise ValueError("Stripe Billing Portal is not enabled yet.")
    secret_key = os.environ.get("DOCOS_STRIPE_SECRET_KEY", "").strip()
    public_url = _configured_public_url()
    return_url = os.environ.get("DOCOS_STRIPE_PORTAL_RETURN_URL", "").strip() or f"{public_url}/pro"
    customer_id = (customer_id or "").strip()
    if not (secret_key and public_url and customer_id):
        raise ValueError("Stripe Billing Portal is not fully configured for this license.")

    payload = url_parse.urlencode({"customer": customer_id, "return_url": return_url}).encode("utf-8")
    request_object = url_request.Request(
        "https://api.stripe.com/v1/billing_portal/sessions",
        data=payload,
        headers={
            "Authorization": f"Bearer {secret_key}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with url_request.urlopen(request_object, timeout=15) as response:  # nosec B310
            data = json.loads(response.read().decode("utf-8"))
    except url_error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")
        raise ValueError(f"Stripe portal failed: {detail or exc.reason}") from exc
    except url_error.URLError as exc:
        raise ValueError(f"Stripe portal failed: {exc.reason}") from exc
    portal_url = data.get("url")
    if not portal_url:
        raise ValueError("Stripe did not return a billing portal URL.")
    return portal_url


def _stripe_customer_for_entitlement(token):
    entitlement = _read_entitlement_token(token)
    if not entitlement:
        return None
    _ensure_licenses()
    with _license_connect() as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            """
            SELECT customer_id
            FROM payment_events
            WHERE provider = 'stripe'
              AND license_id = ?
              AND customer_id != ''
            ORDER BY fulfilled_at DESC, created_at DESC, id DESC
            LIMIT 1
            """,
            (entitlement["license_id"],),
        ).fetchone()


def _sample_pdf_bytes(kind="basic"):
    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=(612, 792))
    canvas.setFont("Helvetica-Bold", 22)
    canvas.drawString(72, 704, "DocOS sample PDF")
    canvas.setFont("Helvetica", 12)
    canvas.drawString(72, 672, "Use this file to test PDF tools without uploading a personal document.")
    canvas.drawString(72, 648, "It includes text, page margins, and two pages for split, merge, crop, and redact workflows.")
    canvas.rect(72, 108, 468, 612)
    canvas.drawString(96, 600, "Sample content block")
    canvas.drawString(96, 578, "Invoice ID: DOCOS-0001")
    canvas.drawString(96, 556, "Visible sample text for extraction and OCR comparison.")
    canvas.showPage()
    canvas.setFont("Helvetica-Bold", 18)
    canvas.drawString(72, 704, "Second sample page")
    canvas.setFont("Helvetica", 12)
    canvas.drawString(72, 672, "This page helps test page ranges, rotation, numbering, and organization.")
    canvas.rect(90, 130, 432, 560)
    if kind == "form":
        canvas.drawString(96, 620, "Name")
        canvas.acroForm.textfield(name="sample_name", x=150, y=610, width=260, height=22, value="")
        canvas.drawString(96, 580, "Company")
        canvas.acroForm.textfield(name="sample_company", x=150, y=570, width=260, height=22, value="")
    canvas.save()
    output.seek(0)
    return output


def _processor_environment(workspace):
    workspace = str(workspace)
    python_paths = [str(Path(__file__).resolve().parent)]
    python_paths.extend(
        path
        for path in sys.path
        if path and Path(path).is_absolute() and ("site-packages" in path or "dist-packages" in path)
    )
    environment = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "PYTHONPATH": os.pathsep.join(dict.fromkeys(python_paths)),
        "LANG": os.environ.get("LANG", "C.UTF-8"),
        "HOME": workspace,
        "TMPDIR": workspace,
        "PYTHONPYCACHEPREFIX": str(Path(workspace) / "pycache"),
        "DOCOS_PROCESSOR_CHILD": "1",
        "DOCOS_SECRET_KEY": secrets.token_urlsafe(32),
        "DOCOS_ANALYTICS_ENABLED": "0",
        "DOCOS_SERVER_QUOTAS_ENABLED": "0",
        "DOCOS_ENABLE_WATCH_FOLDER": "0",
        # The child renders the page for a failed job, so it must know which limits and offer to show.
        "DOCOS_FREE_LIMITS": str(int(_free_limits_enabled())),
        "DOCOS_PAYMENTS_ENABLED": str(int(_payments_enabled())),
        "DOCOS_BATCH_FREE_UNTIL": str(_batch_offer_end() or ""),
        "DOCOS_FREE_EXPORTS_PER_DAY": str(FREE_EXPORTS_PER_DAY),
        "DOCOS_LICENSE_DB": str(Path(workspace) / "licenses.sqlite3"),
        "DOCOS_ANALYTICS_DB": str(Path(workspace) / "analytics.sqlite3"),
        "DOCOS_RATE_LIMIT_DB": str(Path(workspace) / "rate-limit.sqlite3"),
        "DOCOS_QUOTA_DB": str(Path(workspace) / "quotas.sqlite3"),
        "DOCOS_PROCESSOR_LIMITS_ENABLED": "1" if _env_flag("DOCOS_PROCESSOR_LIMITS", _is_production()) else "0",
        "DOCOS_PROCESSOR_TIMEOUT_SECONDS": str(PROCESSOR_TIMEOUT_SECONDS),
        "DOCOS_PROCESSOR_MEMORY_MB": str(PROCESSOR_MEMORY_MB),
        "DOCOS_PROCESSOR_CPU_SECONDS": str(PROCESSOR_CPU_SECONDS),
        # The child does not know that this is a production host.
        "DOCOS_OCR_JOBS": str(OCR_JOBS),
    }
    for name in (
        "DOCOS_MAX_UPLOAD_MB",
        "DOCOS_MAX_IMAGE_PIXELS",
        "DOCOS_MAX_PDF_PAGES",
        "DOCOS_MAX_PREVIEW_PAGES",
        "TZ",  # The offer ends by the server's clock, so both processes must agree on the day.
    ):
        if os.environ.get(name):
            environment[name] = os.environ[name]
    return environment


def _run_isolated_processor(manifest_path, metadata_path, workspace):
    command = [
        sys.executable,
        str(Path(__file__).resolve().parent / "scripts" / "isolated_processor.py"),
        str(manifest_path),
        str(metadata_path),
    ]
    process = subprocess.Popen(  # nosec B603
        command,
        cwd=Path(__file__).resolve().parent,
        env=_processor_environment(workspace),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        _stdout, stderr = process.communicate(timeout=PROCESSOR_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as exc:
        # Ask first, so the child can stop OCR or Office engines running in their own process groups.
        process.terminate()
        try:
            process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        _kill_process_group(process.pid)
        process.communicate()
        raise TimeoutError("Document processing exceeded the safe time limit.") from exc
    if process.returncode != 0:
        detail = stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(detail[-1] if detail else "The isolated document processor stopped unexpectedly.")


@contextmanager
def _job_slot():
    """Yield whether a document job may start. The system releases a slot if its web worker dies."""
    if fcntl is None:
        yield True
        return
    slot_dir = Path(JOB_SLOT_DIR)
    slot_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for index in range(MAX_CONCURRENT_JOBS):
        with (slot_dir / f"slot-{index}").open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                continue
            yield True
            return
    yield False


def _processing_unavailable(message, retry_after=None):
    if request.endpoint in PREVIEW_ENDPOINTS:
        response = make_response(jsonify({"ok": False, "error": message}), 503)
    else:
        response = make_response(message, 503)
        response.mimetype = "text/plain"
    if retry_after:
        response.headers["Retry-After"] = str(retry_after)
    return response


def _isolated_processing_response():
    with _job_slot() as available:
        if not available:
            _operational_event("processor_busy", level="warning", endpoint=request.path, status=503)
            return _processing_unavailable("DocOS is busy with another document. Go back and try again in a moment.", retry_after=15)
        return _run_isolated_request()


def _run_isolated_request():
    started_at = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="docos-process-") as tmp:
        workspace = Path(tmp)
        uploads = []
        for field, file_items in request.files.lists():
            for index, file_storage in enumerate(file_items):
                upload_path = workspace / f"upload-{len(uploads)}-{index}.bin"
                file_storage.save(upload_path)
                uploads.append(
                    {
                        "field": field,
                        "path": str(upload_path),
                        "filename": file_storage.filename or "upload.bin",
                        "content_type": file_storage.content_type or "application/octet-stream",
                    }
                )
        manifest = {
            "path": request.path,
            "form": [[key, value] for key, values in request.form.lists() for value in values],
            "files": uploads,
            "response_path": str(workspace / "response.bin"),
        }
        manifest_path = workspace / "request.json"
        metadata_path = workspace / "response.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        try:
            _run_isolated_processor(manifest_path, metadata_path, workspace)
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            response_path = Path(manifest["response_path"])
            if response_path.stat().st_size > PROCESSOR_MAX_OUTPUT_MB * 1024 * 1024:
                raise ValueError("The generated file exceeded the safe output size limit.")
            response = make_response(response_path.read_bytes(), int(metadata["status"]))
            for name in ("Content-Type", "Content-Disposition"):
                if metadata.get("headers", {}).get(name):
                    response.headers[name] = metadata["headers"][name]
            response.headers["X-DocOS-Processor-Isolation"] = "process"
            _operational_event(
                "processor_completed",
                endpoint=request.path,
                status=response.status_code,
                duration_ms=round((time.monotonic() - started_at) * 1000),
            )
            return response
        except Exception as error:
            _operational_event(
                "processor_failed",
                level="warning",
                endpoint=request.path,
                status=503,
                duration_ms=round((time.monotonic() - started_at) * 1000),
                error_type=type(error).__name__,
            )
            return _processing_unavailable("The isolated document processor stopped safely. Try a smaller file or another workflow.")


def _ensure_rate_limit_db():
    global _rate_db_ready
    if _rate_db_ready:
        return
    with _rate_lock:
        if _rate_db_ready:
            return
        path = Path(RATE_LIMIT_DB_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        with _sqlite_connection(path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS rate_limits (bucket INTEGER NOT NULL, client_hash TEXT NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(bucket, client_hash))"
            )
        _rate_db_ready = True


@app.before_request
def _reject_unexpected_hosts():
    if request.endpoint == "health" or _host_allowed(request.host):
        return None
    return "This address is not allowed. Set DOCOS_ALLOWED_HOSTS or DOCOS_PUBLIC_URL to the host name you use.", 400


@app.before_request
def _reject_cross_site_browser_posts():
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return None
    if request.endpoint in {"stripe_webhook", "lemonsqueezy_webhook"}:
        return None
    if request.headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
        return "Cross-site requests are not allowed.", 403
    origin = request.headers.get("Origin", "").strip()
    if origin:
        parsed = url_parse.urlsplit(origin)
        expected = url_parse.urlsplit(request.host_url)
        if (parsed.scheme, parsed.netloc) != (expected.scheme, expected.netloc):
            return "Cross-site requests are not allowed.", 403
    return None


@app.before_request
def _rate_limit():
    if request.endpoint in {"static", "health"}:
        return None
    # On a home network the address is private but still tells people apart.
    client = _client_address() or request.remote_addr or "unknown"
    sensitive_endpoints = {
        "admin_login",
        "verify_license",
        "license_recover",
        "license_redeem_recovery",
        "checkout_redeem",
    }
    sensitive = request.method == "POST" and request.endpoint in sensitive_endpoints
    scope = request.endpoint if sensitive else "global"
    window_seconds = AUTH_RATE_LIMIT_WINDOW_SECONDS if sensitive else RATE_LIMIT_WINDOW_SECONDS
    request_limit = AUTH_RATE_LIMIT_REQUESTS if sensitive else RATE_LIMIT_REQUESTS
    client_hash = hmac.new(
        app.secret_key.encode("utf-8"),
        f"{scope}:{client}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    # The second a window starts, so that counts for windows of different lengths can be cleaned up together.
    now_seconds = int(time.time())
    bucket = now_seconds - now_seconds % window_seconds
    try:
        _ensure_rate_limit_db()
        with _sqlite_connection(RATE_LIMIT_DB_PATH) as connection:
            connection.execute(
                "INSERT INTO rate_limits(bucket, client_hash, count) VALUES (?, ?, 1) ON CONFLICT(bucket, client_hash) DO UPDATE SET count = count + 1",
                (bucket, client_hash),
            )
            count = connection.execute(
                "SELECT count FROM rate_limits WHERE bucket = ? AND client_hash = ?",
                (bucket, client_hash),
            ).fetchone()[0]
            if secrets.randbelow(100) == 0:
                connection.execute("DELETE FROM rate_limits WHERE bucket < ?", (now_seconds - 2 * max(RATE_LIMIT_WINDOW_SECONDS, AUTH_RATE_LIMIT_WINDOW_SECONDS),))
    except sqlite3.Error:
        if _is_production():
            return "Request protection is temporarily unavailable. Please try again shortly.", 503
        now = time.monotonic()
        with _rate_lock:
            events = _rate_events[client]
            while events and now - events[0] > RATE_LIMIT_WINDOW_SECONDS:
                events.popleft()
            events.append(now)
            count = len(events)
    if count > request_limit:
        return "Too many requests. Please wait a moment and try again.", 429
    return None


@app.before_request
def _server_export_quota():
    if not _server_quotas_enabled() or not _free_limits_enabled() or request.method != "POST" or (request.endpoint or "") not in TOOL_ENDPOINTS:
        return None
    if _read_entitlement_token(request.form.get("entitlement_token", "")):
        return None
    token, quota_id, _new = _quota_token()
    g.docos_quota_token = token
    g.docos_quota_id = quota_id
    g.docos_quota_day = date.today().isoformat()
    address = _client_address()
    if address is None and _is_production():
        _operational_event("client_address_unknown", level="warning", endpoint=request.endpoint)
    try:
        outcome, g.docos_quota_address_hash = _reserve_export_quota(g.docos_quota_day, quota_id, address)
    except sqlite3.Error:
        if _is_production():
            return make_response("Export quota protection is temporarily unavailable. Please try again shortly.", 503)
        raise
    if outcome == "address_limit":
        return make_response(
            "Too many browsers on your network have exported from DocOS today. If your browser blocks cookies, allow them "
            "for this site. Otherwise, try again tomorrow or use another network.",
            429,
        )
    if outcome == "browser_limit":
        return make_response(
            f"You have used all {FREE_EXPORTS_PER_DAY} of today's exports. "
            + ("Upgrade to Pro for unlimited exports." if _payments_enabled() else "You can export again tomorrow."),
            429,
        )
    g.docos_quota_reserved = True
    return None


@app.after_request
def _settle_export_quota(response):
    if response.status_code >= 400 and getattr(g, "docos_quota_reserved", False):
        try:
            _release_export_quota(g.docos_quota_day, g.docos_quota_id, g.docos_quota_address_hash)
        except sqlite3.Error:
            app.logger.exception("quota_release_failed")
    return response


@app.before_request
def _isolate_document_processing():
    endpoint = request.endpoint or ""
    if (
        request.method != "POST"
        or not _env_flag("DOCOS_ISOLATE_PROCESSING", _is_production())
        or _env_flag("DOCOS_PROCESSOR_CHILD")
        or endpoint not in TOOL_ENDPOINTS.keys() | PREVIEW_ENDPOINTS
        or endpoint in NON_ISOLATED_TOOL_ENDPOINTS
    ):
        return None
    if endpoint in PRO_TOOL_ENDPOINTS and _batch_needs_pro() and not _read_entitlement_token(request.form.get("entitlement_token", "")):
        return None
    return _isolated_processing_response()


@app.after_request
def _security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Embedder-Policy", "require-corp")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "frame-src 'self' blob:; "
        "img-src 'self' data: blob:; "
        "object-src 'none'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "connect-src 'self'"
        # On a copy opened over plain HTTP this would send every script and style to an HTTPS address
        # that does not exist. Safari does so even for localhost.
        + ("; upgrade-insecure-requests" if request.is_secure or _env_flag("DOCOS_FORCE_HSTS") else ""),
    )
    if request.is_secure or _env_flag("DOCOS_FORCE_HSTS"):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    response.headers.setdefault("Cache-Control", "no-store")
    if getattr(g, "docos_quota_token", None):
        response.set_cookie(
            "docos_quota",
            g.docos_quota_token,
            max_age=90 * 24 * 60 * 60,
            secure=request.is_secure or _env_flag("DOCOS_FORCE_HSTS"),
            httponly=True,
            samesite="Lax",
        )
    return response


@app.after_request
def _seo_metadata(response):
    if response.mimetype != "text/html" or response.direct_passthrough:
        return response
    html = response.get_data(as_text=True)
    if "theme-init.js" not in html and "</head>" in html:
        theme_boot = '<script src="/static/theme-init.js?v=docos-theme-1"></script>'
        html = html.replace("</head>", f"    {theme_boot}\n  </head>", 1)
        response.set_data(html)
        response.headers["Content-Length"] = str(len(response.get_data()))
    tags = _seo_head_tags(request.path)
    if not tags:
        return response
    html = response.get_data(as_text=True)
    seo = _seo_for_path(request.path)
    if seo and "<title>" in html:
        title, _description = seo
        html = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", html, count=1, flags=re.IGNORECASE | re.DOTALL)
    if tags not in html and "</head>" in html:
        html = html.replace("</head>", f"    {tags}\n  </head>", 1)
        response.set_data(html)
        response.headers["Content-Length"] = str(len(response.get_data()))
    return response


@app.after_request
def _monetization_assets(response):
    if response.mimetype != "text/html" or response.direct_passthrough:
        return response
    html = response.get_data(as_text=True)
    if "data-docos-icons" not in html and "</head>" in html:
        app_head = (
            f'<link rel="icon" href="{request.script_root}/favicon.ico" sizes="any" data-docos-icons>\n'
            f'    <link rel="icon" href="{request.script_root}/static/favicon-32.png" type="image/png" sizes="32x32">\n'
            f'    <link rel="icon" href="{request.script_root}/static/docos-mark.svg" type="image/svg+xml">\n'
            f'    <link rel="apple-touch-icon" href="{request.script_root}/static/apple-touch-icon.png" sizes="180x180">\n'
            f'    <link rel="manifest" href="{request.script_root}/static/manifest.webmanifest">\n'
            '    <meta name="theme-color" content="#ffffff" data-docos-theme-color>'
        )
        html = html.replace("</head>", f"    {app_head}\n  </head>", 1)
    seo_body = _seo_body_section(request.path)
    if seo_body and "seo-panel" not in html and "</main>" in html:
        html = html.replace("</main>", f"{seo_body}\n    </main>", 1)
    if "</body>" not in html or "usage-limits.js" in html:
        response.set_data(html)
        response.headers["Content-Length"] = str(len(response.get_data()))
        return response
    script = (
        f'    <script src="{request.script_root}/static/site-shell.js?v=docos-shell-6" data-source-url="{escape(_source_url())}" data-pro="{int(_free_limits_enabled())}" data-batch="{int(_batch_listed())}"></script>\n'
        f'    <script src="{request.script_root}/static/theme-toggle.js?v=docos-theme-2"></script>\n'
        f'    <script src="{request.script_root}/static/submit-state.js?v=docos-submit-2"></script>\n'
        f'    <script src="{request.script_root}/static/sample-file.js?v=docos-sample-2"></script>\n'
        f'    <script src="{request.script_root}/static/usage-limits.js?v=docos-pro-4" data-limits="{int(_free_limits_enabled())}" data-daily-limit="{FREE_EXPORTS_PER_DAY}" data-payments="{int(_payments_enabled())}"></script>\n'
    )
    html = html.replace("</body>", f"{script}  </body>", 1)
    response.set_data(html)
    response.headers["Content-Length"] = str(len(response.get_data()))
    return response


@app.after_request
def _analytics(response):
    endpoint = request.endpoint or ""
    if endpoint in {
        "static",
        "favicon",
        "health",
        "robots_txt",
        "sitemap_xml",
        "analytics",
        "analytics_csv",
        "sample_pdf",
        "admin_licenses",
        "create_license",
        "revoke_license",
        "verify_license",
        "license_status",
        "license_recover",
        "license_redeem_recovery",
        "checkout_start",
        "checkout_redeem",
        "billing_portal",
        "stripe_webhook",
        "lemonsqueezy_webhook",
        "fulfill_payment",
    }:
        return response
    if response.status_code >= 500:
        return response
    if request.method == "GET" and response.mimetype == "text/html":
        _track_analytics("page_view", request.path)
    if request.method == "POST" and endpoint in TOOL_ENDPOINTS:
        event = "tool_success" if response.status_code < 400 else "tool_error"
        _track_analytics(event, request.path, TOOL_ENDPOINTS[endpoint])
    return response


@app.errorhandler(404)
def _page_not_found(error):
    if request.method != "GET" or request.path.startswith(("/api/", "/static/")):
        return error
    return render_template("not_found.html"), 404


@app.errorhandler(413)
def _payload_too_large(_error):
    _operational_event("upload_rejected", level="warning", endpoint=request.path, status=413)
    return make_response(f"Upload is too large. Keep each request under {MAX_UPLOAD_MB} MB.", 413)


def _clean_download_filename(value, fallback, extension):
    extension = extension if extension.startswith(".") else f".{extension}"
    raw_name = str(value or fallback)
    raw_name = raw_name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f:*?\"<>|]+", "-", raw_name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    fallback_name = fallback if fallback.lower().endswith(extension) else f"{fallback}{extension}"
    if not name:
        name = fallback_name
    if not name.lower().endswith(extension):
        name += extension
    return name


def _clean_output_filename(value):
    return _clean_download_filename(value, "orderly-bundle.pdf", ".pdf")


def _default_header(filename, index):
    stem = Path(filename).stem
    label = re.sub(r"[-_]+", " ", stem).strip().title() or f"Document {index}"
    letter = chr(64 + index) if 1 <= index <= 26 else str(index)
    return f"Annexure {letter} - {label}"


def _safe_pdf_filename(filename):
    if not filename.lower().endswith(".pdf"):
        raise ValueError(f"{filename} is not a PDF.")
    # secure_filename drops every non-Latin letter, so a name can end up empty.
    stem = secure_filename(filename[:-4]) or "document"
    return f"{stem}.pdf"


def _unique_filename(filename, used, separator="-"):
    """Return a name not in ``used``, ignoring case, and record it there."""
    path = Path(filename)
    candidate = filename
    number = 2
    while candidate.lower() in used:
        candidate = f"{path.stem}{separator}{number}{path.suffix}"
        number += 1
    used.add(candidate.lower())
    return candidate


def _uploaded_pdfs(files):
    pdfs = []
    used = set()
    for item in files:
        if not item or not item.filename:
            continue
        pdfs.append((_unique_filename(_safe_pdf_filename(item.filename), used), item))
    if not pdfs:
        raise ValueError("Upload at least one PDF.")
    return pdfs


def _clean_image_pdf_filename(value):
    return _clean_download_filename(value, "images.pdf", ".pdf")


def _target_size_bytes(form):
    try:
        amount = float(form.get("target_size") or 2)
    except ValueError as exc:
        raise ValueError("Enter a valid target file size.") from exc

    unit = (form.get("target_unit") or "MB").upper()
    multiplier = 1024 * 1024 if unit == "MB" else 1024
    target = int(amount * multiplier)
    if target < MIN_TARGET_BYTES:
        raise ValueError("Target size must be at least 40 KB.")
    if target > MAX_TARGET_BYTES:
        raise ValueError("Target size must be 100 MB or smaller.")
    return target


def _optional_target_size_bytes(form):
    value = (form.get("target_size") or "").strip()
    if not value:
        return None
    return _target_size_bytes(form)


def _uploaded_images(files):
    images = []
    for item in files:
        if not item or not item.filename:
            continue
        filename = secure_filename(item.filename)
        if Path(filename).suffix.lower() not in IMAGE_EXTENSIONS:
            raise ValueError(f"{item.filename} is not a supported image file.")
        try:
            image = _open_uploaded_image(item.stream)
            image.verify()
            item.stream.seek(0)
            image = _open_uploaded_image(item.stream)
            image = ImageOps.exif_transpose(image)
            images.append((filename, _to_rgb(image)))
        except Exception as exc:
            raise ValueError(f"Could not read {item.filename} as an image.") from exc
    if not images:
        raise ValueError("Upload at least one image.")
    return images


def _center_crop_to_ratio(image, ratio):
    current_ratio = image.width / image.height
    if abs(current_ratio - ratio) < 0.01:
        return image.copy()

    if current_ratio > ratio:
        new_width = max(1, int(image.height * ratio))
        left = (image.width - new_width) // 2
        box = (left, 0, left + new_width, image.height)
    else:
        new_height = max(1, int(image.width / ratio))
        top = (image.height - new_height) // 2
        box = (0, top, image.width, top + new_height)
    return image.crop(box)


def _prepare_press_images(images, form):
    rotations = form.getlist("rotate_degrees")
    crop_modes = form.getlist("crop_mode")
    crop_ratios = {
        "original": None,
        "square": 1,
        "portrait": 4 / 5,
        "landscape": 16 / 9,
    }
    prepared = []

    for index, (filename, image) in enumerate(images):
        crop_mode = crop_modes[index] if index < len(crop_modes) else "original"
        if crop_mode not in crop_ratios:
            raise ValueError("Choose a valid crop option.")

        try:
            degrees = int(rotations[index] if index < len(rotations) else 0)
        except ValueError as exc:
            raise ValueError("Choose a valid image rotation.") from exc
        if degrees not in {0, 90, 180, 270}:
            raise ValueError("Image rotation must be 0, 90, 180, or 270 degrees.")

        processed = image.rotate(-degrees, expand=True) if degrees else image.copy()
        ratio = crop_ratios[crop_mode]
        if ratio:
            processed = _center_crop_to_ratio(processed, ratio)
        prepared.append((filename, _to_rgb(processed)))

    return prepared


def _to_rgb(image):
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        background = Image.new("RGB", image.size, "white")
        background.paste(image.convert("RGBA"), mask=image.convert("RGBA").split()[-1])
        return background
    return image.convert("RGB")


def _scaled_images(images, scale):
    scaled = []
    for image in images:
        if scale >= 0.999:
            scaled.append(image.copy())
            continue
        width = max(1, int(image.width * scale))
        height = max(1, int(image.height * scale))
        scaled.append(image.resize((width, height), Image.Resampling.LANCZOS))
    return scaled


def _images_to_pdf_bytes(images, quality, scale):
    pages = _scaled_images(images, scale)
    output = BytesIO()
    first, rest = pages[0], pages[1:]
    first.save(
        output,
        format="PDF",
        save_all=True,
        append_images=rest,
        quality=quality,
        optimize=True,
        resolution=100.0,
    )
    return output.getvalue()


def _optimized_image_pdf(images, target_bytes):
    original_images = [image for _, image in images]
    best = None
    best_size = None
    best_under_target = None

    scale = 1.0
    for _ in range(10):
        low, high = 18, 92
        for _ in range(7):
            quality = (low + high) // 2
            candidate = _images_to_pdf_bytes(original_images, quality, scale)
            size = len(candidate)

            if best is None or size < best_size:
                best = candidate
                best_size = size

            if size <= target_bytes:
                best_under_target = candidate
                low = quality + 1
            else:
                high = quality - 1

        if best_under_target is not None:
            return best_under_target

        largest_edge = max(max(image.size) for image in original_images) * scale
        if largest_edge <= 360:
            break
        scale *= 0.82

    return best


def _clean_tool_pdf_filename(value, fallback):
    return _clean_download_filename(value, fallback, ".pdf")


def _uploaded_single_pdf(file_storage):
    if not file_storage or not file_storage.filename:
        raise ValueError("Upload a PDF.")
    _safe_pdf_filename(file_storage.filename)
    data = file_storage.read()
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{file_storage.filename} does not look like a valid PDF.")
    return BytesIO(data)


def _reader_from_pdf(file_storage, password=None):
    return _reader_from_pdf_bytes(_uploaded_pdf_bytes(file_storage), password)


def _reader_from_pdf_bytes(pdf_bytes, password=None):
    reader = PdfReader(BytesIO(pdf_bytes))
    if reader.is_encrypted:
        if not password:
            raise ValueError("This PDF is encrypted. Enter the current password.")
        result = reader.decrypt(password)
        if result == 0:
            raise ValueError("The password did not unlock this PDF.")
    _validate_pdf_page_count(len(reader.pages))
    return reader


def _unlocked_pdf_bytes(pdf_bytes, password=None):
    """Return bytes that tools without password support can open."""
    if b"/Encrypt" not in pdf_bytes:
        return pdf_bytes
    reader = _reader_from_pdf_bytes(pdf_bytes, password)
    if not reader.is_encrypted:
        return pdf_bytes
    return _write_pdf(PdfWriter(clone_from=reader)).getvalue()


def _lock_password(form):
    password = form.get("password") or ""
    if not password:
        raise ValueError("Enter a password.")
    if password != (form.get("confirm_password") or ""):
        raise ValueError("Passwords do not match.")
    if len(password) < MIN_LOCK_PASSWORD_LENGTH:
        raise ValueError(f"Use a password with at least {MIN_LOCK_PASSWORD_LENGTH} characters.")
    return password


def _locked_pdf(reader, password):
    writer = PdfWriter(clone_from=reader)
    writer.encrypt(password, algorithm="AES-256")
    return _write_pdf(writer)


def _send_pdf_bytes(output, filename):
    return send_file(
        output,
        mimetype=PDF_MIME_TYPE,
        as_attachment=True,
        download_name=filename,
    )


def _parse_page_ranges(value, total_pages):
    value = (value or "").strip()
    if not value:
        raise ValueError("Enter page ranges such as 1-3, 5, 8-10.")
    sections = []
    seen = set()
    for raw_part in value.split(","):
        part = raw_part.strip()
        if not part:
            continue
        if "-" in part:
            start_text, end_text = [item.strip() for item in part.split("-", 1)]
            if not start_text.isdigit() or not end_text.isdigit():
                raise ValueError(f"Invalid page range: {part}")
            start, end = int(start_text), int(end_text)
        else:
            if not part.isdigit():
                raise ValueError(f"Invalid page number: {part}")
            start = end = int(part)
        if start < 1 or end < start or end > total_pages:
            raise ValueError(f"Range {part} is outside this PDF's {total_pages} pages.")
        pages = list(range(start - 1, end))
        sections.append((part, pages))
        seen.update(pages)
    if not sections:
        raise ValueError("Enter at least one valid page range.")
    return sections


def _parse_page_sequence(value, total_pages, *, default_all=False, label="pages"):
    value = (value or "").strip().lower()
    if value == "all":
        value = ""
        default_all = True
    if not value:
        return list(range(total_pages)) if default_all else []

    pages = []
    for raw_part in value.split(","):
        part = raw_part.strip()
        if not part:
            continue
        if "-" in part:
            start_text, end_text = [item.strip() for item in part.split("-", 1)]
            if not start_text.isdigit() or not end_text.isdigit():
                raise ValueError(f"Invalid {label} range: {part}")
            start, end = int(start_text), int(end_text)
            if start < 1 or end < 1 or start > total_pages or end > total_pages:
                raise ValueError(f"Range {part} is outside this PDF's {total_pages} pages.")
            step = 1 if end >= start else -1
            pages.extend(range(start - 1, end - 1 + step, step))
        else:
            if not part.isdigit():
                raise ValueError(f"Invalid {label} number: {part}")
            page = int(part)
            if page < 1 or page > total_pages:
                raise ValueError(f"Page {page} is outside this PDF's {total_pages} pages.")
            pages.append(page - 1)
    return pages


def _rotation_targets(form, total_pages):
    rotations = {}
    for key, degrees in (("rotate_right", 90), ("rotate_left", -90), ("rotate_180", 180)):
        for page_index in _parse_page_sequence(form.get(key), total_pages, label=key.replace("_", " ")):
            rotations[page_index] = degrees
    return rotations


def _organized_pdf(reader, form):
    total_pages = len(reader.pages)
    page_order = _parse_page_sequence(form.get("page_order"), total_pages, default_all=True, label="page order")
    remove_pages = set(_parse_page_sequence(form.get("remove_pages"), total_pages, label="remove pages"))
    rotations = _rotation_targets(form, total_pages)

    if remove_pages:
        page_order = [page_index for page_index in page_order if page_index not in remove_pages]
    if not page_order:
        raise ValueError("Your settings remove every page. Keep at least one page.")

    writer = PdfWriter()
    _append_pdf_pages(writer, reader, page_order)
    if reader.metadata:
        writer.add_metadata(dict(reader.metadata))
    for page, page_index in zip(writer.pages, page_order, strict=True):
        if page_index in rotations:
            page.rotate(rotations[page_index])
    return _write_pdf(writer), len(page_order), total_pages


def _rotated_pdf(reader, form):
    total_pages = len(reader.pages)
    pages = set(_parse_page_sequence(form.get("pages"), total_pages, default_all=True, label="pages to rotate"))
    if not pages:
        raise ValueError("Choose at least one page to rotate.")
    try:
        degrees = int(form.get("degrees") or 90)
    except ValueError as exc:
        raise ValueError("Choose a valid rotation.") from exc
    if degrees not in {90, 180, 270}:
        raise ValueError("Choose 90, 180, or 270 degrees.")

    writer = PdfWriter(clone_from=reader)
    for page_index in pages:
        writer.pages[page_index].rotate(degrees)
    return _write_pdf(writer), len(pages), total_pages


def _crop_margin(form, key):
    try:
        value = float(form.get(key) or 0)
    except ValueError as exc:
        raise ValueError(f"{key.replace('_', ' ').title()} must be a number.") from exc
    if value < 0:
        raise ValueError("Crop margins cannot be negative.")
    if value > 1440:
        raise ValueError("Crop margins must be 1440 points or less.")
    return value


def _cropped_pdf(reader, form):
    total_pages = len(reader.pages)
    pages = set(_parse_page_sequence(form.get("pages"), total_pages, default_all=True, label="pages to crop"))
    if not pages:
        raise ValueError("Choose at least one page to crop.")

    uniform = _crop_margin(form, "margin")
    margins = {
        "left": _crop_margin(form, "left_margin") if form.get("left_margin") else uniform,
        "right": _crop_margin(form, "right_margin") if form.get("right_margin") else uniform,
        "top": _crop_margin(form, "top_margin") if form.get("top_margin") else uniform,
        "bottom": _crop_margin(form, "bottom_margin") if form.get("bottom_margin") else uniform,
    }
    if not any(margins.values()):
        raise ValueError("Enter at least one crop margin.")

    writer = PdfWriter(clone_from=reader)
    for page_index in pages:
        page = writer.pages[page_index]
        width, height, matrix = _visible_page_geometry(page)
        if width - margins["left"] - margins["right"] < 36 or height - margins["top"] - margins["bottom"] < 36:
            raise ValueError("Crop margins leave less than 36 points of visible page area.")
        to_page = Transformation(matrix)
        x1, y1 = to_page.apply_on((margins["left"], margins["bottom"]))
        x2, y2 = to_page.apply_on((width - margins["right"], height - margins["top"]))
        page.cropbox = RectangleObject((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
    output = _write_pdf(writer)
    if form.get("crop_mode") == "permanent":
        output = BytesIO(_rasterized_pdf_bytes(output.getvalue(), scale=2.0, quality=88))
    return output, len(pages), total_pages


METADATA_FIELDS = {
    "title": "/Title",
    "author": "/Author",
    "subject": "/Subject",
    "keywords": "/Keywords",
    "creator": "/Creator",
    "producer": "/Producer",
}


def _metadata_payload(reader):
    metadata = reader.metadata or {}
    return {
        key: str(metadata.get(pdf_key, "") or "")
        for key, pdf_key in METADATA_FIELDS.items()
    }


def _updated_metadata_pdf(reader, form):
    clear_empty = form.get("clear_empty") == "on"
    existing = dict(reader.metadata or {})
    for pdf_key in METADATA_FIELDS.values():
        if clear_empty or (form.get(pdf_key.strip("/").lower()) or "").strip():
            existing.pop(pdf_key, None)

    updates = {}
    for form_key, pdf_key in METADATA_FIELDS.items():
        value = (form.get(form_key) or "").strip()
        if value:
            updates[pdf_key] = value

    writer = PdfWriter(clone_from=reader)
    # The XMP packet repeats the old values, which would undo an edit or removal.
    writer.xmp_metadata = None
    writer.metadata = {**existing, **updates}
    return _write_pdf(writer), len(reader.pages), _metadata_payload(reader)


def _cleaned_pdf(reader, form):
    remove_annotations = form.get("remove_annotations") == "on"
    keep_minimal_metadata = form.get("keep_minimal_metadata") == "on"
    annotations_removed = sum(1 for page in reader.pages if remove_annotations and "/Annots" in page)

    # Copying pages leaves document-level data behind: metadata, scripts and attachments.
    writer = PdfWriter()
    excluded_fields = ("/B", "/Annots") if remove_annotations else ("/B",)
    _append_pdf_pages(writer, reader, excluded_fields=excluded_fields)
    if keep_minimal_metadata:
        writer.add_metadata({"/Producer": "DocOS"})
    return _write_pdf(writer), len(reader.pages), annotations_removed


def _extracted_pdf_text(reader, form):
    include_page_headers = form.get("include_page_headers") == "on"
    page_chunks = []
    pages_with_text = 0
    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages_with_text += 1
        if include_page_headers:
            page_chunks.append(f"--- Page {index} ---\n{text}".strip())
        else:
            page_chunks.append(text)
    body = "\n\n".join(chunk for chunk in page_chunks if chunk).strip()
    if not body:
        raise ValueError("No selectable text was found. For scanned PDFs, run OCR first and then extract text.")
    output = BytesIO(body.encode("utf-8"))
    output.seek(0)
    return output, len(reader.pages), pages_with_text


FORM_FIELD_TYPES = {
    "/Tx": "text",
    "/Btn": "button",
    "/Ch": "choice",
    "/Sig": "signature",
}


def _pdf_form_fields(reader):
    fields = reader.get_fields() or {}
    payload = []
    for name, field in sorted(fields.items(), key=lambda item: item[0].lower()):
        raw_type = str(field.get("/FT", "") or "")
        value = field.get("/V", "")
        if value is None:
            value = ""
        payload.append(
            {
                "name": name,
                "type": FORM_FIELD_TYPES.get(raw_type, raw_type.strip("/") or "field"),
                "value": str(value),
            }
        )
    return payload


def _filled_pdf(reader, form):
    raw_values = (form.get("field_values") or "").strip()
    if not raw_values:
        raise ValueError("Inspect the PDF form and enter at least one field value.")
    try:
        values = json.loads(raw_values)
    except json.JSONDecodeError as exc:
        raise ValueError("Field values must be valid JSON.") from exc
    if not isinstance(values, dict):
        raise ValueError("Field values must be a JSON object.")
    fields = reader.get_fields() or {}
    if not fields:
        raise ValueError("No fillable AcroForm fields were found in this PDF.")
    clean_values = {
        str(key): "" if value is None else str(value)
        for key, value in values.items()
        if str(key) in fields
    }
    if not clean_values:
        raise ValueError("Enter values for at least one field found in the PDF.")

    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    writer.set_need_appearances_writer(True)
    for page in writer.pages:
        writer.update_page_form_field_values(page, clean_values)
    return _write_pdf(writer), len(reader.pages), len(clean_values)


def _merge_uploaded_pdfs(files, password=None):
    pdfs = _uploaded_pdfs(files)
    writer = PdfWriter()
    for _, upload in pdfs:
        try:
            reader = _reader_from_pdf(upload, password)
        except ValueError as exc:
            raise ValueError(f"{upload.filename}: {exc}") from exc
        _use_direct_destinations(reader)
        _append_pdf_pages(writer, reader)
    return _write_pdf(writer)


def _split_pdf_to_zip(reader, ranges, base_name):
    archive = BytesIO()
    used = set()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for label, pages in ranges:
            writer = PdfWriter()
            _append_pdf_pages(writer, reader, pages)
            pdf_data = _write_pdf(writer)
            safe_label = re.sub(r"[^0-9A-Za-z_-]+", "_", label).strip("_") or "pages"
            entry_name = _unique_filename(f"{base_name}-{safe_label}.pdf", used, separator="-copy-")
            zf.writestr(entry_name, pdf_data.getvalue())
    archive.seek(0)
    return archive


def _uploaded_pdf_bytes(file_storage, password=None, *, unlock=False):
    data = _uploaded_single_pdf(file_storage).getvalue()
    return _unlocked_pdf_bytes(data, password) if unlock else data


def _uploaded_batch_pdf_items(files):
    pdfs = []
    used = set()
    for item in files:
        if not item or not item.filename:
            continue
        filename = _unique_filename(_safe_pdf_filename(item.filename), used)
        data = item.read()
        if not data.startswith(b"%PDF"):
            raise ValueError(f"{item.filename} does not look like a valid PDF.")
        pdfs.append((filename, data))
    if not pdfs:
        raise ValueError("Upload at least one PDF.")
    if len(pdfs) > 25:
        raise ValueError("Batch workflows support up to 25 PDFs at a time.")
    return pdfs


def _watch_pdf_items(source_folder):
    source = Path(source_folder or "").expanduser()
    try:
        source = source.resolve(strict=True)
    except OSError as exc:
        raise ValueError("Choose an existing local source folder.") from exc
    if not source.is_dir():
        raise ValueError("Choose an existing local source folder.")

    pdfs = []
    used = set()
    for path in sorted(source.iterdir(), key=lambda item: item.name.lower()):
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".pdf":
            continue
        data = path.read_bytes()
        if not data.startswith(b"%PDF"):
            continue
        pdfs.append((_unique_filename(_safe_pdf_filename(path.name), used), data))
        if len(pdfs) >= 25:
            break
    if not pdfs:
        raise ValueError("No valid PDFs were found in that folder.")
    return source, pdfs


def _watch_output_folder(output_folder):
    output = Path(output_folder or "").expanduser()
    try:
        output = output.resolve()
    except OSError as exc:
        raise ValueError("Choose a valid local output folder.") from exc
    output.mkdir(parents=True, exist_ok=True)
    if not output.is_dir():
        raise ValueError("Choose a valid local output folder.")

    timestamp = time.strftime("%Y%m%d-%H%M%S")
    run_folder = output / f"docos-watch-{timestamp}-{secrets.token_hex(3)}"
    run_folder.mkdir()
    return run_folder


def _open_rendered_pdf(pdf_bytes):
    document = pdfium.PdfDocument(pdf_bytes)
    # Without this, PDFium leaves filled form fields out of the rendered page.
    document.init_forms()
    return document


def _page_jpeg(page, scale, quality, paint=None):
    """Render one page to JPEG and free its pixels at once. A large page uses tens of megabytes while open."""
    bitmap = page.render(scale=scale)
    try:
        with bitmap.to_pil() as source, source.convert("RGB") as image:
            if paint:
                paint(image)
            output = BytesIO()
            image.save(output, format="JPEG", quality=quality, optimize=True)
    finally:
        bitmap.close()
    output.seek(0)
    return output


def _draw_page_jpeg(pdf, jpeg, width, height):
    """Place a JPEG without decoding it. ReportLab embeds a .jpg file as is, but unpacks an in-memory image."""
    with tempfile.NamedTemporaryFile(prefix="docos-page-", suffix=".jpg") as page_file:
        page_file.write(jpeg.getbuffer())
        page_file.flush()
        pdf.drawImage(page_file.name, 0, 0, width=width, height=height)


def _render_pdf_pages_to_jpg_entries(pdf_bytes, scale=2.0, quality=88):
    entries = []
    document = _open_rendered_pdf(pdf_bytes)
    try:
        _validate_pdf_page_count(len(document))
        for index in range(len(document)):
            page = document[index]
            try:
                entries.append((f"page-{index + 1}.jpg", _page_jpeg(page, scale, quality).getvalue()))
            finally:
                page.close()
    finally:
        document.close()
    return entries


def _render_pdf_pages_to_jpg_zip(pdf_bytes, scale=2.0, quality=88):
    archive = BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, data in _render_pdf_pages_to_jpg_entries(pdf_bytes, scale=scale, quality=quality):
            zf.writestr(filename, data)
    archive.seek(0)
    return archive


def _optimize_pdf_streams(reader):
    writer = PdfWriter(clone_from=reader)
    for page in writer.pages:
        page.compress_content_streams()
    output = _write_pdf(writer)
    return output.getvalue()


def _rasterized_pdf_bytes(pdf_bytes, scale, quality):
    document = _open_rendered_pdf(pdf_bytes)
    output = BytesIO()
    pdf = rl_canvas.Canvas(output)
    try:
        _validate_pdf_page_count(len(document))
        for index in range(len(document)):
            page = document[index]
            page_width, page_height = page.get_size()
            image_output = _page_jpeg(page, scale, quality)

            pdf.setPageSize((page_width, page_height))
            _draw_page_jpeg(pdf, image_output, page_width, page_height)
            pdf.showPage()
            page.close()
    finally:
        pdf.save()
        document.close()
    output.seek(0)
    return output.getvalue()


def _flattened_pdf_bytes(pdf_bytes, form):
    scale = _float_form(form, "scale", 1.6, 0.75, 3.0)
    quality = _int_form(form, "quality", 82, 40, 95)
    return _rasterized_pdf_bytes(pdf_bytes, scale=scale, quality=quality)


def _redaction_items(form):
    raw = (form.get("redactions") or "").strip()
    if not raw:
        raise ValueError("Add at least one redaction rectangle.")
    try:
        items = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Redactions must be valid JSON.") from exc
    if not isinstance(items, list):
        raise ValueError("Redactions must be a JSON array.")

    redactions = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each redaction must be an object.")
        try:
            page = int(item.get("page", 1))
            x = float(item.get("x", 0))
            y = float(item.get("y", 0))
            width = float(item.get("width", 0))
            height = float(item.get("height", 0))
        except (TypeError, ValueError) as exc:
            raise ValueError("Redaction values must be numeric.") from exc
        if page < 1:
            raise ValueError("Redaction page numbers start at 1.")
        if width <= 0 or height <= 0:
            raise ValueError("Redaction width and height must be greater than 0.")
        if x < 0 or y < 0 or x + width > 100 or y + height > 100:
            raise ValueError("Redaction coordinates must stay within the page percentage grid.")
        redactions.append({"page": page, "x": x, "y": y, "width": width, "height": height})
    return redactions


def _redacted_pdf_bytes(pdf_bytes, form):
    scale = _float_form(form, "scale", 1.8, 0.75, 3.0)
    quality = _int_form(form, "quality", 88, 45, 95)
    redactions = _redaction_items(form)
    redactions_by_page = defaultdict(list)
    for item in redactions:
        redactions_by_page[item["page"]].append(item)

    document = _open_rendered_pdf(pdf_bytes)
    output = BytesIO()
    pdf = rl_canvas.Canvas(output)
    try:
        page_count = len(document)
        for page_number in redactions_by_page:
            if page_number > page_count:
                raise ValueError(f"Redaction page {page_number} is outside this PDF's {page_count} pages.")
        for index in range(page_count):
            page_number = index + 1
            page = document[index]
            try:
                page_width, page_height = page.get_size()
                page_items = redactions_by_page.get(page_number, [])

                def cover(image, items=page_items):
                    draw = ImageDraw.Draw(image)
                    for item in items:
                        left = image.width * (item["x"] / 100)
                        top = image.height * (item["y"] / 100)
                        right = left + image.width * (item["width"] / 100)
                        bottom = top + image.height * (item["height"] / 100)
                        draw.rectangle([left, top, right, bottom], fill="black")

                image_output = _page_jpeg(page, scale, quality, paint=cover)
                pdf.setPageSize((page_width, page_height))
                _draw_page_jpeg(pdf, image_output, page_width, page_height)
                pdf.showPage()
            finally:
                page.close()
    finally:
        pdf.save()
        document.close()
    output.seek(0)
    return output.getvalue(), len(redactions), page_count


def _redaction_preview_pages(pdf_bytes, scale=1.2, quality=82):
    document = _open_rendered_pdf(pdf_bytes)
    pages = []
    try:
        _validate_pdf_page_count(len(document), min(MAX_PDF_PAGES, MAX_PREVIEW_PAGES))
        for index in range(len(document)):
            page = document[index]
            try:
                page_width, page_height = page.get_size()
                image_output = _page_jpeg(page, scale, quality)
                encoded = base64.b64encode(image_output.getvalue()).decode("ascii")
                pages.append(
                    {
                        "page": index + 1,
                        "width": page_width,
                        "height": page_height,
                        "image": f"data:image/jpeg;base64,{encoded}",
                    }
                )
            finally:
                page.close()
    finally:
        document.close()
    if not pages:
        raise ValueError("This PDF does not contain pages that can be previewed.")
    return pages


def _previewable_pdf_bytes(file_storage, password=None):
    data = _uploaded_pdf_bytes(file_storage)
    _reader_from_pdf_bytes(data, password)
    return _unlocked_pdf_bytes(data, password)


def _validate_pdf_page_count(page_count, limit=None):
    limit = MAX_PDF_PAGES if limit is None else limit
    if page_count > limit:
        raise ValueError(f"DocOS supports up to {limit} pages per PDF. Split this document into smaller parts and try again.")


def _compress_pdf_bytes(pdf_bytes, mode, target_bytes=None):
    reader = PdfReader(BytesIO(pdf_bytes))
    if reader.is_encrypted:
        raise ValueError("Unlock this PDF before compressing it.")
    _validate_pdf_page_count(len(reader.pages))
    if target_bytes and len(pdf_bytes) <= target_bytes:
        return pdf_bytes

    presets = {
        "balanced": [(1.6, 72), (1.4, 66), (1.25, 60)],
        "small": [(1.3, 58), (1.15, 52), (1.0, 46)],
        "smallest": [(1.05, 46), (0.9, 40), (0.75, 34)],
    }
    large_job = len(pdf_bytes) >= LARGE_COMPRESSION_BYTES or len(reader.pages) >= LARGE_COMPRESSION_PAGES
    candidates = [(pdf_bytes, len(pdf_bytes))]

    # Keep Standard vector-based. For raster modes, large jobs skip this
    # additional full-document rewrite and go directly to the selected pass.
    if mode == "standard" or not large_job:
        standard = _optimize_pdf_streams(reader)
        candidates.append((standard, len(standard)))
        if mode == "standard" and not target_bytes:
            return standard
        if target_bytes and len(standard) <= target_bytes:
            return standard

    raster_presets = presets.get(mode, presets["balanced"])
    if not target_bytes:
        raster_presets = raster_presets[:1]
    else:
        target_ratio = target_bytes / max(len(pdf_bytes), 1)
        start_index = 0 if target_ratio >= 0.65 else 1 if target_ratio >= 0.35 else 2
        raster_presets = raster_presets[start_index:]
        if large_job:
            raster_presets = raster_presets[:1]

    for scale, quality in raster_presets:
        candidate = _rasterized_pdf_bytes(pdf_bytes, scale=scale, quality=quality)
        candidates.append((candidate, len(candidate)))
        if target_bytes and len(candidate) <= target_bytes:
            return candidate

    if target_bytes:
        under_target = [item for item in candidates if item[1] <= target_bytes]
        if under_target:
            return max(under_target, key=lambda item: item[1])[0]
    return min(candidates, key=lambda item: item[1])[0]


def _pdf_to_docx_bytes(reader):
    document = Document()
    document.add_heading("Converted PDF", level=1)
    document.add_paragraph(
        "This DOCX was generated from extracted PDF text. Complex layouts, tables, forms, and scanned pages may need manual cleanup."
    )

    for index, page in enumerate(reader.pages, start=1):
        if index > 1:
            document.add_page_break()
        document.add_heading(f"Page {index}", level=2)
        text = (page.extract_text() or "").strip()
        if text:
            for block in text.splitlines():
                block = block.strip()
                if block:
                    document.add_paragraph(block)
        else:
            document.add_paragraph("No selectable text was found on this page.")

    output = BytesIO()
    document.save(output)
    output.seek(0)
    return output


def _pdf_to_docx_data(pdf_bytes, password=None):
    reader = _reader_from_pdf_bytes(pdf_bytes, password)
    output = _pdf_to_docx_bytes(reader)
    return output.getvalue()


def _soffice_path():
    return shutil.which("soffice") or shutil.which("libreoffice")


def _ocrmypdf_path():
    return shutil.which("ocrmypdf")


def _tool_description(tool):
    if tool["name"] == "Convert" and not _soffice_path():
        return "Turn PDFs into JPG images or editable Word text, or extract their images."
    return tool["description"]


def _tool_caption(tool):
    if tool["name"] == "Convert" and _soffice_path():
        return "Between PDF, pictures, Word and PowerPoint."
    return tool["caption"]


def _tool_listed(slug):
    """Leave a tool out of menus, search and the sitemap when this host cannot offer it."""
    if slug == "/batch":
        return _batch_listed()
    return slug != "/ocr-pdf" or bool(_ocrmypdf_path())


# Looked up on each call, so a newly installed engine shows its tools without a code change.
app.jinja_env.globals["ocr_installed"] = lambda: bool(_ocrmypdf_path())
app.jinja_env.globals["office_installed"] = lambda: bool(_soffice_path())
app.jinja_env.globals["batch_listed"] = _batch_listed
app.jinja_env.globals["batch_offer_end"] = lambda: (last_day := _batch_offer_end()) and _long_date(last_day)


def _home_groups():
    """Return the front page's tools by group, without tools this host cannot run."""
    return [
        (title, [{**TOOL_REGISTRY_BY_SLUG[slug], "caption": _tool_caption(TOOL_REGISTRY_BY_SLUG[slug])} for slug in slugs if _tool_listed(slug)])
        for title, slugs in HOME_GROUPS
    ]


@lru_cache(maxsize=128)
def _file_version(path, _modified):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:10]


def _asset(filename):
    """Link to a static file by its content, so browsers fetch it again only when it changes."""
    path = Path(app.static_folder) / filename
    return url_for("static", filename=filename, v=_file_version(str(path), path.stat().st_mtime_ns))


app.jinja_env.globals["home_groups"] = _home_groups
app.jinja_env.globals["tool_page"] = TOOL_REGISTRY_BY_SLUG.__getitem__
app.jinja_env.globals["asset"] = _asset


@lru_cache(maxsize=1)
def _installed_ocr_languages():
    """Return the language codes that Tesseract has data for."""
    tesseract = shutil.which("tesseract")
    if not tesseract:
        return ()
    try:
        result = _run_external_command([tesseract, "--list-langs"], timeout=20)
    except (OSError, ValueError):
        return ()
    lines = (result.stdout or result.stderr or "").splitlines()
    return tuple(line.strip() for line in lines if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", line.strip()) and line.strip() != "osd")


def _ocr_language_options():
    """Return (code, label) choices for the OCR forms, limited to what can run here."""
    installed = _installed_ocr_languages() or ("eng",)
    options = [("eng", "English"), ("nep", "Nepali"), ("nep+eng", "Nepali and English")]
    options = [(code, label) for code, label in options if set(code.split("+")) <= set(installed)]
    return options + [(code, code) for code in installed if code not in OCR_LANGUAGE_NAMES]


app.jinja_env.globals["ocr_language_options"] = _ocr_language_options


def _ocr_language(form):
    language = re.sub(r"[^A-Za-z0-9_+-]", "", form.get("language") or "eng") or "eng"
    installed = _installed_ocr_languages()
    missing = [code for code in language.split("+") if installed and code not in installed]
    if missing:
        names = ", ".join(OCR_LANGUAGE_NAMES.get(code, code) for code in missing)
        raise ValueError(f"This DocOS host has no OCR language data for {names}. Choose another language, or ask whoever runs this host to add it.")
    return language


def _run_ocr(input_path, output_path, form, mode, language, optimize):
    command = [
        _ocrmypdf_path(),
        f"--{mode}",
        "--language",
        language,
        "--optimize",
        optimize,
        "--output-type",
        "pdf",
    ]
    if OCR_JOBS:
        command.extend(["--jobs", str(OCR_JOBS)])
    if form.get("deskew") == "on":
        command.append("--deskew")
    if form.get("rotate_pages") == "on":
        command.append("--rotate-pages")
    if form.get("photo") == "on":
        # Judging each area against its surroundings rescues shadowed photos but loses faint text, so it stays optional.
        command.extend(["--tesseract-thresholding", "sauvola"])
    command.extend([str(input_path), str(output_path)])
    result = _run_external_command(command, timeout=300)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "OCRmyPDF could not process this file.").splitlines()
        raise ValueError(detail[-1] if detail else "OCRmyPDF could not process this file.")


def _ocr_pdf_bytes(pdf_bytes, filename, form):
    if not _ocrmypdf_path():
        raise ValueError("OCR needs OCRmyPDF and Tesseract installed on this DocOS host.")
    language = _ocr_language(form)
    mode = form.get("ocr_mode") or "skip-text"
    if mode not in {"skip-text", "force-ocr"}:
        raise ValueError("Choose a valid OCR mode.")
    optimize = form.get("optimize") or "1"
    if optimize not in {"0", "1", "2", "3"}:
        raise ValueError("Choose a valid optimization level.")

    with tempfile.TemporaryDirectory(prefix="docos-ocr-") as tmp:
        workspace = Path(tmp)
        input_path = workspace / (secure_filename(filename) or "source.pdf")
        output_path = workspace / f"{input_path.stem}-ocr.pdf"
        input_path.write_bytes(pdf_bytes)
        _run_ocr(input_path, output_path, form, mode, language, optimize)
        return output_path.read_bytes()


def _validate_office_content(file_storage, suffix):
    """LibreOffice chooses a parser from the content, so confirm the content matches the extension."""
    stream = file_storage.stream
    stream.seek(0)
    required_part = OFFICE_PACKAGE_PARTS.get(suffix)
    if required_part:
        try:
            with zipfile.ZipFile(stream) as package:
                valid = {"[Content_Types].xml", required_part} <= set(package.namelist()) and "mimetype" not in package.namelist()
        except zipfile.BadZipFile:
            valid = False
    else:
        valid = stream.read(len(OLE_FILE_SIGNATURE)) == OLE_FILE_SIGNATURE
    stream.seek(0)
    if not valid:
        raise ValueError(f"This file does not look like a valid {suffix} document. Open it in your Office app, save a new copy, then try again.")


def _office_to_pdf(file_storage, allowed_suffixes):
    if not file_storage or not file_storage.filename:
        raise ValueError("Choose a file to convert.")
    filename = secure_filename(file_storage.filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in allowed_suffixes:
        raise ValueError(f"{file_storage.filename} is not a supported file type for this conversion.")
    _validate_office_content(file_storage, suffix)

    soffice = _soffice_path()
    if not soffice:
        raise ValueError("LibreOffice is not installed. Install LibreOffice on the DocOS host to enable this conversion without external services.")

    with tempfile.TemporaryDirectory(prefix="docos-convert-") as tmp:
        workspace = Path(tmp)
        profile_dir = workspace / "lo-profile"
        profile_dir.mkdir()
        source_path = workspace / filename
        file_storage.save(source_path)
        command = [
            soffice,
            "--headless",
            "--nologo",
            "--nofirststartwizard",
            "--nolockcheck",
            "--nodefault",
            "--norestore",
            f"-env:UserInstallation=file://{profile_dir}",
            "--convert-to",
            "pdf",
            "--outdir",
            str(workspace),
            str(source_path),
        ]
        result = _run_external_command(command, timeout=120, cwd=workspace)
        if result.returncode != 0:
            raise ValueError("LibreOffice could not convert this file. Try opening it in LibreOffice and saving it as PDF.")
        output_path = workspace / f"{source_path.stem}.pdf"
        if not output_path.exists():
            raise ValueError("LibreOffice finished without producing a PDF.")
        return BytesIO(output_path.read_bytes()), f"{source_path.stem}.pdf"


def _float_form(form, key, default, minimum=None, maximum=None):
    try:
        value = float(form.get(key) or default)
    except ValueError as exc:
        raise ValueError(f"Enter a valid value for {key.replace('_', ' ')}.") from exc
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _int_form(form, key, default, minimum=None, maximum=None):
    return int(round(_float_form(form, key, default, minimum, maximum)))


def _page_indexes(total_pages, page_mode, page_number):
    if page_mode == "all":
        return set(range(total_pages))
    page = max(1, min(total_pages, page_number))
    return {page - 1}


def _placement_xy(page_width, page_height, overlay_width, overlay_height, placement, margin):
    positions = {
        "top-left": (margin, page_height - overlay_height - margin),
        "top-center": ((page_width - overlay_width) / 2, page_height - overlay_height - margin),
        "top-right": (page_width - overlay_width - margin, page_height - overlay_height - margin),
        "center": ((page_width - overlay_width) / 2, (page_height - overlay_height) / 2),
        "bottom-left": (margin, margin),
        "bottom-center": ((page_width - overlay_width) / 2, margin),
        "bottom-right": (page_width - overlay_width - margin, margin),
    }
    return positions.get(placement, positions["bottom-right"])


def _png_data_from_data_url(value):
    if not value:
        return None
    if "," in value:
        value = value.split(",", 1)[1]
    import base64

    try:
        return base64.b64decode(value)
    except Exception as exc:
        raise ValueError("Could not read the drawn signature.") from exc


def _image_with_opacity(image, opacity):
    image = ImageOps.exif_transpose(image).convert("RGBA")
    if opacity < 0.999:
        alpha = image.getchannel("A")
        alpha = alpha.point(lambda pixel: int(pixel * opacity))
        image.putalpha(alpha)
    output = BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return output


def _typed_signature(form):
    text = (form.get("typed_signature") or "").strip()
    if not text:
        raise ValueError("Type a signature or draw one.")
    signature = ShapedText(text, HANDWRITING)
    if signature.ink_box is None:
        raise ValueError("Type a signature or draw one.")
    return signature


def _signature_image_from_form(form, files):
    uploaded = files.get("signature_image")
    if uploaded and uploaded.filename:
        return _open_uploaded_image(uploaded.stream)
    png_data = _png_data_from_data_url(form.get("signature_data"))
    if png_data:
        return _open_uploaded_image(BytesIO(png_data))
    raise ValueError("Draw, type, or upload a signature.")


def _overlay_box(page_width, page_height, ratio, form, default_width_pct):
    """Return x, y, width and height for an overlay whose height is width times ratio."""
    width_pct = _float_form(form, "width_pct", default_width_pct, 5, 95)
    margin = _float_form(form, "margin", 36, 0, 220)
    placement = form.get("placement") or "bottom-right"
    width = page_width * (width_pct / 100)
    height = width * ratio
    if form.get("x_pct") and form.get("y_pct"):
        x = page_width * (_float_form(form, "x_pct", 0, 0, 100) / 100)
        top = page_height * (_float_form(form, "y_pct", 0, 0, 100) / 100)
        y = max(0, min(page_height - height, page_height - top - height))
    else:
        x, y = _placement_xy(page_width, page_height, width, height, placement, margin)
    return x, y, width, height


def _create_image_overlay(page_width, page_height, image, form, default_width_pct=28):
    opacity = _float_form(form, "opacity", 0.9, 0.05, 1.0)
    x, y, width, height = _overlay_box(page_width, page_height, image.height / image.width, form, default_width_pct)

    buffer = BytesIO()
    canvas = rl_canvas.Canvas(buffer, pagesize=(page_width, page_height))
    canvas.drawImage(ImageReader(_image_with_opacity(image, opacity)), x, y, width=width, height=height, mask="auto")
    canvas.save()
    buffer.seek(0)
    return buffer


def _create_signature_text_overlay(page_width, page_height, signature, form):
    opacity = _float_form(form, "opacity", 0.9, 0.05, 1.0)
    x, y, width, height = _overlay_box(page_width, page_height, TYPED_SIGNATURE_RATIO, form, 28)
    left, bottom, right, top = signature.ink_box
    # A short name keeps a natural size, and a long one shrinks to fit the box.
    scale = min(height * 0.55 / signature.units_per_em, width * 0.95 / (right - left), height * 0.95 / (top - bottom))

    buffer = BytesIO()
    canvas = rl_canvas.Canvas(buffer, pagesize=(page_width, page_height))
    canvas.setFillColor(Color(0.09, 0.09, 0.11, alpha=opacity))
    signature.draw(
        canvas,
        x + width / 2 - (left + right) / 2 * scale,
        y + height / 2 - (bottom + top) / 2 * scale,
        scale,
    )
    canvas.save()
    buffer.seek(0)
    return buffer


def _create_text_overlay(page_width, page_height, form):
    text = (form.get("stamp_text") or "").strip()
    if not text:
        raise ValueError("Enter stamp text or upload a stamp image.")
    opacity = _float_form(form, "opacity", 0.25, 0.05, 1.0)
    font_size = _float_form(form, "font_size", 42, 8, 180)
    rotation = _float_form(form, "rotation", 0, -90, 90)
    placement = form.get("placement") or "center"
    margin = _float_form(form, "margin", 36, 0, 220)

    text_width, draw_text = _measured_text(text, "Helvetica-Bold", BOLD, font_size)
    text_height = font_size
    if form.get("x_pct") and form.get("y_pct"):
        x = page_width * (_float_form(form, "x_pct", 0, 0, 100) / 100)
        top = page_height * (_float_form(form, "y_pct", 0, 0, 100) / 100)
        y = max(0, min(page_height - text_height, page_height - top - text_height))
    else:
        x, y = _placement_xy(page_width, page_height, text_width, text_height, placement, margin)

    buffer = BytesIO()
    canvas = rl_canvas.Canvas(buffer, pagesize=(page_width, page_height))
    canvas.saveState()
    canvas.setFillColor(Color(0.08, 0.1, 0.13, alpha=opacity))
    canvas.translate(x + text_width / 2, y + text_height / 2)
    canvas.rotate(rotation)
    draw_text(canvas, -text_width / 2, -text_height / 3)
    canvas.restoreState()
    canvas.save()
    buffer.seek(0)
    return buffer


def _pdf_overlay_bytes(pdf_file, overlay_factory, page_mode, page_number):
    reader = PdfReader(pdf_file)
    _validate_pdf_page_count(len(reader.pages))
    writer = PdfWriter(clone_from=reader)
    targets = _page_indexes(len(reader.pages), page_mode, page_number)

    for index, page in enumerate(writer.pages):
        if index in targets:
            _merge_visible_overlay(page, overlay_factory)

    return _write_pdf(writer)


def _apply_pdf_overlay(pdf_file, overlay_factory, output_filename, page_mode, page_number):
    output = _pdf_overlay_bytes(pdf_file, overlay_factory, page_mode, page_number)
    return send_file(
        output,
        mimetype=PDF_MIME_TYPE,
        as_attachment=True,
        download_name=output_filename,
    )


def _page_number_text(form, page_number, final_number):
    prefix = form.get("prefix")
    if prefix is None:
        prefix = "Page "
    suffix = form.get("suffix") or ""
    if form.get("include_total") == "on":
        return f"{prefix}{page_number} of {final_number}{suffix}"
    return f"{prefix}{page_number}{suffix}"


def _create_page_number_overlay(page_width, page_height, text, form):
    opacity = _float_form(form, "opacity", 0.9, 0.1, 1.0)
    font_size = _float_form(form, "font_size", 11, 7, 72)
    margin = _float_form(form, "margin", 36, 0, 220)
    placement = form.get("placement") or "bottom-center"
    text_width, draw_text = _measured_text(text, "Helvetica", REGULAR, font_size)
    text_height = font_size
    x, y = _placement_xy(page_width, page_height, text_width, text_height, placement, margin)

    buffer = BytesIO()
    canvas = rl_canvas.Canvas(buffer, pagesize=(page_width, page_height))
    canvas.saveState()
    canvas.setFillColor(Color(0.08, 0.1, 0.13, alpha=opacity))
    draw_text(canvas, x, y)
    canvas.restoreState()
    canvas.save()
    buffer.seek(0)
    return buffer


def _numbered_pdf(reader, form):
    start_number = _int_form(form, "start_number", 1, 0, 99999)
    writer = PdfWriter(clone_from=reader)
    total_pages = len(reader.pages)
    final_number = start_number + total_pages - 1

    for index, page in enumerate(writer.pages):
        text = _page_number_text(form, start_number + index, final_number)
        _merge_visible_overlay(
            page,
            lambda page_width, page_height, text=text: _create_page_number_overlay(page_width, page_height, text, form),
        )

    return _write_pdf(writer), total_pages


def _bundle_order(names, order):
    """Return (upload index, header position) pairs for the requested order.

    ``names`` are the browser's filenames. Files that share a name are taken in
    upload order, and files missing from ``order`` go last so none is lost.
    """
    remaining = list(range(len(names)))
    result = []
    for position, name in enumerate(order):
        match = next((index for index in remaining if names[index] == name), None)
        if match is not None:
            remaining.remove(match)
            result.append((match, position))
    return result + [(index, None) for index in remaining]


def _orderly_pdf(files, form):
    uploads = [upload for _, upload in _uploaded_pdfs(files)]
    order = form.getlist("order[]")
    headers = form.getlist("header[]")
    header_size = _int_form(form, "font_size", 9, 6, 16)

    items = []
    for number, (index, position) in enumerate(_bundle_order([upload.filename for upload in uploads], order), start=1):
        upload = uploads[index]
        header = headers[position].strip() if position is not None and position < len(headers) else ""
        items.append(
            orderly_bundle.BundleItem(
                reader=_orderly_reader(upload, form.get("password")),
                header=header or _default_header(upload.filename, number),
            )
        )
    return orderly_bundle.combine_documents(items, contents=form.get("toc") == "on", header_size=header_size)


def _orderly_reader(upload, password):
    pdf_bytes = _uploaded_pdf_bytes(upload)
    try:
        reader = _reader_from_pdf_bytes(pdf_bytes, password)
    except ValueError as exc:
        raise ValueError(f"{upload.filename}: {exc}") from exc
    except MemoryError:
        raise
    except Exception as exc:
        raise ValueError(f"{upload.filename} is damaged.") from exc
    if not reader.pages:
        raise ValueError(f"{upload.filename} is damaged.")
    return reader


@app.get("/")
def index():
    return render_template("hub.html", setup_visible=_setup_access_allowed())


@app.get("/api/tools")
def api_tools():
    tools = [
        {
            "name": tool["name"],
            "label": tool.get("label", tool["name"]),
            "keywords": tool["keywords"],
            "slug": tool["slug"],
            "aliases": tool["aliases"],
            "category": "Many files" if tool["pro_required"] and not _batch_needs_pro() else tool["category"],
            "description": _tool_description(tool),
            "pro_required": tool["pro_required"] and _batch_needs_pro(),
            "status": tool["status"] if _batch_needs_pro() or not tool["pro_required"] else "ready",
        }
        for tool in TOOL_REGISTRY
        if _tool_listed(tool["slug"])
    ]
    if _free_limits_enabled():
        tools.append(
            {
                "name": "DocOS Pro",
                "slug": "/pro",
                "aliases": ["/pricing"],
                "category": "Pro",
                "description": "Compare plans, activate Pro, recover access, and manage billing." if _payments_enabled() else "Activate a Pro license key or recover access.",
                "pro_required": False,
                "status": "ready",
            }
        )
    if _setup_access_allowed():
        tools.append(
            {
                "name": "Setup",
                "slug": "/setup",
                "aliases": ["/status"],
                "category": "Host",
                "description": "Check engines, security, payments, email, and deployment readiness.",
                "pro_required": False,
                "status": "ready",
            }
        )
    return jsonify({"ok": True, "tools": tools})


@app.get("/pro")
@app.get("/pricing")
def pro():
    if not _free_limits_enabled():
        return redirect("/batch")
    return render_template(
        "pro.html",
        setup_visible=_setup_access_allowed(),
        payments_enabled=_payments_enabled(),
        daily_exports=FREE_EXPORTS_PER_DAY,
        support_email=os.environ.get("DOCOS_SUPPORT_EMAIL", "").strip() or "support@example.com",
        monthly_price_label=os.environ.get("DOCOS_PRO_MONTHLY_PRICE_LABEL", "$9/month"),
        annual_price_label=os.environ.get("DOCOS_PRO_ANNUAL_PRICE_LABEL", "$90/year"),
        annual_savings_label=os.environ.get("DOCOS_PRO_ANNUAL_SAVINGS_LABEL", "Save two months"),
    )


@app.get("/setup")
@app.get("/status")
def setup_status():
    if not _setup_access_allowed():
        return make_response("Not found.", 404)
    return render_template("setup.html", **_setup_context())


@app.get("/privacy")
@app.get("/terms")
@app.get("/refunds")
@app.get("/contact")
def legal_page():
    slug = request.path.lstrip("/")
    page = LEGAL_PAGES[slug]
    return render_template(
        "legal.html",
        **page,
        source_url=_source_url(),
        support_email=os.environ.get("DOCOS_SUPPORT_EMAIL", "").strip(),
    )


@app.get("/batch")
@app.get("/batch-compress")
def batch():
    return render_template("batch.html", **_batch_context())


@app.get("/robots.txt")
def robots_txt():
    base_url = _public_base_url()
    body = f"User-agent: *\nAllow: /\nSitemap: {base_url}/sitemap.xml\n"
    response = make_response(body)
    response.mimetype = "text/plain"
    return response


@app.get("/sitemap.xml")
def sitemap_xml():
    base_url = _public_base_url()
    public_paths = [
        path for path in SITEMAP_PATHS
        if _tool_listed(path) and (path != "/setup" or _setup_access_allowed()) and (path != "/pro" or _free_limits_enabled())
    ]
    urls = "\n".join(
        f"  <url><loc>{base_url}{path}</loc><changefreq>weekly</changefreq><priority>{'1.0' if path == '/' else '0.8'}</priority></url>"
        for path in public_paths
    )
    body = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}\n</urlset>\n'
    response = make_response(body)
    response.mimetype = "application/xml"
    return response


@app.get("/health")
def health():
    payload = {
        "status": "ok",
        "service": "docos",
        "engines": {
            "libreoffice": bool(_soffice_path()),
            "ocr": bool(_ocrmypdf_path()),
        },
    }
    revision = (
        os.environ.get("DOCOS_BUILD_REVISION", "").strip()
        or os.environ.get("RENDER_GIT_COMMIT", "").strip()
    )
    if revision:
        payload["revision"] = revision[:12]
    return payload


# The site that version 1.0.0 of the Android app opens. Later versions work without a site.
ANDROID_APP_HOST = "docos-mwyq.onrender.com"


@app.get("/.well-known/assetlinks.json")
def android_asset_links():
    """Android asks for this file before it lets the DocOS app fill the screen without an address bar."""
    # Another host must not vouch for an app that its owner did not build.
    if request.host != ANDROID_APP_HOST:
        abort(404)
    # Kept for a day, so opening the app does not always wait for a free host that has been asleep.
    return send_from_directory(app.static_folder, "assetlinks.json", mimetype="application/json", max_age=86400)


@app.get("/favicon.ico")
def favicon():
    return send_from_directory(app.static_folder, "favicon.ico", mimetype="image/vnd.microsoft.icon")


@app.get("/analytics")
@app.get("/admin/analytics")
def analytics():
    if not _analytics_allowed():
        return "Not found", 404
    totals, daily, tools = _analytics_rows()
    return render_template(
        "analytics.html",
        totals=totals,
        daily=daily,
        tools=tools,
        analytics_enabled=_analytics_enabled(),
        rollup_days=ANALYTICS_ROLLUP_DAYS,
    )


@app.get("/analytics.csv")
@app.get("/admin/analytics.csv")
def analytics_csv():
    if not _analytics_allowed():
        return "Not found", 404
    return _analytics_csv_response()


@app.get("/samples/basic.pdf")
@app.get("/samples/form.pdf")
def sample_pdf():
    kind = "form" if request.path.endswith("form.pdf") else "basic"
    return send_file(
        _sample_pdf_bytes(kind),
        mimetype=PDF_MIME_TYPE,
        as_attachment=True,
        download_name=f"docos-{kind}-sample.pdf",
    )


@app.post("/pdf/preview-pages")
def preview_pdf_pages():
    try:
        pdf_bytes = _previewable_pdf_bytes(request.files.get("pdf"), request.form.get("password"))
        scale = _float_form(request.form, "scale", 1.0, 0.6, 2.0)
        pages = _redaction_preview_pages(pdf_bytes, scale=scale, quality=78)
        return jsonify({"ok": True, "pages": pages})
    except Exception as exc:
        return jsonify({"ok": False, "error": _friendly_error_message(exc)}), 400


def _admin_template(**extra):
    filters = extra.pop("filters", None) or {
        "q": request.args.get("q", "").strip(),
        "status": request.args.get("status", "").strip(),
        "provider": request.args.get("provider", "").strip(),
    }
    context = {
        "licenses": _license_rows(filters.get("q", ""), filters.get("status", "")),
        "payments": _payment_rows(filters.get("q", ""), filters.get("status", ""), filters.get("provider", "")),
        "summary": _license_admin_summary(),
        "filters": filters,
        "csrf_token": _csrf_token(),
        "checkout_url": os.environ.get("DOCOS_CHECKOUT_URL", ""),
        "smtp_configured": _smtp_configured(),
        "stripe_portal_enabled": _env_flag("DOCOS_STRIPE_PORTAL_ENABLED", False),
    }
    context.update(extra)
    return render_template("admin_licenses.html", **context)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if not _csrf_valid():
            return "Invalid or expired form. Refresh the page and try again.", 400
        configured = _admin_token()
        provided = request.form.get("admin_token", "")
        if not configured or not _safe_equal(provided, configured):
            return render_template("admin_login.html", csrf_token=_csrf_token(), error="The admin token is not valid."), 401
        session.clear()
        session["docos_admin_authenticated_at"] = int(time.time())
        session["docos_admin_token_mark"] = _admin_token_mark(configured)
        session["docos_csrf_token"] = secrets.token_urlsafe(32)
        return redirect("/admin/licenses")
    return render_template("admin_login.html", csrf_token=_csrf_token(), error="")


@app.post("/admin/logout")
def admin_logout():
    if not _admin_form_allowed():
        return "Invalid or expired form. Refresh the page and try again.", 400
    session.clear()
    return redirect("/admin/login")


@app.get("/admin/licenses")
def admin_licenses():
    if not _admin_allowed():
        return "Not found", 404
    return _admin_template()


@app.post("/admin/licenses")
def create_license():
    if not _admin_form_allowed():
        return "Invalid or expired form. Refresh the page and try again.", 400
    license_key = _create_license(
        email=request.form.get("email", ""),
        plan=request.form.get("plan", "pro"),
        notes=request.form.get("notes", ""),
    )
    return _admin_template(filters={}, generated_key=license_key)


@app.post("/admin/licenses/revoke")
def revoke_license():
    if not _admin_form_allowed():
        return "Invalid or expired form. Refresh the page and try again.", 400
    license_id = request.form.get("license_id", type=int)
    if license_id:
        _ensure_licenses()
        with _license_lock:
            with _license_connect() as connection:
                connection.execute(
                    """
                    UPDATE licenses
                    SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (license_id,),
                )
    return redirect("/admin/licenses")


@app.post("/admin/payments/fulfill")
def fulfill_payment():
    if not _admin_form_allowed():
        return "Invalid or expired form. Refresh the page and try again.", 400
    payment_id = request.form.get("payment_id", type=int)
    generated_key = None
    if payment_id:
        try:
            generated_key = _fulfill_payment_event(payment_id, send_email=False)
        except Exception as exc:
            flash(_friendly_error_message(exc))
    return _admin_template(filters={}, generated_key=generated_key)


@app.post("/api/license/verify")
def verify_license():
    payload = _request_payload()
    try:
        entitlement = _verify_license_key(payload.get("license_key", ""), payload.get("email", ""))
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    if not entitlement:
        return jsonify({"ok": False, "error": "License key could not be verified."}), 401
    return jsonify({"ok": True, **entitlement})


@app.post("/api/license/status")
def license_status():
    payload = _request_payload()
    token = payload.get("token", "")
    entitlement = _read_entitlement_token(token)
    if not entitlement:
        return jsonify({"ok": False, "active": False}), 401
    return jsonify({"ok": True, "active": True, "plan": entitlement.get("plan", "pro")})


@app.post("/api/license/recover")
def license_recover():
    payload = _request_payload()
    email = (payload.get("email") or "").strip().lower()[:254]
    neutral = {
        "ok": True,
        "message": "If a Pro license exists for this email, we'll send a secure activation link.",
    }
    if not email:
        return jsonify({"ok": False, "error": "Enter the email address used for Pro."}), 400
    if not _smtp_configured():
        return jsonify({
            "ok": False,
            "error": "License recovery email is not configured yet. Contact support or use your license key.",
            "setup_required": True,
        }), 503
    license_row = _find_active_license_for_email(email)
    if license_row:
        try:
            token = _recovery_token_for_license(license_row)
            _send_recovery_email(email, _recovery_activation_url(token))
        except Exception:
            return jsonify({
                "ok": False,
                "error": "DocOS could not send the recovery email right now. Try again later or contact support.",
            }), 502
    return jsonify(neutral)


@app.post("/api/license/redeem-recovery")
def license_redeem_recovery():
    payload = _request_payload()
    try:
        entitlement = _redeem_recovery_token(payload.get("token", ""))
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, **entitlement})


@app.post("/api/checkout/start")
def checkout_start():
    if not _payments_enabled():
        return jsonify({"ok": False, "error": "DocOS Pro is not on sale on this host."}), 404
    payload = _request_payload()
    plan = (payload.get("plan") or "monthly").strip().lower()
    if plan not in {"monthly", "annual"}:
        return jsonify({"ok": False, "error": "Choose monthly or annual billing."}), 400
    try:
        stripe_url = _stripe_checkout_session(plan=plan)
        if stripe_url:
            return jsonify({"ok": True, "checkout_url": stripe_url, "provider": "stripe", "plan": plan})
    except ValueError as exc:
        return jsonify({"ok": False, "error": _friendly_error_message(exc)}), 502
    checkout_url = os.environ.get("DOCOS_CHECKOUT_URL", "").strip()
    if checkout_url:
        return jsonify({"ok": True, "checkout_url": checkout_url, "provider": "configured_url", "plan": plan})
    return jsonify({
        "ok": False,
        "error": "Checkout is not connected yet. Configure Stripe price IDs or set DOCOS_CHECKOUT_URL.",
    }), 501


@app.post("/api/checkout/redeem")
def checkout_redeem():
    payload = _request_payload()
    session_id = (payload.get("session_id") or "").strip()[:180]
    email = (payload.get("email") or "").strip().lower()[:254]
    if not session_id:
        return jsonify({"ok": False, "error": "Checkout session is missing."}), 400
    if not email:
        return jsonify({"ok": False, "error": "Enter the email address used at checkout."}), 400
    payment = _payment_event_by_provider_id("stripe", session_id)
    if not payment:
        return jsonify({
            "ok": False,
            "pending": True,
            "error": "Stripe is still confirming this checkout. Wait a few seconds, then try again.",
        }), 202
    if payment["email"] and payment["email"] != email:
        return jsonify({"ok": False, "error": "Use the same email address used at checkout."}), 403
    if payment["status"] != "fulfilled" or not payment["license_id"]:
        return jsonify({
            "ok": False,
            "pending": True,
            "error": "Your payment is recorded, but the Pro license is still being created. Try again shortly.",
        }), 202
    try:
        entitlement = _entitlement_for_license_id(payment["license_id"], email=email)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    if not entitlement:
        return jsonify({"ok": False, "error": "This checkout could not be activated."}), 401
    return jsonify({"ok": True, **entitlement})


@app.post("/api/billing/portal")
def billing_portal():
    payload = _request_payload()
    row = _stripe_customer_for_entitlement(payload.get("token", ""))
    if not row:
        return jsonify({"ok": False, "error": "Billing management is available for Stripe Pro purchases only."}), 403
    try:
        portal_url = _stripe_billing_portal_session(row["customer_id"])
    except ValueError as exc:
        return jsonify({"ok": False, "error": _friendly_error_message(exc)}), 502
    return jsonify({"ok": True, "portal_url": portal_url})


@app.post("/api/webhooks/stripe")
def stripe_webhook():
    raw_body = request.get_data()
    try:
        if not _verify_stripe_signature(raw_body):
            return jsonify({"ok": False, "error": "Invalid signature."}), 400
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 503
    try:
        event = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        event = None
    if not isinstance(event, dict):
        return jsonify({"ok": False, "error": "Invalid JSON."}), 400
    event_type = event.get("type", "")
    if event_type != "checkout.session.completed":
        return jsonify({"ok": True, "ignored": True})
    session = (event.get("data") or {}).get("object") or {}
    event_id = session.get("id") or event.get("id")
    customer_details = session.get("customer_details") or {}
    email = customer_details.get("email") or session.get("customer_email") or ""
    amount = session.get("amount_total") or ""
    currency = session.get("currency") or ""
    metadata = session.get("metadata") or {}
    plan = metadata.get("docos_plan") or "pro"
    payment = _handle_completed_payment(
        "stripe",
        event_id,
        email=email,
        amount=amount,
        currency=currency,
        event_type=event_type,
        customer_id=session.get("customer") or "",
        subscription_id=session.get("subscription") or "",
        plan=plan,
    )
    return jsonify({"ok": True, "payment_id": payment["id"], "status": payment["status"]})


@app.post("/api/webhooks/lemonsqueezy")
def lemonsqueezy_webhook():
    raw_body = request.get_data()
    try:
        if not _verify_lemonsqueezy_signature(raw_body):
            return jsonify({"ok": False, "error": "Invalid signature."}), 400
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 503
    try:
        event = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        event = None
    if not isinstance(event, dict):
        return jsonify({"ok": False, "error": "Invalid JSON."}), 400
    meta = event.get("meta") or {}
    event_type = meta.get("event_name", "")
    if event_type not in {"order_created", "subscription_created", "subscription_payment_success"}:
        return jsonify({"ok": True, "ignored": True})
    data = event.get("data") or {}
    attributes = data.get("attributes") or {}
    event_id = str(data.get("id") or meta.get("webhook_id") or attributes.get("identifier") or "")
    email = attributes.get("user_email") or attributes.get("customer_email") or ""
    amount = attributes.get("total") or attributes.get("subtotal") or ""
    currency = attributes.get("currency") or attributes.get("currency_code") or ""
    payment = _handle_completed_payment("lemonsqueezy", event_id, email=email, amount=amount, currency=currency, event_type=event_type)
    return jsonify({"ok": True, "payment_id": payment["id"], "status": payment["status"]})


@app.get("/orderly")
def orderly():
    return render_template("orderly.html")


@app.post("/build")
@app.post("/orderly/build")
def build():
    try:
        output_filename = _clean_output_filename(request.form.get("output_filename"))
        output = _orderly_pdf(request.files.getlist("pdfs"), request.form)
        return _send_pdf_bytes(output, output_filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("orderly.html"), 400


@app.get("/image-to-pdf")
@app.get("/images-to-pdf")
@app.get("/jpg-to-pdf")
def image_to_pdf():
    return render_template("press.html")


@app.post("/image-to-pdf/build")
def build_image_pdf():
    return _build_press_pdf("press.html")


@app.get("/press")
def press():
    return render_template("press.html")


@app.post("/press/build")
def build_press_pdf():
    return _build_press_pdf("press.html")


@app.get("/compress")
@app.get("/compress-pdf")
def compress():
    return render_template("compress.html")


@app.post("/compress/build")
@app.post("/compress-pdf/build")
def build_compressed_pdf():
    try:
        pdf_bytes = _uploaded_pdf_bytes(request.files.get("pdf"), request.form.get("password"), unlock=True)
        mode = request.form.get("mode") or "balanced"
        if mode not in {"standard", "balanced", "small", "smallest"}:
            raise ValueError("Choose a valid compression level.")
        target_bytes = _optional_target_size_bytes(request.form)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "compressed.pdf")
        output = BytesIO(_compress_pdf_bytes(pdf_bytes, mode, target_bytes))
        output.seek(0)
        return _send_pdf_bytes(output, output_filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("compress.html"), 400


@app.post("/batch/compress")
@app.post("/batch-compress/build")
def build_batch_compress():
    try:
        _require_batch_access(request.form)
        pdfs = _uploaded_batch_pdf_items(request.files.getlist("pdfs"))
        mode = request.form.get("mode") or "balanced"
        if mode not in {"standard", "balanced", "small", "smallest"}:
            raise ValueError("Choose a valid compression level.")
        target_bytes = _optional_target_size_bytes(request.form)
        zip_name = _clean_download_filename(request.form.get("output_filename"), "docos-batch-compress.zip", ".zip")

        archive = BytesIO()
        manifest = ["filename,original_bytes,compressed_bytes,status"]
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            for filename, pdf_bytes in pdfs:
                try:
                    compressed = _compress_pdf_bytes(_unlocked_pdf_bytes(pdf_bytes, request.form.get("password")), mode, target_bytes)
                    output_name = f"{Path(filename).stem}-compressed.pdf"
                    zipped.writestr(output_name, compressed)
                    manifest.append(f"{filename},{len(pdf_bytes)},{len(compressed)},ok")
                except Exception as exc:
                    manifest.append(f"{filename},{len(pdf_bytes)},0,error: {str(exc).replace(',', ';')}")
            zipped.writestr("docos-batch-report.csv", "\n".join(manifest) + "\n")
        archive.seek(0)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name=zip_name,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_batch(400)


@app.post("/batch/stamp")
def build_batch_stamp():
    try:
        _require_batch_access(request.form)
        pdfs = _uploaded_batch_pdf_items(request.files.getlist("pdfs"))
        stamp_type = request.form.get("stamp_type") or "text"
        page_mode = request.form.get("page_mode") or "all"
        page_number = _int_form(request.form, "page_number", 1, 1)
        zip_name = _clean_download_filename(request.form.get("output_filename"), "docos-batch-stamp.zip", ".zip")

        if stamp_type == "image":
            uploaded = request.files.get("stamp_image")
            if not uploaded or not uploaded.filename:
                raise ValueError("Upload a stamp image.")
            stamp_image_bytes = uploaded.read()

            def overlay_factory(page_width, page_height):
                stamp_image = _open_uploaded_image(BytesIO(stamp_image_bytes))
                return _create_image_overlay(page_width, page_height, stamp_image, request.form, 32)
        else:
            def overlay_factory(page_width, page_height):
                return _create_text_overlay(page_width, page_height, request.form)

        archive = BytesIO()
        manifest = ["filename,original_bytes,stamped_bytes,status"]
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            for filename, pdf_bytes in pdfs:
                try:
                    source = BytesIO(_unlocked_pdf_bytes(pdf_bytes, request.form.get("password")))
                    stamped = _pdf_overlay_bytes(source, overlay_factory, page_mode, page_number)
                    stamped_bytes = stamped.getvalue()
                    output_name = f"{Path(filename).stem}-stamped.pdf"
                    zipped.writestr(output_name, stamped_bytes)
                    manifest.append(f"{filename},{len(pdf_bytes)},{len(stamped_bytes)},ok")
                except Exception as exc:
                    manifest.append(f"{filename},{len(pdf_bytes)},0,error: {str(exc).replace(',', ';')}")
            zipped.writestr("docos-batch-report.csv", "\n".join(manifest) + "\n")
        archive.seek(0)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name=zip_name,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_batch(400)


@app.post("/batch/convert")
def build_batch_convert():
    try:
        _require_batch_access(request.form)
        pdfs = _uploaded_batch_pdf_items(request.files.getlist("pdfs"))
        conversion = request.form.get("conversion") or "pdf-to-jpg"
        if conversion not in {"pdf-to-jpg", "pdf-to-docx"}:
            raise ValueError("Choose a valid batch conversion.")
        scale = _float_form(request.form, "scale", 2.0, 0.5, 4.0)
        quality = _int_form(request.form, "quality", 88, 30, 95)
        password = request.form.get("password") or None
        zip_name = _clean_download_filename(request.form.get("output_filename"), "docos-batch-convert.zip", ".zip")

        archive = BytesIO()
        manifest = ["filename,outputs,output_bytes,status"]
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            for filename, pdf_bytes in pdfs:
                try:
                    folder = secure_filename(Path(filename).stem) or "pdf"
                    if conversion == "pdf-to-docx":
                        docx_bytes = _pdf_to_docx_data(pdf_bytes, password)
                        zipped.writestr(f"{folder}.docx", docx_bytes)
                        manifest.append(f"{filename},1,{len(docx_bytes)},ok")
                    else:
                        entries = _render_pdf_pages_to_jpg_entries(_unlocked_pdf_bytes(pdf_bytes, password), scale=scale, quality=quality)
                        total_bytes = 0
                        for jpg_name, jpg_data in entries:
                            total_bytes += len(jpg_data)
                            zipped.writestr(f"{folder}/{jpg_name}", jpg_data)
                        manifest.append(f"{filename},{len(entries)},{total_bytes},ok")
                except Exception as exc:
                    manifest.append(f"{filename},0,0,error: {str(exc).replace(',', ';')}")
            zipped.writestr("docos-batch-report.csv", "\n".join(manifest) + "\n")
        archive.seek(0)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name=zip_name,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_batch(400)


@app.post("/batch/organize")
def build_batch_organize():
    try:
        _require_batch_access(request.form)
        pdfs = _uploaded_batch_pdf_items(request.files.getlist("pdfs"))
        password = request.form.get("password") or None
        zip_name = _clean_download_filename(request.form.get("output_filename"), "docos-batch-organize.zip", ".zip")

        archive = BytesIO()
        manifest = ["filename,original_bytes,organized_bytes,pages_out,status"]
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            for filename, pdf_bytes in pdfs:
                try:
                    reader = _reader_from_pdf_bytes(pdf_bytes, password)
                    organized, kept_pages, _total_pages = _organized_pdf(reader, request.form)
                    organized_bytes = organized.getvalue()
                    output_name = f"{Path(filename).stem}-organized.pdf"
                    zipped.writestr(output_name, organized_bytes)
                    manifest.append(f"{filename},{len(pdf_bytes)},{len(organized_bytes)},{kept_pages},ok")
                except Exception as exc:
                    manifest.append(f"{filename},{len(pdf_bytes)},0,0,error: {str(exc).replace(',', ';')}")
            zipped.writestr("docos-batch-report.csv", "\n".join(manifest) + "\n")
        archive.seek(0)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name=zip_name,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_batch(400)


@app.post("/batch/lock")
def build_batch_lock():
    try:
        _require_batch_access(request.form)
        pdfs = _uploaded_batch_pdf_items(request.files.getlist("pdfs"))
        password = _lock_password(request.form)
        zip_name = _clean_download_filename(request.form.get("output_filename"), "docos-batch-lock.zip", ".zip")

        archive = BytesIO()
        manifest = ["filename,original_bytes,locked_bytes,status"]
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            for filename, pdf_bytes in pdfs:
                try:
                    reader = _reader_from_pdf_bytes(pdf_bytes, request.form.get("current_password"))
                    locked = _locked_pdf(reader, password).getvalue()
                    output_name = f"{Path(filename).stem}-locked.pdf"
                    zipped.writestr(output_name, locked)
                    manifest.append(f"{filename},{len(pdf_bytes)},{len(locked)},ok")
                except Exception as exc:
                    manifest.append(f"{filename},{len(pdf_bytes)},0,error: {str(exc).replace(',', ';')}")
            zipped.writestr("docos-batch-report.csv", "\n".join(manifest) + "\n")
        archive.seek(0)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name=zip_name,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_batch(400)


@app.post("/batch/ocr")
def build_batch_ocr():
    try:
        _require_batch_access(request.form)
        if not _ocrmypdf_path():
            raise ValueError(
                "Batch OCR needs OCRmyPDF installed on this DocOS host. Install OCRmyPDF and Tesseract, then restart DocOS."
            )
        pdfs = _uploaded_batch_pdf_items(request.files.getlist("pdfs"))
        language = _ocr_language(request.form)
        mode = request.form.get("ocr_mode") or "skip-text"
        if mode not in {"skip-text", "force-ocr"}:
            raise ValueError("Choose a valid OCR mode.")
        optimize = request.form.get("optimize") or "1"
        if optimize not in {"0", "1", "2", "3"}:
            raise ValueError("Choose a valid optimization level.")
        zip_name = _clean_download_filename(request.form.get("output_filename"), "docos-batch-ocr.zip", ".zip")

        archive = BytesIO()
        manifest = ["filename,original_bytes,ocr_bytes,status"]
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            for filename, pdf_bytes in pdfs:
                try:
                    with tempfile.TemporaryDirectory(prefix="docos-ocr-") as tmp:
                        workspace = Path(tmp)
                        input_path = workspace / filename
                        output_path = workspace / f"{Path(filename).stem}-ocr.pdf"
                        input_path.write_bytes(_unlocked_pdf_bytes(pdf_bytes, request.form.get("password")))
                        _run_ocr(input_path, output_path, request.form, mode, language, optimize)
                        ocr_bytes = output_path.read_bytes()
                        zipped.writestr(output_path.name, ocr_bytes)
                        manifest.append(f"{filename},{len(pdf_bytes)},{len(ocr_bytes)},ok")
                except Exception as exc:
                    manifest.append(f"{filename},{len(pdf_bytes)},0,error: {str(exc).replace(',', ';')}")
            zipped.writestr("docos-batch-report.csv", "\n".join(manifest) + "\n")
        archive.seek(0)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name=zip_name,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_batch(400)


@app.post("/batch/watch-folder")
def build_batch_watch_folder():
    try:
        _require_pro_entitlement(request.form)
        if not _watch_folder_enabled():
            raise ValueError("Watch Folder is disabled. Set DOCOS_ENABLE_WATCH_FOLDER=1 for a trusted local DocOS instance.")

        source, pdfs = _watch_pdf_items(request.form.get("source_folder"))
        run_folder = _watch_output_folder(request.form.get("output_folder"))
        workflow = request.form.get("workflow") or "compress"
        if workflow not in {"compress", "organize", "lock", "ocr"}:
            raise ValueError("Choose a valid Watch Folder workflow.")

        mode = request.form.get("mode") or "balanced"
        target_bytes = _optional_target_size_bytes(request.form)
        shared_pdf_password = request.form.get("pdf_password") or None
        if workflow == "compress" and mode not in {"standard", "balanced", "small", "smallest"}:
            raise ValueError("Choose a valid compression level.")
        if workflow == "lock":
            password = _lock_password(request.form)
        if workflow == "ocr" and not _ocrmypdf_path():
            raise ValueError("Watch Folder OCR needs OCRmyPDF and Tesseract installed on this DocOS host.")
        ocr_language = _ocr_language(request.form) if workflow == "ocr" else ""
        ocr_optimize = request.form.get("optimize") if request.form.get("optimize") in {"0", "1", "2", "3"} else "1"

        manifest = ["filename,output,status"]
        ok_count = 0
        for filename, pdf_bytes in pdfs:
            try:
                stem = secure_filename(Path(filename).stem) or "document"
                if workflow == "compress":
                    output = _compress_pdf_bytes(_unlocked_pdf_bytes(pdf_bytes, shared_pdf_password), mode, target_bytes)
                    output_path = run_folder / f"{stem}-compressed.pdf"
                    output_path.write_bytes(output)
                elif workflow == "organize":
                    reader = _reader_from_pdf_bytes(pdf_bytes, shared_pdf_password)
                    organized, _kept_pages, _total_pages = _organized_pdf(reader, request.form)
                    output_path = run_folder / f"{stem}-organized.pdf"
                    output_path.write_bytes(organized.getvalue())
                elif workflow == "lock":
                    reader = _reader_from_pdf_bytes(pdf_bytes, shared_pdf_password)
                    output_path = run_folder / f"{stem}-locked.pdf"
                    output_path.write_bytes(_locked_pdf(reader, password).getvalue())
                else:
                    input_path = run_folder / f"{stem}-source.pdf"
                    output_path = run_folder / f"{stem}-ocr.pdf"
                    input_path.write_bytes(_unlocked_pdf_bytes(pdf_bytes, shared_pdf_password))
                    try:
                        _run_ocr(input_path, output_path, request.form, "skip-text", ocr_language, ocr_optimize)
                    finally:
                        input_path.unlink(missing_ok=True)
                ok_count += 1
                manifest.append(f"{filename},{output_path.name},ok")
            except Exception as exc:
                manifest.append(f"{filename},,error: {str(exc).replace(',', ';')}")

        (run_folder / "docos-watch-report.csv").write_text("\n".join(manifest) + "\n", encoding="utf-8")
        return render_template(
            "batch.html",
            **_batch_context(
                watch_result={
                    "source": str(source),
                    "output": str(run_folder),
                    "workflow": workflow.title(),
                    "processed": ok_count,
                    "failed": len(pdfs) - ok_count,
                    "total": len(pdfs),
                }
            ),
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_batch(400)


@app.get("/organize")
@app.get("/organize-pdf")
def organize():
    return render_template("organize.html")


@app.post("/organize/build")
@app.post("/organize-pdf/build")
def build_organized_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        output, kept_pages, total_pages = _organized_pdf(reader, request.form)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "organized.pdf")
        response = _send_pdf_bytes(output, output_filename)
        response.headers["X-DocOS-Pages"] = f"{kept_pages}/{total_pages}"
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("organize.html"), 400


@app.get("/rotate")
@app.get("/rotate-pdf")
def rotate():
    return render_template("rotate.html")


@app.post("/rotate/build")
@app.post("/rotate-pdf/build")
def build_rotated_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        output, rotated_pages, total_pages = _rotated_pdf(reader, request.form)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "rotated.pdf")
        response = _send_pdf_bytes(output, output_filename)
        response.headers["X-DocOS-Pages"] = f"{rotated_pages}/{total_pages}"
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("rotate.html"), 400


@app.get("/crop")
@app.get("/crop-pdf")
def crop_pdf():
    return render_template("crop.html")


@app.post("/crop/build")
@app.post("/crop-pdf/build")
def build_cropped_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        output, cropped_pages, total_pages = _cropped_pdf(reader, request.form)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "cropped.pdf")
        response = _send_pdf_bytes(output, output_filename)
        response.headers["X-DocOS-Pages"] = f"{cropped_pages}/{total_pages}"
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("crop.html"), 400


@app.get("/metadata")
@app.get("/metadata-pdf")
@app.get("/edit-metadata")
def metadata():
    return render_template("metadata.html")


@app.post("/metadata/inspect")
@app.post("/metadata-pdf/inspect")
def inspect_metadata_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        return jsonify({"ok": True, "pages": len(reader.pages), "metadata": _metadata_payload(reader)})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.post("/metadata/build")
@app.post("/metadata-pdf/build")
def build_metadata_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        output, pages, _ = _updated_metadata_pdf(reader, request.form)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "metadata-updated.pdf")
        response = _send_pdf_bytes(output, output_filename)
        response.headers["X-DocOS-Pages"] = str(pages)
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("metadata.html"), 400


@app.get("/number")
@app.get("/number-pdf")
@app.get("/page-numbers")
@app.get("/add-page-numbers")
def number_pdf():
    return render_template("number.html")


@app.post("/number/build")
@app.post("/number-pdf/build")
@app.post("/page-numbers/build")
def build_numbered_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        output, pages = _numbered_pdf(reader, request.form)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "numbered.pdf")
        response = _send_pdf_bytes(output, output_filename)
        response.headers["X-DocOS-Pages"] = str(pages)
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("number.html"), 400


@app.get("/clean")
@app.get("/clean-pdf")
@app.get("/sanitize-pdf")
@app.get("/remove-metadata")
def clean_pdf():
    return render_template("clean.html")


@app.post("/clean/build")
@app.post("/clean-pdf/build")
def build_cleaned_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        output, pages, annotations_removed = _cleaned_pdf(reader, request.form)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "cleaned.pdf")
        response = _send_pdf_bytes(output, output_filename)
        response.headers["X-DocOS-Pages"] = str(pages)
        response.headers["X-DocOS-Annotations-Removed"] = str(annotations_removed)
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("clean.html"), 400


@app.get("/text")
@app.get("/extract-text")
@app.get("/pdf-to-text")
def text_pdf():
    return render_template("text.html")


@app.post("/text/extract")
@app.post("/extract-text/build")
@app.post("/pdf-to-text/build")
def extract_pdf_text():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        output, pages, pages_with_text = _extracted_pdf_text(reader, request.form)
        output_filename = _clean_download_filename(request.form.get("output_filename"), "extracted-text.txt", ".txt")
        response = send_file(
            output,
            mimetype="text/plain; charset=utf-8",
            as_attachment=True,
            download_name=output_filename,
        )
        response.headers["X-DocOS-Pages"] = str(pages)
        response.headers["X-DocOS-Pages-With-Text"] = str(pages_with_text)
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("text.html"), 400


@app.get("/forms")
@app.get("/pdf-forms")
@app.get("/fill-pdf")
def forms_pdf():
    return render_template("forms.html")


@app.post("/forms/inspect")
@app.post("/fill-pdf/inspect")
def inspect_pdf_form():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        fields = _pdf_form_fields(reader)
        if not fields:
            raise ValueError("No fillable AcroForm fields were found in this PDF.")
        return jsonify({"ok": True, "pages": len(reader.pages), "fields": fields})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.post("/forms/build")
@app.post("/fill-pdf/build")
def build_filled_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        output, pages, fields_filled = _filled_pdf(reader, request.form)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "filled.pdf")
        response = _send_pdf_bytes(output, output_filename)
        response.headers["X-DocOS-Pages"] = str(pages)
        response.headers["X-DocOS-Fields-Filled"] = str(fields_filled)
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("forms.html"), 400


@app.get("/ocr")
@app.get("/ocr-pdf")
def ocr_pdf():
    return render_template("ocr.html", ocr_available=bool(_ocrmypdf_path()))


@app.post("/ocr/build")
@app.post("/ocr-pdf/build")
def build_ocr_pdf():
    try:
        upload = request.files.get("pdf")
        filename = upload.filename if upload else "source.pdf"
        pdf_bytes = _uploaded_pdf_bytes(upload, request.form.get("password"), unlock=True)
        output = BytesIO(_ocr_pdf_bytes(pdf_bytes, filename, request.form))
        output.seek(0)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "ocr.pdf")
        return _send_pdf_bytes(output, output_filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("ocr.html", ocr_available=bool(_ocrmypdf_path())), 400


@app.get("/flatten")
@app.get("/flatten-pdf")
def flatten_pdf():
    return render_template("flatten.html")


@app.post("/flatten/build")
@app.post("/flatten-pdf/build")
def build_flattened_pdf():
    try:
        pdf_bytes = _uploaded_pdf_bytes(request.files.get("pdf"), request.form.get("password"), unlock=True)
        output = BytesIO(_flattened_pdf_bytes(pdf_bytes, request.form))
        output.seek(0)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "flattened.pdf")
        return _send_pdf_bytes(output, output_filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("flatten.html"), 400


@app.get("/redact")
@app.get("/redact-pdf")
def redact_pdf():
    return render_template("redact.html")


@app.post("/redact/preview")
@app.post("/redact-pdf/preview")
def preview_redaction_pdf():
    try:
        pdf_bytes = _uploaded_pdf_bytes(request.files.get("pdf"), request.form.get("password"), unlock=True)
        scale = _float_form(request.form, "preview_scale", 1.2, 0.75, 2.0)
        pages = _redaction_preview_pages(pdf_bytes, scale=scale)
        return jsonify({"ok": True, "pages": pages})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.post("/redact/build")
@app.post("/redact-pdf/build")
def build_redacted_pdf():
    try:
        pdf_bytes = _uploaded_pdf_bytes(request.files.get("pdf"), request.form.get("password"), unlock=True)
        redacted, count, pages = _redacted_pdf_bytes(pdf_bytes, request.form)
        output = BytesIO(redacted)
        output.seek(0)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "redacted.pdf")
        response = _send_pdf_bytes(output, output_filename)
        response.headers["X-DocOS-Redactions"] = str(count)
        response.headers["X-DocOS-Pages"] = str(pages)
        return response
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("redact.html"), 400


def _build_press_pdf(error_template):
    try:
        images = _uploaded_images(request.files.getlist("images"))
        images = _prepare_press_images(images, request.form)
        target_bytes = _target_size_bytes(request.form)
        output_filename = _clean_image_pdf_filename(request.form.get("output_filename"))
        output_data = BytesIO(_optimized_image_pdf(images, target_bytes))

        return send_file(
            output_data,
            mimetype=PDF_MIME_TYPE,
            as_attachment=True,
            download_name=output_filename,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template(error_template), 400


@app.get("/join")
@app.get("/merge-pdf")
def join():
    return render_template("join.html")


@app.post("/join/build")
def build_joined_pdf():
    try:
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "joined.pdf")
        output = _merge_uploaded_pdfs(request.files.getlist("pdfs"), request.form.get("password"))
        return _send_pdf_bytes(output, output_filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("join.html"), 400


@app.get("/split")
@app.get("/split-pdf")
def split():
    return render_template("split.html")


@app.post("/split/build")
def build_split_pdf():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        ranges = _parse_page_ranges(request.form.get("ranges"), len(reader.pages))
        output_name = secure_filename(request.form.get("output_basename") or "split") or "split"
        archive = _split_pdf_to_zip(reader, ranges, output_name)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name=f"{output_name}.zip",
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("split.html"), 400


@app.get("/lock")
@app.get("/lock-pdf")
@app.get("/protect-pdf")
def lock():
    return render_template("lock.html")


@app.post("/lock/build")
def build_locked_pdf():
    try:
        password = _lock_password(request.form)
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("current_password"))
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "locked.pdf")
        return _send_pdf_bytes(_locked_pdf(reader, password), output_filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("lock.html"), 400


@app.get("/unlock")
@app.get("/unlock-pdf")
def unlock():
    return render_template("unlock.html")


@app.post("/unlock/build")
def build_unlocked_pdf():
    try:
        password = request.form.get("password") or ""
        reader = _reader_from_pdf(request.files.get("pdf"), password)
        writer = PdfWriter(clone_from=reader)
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "unlocked.pdf")
        return _send_pdf_bytes(_write_pdf(writer), output_filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("unlock.html"), 400


@app.get("/convert")
@app.get("/pdf-converter")
@app.get("/pdf-to-word")
@app.get("/pdf-to-jpg")
@app.get("/word-to-pdf")
@app.get("/powerpoint-to-pdf")
def convert():
    return render_template("convert.html", **_convert_context())


@app.post("/convert/pdf-images")
def convert_pdf_images():
    try:
        reader = _reader_from_pdf(request.files.get("pdf"), request.form.get("password"))
        archive = BytesIO()
        image_count = 0
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for page_index, page in enumerate(reader.pages, start=1):
                for image_index, image in enumerate(page.images, start=1):
                    image_count += 1
                    ext = Path(image.name).suffix or ".bin"
                    zf.writestr(f"page-{page_index}-image-{image_index}{ext}", image.data)
        if image_count == 0:
            raise ValueError("No extractable embedded images were found in this PDF.")
        archive.seek(0)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name="pdf-images.zip",
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_convert(400)


@app.post("/convert/pdf-to-jpg")
def convert_pdf_to_jpg():
    try:
        pdf_bytes = _uploaded_pdf_bytes(request.files.get("pdf"), request.form.get("password"), unlock=True)
        scale = _float_form(request.form, "scale", 2.0, 0.5, 4.0)
        quality = _int_form(request.form, "quality", 88, 30, 95)
        output_filename = _clean_download_filename(request.form.get("output_filename"), "pdf-pages-jpg.zip", ".zip")
        archive = _render_pdf_pages_to_jpg_zip(pdf_bytes, scale=scale, quality=quality)
        return send_file(
            archive,
            mimetype="application/zip",
            as_attachment=True,
            download_name=output_filename,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_convert(400)


@app.post("/convert/pdf-to-word")
def convert_pdf_to_word():
    try:
        pdf_upload = request.files.get("pdf")
        source_name = secure_filename(pdf_upload.filename) if pdf_upload and pdf_upload.filename else "converted.pdf"
        reader = _reader_from_pdf(pdf_upload, request.form.get("password"))
        output = _pdf_to_docx_bytes(reader)
        default_name = f"{Path(source_name).stem or 'converted'}.docx"
        output_filename = _clean_download_filename(request.form.get("output_filename"), default_name, ".docx")
        return send_file(
            output,
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=output_filename,
        )
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_convert(400)


@app.post("/convert/word-to-pdf")
def convert_word_to_pdf():
    try:
        output, filename = _office_to_pdf(request.files.get("document"), {".doc", ".docx"})
        return _send_pdf_bytes(output, filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_convert(400)


@app.post("/convert/powerpoint-to-pdf")
def convert_powerpoint_to_pdf():
    try:
        output, filename = _office_to_pdf(request.files.get("presentation"), {".ppt", ".pptx"})
        return _send_pdf_bytes(output, filename)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return _render_convert(400)


@app.get("/sign")
@app.get("/sign-pdf")
def sign():
    return render_template("sign.html")


@app.post("/sign/build")
def build_signed_pdf():
    try:
        pdf_file = BytesIO(_uploaded_pdf_bytes(request.files.get("pdf"), request.form.get("password"), unlock=True))
        typed = request.form.get("signature_mode") == "type"
        signature = _typed_signature(request.form) if typed else _signature_image_from_form(request.form, request.files)
        create_overlay = _create_signature_text_overlay if typed else _create_image_overlay
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "signed.pdf")
        page_mode = request.form.get("page_mode") or "single"
        page_number = _int_form(request.form, "page_number", 1, 1)

        def overlay_factory(page_width, page_height):
            return create_overlay(page_width, page_height, signature, request.form)

        return _apply_pdf_overlay(pdf_file, overlay_factory, output_filename, page_mode, page_number)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("sign.html"), 400


@app.get("/stamp")
@app.get("/stamp-pdf")
@app.get("/watermark-pdf")
def stamp():
    return render_template("stamp.html")


@app.post("/stamp/build")
def build_stamped_pdf():
    try:
        pdf_file = BytesIO(_uploaded_pdf_bytes(request.files.get("pdf"), request.form.get("password"), unlock=True))
        output_filename = _clean_tool_pdf_filename(request.form.get("output_filename"), "stamped.pdf")
        page_mode = request.form.get("page_mode") or "all"
        page_number = _int_form(request.form, "page_number", 1, 1)
        stamp_type = request.form.get("stamp_type") or "text"

        if stamp_type == "image":
            uploaded = request.files.get("stamp_image")
            if not uploaded or not uploaded.filename:
                raise ValueError("Upload a stamp image.")
            stamp_image = _open_uploaded_image(uploaded.stream)

            def overlay_factory(page_width, page_height):
                return _create_image_overlay(page_width, page_height, stamp_image, request.form, 32)
        else:
            def overlay_factory(page_width, page_height):
                return _create_text_overlay(page_width, page_height, request.form)

        return _apply_pdf_overlay(pdf_file, overlay_factory, output_filename, page_mode, page_number)
    except Exception as exc:
        flash(_friendly_error_message(exc))
        return render_template("stamp.html"), 400


class PromptRequestHandler(WSGIRequestHandler):
    """Drop connections that send nothing, because this server handles one connection at a time."""

    def handle(self):
        if select.select([self.connection], [], [], 2)[0]:
            super().handle()


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
        threaded=False,
        request_handler=PromptRequestHandler,
        use_reloader=False,
    )

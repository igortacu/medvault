"""Tesseract OCR over images and PDFs.

Tesseract runs as a separate process per page (the CLI, as in the benchmark's
adapter), with a hard timeout, so a hostile or huge file can never hang a worker.
PDFs with a real text layer are read directly; scanned PDFs are rendered at
200 DPI (the benchmark's fixed renderer setting) and OCR'd page by page.
"""
from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field

from PIL import Image, ImageOps

LANGUAGES = os.getenv("OCR_LANGUAGES", "ron+rus+eng")
PAGE_TIMEOUT_SECONDS = int(os.getenv("OCR_PAGE_TIMEOUT_SECONDS", "60"))
MAX_PDF_PAGES = int(os.getenv("OCR_MAX_PDF_PAGES", "5"))
# psm 4 (one column of variable-size text) keeps "label: value" and table rows on one
# line, which is what medical forms and lab sheets are; psm 3 (fully automatic) split
# reference-range columns and form labels into separate blocks on our samples.
PAGE_SEGMENTATION = os.getenv("OCR_PSM", "4")
PDF_DPI = 200
# Larger photos are scaled down: Tesseract gains nothing past ~3500 px and slows down.
MAX_SIDE_PX = 3500
# Decompression-bomb guard: refuse anything that would decode past ~60 MP.
Image.MAX_IMAGE_PIXELS = 60_000_000
# A PDF page with at least this many text-layer characters is read, not OCR'd.
TEXT_LAYER_MIN_CHARS = 40


class OcrError(RuntimeError):
    """The file could not be read or the OCR engine failed."""


class OcrUnavailable(OcrError):
    """Tesseract is not installed on this host."""


@dataclass
class OcrPage:
    number: int
    text: str
    confidence: float | None  # mean word confidence 0-100; None for a text layer
    source: str  # "ocr" or "text_layer"


@dataclass
class OcrResult:
    pages: list[OcrPage] = field(default_factory=list)
    duration_ms: int = 0
    engine: str = "tesseract"
    languages: str = LANGUAGES

    @property
    def text(self) -> str:
        return "\n\n".join(p.text.strip() for p in self.pages if p.text.strip())

    @property
    def confidence(self) -> float | None:
        values = [p.confidence for p in self.pages if p.confidence is not None]
        return round(sum(values) / len(values), 1) if values else None


def tesseract_path() -> str | None:
    return shutil.which(os.getenv("TESSERACT_CMD", "tesseract"))


def _prepare(image: Image.Image) -> Image.Image:
    """Upright, greyscale and a sensible size: what Tesseract reads best."""
    image = ImageOps.exif_transpose(image)
    image = image.convert("L")
    longest = max(image.size)
    if longest > MAX_SIDE_PX:
        scale = MAX_SIDE_PX / longest
        image = image.resize(
            (int(image.width * scale), int(image.height * scale)), Image.LANCZOS
        )
    elif longest < 1200:
        # Small phone crops: upscale so letters are ~20 px tall.
        scale = 1200 / longest
        image = image.resize(
            (int(image.width * scale), int(image.height * scale)), Image.LANCZOS
        )
    return image


def _mean_confidence(tsv: str) -> float | None:
    confidences = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        try:
            conf = float(row.get("conf") or -1)
        except ValueError:
            continue
        if conf >= 0 and (row.get("text") or "").strip():
            confidences.append(conf)
    return round(sum(confidences) / len(confidences), 1) if confidences else None


def _ocr_image(image: Image.Image) -> tuple[str, float | None]:
    binary = tesseract_path()
    if not binary:
        raise OcrUnavailable("Tesseract is not installed")
    with tempfile.TemporaryDirectory(prefix="medvault-ocr-") as tmp:
        source = os.path.join(tmp, "page.png")
        _prepare(image).save(source, format="PNG")
        base = os.path.join(tmp, "out")
        try:
            subprocess.run(
                # One call writes both plain text and word TSV. See PAGE_SEGMENTATION.
                [binary, source, base, "-l", LANGUAGES, "--psm", PAGE_SEGMENTATION, "txt", "tsv"],
                check=True,
                capture_output=True,
                timeout=PAGE_TIMEOUT_SECONDS,
                env={"PATH": os.environ.get("PATH", ""), "OMP_THREAD_LIMIT": "2"},
            )
        except subprocess.TimeoutExpired as exc:
            raise OcrError("OCR timed out") from exc
        except subprocess.CalledProcessError as exc:
            raise OcrError("OCR engine failed") from exc
        with open(base + ".txt", encoding="utf-8") as fh:
            text = fh.read()
        with open(base + ".tsv", encoding="utf-8") as fh:
            confidence = _mean_confidence(fh.read())
    return text, confidence


def _pdf_pages(content: bytes) -> list[OcrPage]:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(content)
    except Exception as exc:  # pdfium raises its own error type
        raise OcrError("The PDF could not be opened") from exc
    pages: list[OcrPage] = []
    try:
        for index in range(min(len(pdf), MAX_PDF_PAGES)):
            page = pdf[index]
            text_page = page.get_textpage()
            layer = text_page.get_text_bounded() or ""
            text_page.close()
            if len(layer.strip()) >= TEXT_LAYER_MIN_CHARS:
                pages.append(OcrPage(index + 1, layer.replace("\r\n", "\n"), None, "text_layer"))
            else:
                bitmap = page.render(scale=PDF_DPI / 72)
                text, conf = _ocr_image(bitmap.to_pil())
                pages.append(OcrPage(index + 1, text, conf, "ocr"))
            page.close()
    finally:
        pdf.close()
    return pages


def run(content: bytes, mime_type: str) -> OcrResult:
    """OCR one uploaded file (already size- and type-checked by the caller)."""
    started = time.perf_counter()
    if mime_type == "application/pdf":
        pages = _pdf_pages(content)
    else:
        try:
            image = Image.open(io.BytesIO(content))
            image.load()
        except (Image.DecompressionBombError, OSError) as exc:
            raise OcrError("The image could not be read") from exc
        text, conf = _ocr_image(image)
        pages = [OcrPage(1, text, conf, "ocr")]
    return OcrResult(pages=pages, duration_ms=int((time.perf_counter() - started) * 1000))

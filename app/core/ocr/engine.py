"""Adaptive OCR engine using Tesseract.

Only applies OCR where needed (pages/regions without reliable native text).
Tracks confidence and provenance of all OCR-derived text.
"""

from __future__ import annotations

import io
import logging
from typing import Any

import fitz

from app.models.config import AppConfig
from app.models.document import (
    BoundingBox,
    DocumentIR,
    ImageRegion,
    PageIR,
    TextBlock,
    TextLine,
    TextSpan,
)
from app.utils.text import clean_ocr_text, normalize_text

logger = logging.getLogger(__name__)

# Lazy import to handle missing tesseract gracefully
_pytesseract = None
_PIL_Image = None


def _ensure_tesseract() -> bool:
    """Lazy-import pytesseract and PIL."""
    global _pytesseract, _PIL_Image
    if _pytesseract is not None:
        return True
    try:
        import pytesseract
        from PIL import Image

        _pytesseract = pytesseract
        _PIL_Image = Image
        return True
    except ImportError:
        logger.warning("pytesseract or Pillow not available. OCR disabled.")
        return False


class OCREngine:
    """Adaptive OCR engine that processes pages/regions lacking native text."""

    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()
        self.available = _ensure_tesseract()

    def process_document(self, doc_ir: DocumentIR, fitz_doc: fitz.Document) -> DocumentIR:
        """Apply OCR to pages/regions that need it.

        Modifies the DocumentIR in-place, adding OCR text to pages
        that were identified as needing it.
        """
        if not self.config.ocr.enabled:
            logger.info("OCR disabled in configuration")
            return doc_ir

        if not self.available:
            doc_ir.warnings.append("OCR requested but Tesseract is not available")
            return doc_ir

        for page_ir in doc_ir.pages:
            if not page_ir.needs_ocr:
                continue

            logger.info("Running OCR on page %d", page_ir.page_number)
            fitz_page = fitz_doc[page_ir.page_number]
            self._ocr_page(page_ir, fitz_page)

        return doc_ir

    def _ocr_page(self, page_ir: PageIR, fitz_page: fitz.Page) -> None:
        """Apply OCR to a full page."""
        dpi = self.config.ocr.dpi
        lang = self.config.ocr.language

        # Render page to image
        mat = fitz.Matrix(dpi / 72, dpi / 72)
        pix = fitz_page.get_pixmap(matrix=mat)
        img_bytes = pix.tobytes("png")

        img = _PIL_Image.open(io.BytesIO(img_bytes))

        # Run Tesseract with detailed output
        try:
            ocr_data = _pytesseract.image_to_data(
                img, lang=lang, output_type=_pytesseract.Output.DICT
            )
        except Exception as e:
            logger.error("OCR failed on page %d: %s", page_ir.page_number, e)
            page_ir.warnings = getattr(page_ir, "warnings", [])
            return

        # Parse OCR results into spans
        scale_x = page_ir.width / pix.width
        scale_y = page_ir.height / pix.height

        blocks = self._parse_ocr_data(ocr_data, scale_x, scale_y)
        page_ir.blocks.extend(blocks)
        page_ir.ocr_applied = True

        # Compute overall OCR confidence
        confidences = [
            float(c) for c in ocr_data.get("conf", [])
            if str(c).strip() and str(c) != "-1"
        ]
        if confidences:
            page_ir.ocr_confidence = sum(confidences) / len(confidences) / 100.0

        logger.info(
            "OCR page %d: %d blocks, confidence %.2f",
            page_ir.page_number,
            len(blocks),
            page_ir.ocr_confidence,
        )

    def _parse_ocr_data(
        self,
        ocr_data: dict[str, Any],
        scale_x: float,
        scale_y: float,
    ) -> list[TextBlock]:
        """Parse Tesseract output into TextBlocks with coordinates."""
        blocks: list[TextBlock] = []
        current_block: TextBlock | None = None
        current_line: TextLine | None = None
        prev_block_num = -1
        prev_line_num = -1
        block_order = len(blocks)

        n_items = len(ocr_data.get("text", []))

        for i in range(n_items):
            text = ocr_data["text"][i].strip()
            conf = float(ocr_data["conf"][i]) if str(ocr_data["conf"][i]) != "-1" else 0
            block_num = ocr_data["block_num"][i]
            line_num = ocr_data["line_num"][i]

            if not text:
                continue

            if conf < self.config.ocr.min_confidence:
                continue

            # Scale coordinates back to PDF space
            x = ocr_data["left"][i] * scale_x
            y = ocr_data["top"][i] * scale_y
            w = ocr_data["width"][i] * scale_x
            h = ocr_data["height"][i] * scale_y

            bbox = BoundingBox(x0=x, y0=y, x1=x + w, y1=y + h)

            text_clean = clean_ocr_text(text)
            normalized, offset_map = normalize_text(text_clean)

            span = TextSpan(
                text=text_clean,
                bbox=bbox,
                text_normalized=normalized,
                char_offset_map=offset_map,
                from_ocr=True,
                ocr_confidence=conf / 100.0,
            )

            # Group into blocks and lines
            if block_num != prev_block_num:
                current_block = TextBlock(
                    reading_order=block_order,
                    block_type="text",
                )
                blocks.append(current_block)
                block_order += 1
                current_line = None
                prev_block_num = block_num
                prev_line_num = -1

            if line_num != prev_line_num or current_line is None:
                current_line = TextLine(bbox=bbox)
                if current_block:
                    current_block.lines.append(current_line)
                prev_line_num = line_num

            current_line.spans.append(span)

        # Update block bboxes
        for block in blocks:
            for line in block.lines:
                computed = line.compute_bbox()
                if computed:
                    line.bbox = computed
            if block.lines:
                block.bbox = BoundingBox(
                    x0=min(l.bbox.x0 for l in block.lines if l.bbox),
                    y0=min(l.bbox.y0 for l in block.lines if l.bbox),
                    x1=max(l.bbox.x1 for l in block.lines if l.bbox),
                    y1=max(l.bbox.y1 for l in block.lines if l.bbox),
                )

        return blocks

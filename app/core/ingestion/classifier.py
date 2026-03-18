"""PDF document type classification."""

from __future__ import annotations

import logging

import fitz

from app.models.document import DocumentType

logger = logging.getLogger(__name__)


class PDFClassifier:
    """Classify PDF documents as native, scanned, or hybrid."""

    # Minimum characters per page to consider it "has text"
    MIN_TEXT_CHARS = 50
    # Minimum ratio of text-pages to total pages for "native"
    NATIVE_THRESHOLD = 0.8
    # Maximum ratio of text-pages for "scanned"
    SCANNED_THRESHOLD = 0.2

    @classmethod
    def classify(cls, doc: fitz.Document) -> DocumentType:
        """Classify a PDF document type.

        Analyzes each page for native text content vs image-only content.
        """
        if doc.page_count == 0:
            return DocumentType.UNKNOWN

        pages_with_text = 0
        pages_with_images = 0

        for page_num in range(doc.page_count):
            page = doc[page_num]
            text = page.get_text("text").strip()
            images = page.get_images(full=True)

            has_text = len(text) >= cls.MIN_TEXT_CHARS
            has_images = len(images) > 0

            if has_text:
                pages_with_text += 1
            if has_images:
                pages_with_images += 1

        text_ratio = pages_with_text / doc.page_count

        if text_ratio >= cls.NATIVE_THRESHOLD:
            doc_type = DocumentType.NATIVE
        elif text_ratio <= cls.SCANNED_THRESHOLD:
            doc_type = DocumentType.SCANNED
        else:
            doc_type = DocumentType.HYBRID

        logger.info(
            "Classified PDF as %s (text pages: %d/%d, image pages: %d/%d)",
            doc_type.value,
            pages_with_text,
            doc.page_count,
            pages_with_images,
            doc.page_count,
        )
        return doc_type

    @classmethod
    def page_needs_ocr(cls, page: fitz.Page) -> bool:
        """Determine if a specific page needs OCR."""
        text = page.get_text("text").strip()
        return len(text) < cls.MIN_TEXT_CHARS

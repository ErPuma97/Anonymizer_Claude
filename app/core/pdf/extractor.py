"""PDF text extraction with coordinate preservation.

Uses PyMuPDF's detailed text extraction (dict mode) to get text spans
with bounding boxes, font information, and reading order.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import fitz

from app.core.ingestion.classifier import PDFClassifier
from app.core.ingestion.loader import PDFLoader
from app.models.config import AppConfig
from app.models.document import (
    BoundingBox,
    DocumentIR,
    DocumentType,
    ImageRegion,
    PageIR,
    TextBlock,
    TextLine,
    TextSpan,
)
from app.utils.text import normalize_text

logger = logging.getLogger(__name__)


class PDFExtractor:
    """Extract structured text with coordinates from PDF documents."""

    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()

    def extract(
        self, path: str | Path, password: str | None = None
    ) -> DocumentIR:
        """Extract full Document IR from a PDF file.

        Args:
            path: Path to PDF file.
            password: Optional password for encrypted PDFs.

        Returns:
            Complete DocumentIR with text, coordinates, and metadata.
        """
        path = Path(path)
        doc = PDFLoader.open_document(path, password)

        try:
            doc_type = PDFClassifier.classify(doc)
            file_hash = DocumentIR.compute_file_hash(path)

            document = DocumentIR(
                source_path=str(path),
                file_hash_sha256=file_hash,
                document_type=doc_type,
                num_pages=doc.page_count,
                metadata=self._extract_metadata(doc),
                has_forms=bool(doc.is_form_pdf),
                has_annotations=self._has_annotations(doc),
                has_encryption=doc.is_encrypted,
            )

            # Extract form fields
            if document.has_forms:
                document.form_fields = self._extract_form_fields(doc)

            # Extract annotations
            if document.has_annotations:
                document.annotations = self._extract_annotations(doc)

            # Extract pages
            for page_num in range(doc.page_count):
                page = doc[page_num]
                page_ir = self._extract_page(page, page_num, doc_type)
                document.pages.append(page_ir)

            logger.info(
                "Extracted %d pages from %s (%s)",
                len(document.pages),
                path.name,
                doc_type.value,
            )
            return document

        finally:
            doc.close()

    def _extract_page(
        self, page: fitz.Page, page_num: int, doc_type: DocumentType
    ) -> PageIR:
        """Extract text and structure from a single page."""
        needs_ocr = PDFClassifier.page_needs_ocr(page)
        rect = page.rect

        page_ir = PageIR(
            page_number=page_num,
            width=rect.width,
            height=rect.height,
            rotation=page.rotation,
            has_native_text=not needs_ocr,
            needs_ocr=needs_ocr and self.config.ocr.enabled,
        )

        # Extract native text with coordinates
        if not needs_ocr or doc_type == DocumentType.HYBRID:
            blocks = self._extract_text_blocks(page)
            page_ir.blocks = blocks

        # Identify image regions that may need OCR
        if needs_ocr or doc_type == DocumentType.HYBRID:
            page_ir.image_regions = self._extract_image_regions(page)

        return page_ir

    def _extract_text_blocks(self, page: fitz.Page) -> list[TextBlock]:
        """Extract text blocks with full coordinate and font information."""
        blocks: list[TextBlock] = []
        page_dict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)

        for block_idx, block_data in enumerate(page_dict.get("blocks", [])):
            if block_data.get("type") != 0:  # 0 = text block
                continue

            text_block = TextBlock(
                reading_order=block_idx,
                bbox=BoundingBox(
                    x0=block_data["bbox"][0],
                    y0=block_data["bbox"][1],
                    x1=block_data["bbox"][2],
                    y1=block_data["bbox"][3],
                ),
            )

            for line_data in block_data.get("lines", []):
                text_line = TextLine(
                    bbox=BoundingBox(
                        x0=line_data["bbox"][0],
                        y0=line_data["bbox"][1],
                        x1=line_data["bbox"][2],
                        y1=line_data["bbox"][3],
                    )
                )

                for span_data in line_data.get("spans", []):
                    text = span_data.get("text", "")
                    if not text:
                        continue

                    normalized, offset_map = normalize_text(text)

                    span = TextSpan(
                        text=text,
                        bbox=BoundingBox(
                            x0=span_data["bbox"][0],
                            y0=span_data["bbox"][1],
                            x1=span_data["bbox"][2],
                            y1=span_data["bbox"][3],
                        ),
                        font_name=span_data.get("font", ""),
                        font_size=span_data.get("size", 0.0),
                        is_bold="Bold" in span_data.get("font", "")
                        or "bold" in span_data.get("font", ""),
                        is_italic="Italic" in span_data.get("font", "")
                        or "italic" in span_data.get("font", ""),
                        color=span_data.get("color", 0),
                        origin_x=span_data.get("origin", (0, 0))[0],
                        origin_y=span_data.get("origin", (0, 0))[1],
                        text_normalized=normalized,
                        char_offset_map=offset_map,
                        from_ocr=False,
                        ocr_confidence=1.0,
                    )
                    text_line.spans.append(span)

                if text_line.spans:
                    blocks_bbox = text_line.compute_bbox()
                    if blocks_bbox:
                        text_line.bbox = blocks_bbox
                    text_block.lines.append(text_line)

            if text_block.lines:
                blocks.append(text_block)

        return blocks

    def _extract_image_regions(self, page: fitz.Page) -> list[ImageRegion]:
        """Extract image regions from a page for potential OCR."""
        regions: list[ImageRegion] = []
        images = page.get_images(full=True)

        for img_idx, img_info in enumerate(images):
            xref = img_info[0]
            try:
                # Get image bbox on page
                rects = page.get_image_rects(xref)
                if rects:
                    rect = rects[0]
                    region = ImageRegion(
                        bbox=BoundingBox(
                            x0=rect.x0, y0=rect.y0,
                            x1=rect.x1, y1=rect.y1,
                        ),
                        image_index=img_idx,
                    )
                    regions.append(region)
            except Exception:
                logger.debug("Could not get rect for image xref %d", xref)

        return regions

    def _extract_metadata(self, doc: fitz.Document) -> dict[str, Any]:
        """Extract document metadata."""
        meta = doc.metadata or {}
        return {k: v for k, v in meta.items() if v}

    def _has_annotations(self, doc: fitz.Document) -> bool:
        """Check if document has any annotations."""
        for page_num in range(min(doc.page_count, 10)):  # Sample first 10 pages
            page = doc[page_num]
            if page.annots():
                return True
        return False

    def _extract_form_fields(self, doc: fitz.Document) -> list[dict[str, Any]]:
        """Extract form field information."""
        fields: list[dict[str, Any]] = []
        for page_num in range(doc.page_count):
            page = doc[page_num]
            widgets = page.widgets()
            if widgets:
                for widget in widgets:
                    fields.append({
                        "page": page_num,
                        "field_name": widget.field_name or "",
                        "field_value": widget.field_value or "",
                        "field_type": widget.field_type,
                        "rect": list(widget.rect),
                    })
        return fields

    def _extract_annotations(self, doc: fitz.Document) -> list[dict[str, Any]]:
        """Extract annotation information."""
        annots_list: list[dict[str, Any]] = []
        for page_num in range(doc.page_count):
            page = doc[page_num]
            for annot in page.annots():
                annots_list.append({
                    "page": page_num,
                    "type": annot.type[1] if annot.type else "unknown",
                    "content": annot.info.get("content", ""),
                    "rect": list(annot.rect),
                })
        return annots_list

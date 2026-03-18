"""Irreversible PDF redaction engine using PyMuPDF.

Uses PyMuPDF's built-in redaction API which truly removes content
from the PDF (not just an overlay). Also cleans metadata, annotations,
and form fields.
"""

from __future__ import annotations

import logging
from pathlib import Path

import fitz

from app.models.config import AppConfig
from app.models.entities import RedactionAction, RedactionPlan

logger = logging.getLogger(__name__)


class RedactionEngine:
    """Apply irreversible redactions to PDF documents.

    Uses PyMuPDF's `add_redact_annot()` + `apply_redactions()` which
    physically removes content from the PDF content stream.
    """

    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()

    def redact(
        self,
        input_path: str | Path,
        output_path: str | Path,
        plan: RedactionPlan,
        password: str | None = None,
    ) -> Path:
        """Apply redaction plan to a PDF and save the result.

        Args:
            input_path: Source PDF path.
            output_path: Destination path for redacted PDF.
            plan: Redaction plan with items to apply.
            password: Optional password for encrypted source PDF.

        Returns:
            Path to the redacted PDF.
        """
        input_path = Path(input_path)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        doc = fitz.open(str(input_path))
        if doc.is_encrypted and password:
            doc.authenticate(password)

        try:
            # Apply redactions page by page
            pages_modified = set()
            for item in plan.items:
                page = doc[item.page_number]
                pages_modified.add(item.page_number)

                fill_color = tuple(self.config.redaction.color)

                for bbox in item.bboxes:
                    rect = fitz.Rect(bbox.to_fitz_rect())

                    # Expand slightly to ensure full coverage
                    rect = rect + (-1, -1, 1, 1)

                    # Add redaction annotation
                    if item.replacement_text and self.config.redaction.style == "placeholder_text":
                        page.add_redact_annot(
                            rect,
                            text=item.replacement_text,
                            fontsize=8,
                            fill=fill_color,
                            text_color=(1, 1, 1),  # White text on dark bg
                        )
                    else:
                        page.add_redact_annot(
                            rect,
                            fill=fill_color,
                        )

            # Apply all redactions (irreversible content removal)
            for page_num in pages_modified:
                page = doc[page_num]
                page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_REMOVE)

            # Clean metadata
            self._clean_metadata(doc)

            # Remove remaining annotations
            self._clean_annotations(doc)

            # Remove form fields
            self._clean_form_fields(doc)

            # Save
            doc.save(
                str(output_path),
                garbage=4,  # Maximum garbage collection
                deflate=True,
                clean=True,
            )

            logger.info(
                "Redacted PDF saved: %s (%d pages modified, %d redactions)",
                output_path.name,
                len(pages_modified),
                len(plan.items),
            )
            return output_path

        finally:
            doc.close()

    def _clean_metadata(self, doc: fitz.Document) -> None:
        """Remove potentially sensitive metadata."""
        # Clear standard metadata fields
        doc.set_metadata({
            "title": "",
            "author": "",
            "subject": "",
            "keywords": "",
            "creator": "PDF Anonymizer",
            "producer": "PDF Anonymizer",
            "creationDate": "",
            "modDate": "",
        })

        # Remove XMP metadata
        try:
            doc.del_xml_metadata()
        except Exception:
            logger.debug("Could not remove XMP metadata")

    def _clean_annotations(self, doc: fitz.Document) -> None:
        """Remove all annotations from the document."""
        for page_num in range(doc.page_count):
            page = doc[page_num]
            annots = list(page.annots())
            for annot in annots:
                try:
                    page.delete_annot(annot)
                except Exception:
                    logger.debug(
                        "Could not delete annotation on page %d", page_num
                    )

    def _clean_form_fields(self, doc: fitz.Document) -> None:
        """Remove form fields that might contain sensitive data."""
        for page_num in range(doc.page_count):
            page = doc[page_num]
            widgets = list(page.widgets()) if page.widgets() else []
            for widget in widgets:
                try:
                    # Reset field value
                    widget.field_value = ""
                    widget.update()
                except Exception:
                    logger.debug(
                        "Could not clear widget on page %d", page_num
                    )

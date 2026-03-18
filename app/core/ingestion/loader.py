"""PDF file loading and validation."""

from __future__ import annotations

import logging
from pathlib import Path

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


class PDFLoadError(Exception):
    """Raised when a PDF cannot be loaded."""


class PDFLoader:
    """Load and validate PDF files."""

    SUPPORTED_EXTENSIONS = {".pdf"}
    MAX_FILE_SIZE_MB = 500

    @classmethod
    def validate_file(cls, path: str | Path) -> Path:
        """Validate that the file exists, is a PDF, and is within size limits."""
        path = Path(path)

        if not path.exists():
            raise PDFLoadError(f"File not found: {path}")

        if not path.is_file():
            raise PDFLoadError(f"Not a file: {path}")

        if path.suffix.lower() not in cls.SUPPORTED_EXTENSIONS:
            raise PDFLoadError(f"Unsupported file type: {path.suffix}")

        size_mb = path.stat().st_size / (1024 * 1024)
        if size_mb > cls.MAX_FILE_SIZE_MB:
            raise PDFLoadError(
                f"File too large: {size_mb:.1f}MB (max {cls.MAX_FILE_SIZE_MB}MB)"
            )

        return path

    @classmethod
    def open_document(
        cls, path: str | Path, password: str | None = None
    ) -> fitz.Document:
        """Open a PDF document with PyMuPDF.

        Args:
            path: Path to PDF file.
            password: Optional password for encrypted PDFs.

        Returns:
            PyMuPDF Document object.

        Raises:
            PDFLoadError: If the file cannot be opened.
        """
        path = cls.validate_file(path)

        try:
            doc = fitz.open(str(path))
        except Exception as e:
            raise PDFLoadError(f"Cannot open PDF: {e}") from e

        if doc.is_encrypted:
            if password:
                if not doc.authenticate(password):
                    doc.close()
                    raise PDFLoadError("Invalid password for encrypted PDF")
            else:
                doc.close()
                raise PDFLoadError(
                    "PDF is encrypted. Please provide the password."
                )

        if doc.page_count == 0:
            doc.close()
            raise PDFLoadError("PDF has no pages")

        logger.info(
            "Opened PDF: %s (%d pages)", path.name, doc.page_count
        )
        return doc

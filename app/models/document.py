"""Document Intermediate Representation (Document IR).

This module defines the core data structures that represent a PDF document
throughout the processing pipeline. The IR preserves spatial information
(bounding boxes), text content, reading order, and metadata needed for
accurate detection and redaction.
"""

from __future__ import annotations

import hashlib
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    """Classification of PDF document type."""

    NATIVE = "native"
    SCANNED = "scanned"
    HYBRID = "hybrid"
    UNKNOWN = "unknown"


class BoundingBox(BaseModel):
    """Axis-aligned bounding box in PDF coordinates (points from bottom-left)."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def area(self) -> float:
        return self.width * self.height

    def overlaps(self, other: BoundingBox) -> bool:
        """Check if this box overlaps with another."""
        return not (
            self.x1 < other.x0
            or self.x0 > other.x1
            or self.y1 < other.y0
            or self.y0 > other.y1
        )

    def expand(self, margin: float) -> BoundingBox:
        """Return a new box expanded by margin on all sides."""
        return BoundingBox(
            x0=self.x0 - margin,
            y0=self.y0 - margin,
            x1=self.x1 + margin,
            y1=self.y1 + margin,
        )

    def to_fitz_rect(self) -> tuple[float, float, float, float]:
        """Convert to PyMuPDF rect tuple."""
        return (self.x0, self.y0, self.x1, self.y1)


class TextSpan(BaseModel):
    """A contiguous run of text with uniform styling."""

    text: str
    bbox: BoundingBox
    font_name: str = ""
    font_size: float = 0.0
    is_bold: bool = False
    is_italic: bool = False
    color: int = 0
    origin_x: float = 0.0
    origin_y: float = 0.0
    # Normalized text for detection (lowercase, unicode-normalized)
    text_normalized: str = ""
    # Character offset mapping: normalized[i] -> original char index
    char_offset_map: list[int] = Field(default_factory=list)
    # Source of this text
    from_ocr: bool = False
    ocr_confidence: float = 1.0


class TextLine(BaseModel):
    """A line of text composed of one or more spans."""

    spans: list[TextSpan] = Field(default_factory=list)
    bbox: BoundingBox | None = None

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.spans)

    @property
    def text_normalized(self) -> str:
        return "".join(s.text_normalized for s in self.spans)

    def compute_bbox(self) -> BoundingBox | None:
        if not self.spans:
            return None
        return BoundingBox(
            x0=min(s.bbox.x0 for s in self.spans),
            y0=min(s.bbox.y0 for s in self.spans),
            x1=max(s.bbox.x1 for s in self.spans),
            y1=max(s.bbox.y1 for s in self.spans),
        )


class TextBlock(BaseModel):
    """A block of text (paragraph-level grouping)."""

    lines: list[TextLine] = Field(default_factory=list)
    bbox: BoundingBox | None = None
    block_type: str = "text"  # text, table, header, footer
    reading_order: int = 0

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @property
    def text_normalized(self) -> str:
        return "\n".join(line.text_normalized for line in self.lines)


class ImageRegion(BaseModel):
    """An image region within a page."""

    bbox: BoundingBox
    image_index: int = 0
    # OCR results for this image region
    ocr_text: str = ""
    ocr_confidence: float = 0.0
    ocr_lines: list[TextLine] = Field(default_factory=list)


class PageIR(BaseModel):
    """Intermediate representation of a single page."""

    page_number: int  # 0-indexed
    width: float
    height: float
    rotation: int = 0
    blocks: list[TextBlock] = Field(default_factory=list)
    image_regions: list[ImageRegion] = Field(default_factory=list)
    has_native_text: bool = True
    needs_ocr: bool = False
    ocr_applied: bool = False
    ocr_confidence: float = 1.0

    @property
    def full_text(self) -> str:
        """All text on the page in reading order."""
        parts = [b.text for b in sorted(self.blocks, key=lambda b: b.reading_order)]
        for img in self.image_regions:
            if img.ocr_text:
                parts.append(img.ocr_text)
        return "\n".join(parts)

    @property
    def full_text_normalized(self) -> str:
        parts = [b.text_normalized for b in sorted(self.blocks, key=lambda b: b.reading_order)]
        return "\n".join(parts)

    @property
    def all_lines(self) -> list[TextLine]:
        lines = []
        for block in self.blocks:
            lines.extend(block.lines)
        for img in self.image_regions:
            lines.extend(img.ocr_lines)
        return lines

    @property
    def all_spans(self) -> list[TextSpan]:
        spans = []
        for line in self.all_lines:
            spans.extend(line.spans)
        return spans


class DocumentIR(BaseModel):
    """Complete intermediate representation of a PDF document."""

    source_path: str
    file_hash_sha256: str = ""
    document_type: DocumentType = DocumentType.UNKNOWN
    num_pages: int = 0
    pages: list[PageIR] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    has_forms: bool = False
    has_annotations: bool = False
    has_encryption: bool = False
    form_fields: list[dict[str, Any]] = Field(default_factory=list)
    annotations: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.full_text for p in self.pages)

    @classmethod
    def compute_file_hash(cls, file_path: str | Path) -> str:
        h = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()

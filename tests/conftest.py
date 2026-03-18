"""Shared test fixtures."""

from __future__ import annotations

from pathlib import Path

import fitz
import pytest

from app.models.config import AppConfig
from app.models.document import BoundingBox, PageIR, TextBlock, TextLine, TextSpan


@pytest.fixture
def app_config() -> AppConfig:
    """Default test configuration."""
    return AppConfig(
        policy_mode="balanced",
        ocr={"enabled": False},
    )


@pytest.fixture
def sample_bbox() -> BoundingBox:
    return BoundingBox(x0=50, y0=100, x1=200, y1=120)


def make_span(text: str, x0: float = 50, y0: float = 100, x1: float = 200, y1: float = 120) -> TextSpan:
    """Create a TextSpan for testing."""
    from app.utils.text import normalize_text

    normalized, offset_map = normalize_text(text)
    return TextSpan(
        text=text,
        bbox=BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1),
        text_normalized=normalized,
        char_offset_map=offset_map,
    )


def make_page(texts: list[str], page_number: int = 0) -> PageIR:
    """Create a PageIR from a list of text strings (one per line)."""
    blocks = []
    y = 50
    for text in texts:
        span = make_span(text, x0=50, y0=y, x1=500, y1=y + 15)
        line = TextLine(
            spans=[span],
            bbox=span.bbox,
        )
        block = TextBlock(
            lines=[line],
            bbox=span.bbox,
            reading_order=len(blocks),
        )
        blocks.append(block)
        y += 20

    return PageIR(
        page_number=page_number,
        width=595,
        height=842,
        blocks=blocks,
    )


@pytest.fixture
def tmp_pdf(tmp_path: Path) -> Path:
    """Create a temporary PDF with sample Italian text for testing."""
    pdf_path = tmp_path / "test_sample.pdf"
    doc = fitz.open()

    # Page 1: Mixed content
    page = doc.new_page(width=595, height=842)
    page.insert_text(
        (50, 50),
        "DOCUMENTO DI ESEMPIO",
        fontsize=14,
    )
    page.insert_text(
        (50, 80),
        "Nome: Mario Rossi",
        fontsize=11,
    )
    page.insert_text(
        (50, 100),
        "Codice Fiscale: RSSMRA85M01H501Z",
        fontsize=11,
    )
    page.insert_text(
        (50, 120),
        "Email: mario.rossi@example.com",
        fontsize=11,
    )
    page.insert_text(
        (50, 140),
        "Telefono: +39 02 1234567",
        fontsize=11,
    )
    page.insert_text(
        (50, 160),
        "IBAN: IT60X0542811101000000123456",
        fontsize=11,
    )
    page.insert_text(
        (50, 180),
        "Via Roma 123, 00100 Roma (RM)",
        fontsize=11,
    )
    page.insert_text(
        (50, 200),
        "Nato a Milano il 01/01/1985",
        fontsize=11,
    )
    page.insert_text(
        (50, 220),
        "Targa: AB123CD",
        fontsize=11,
    )

    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


@pytest.fixture
def tmp_pdf_uppercase(tmp_path: Path) -> Path:
    """Create a PDF with all-uppercase Italian text."""
    pdf_path = tmp_path / "test_uppercase.pdf"
    doc = fitz.open()

    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 50), "MARIO ROSSI", fontsize=11)
    page.insert_text((50, 70), "CODICE FISCALE: RSSMRA85M01H501Z", fontsize=11)
    page.insert_text((50, 90), "EMAIL: MARIO.ROSSI@EXAMPLE.COM", fontsize=11)
    page.insert_text((50, 110), "VIA ROMA 123, 00100 ROMA", fontsize=11)
    page.insert_text((50, 130), "IBAN: IT60X0542811101000000123456", fontsize=11)

    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


@pytest.fixture
def tmp_pdf_lowercase(tmp_path: Path) -> Path:
    """Create a PDF with all-lowercase Italian text."""
    pdf_path = tmp_path / "test_lowercase.pdf"
    doc = fitz.open()

    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 50), "mario rossi", fontsize=11)
    page.insert_text((50, 70), "codice fiscale: rssmra85m01h501z", fontsize=11)
    page.insert_text((50, 90), "email: mario.rossi@example.com", fontsize=11)
    page.insert_text((50, 110), "via roma 123, 00100 roma", fontsize=11)

    doc.save(str(pdf_path))
    doc.close()
    return pdf_path

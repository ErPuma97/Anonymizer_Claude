"""Tests for post-redaction verification."""

from pathlib import Path

import fitz
import pytest

from app.core.verification.verifier import Verifier, VerificationResult
from app.models.entities import Entity, EntityType, RedactionPlan


class TestVerifier:
    """Test post-redaction verification."""

    @pytest.fixture
    def verifier(self):
        return Verifier()

    @pytest.fixture
    def clean_pdf(self, tmp_path) -> Path:
        """Create a clean PDF with no sensitive data."""
        pdf_path = tmp_path / "clean.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "This is clean content.")
        doc.save(str(pdf_path))
        doc.close()
        return pdf_path

    def test_clean_pdf_passes(self, verifier, clean_pdf):
        plan = RedactionPlan(document_path="test.pdf")
        result = verifier.verify(clean_pdf, plan, [])
        assert result.passed
        assert len(result.critical_issues) == 0

    def test_detects_text_leak(self, verifier, tmp_path):
        """Test that verifier catches leaked entity text."""
        pdf_path = tmp_path / "leaky.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "Contains RSSMRA85M01H501Z which should be redacted")
        doc.save(str(pdf_path))
        doc.close()

        entity = Entity(
            entity_id="test",
            entity_type=EntityType.CODICE_FISCALE,
            text="RSSMRA85M01H501Z",
            confidence=0.95,
            user_enabled=True,
        )
        plan = RedactionPlan(document_path="test.pdf")
        result = verifier.verify(pdf_path, plan, [entity])
        assert not result.passed
        assert result.residual_entities_found > 0

    def test_metadata_check(self, verifier, tmp_path):
        """Test metadata verification."""
        pdf_path = tmp_path / "meta.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "test")
        doc.set_metadata({"author": "Mario Rossi"})
        doc.save(str(pdf_path))
        doc.close()

        result = verifier.verify(pdf_path, RedactionPlan(document_path=""), [])
        assert not result.metadata_clean
        assert any(i.category == "metadata" for i in result.issues)

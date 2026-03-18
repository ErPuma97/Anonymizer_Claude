"""Integration tests for the anonymization pipeline."""

from pathlib import Path

import pytest

from app.models.config import AppConfig
from app.services.pipeline import AnonymizationPipeline


class TestPipelineIntegration:
    """Integration tests using generated test PDFs."""

    @pytest.fixture
    def pipeline(self):
        config = AppConfig(
            policy_mode="balanced",
            ocr={"enabled": False},
            detection={"ner_enabled": False},  # Avoid spaCy dependency in CI
        )
        return AnonymizationPipeline(config)

    def test_analyze_only(self, pipeline, tmp_pdf):
        result = pipeline.analyze_only(tmp_pdf)
        assert result.success
        assert result.entities_detected > 0
        assert result.output_path == ""

    def test_full_pipeline(self, pipeline, tmp_pdf, tmp_path):
        output_dir = tmp_path / "output"
        result = pipeline.process_file(tmp_pdf, output_dir)
        assert result.success
        assert result.output_path
        assert Path(result.output_path).exists()
        assert result.entities_detected > 0
        assert result.entities_redacted > 0

    def test_verification_runs(self, pipeline, tmp_pdf, tmp_path):
        output_dir = tmp_path / "output"
        result = pipeline.process_file(tmp_pdf, output_dir)
        assert result.success
        assert result.verification is not None
        assert len(result.verification.checks_performed) >= 3

    def test_reports_generated(self, pipeline, tmp_pdf, tmp_path):
        output_dir = tmp_path / "output"
        result = pipeline.process_file(tmp_pdf, output_dir)
        assert result.success
        assert "json" in result.report_paths
        assert Path(result.report_paths["json"]).exists()

    def test_uppercase_pdf(self, pipeline, tmp_pdf_uppercase, tmp_path):
        """Verify detection works on all-uppercase text."""
        result = pipeline.analyze_only(tmp_pdf_uppercase)
        assert result.success
        assert result.entities_detected > 0
        # Should detect at minimum: CF, email, address, IBAN
        entity_types = {e.entity_type.value for e in result.entities}
        assert "CODICE_FISCALE" in entity_types or "EMAIL" in entity_types

    def test_lowercase_pdf(self, pipeline, tmp_pdf_lowercase, tmp_path):
        """Verify detection works on all-lowercase text."""
        result = pipeline.analyze_only(tmp_pdf_lowercase)
        assert result.success
        assert result.entities_detected > 0

    def test_batch_processing(self, pipeline, tmp_pdf, tmp_pdf_uppercase, tmp_path):
        output_dir = tmp_path / "output"
        results = pipeline.process_batch(
            [str(tmp_pdf), str(tmp_pdf_uppercase)], output_dir
        )
        assert len(results) == 2
        assert all(r.success for r in results)

    def test_invalid_file(self, pipeline, tmp_path):
        fake_pdf = tmp_path / "not_a.pdf"
        fake_pdf.write_text("not a pdf")
        result = pipeline.process_file(fake_pdf, tmp_path / "output")
        assert not result.success
        assert result.error


class TestPipelineStrictMode:
    """Test strict mode catches more entities."""

    def test_strict_detects_more(self, tmp_pdf):
        strict_config = AppConfig(
            policy_mode="strict",
            ocr={"enabled": False},
            detection={"ner_enabled": False},
        )
        balanced_config = AppConfig(
            policy_mode="balanced",
            ocr={"enabled": False},
            detection={"ner_enabled": False},
        )

        strict_pipeline = AnonymizationPipeline(strict_config)
        balanced_pipeline = AnonymizationPipeline(balanced_config)

        strict_result = strict_pipeline.analyze_only(tmp_pdf)
        balanced_result = balanced_pipeline.analyze_only(tmp_pdf)

        assert strict_result.success
        assert balanced_result.success
        assert strict_result.entities_redacted >= balanced_result.entities_redacted

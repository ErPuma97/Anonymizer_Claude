"""Main anonymization pipeline orchestrator.

Coordinates all processing stages: ingestion -> extraction -> OCR ->
layout -> detection -> resolution -> policy -> redaction -> verification -> reporting.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable

import fitz
from pydantic import BaseModel, Field

from app.core.detection.composite_detector import CompositeDetector
from app.core.ingestion.loader import PDFLoader
from app.core.layout.analyzer import LayoutAnalyzer
from app.core.ocr.engine import OCREngine
from app.core.pdf.extractor import PDFExtractor
from app.core.policy.engine import PolicyEngine
from app.core.redaction.engine import RedactionEngine
from app.core.reporting.generator import ReportGenerator
from app.core.resolution.resolver import EntityResolver
from app.core.verification.verifier import VerificationResult, Verifier
from app.models.config import AppConfig
from app.models.document import DocumentIR
from app.models.entities import Entity, EntityGroup, RedactionPlan

logger = logging.getLogger(__name__)


class PipelineResult(BaseModel):
    """Result of processing a single PDF."""

    input_path: str
    output_path: str = ""
    success: bool = False
    error: str = ""
    document_type: str = ""
    entities_detected: int = 0
    entities_redacted: int = 0
    entity_groups: int = 0
    verification_passed: bool = False
    verification_issues: int = 0
    report_paths: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    # Internal references (excluded from serialization)
    entities: list[Entity] = Field(default_factory=list, exclude=True)
    groups: list[EntityGroup] = Field(default_factory=list, exclude=True)
    plan: RedactionPlan | None = Field(default=None, exclude=True)
    verification: VerificationResult | None = Field(default=None, exclude=True)
    document_ir: DocumentIR | None = Field(default=None, exclude=True)


class AnonymizationPipeline:
    """Orchestrates the full PDF anonymization workflow."""

    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()
        self.extractor = PDFExtractor(self.config)
        self.ocr_engine = OCREngine(self.config)
        self.layout_analyzer = LayoutAnalyzer()
        self.detector = CompositeDetector(self.config)
        self.resolver = EntityResolver()
        self.policy_engine = PolicyEngine(self.config)
        self.redaction_engine = RedactionEngine(self.config)
        self.verifier = Verifier()
        self.report_generator = ReportGenerator(self.config)

    def process_file(
        self,
        input_path: str | Path,
        output_dir: str | Path | None = None,
        password: str | None = None,
        progress_callback: Callable[[str, float], None] | None = None,
    ) -> PipelineResult:
        """Process a single PDF file through the full pipeline.

        Args:
            input_path: Path to input PDF.
            output_dir: Directory for output files. Defaults to config.
            password: Optional PDF password.
            progress_callback: Called with (stage_name, progress_0_to_1).

        Returns:
            PipelineResult with all processing details.
        """
        input_path = Path(input_path)
        result = PipelineResult(input_path=str(input_path))

        def _progress(stage: str, pct: float) -> None:
            if progress_callback:
                progress_callback(stage, pct)

        try:
            # Stage 1: Extract
            _progress("Extracting text...", 0.05)
            doc_ir = self.extractor.extract(input_path, password)
            result.document_type = doc_ir.document_type.value
            result.warnings.extend(doc_ir.warnings)

            # Stage 2: OCR (if needed)
            _progress("Running OCR...", 0.15)
            if any(p.needs_ocr for p in doc_ir.pages):
                fitz_doc = fitz.open(str(input_path))
                try:
                    doc_ir = self.ocr_engine.process_document(doc_ir, fitz_doc)
                finally:
                    fitz_doc.close()

            # Stage 3: Layout analysis
            _progress("Analyzing layout...", 0.25)
            doc_ir = self.layout_analyzer.analyze(doc_ir)
            result.document_ir = doc_ir

            # Stage 4: Entity detection
            _progress("Detecting entities...", 0.35)
            entities = self.detector.detect(doc_ir)
            result.entities_detected = len(entities)

            # Stage 5: Entity resolution
            _progress("Resolving entities...", 0.50)
            entities, groups = self.resolver.resolve(entities)
            result.entities = entities
            result.groups = groups
            result.entity_groups = len(groups)

            # Stage 6: Create redaction plan
            _progress("Creating redaction plan...", 0.55)
            plan = self.policy_engine.create_redaction_plan(
                entities, str(input_path)
            )
            result.plan = plan
            result.entities_redacted = plan.total_entities

            # Stage 7: Apply redaction
            _progress("Applying redactions...", 0.65)
            output_path = self._get_output_path(input_path, output_dir)
            self.redaction_engine.redact(input_path, output_path, plan, password)
            result.output_path = str(output_path)

            # Stage 8: Verification
            _progress("Verifying...", 0.80)
            verification = self.verifier.verify(output_path, plan, entities)
            result.verification = verification
            result.verification_passed = verification.passed
            result.verification_issues = len(verification.issues)

            # Stage 9: Reporting
            _progress("Generating reports...", 0.90)
            report_paths = self.report_generator.generate(
                input_path, output_path, entities, plan, verification,
                report_dir=output_path.parent,
            )
            result.report_paths = {k: str(v) for k, v in report_paths.items()}

            result.success = True
            _progress("Complete", 1.0)

            logger.info(
                "Pipeline complete for %s: %d entities, %d redacted, verification %s",
                input_path.name,
                result.entities_detected,
                result.entities_redacted,
                "PASSED" if result.verification_passed else "FAILED",
            )

        except Exception as e:
            result.success = False
            result.error = str(e)
            logger.error("Pipeline failed for %s: %s", input_path, e, exc_info=True)

        return result

    def process_batch(
        self,
        input_paths: list[str | Path],
        output_dir: str | Path | None = None,
        progress_callback: Callable[[str, int, int, float], None] | None = None,
    ) -> list[PipelineResult]:
        """Process multiple PDF files.

        Args:
            input_paths: List of PDF paths.
            output_dir: Output directory.
            progress_callback: Called with (filename, file_index, total, progress).

        Returns:
            List of PipelineResults.
        """
        results: list[PipelineResult] = []
        total = len(input_paths)

        for idx, path in enumerate(input_paths):
            filename = Path(path).name

            def file_progress(stage: str, pct: float) -> None:
                if progress_callback:
                    progress_callback(filename, idx, total, pct)

            result = self.process_file(path, output_dir, progress_callback=file_progress)
            results.append(result)

            logger.info(
                "Batch progress: %d/%d (%s: %s)",
                idx + 1,
                total,
                filename,
                "OK" if result.success else f"FAILED: {result.error}",
            )

        return results

    def analyze_only(
        self,
        input_path: str | Path,
        password: str | None = None,
        progress_callback: Callable[[str, float], None] | None = None,
    ) -> PipelineResult:
        """Run only analysis (no redaction) to preview entities.

        Returns a PipelineResult with entities but no output file.
        """
        input_path = Path(input_path)
        result = PipelineResult(input_path=str(input_path))

        def _progress(stage: str, pct: float) -> None:
            if progress_callback:
                progress_callback(stage, pct)

        try:
            _progress("Extracting text...", 0.10)
            doc_ir = self.extractor.extract(input_path, password)
            result.document_type = doc_ir.document_type.value
            result.warnings.extend(doc_ir.warnings)

            _progress("Running OCR...", 0.25)
            if any(p.needs_ocr for p in doc_ir.pages):
                fitz_doc = fitz.open(str(input_path))
                try:
                    doc_ir = self.ocr_engine.process_document(doc_ir, fitz_doc)
                finally:
                    fitz_doc.close()

            _progress("Analyzing layout...", 0.40)
            doc_ir = self.layout_analyzer.analyze(doc_ir)
            result.document_ir = doc_ir

            _progress("Detecting entities...", 0.55)
            entities = self.detector.detect(doc_ir)

            _progress("Resolving entities...", 0.75)
            entities, groups = self.resolver.resolve(entities)
            result.entities = entities
            result.groups = groups
            result.entities_detected = len(entities)
            result.entity_groups = len(groups)

            _progress("Creating plan...", 0.90)
            plan = self.policy_engine.create_redaction_plan(entities, str(input_path))
            result.plan = plan
            result.entities_redacted = plan.total_entities

            result.success = True
            _progress("Analysis complete", 1.0)

        except Exception as e:
            result.success = False
            result.error = str(e)
            logger.error("Analysis failed for %s: %s", input_path, e, exc_info=True)

        return result

    def _get_output_path(
        self, input_path: Path, output_dir: str | Path | None
    ) -> Path:
        """Determine output file path."""
        suffix = self.config.output.suffix
        out_name = f"{input_path.stem}{suffix}.pdf"

        if output_dir:
            out_dir = Path(output_dir)
        else:
            out_dir = input_path.parent / self.config.output.directory

        out_dir.mkdir(parents=True, exist_ok=True)
        return out_dir / out_name

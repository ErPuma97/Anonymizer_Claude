"""Post-redaction verification.

Re-extracts text from the redacted PDF and checks for:
- Residual sensitive text
- Sensitive metadata
- Remaining annotations
- Form field values
- OCR layer text (if applicable)
"""

from __future__ import annotations

import logging
from pathlib import Path

import fitz
from pydantic import BaseModel, Field

from app.models.entities import Entity, RedactionPlan

logger = logging.getLogger(__name__)


class VerificationIssue(BaseModel):
    """A single verification issue found in the redacted PDF."""

    severity: str  # "critical", "warning", "info"
    category: str  # "text_leak", "metadata", "annotation", "form_field"
    description: str
    page_number: int | None = None
    details: str = ""


class VerificationResult(BaseModel):
    """Result of post-redaction verification."""

    passed: bool = True
    issues: list[VerificationIssue] = Field(default_factory=list)
    checks_performed: list[str] = Field(default_factory=list)
    residual_entities_found: int = 0
    metadata_clean: bool = True
    annotations_clean: bool = True
    form_fields_clean: bool = True

    @property
    def critical_issues(self) -> list[VerificationIssue]:
        return [i for i in self.issues if i.severity == "critical"]

    @property
    def warnings(self) -> list[VerificationIssue]:
        return [i for i in self.issues if i.severity == "warning"]


class Verifier:
    """Verify that redaction was successful and complete."""

    def verify(
        self,
        redacted_path: str | Path,
        plan: RedactionPlan,
        original_entities: list[Entity],
    ) -> VerificationResult:
        """Run all verification checks on a redacted PDF.

        Args:
            redacted_path: Path to the redacted PDF.
            plan: The redaction plan that was applied.
            original_entities: List of entities that were detected.

        Returns:
            VerificationResult with any issues found.
        """
        result = VerificationResult()
        redacted_path = Path(redacted_path)

        doc = fitz.open(str(redacted_path))
        try:
            # Check 1: Text leak detection
            result.checks_performed.append("text_leak_check")
            self._check_text_leaks(doc, original_entities, result)

            # Check 2: Metadata
            result.checks_performed.append("metadata_check")
            self._check_metadata(doc, result)

            # Check 3: Annotations
            result.checks_performed.append("annotation_check")
            self._check_annotations(doc, result)

            # Check 4: Form fields
            result.checks_performed.append("form_field_check")
            self._check_form_fields(doc, result)

            # Determine overall pass/fail
            result.passed = len(result.critical_issues) == 0

            logger.info(
                "Verification %s: %d issues (%d critical)",
                "PASSED" if result.passed else "FAILED",
                len(result.issues),
                len(result.critical_issues),
            )

        finally:
            doc.close()

        return result

    def _check_text_leaks(
        self,
        doc: fitz.Document,
        entities: list[Entity],
        result: VerificationResult,
    ) -> None:
        """Check if any entity text is still present in the redacted PDF."""
        # Extract all text from redacted PDF
        full_text = ""
        for page_num in range(doc.page_count):
            page = doc[page_num]
            full_text += page.get_text("text") + "\n"

        full_text_lower = full_text.lower()

        # Check each entity that was supposed to be redacted
        for entity in entities:
            if not entity.user_enabled:
                continue

            search_text = entity.text.strip().lower()
            if len(search_text) < 3:
                continue

            if search_text in full_text_lower:
                result.residual_entities_found += 1
                result.issues.append(VerificationIssue(
                    severity="critical",
                    category="text_leak",
                    description=f"Entity text still present: '{entity.text[:30]}...'",
                    page_number=entity.page_number,
                    details=f"Type: {entity.entity_type.value}, "
                            f"Source: {entity.source.value}",
                ))

    def _check_metadata(
        self, doc: fitz.Document, result: VerificationResult
    ) -> None:
        """Check for sensitive metadata fields."""
        meta = doc.metadata or {}

        sensitive_fields = ["author", "subject", "keywords"]
        for field_name in sensitive_fields:
            value = meta.get(field_name, "")
            if value and len(value.strip()) > 0:
                result.metadata_clean = False
                result.issues.append(VerificationIssue(
                    severity="warning",
                    category="metadata",
                    description=f"Metadata field '{field_name}' is not empty",
                    details=f"Value: {value[:50]}",
                ))

    def _check_annotations(
        self, doc: fitz.Document, result: VerificationResult
    ) -> None:
        """Check for remaining annotations."""
        for page_num in range(doc.page_count):
            page = doc[page_num]
            annots = list(page.annots())
            if annots:
                result.annotations_clean = False
                result.issues.append(VerificationIssue(
                    severity="warning",
                    category="annotation",
                    description=f"Page {page_num + 1} has {len(annots)} remaining annotations",
                    page_number=page_num,
                ))

    def _check_form_fields(
        self, doc: fitz.Document, result: VerificationResult
    ) -> None:
        """Check for form fields with values."""
        for page_num in range(doc.page_count):
            page = doc[page_num]
            widgets = list(page.widgets()) if page.widgets() else []
            for widget in widgets:
                if widget.field_value and widget.field_value.strip():
                    result.form_fields_clean = False
                    result.issues.append(VerificationIssue(
                        severity="warning",
                        category="form_field",
                        description=f"Form field '{widget.field_name}' has value",
                        page_number=page_num,
                        details=f"Value: {widget.field_value[:30]}",
                    ))

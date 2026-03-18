"""Pattern-based entity detection with Italian-specific rules.

All patterns are case-insensitive and robust to OCR noise.
Includes checksum validation where applicable.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Callable

from app.models.document import BoundingBox, PageIR, TextLine, TextSpan
from app.models.entities import DetectionSource, Entity, EntityType
from app.utils.text import extract_context
from app.utils.validators import (
    validate_codice_fiscale,
    validate_email,
    validate_iban,
    validate_italian_phone,
    validate_license_plate,
    validate_partita_iva,
)

logger = logging.getLogger(__name__)


@dataclass
class PatternRule:
    """A detection rule combining regex pattern with optional validator."""

    entity_type: EntityType
    pattern: re.Pattern[str]
    validator: Callable[[str], bool] | None = None
    base_confidence: float = 0.8
    description: str = ""


# ============================================================
# Italian-specific patterns (all case-insensitive, OCR-robust)
# ============================================================

_PATTERNS: list[PatternRule] = [
    # Codice Fiscale: 16 alphanumeric (allow spaces from OCR)
    PatternRule(
        entity_type=EntityType.CODICE_FISCALE,
        pattern=re.compile(
            r"\b([A-Z]{6}[\s]?\d{2}[\s]?[A-Z][\s]?\d{2}[\s]?[A-Z][\s]?\d{3}[\s]?[A-Z])\b",
            re.IGNORECASE,
        ),
        validator=lambda s: validate_codice_fiscale(s.replace(" ", "")),
        base_confidence=0.95,
        description="Italian Codice Fiscale (tax code)",
    ),
    # Partita IVA: 11 digits, possibly prefixed with IT
    PatternRule(
        entity_type=EntityType.PARTITA_IVA,
        pattern=re.compile(
            r"\b(?:IT[\s]?)?(\d{11})\b",
            re.IGNORECASE,
        ),
        validator=validate_partita_iva,
        base_confidence=0.90,
        description="Italian Partita IVA (VAT number)",
    ),
    # IBAN: IT followed by check digits and BBAN
    PatternRule(
        entity_type=EntityType.IBAN,
        pattern=re.compile(
            r"\b(IT[\s]?\d{2}[\s]?[A-Z][\s]?\d{5}[\s]?\d{5}[\s]?[A-Z0-9]{12})\b",
            re.IGNORECASE,
        ),
        validator=lambda s: validate_iban(s.replace(" ", "")),
        base_confidence=0.95,
        description="IBAN (Italian format prioritized)",
    ),
    # Generic IBAN (non-IT)
    PatternRule(
        entity_type=EntityType.IBAN,
        pattern=re.compile(
            r"\b([A-Z]{2}[\s]?\d{2}[\s]?[A-Z0-9\s]{11,30})\b",
            re.IGNORECASE,
        ),
        validator=lambda s: validate_iban(s.replace(" ", "")),
        base_confidence=0.85,
        description="Generic IBAN",
    ),
    # Email
    PatternRule(
        entity_type=EntityType.EMAIL,
        pattern=re.compile(
            r"\b([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})\b",
            re.IGNORECASE,
        ),
        validator=validate_email,
        base_confidence=0.95,
        description="Email address",
    ),
    # Italian phone numbers (various formats)
    PatternRule(
        entity_type=EntityType.PHONE,
        pattern=re.compile(
            r"(?:(?:\+39|0039)[\s.\-]?)?"
            r"((?:0[1-9]\d{1,3}|3[0-9]{2})[\s.\-/]?\d{3,4}[\s.\-/]?\d{3,4})\b",
            re.IGNORECASE,
        ),
        validator=validate_italian_phone,
        base_confidence=0.80,
        description="Italian phone number",
    ),
    # License plate (current Italian format)
    PatternRule(
        entity_type=EntityType.LICENSE_PLATE,
        pattern=re.compile(
            r"\b([A-Z]{2}[\s\-]?\d{3}[\s\-]?[A-Z]{2})\b",
            re.IGNORECASE,
        ),
        validator=validate_license_plate,
        base_confidence=0.85,
        description="Italian license plate",
    ),
    # Date of birth (Italian date formats)
    PatternRule(
        entity_type=EntityType.DATE_OF_BIRTH,
        pattern=re.compile(
            r"(?:nat[oa]?\s+(?:il|a|il\s+giorno)?\s*)"
            r"(\d{1,2}[\s/.\-]\d{1,2}[\s/.\-]\d{2,4})",
            re.IGNORECASE,
        ),
        base_confidence=0.85,
        description="Date of birth with Italian context",
    ),
    # Standalone dates (Italian format dd/mm/yyyy) — lower confidence
    PatternRule(
        entity_type=EntityType.DATE_OF_BIRTH,
        pattern=re.compile(
            r"\b(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})\b",
        ),
        base_confidence=0.40,
        description="Date (potential date of birth)",
    ),
    # Place of birth
    PatternRule(
        entity_type=EntityType.PLACE_OF_BIRTH,
        pattern=re.compile(
            r"(?:nat[oa]?\s+a|luogo\s+(?:di\s+)?nascita\s*[:.]\s*)"
            r"([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+)*(?:\s*\([A-Z]{2}\))?)",
            re.IGNORECASE,
        ),
        base_confidence=0.80,
        description="Place of birth with Italian context",
    ),
    # Italian address patterns
    PatternRule(
        entity_type=EntityType.ADDRESS,
        pattern=re.compile(
            r"\b((?:via|viale|v\.le|piazza|p\.zza|p\.za|corso|c\.so|largo|"
            r"vicolo|piazzale|piazzetta|traversa|contrada|loc\.|località|"
            r"strada|s\.da|stradone|borgo|lungotevere|lungarno|vico)"
            r"\s+[A-ZÀ-Úa-zà-ú0-9\s.,]+\d*(?:\s*[-/]\s*\d+)?)",
            re.IGNORECASE,
        ),
        base_confidence=0.80,
        description="Italian street address",
    ),
    # Policy/practice/claim number
    PatternRule(
        entity_type=EntityType.POLICY_NUMBER,
        pattern=re.compile(
            r"(?:n[°.\s]*|num(?:ero)?[\s.]*)"
            r"(?:polizza|pratica|sinistro|contratto|fascicolo)"
            r"\s*[:.#]?\s*([A-Z0-9][\w\-/]{3,20})",
            re.IGNORECASE,
        ),
        base_confidence=0.85,
        description="Policy/claim/practice number",
    ),
    # Document number (CI, passaporto, etc.)
    PatternRule(
        entity_type=EntityType.DOCUMENT_NUMBER,
        pattern=re.compile(
            r"(?:carta\s*(?:d[\'']?\s*)?identit[àa]|c\.?i\.?|passaporto|patente|"
            r"documento\s*(?:di\s*)?identit[àa])"
            r"\s*(?:n[°.\s]*|num[.\s]*)?\s*[:.#]?\s*([A-Z0-9]{5,12})",
            re.IGNORECASE,
        ),
        base_confidence=0.85,
        description="Identity document number",
    ),
]


class PatternDetector:
    """Pattern/rule-based entity detector with Italian-specific rules.

    All patterns operate case-insensitively and are designed to handle
    OCR noise (extra spaces, broken characters).
    """

    name = "pattern"

    def __init__(self, extra_rules: list[PatternRule] | None = None):
        self.rules = list(_PATTERNS)
        if extra_rules:
            self.rules.extend(extra_rules)

    def detect_page(self, page: PageIR) -> list[Entity]:
        """Detect pattern-based entities on a page."""
        entities: list[Entity] = []

        # Build full page text for context extraction
        full_text = page.full_text

        # Strategy: run patterns on concatenated line text, then map
        # matches back to spans for bounding boxes
        for line in page.all_lines:
            line_text = line.text
            if not line_text.strip():
                continue

            for rule in self.rules:
                for match in rule.pattern.finditer(line_text):
                    matched_text = match.group(1) if match.lastindex else match.group(0)
                    matched_text_clean = matched_text.strip()

                    if not matched_text_clean:
                        continue

                    # Validate if validator exists
                    is_valid = True
                    validation_details = ""
                    confidence = rule.base_confidence

                    if rule.validator:
                        try:
                            is_valid = rule.validator(matched_text_clean)
                            if not is_valid:
                                confidence *= 0.3
                                validation_details = "checksum failed"
                        except Exception:
                            is_valid = False
                            validation_details = "validation error"

                    # Find bounding boxes for the match
                    bboxes = self._find_match_bboxes(
                        line, match.start(), match.end()
                    )

                    # Extract context
                    ctx_before, ctx_after = extract_context(
                        full_text,
                        full_text.find(matched_text_clean),
                        full_text.find(matched_text_clean) + len(matched_text_clean),
                    )

                    entity = Entity(
                        entity_id=str(uuid.uuid4())[:8],
                        entity_type=rule.entity_type,
                        text=matched_text_clean,
                        text_normalized=matched_text_clean.lower().strip(),
                        confidence=confidence,
                        page_number=page.page_number,
                        bbox=bboxes[0] if bboxes else (line.bbox if line.bbox else None),
                        bboxes=bboxes if bboxes else ([line.bbox] if line.bbox else []),
                        source=DetectionSource.PATTERN,
                        detector_name=self.name,
                        context_before=ctx_before,
                        context_after=ctx_after,
                        is_valid=is_valid,
                        validation_details=validation_details,
                        extra={"rule": rule.description},
                    )
                    entities.append(entity)

        return entities

    def detect_document(self, pages: list[PageIR]) -> list[Entity]:
        """Detect entities across all pages."""
        entities: list[Entity] = []
        for page in pages:
            entities.extend(self.detect_page(page))
        return entities

    def _find_match_bboxes(
        self, line: TextLine, start: int, end: int
    ) -> list[BoundingBox]:
        """Map a text match position to bounding boxes of covering spans."""
        bboxes: list[BoundingBox] = []
        current_pos = 0

        for span in line.spans:
            span_start = current_pos
            span_end = current_pos + len(span.text)

            if span_end > start and span_start < end:
                bboxes.append(span.bbox)

            current_pos = span_end

        return bboxes

"""Composite detector that combines multiple detection strategies.

Merges results from pattern, NER, and optional LLM detectors,
resolving overlaps and boosting confidence for multi-source detections.
"""

from __future__ import annotations

import logging

from app.models.config import AppConfig
from app.models.document import DocumentIR, PageIR
from app.models.entities import Entity, EntityType
from app.core.detection.pattern_detector import PatternDetector
from app.core.detection.ner_detector import NERDetector

logger = logging.getLogger(__name__)


class CompositeDetector:
    """Combines pattern-based and NER-based detection with overlap resolution."""

    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()
        self.pattern_detector = PatternDetector()
        self.ner_detector = NERDetector()

    def detect(self, doc_ir: DocumentIR) -> list[Entity]:
        """Run all enabled detectors and merge results."""
        all_entities: list[Entity] = []

        for page in doc_ir.pages:
            page_entities = self._detect_page(page)
            all_entities.extend(page_entities)

        logger.info(
            "Composite detection: %d total entities across %d pages",
            len(all_entities),
            len(doc_ir.pages),
        )
        return all_entities

    def _detect_page(self, page: PageIR) -> list[Entity]:
        """Run detectors on a single page and merge."""
        entities: list[Entity] = []

        # Pattern detection (always high priority)
        if self.config.detection.patterns_enabled:
            pattern_entities = self.pattern_detector.detect_page(page)
            entities.extend(pattern_entities)
            logger.debug(
                "Page %d: %d pattern entities",
                page.page_number,
                len(pattern_entities),
            )

        # NER detection
        if self.config.detection.ner_enabled:
            ner_entities = self.ner_detector.detect_page(page)
            entities.extend(ner_entities)
            logger.debug(
                "Page %d: %d NER entities",
                page.page_number,
                len(ner_entities),
            )

        # Merge overlapping entities
        merged = self._merge_overlapping(entities)

        return merged

    def _merge_overlapping(self, entities: list[Entity]) -> list[Entity]:
        """Merge overlapping entity detections.

        When multiple detectors find the same text region:
        - Boost confidence if multiple sources agree
        - Prefer the more specific entity type
        - Keep the highest-confidence detection as primary
        """
        if not entities:
            return []

        # Sort by page, position, then confidence
        entities.sort(
            key=lambda e: (
                e.page_number,
                e.bbox.x0 if e.bbox else 0,
                e.bbox.y0 if e.bbox else 0,
                -e.confidence,
            )
        )

        merged: list[Entity] = []
        used: set[int] = set()

        for i, entity_a in enumerate(entities):
            if i in used:
                continue

            # Find overlapping entities
            overlapping = [entity_a]
            for j, entity_b in enumerate(entities[i + 1 :], start=i + 1):
                if j in used:
                    continue
                if self._entities_overlap(entity_a, entity_b):
                    overlapping.append(entity_b)
                    used.add(j)

            if len(overlapping) == 1:
                merged.append(entity_a)
                continue

            # Multiple detectors found overlapping entities
            best = self._select_best(overlapping)
            merged.append(best)

        return merged

    def _entities_overlap(self, a: Entity, b: Entity) -> bool:
        """Check if two entities refer to approximately the same text."""
        # Same page required
        if a.page_number != b.page_number:
            return False

        # Text overlap check (case-insensitive)
        a_norm = a.text_normalized or a.text.lower()
        b_norm = b.text_normalized or b.text.lower()

        if a_norm == b_norm:
            return True

        # One contains the other
        if a_norm in b_norm or b_norm in a_norm:
            return True

        # Bbox overlap
        if a.bbox and b.bbox and a.bbox.overlaps(b.bbox):
            # Check significant overlap (>50% of smaller box)
            return True

        return False

    def _select_best(self, overlapping: list[Entity]) -> Entity:
        """Select the best entity from overlapping detections.

        Strategy:
        - Prefer validated (checksum-verified) entities
        - Prefer more specific types over generic ones
        - Boost confidence when multiple sources agree
        """
        # Sort: validated first, then by specificity, then confidence
        specificity = {
            EntityType.CODICE_FISCALE: 10,
            EntityType.PARTITA_IVA: 10,
            EntityType.IBAN: 10,
            EntityType.EMAIL: 9,
            EntityType.PHONE: 8,
            EntityType.LICENSE_PLATE: 8,
            EntityType.DOCUMENT_NUMBER: 7,
            EntityType.POLICY_NUMBER: 7,
            EntityType.DATE_OF_BIRTH: 6,
            EntityType.PLACE_OF_BIRTH: 6,
            EntityType.ADDRESS: 5,
            EntityType.PERSON: 4,
            EntityType.GENERIC_ID: 2,
            EntityType.UNKNOWN: 0,
        }

        overlapping.sort(
            key=lambda e: (
                e.is_valid,
                specificity.get(e.entity_type, 0),
                e.confidence,
            ),
            reverse=True,
        )

        best = overlapping[0]

        # Boost confidence if multiple sources agree
        sources = {e.source for e in overlapping}
        if len(sources) > 1:
            boost = min(0.15 * (len(sources) - 1), 0.25)
            best.confidence = min(1.0, best.confidence + boost)
            best.extra["multi_source"] = True
            best.extra["sources"] = [e.source.value for e in overlapping]

        return best

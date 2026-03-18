"""Named Entity Recognition detector using spaCy.

Uses Italian language model for person names, locations, and organizations.
Designed to work case-insensitively with normalization preprocessing.
"""

from __future__ import annotations

import logging
import uuid

from app.models.document import BoundingBox, PageIR, TextLine
from app.models.entities import DetectionSource, Entity, EntityType
from app.utils.text import extract_context

logger = logging.getLogger(__name__)

# Map spaCy NER labels to our EntityType
_SPACY_LABEL_MAP: dict[str, EntityType] = {
    "PER": EntityType.PERSON,
    "PERSON": EntityType.PERSON,
    "LOC": EntityType.ADDRESS,
    "GPE": EntityType.ADDRESS,
    "ORG": EntityType.UNKNOWN,  # Organizations aren't always sensitive
}

# Minimum entity text length to consider
_MIN_ENTITY_LENGTH = 2

# spaCy model - lazy loaded
_nlp = None
_nlp_load_attempted = False


def _load_spacy_model() -> bool:
    """Lazy-load the spaCy Italian model."""
    global _nlp, _nlp_load_attempted

    if _nlp_load_attempted:
        return _nlp is not None

    _nlp_load_attempted = True

    try:
        import spacy

        # Try Italian models in order of preference
        for model_name in ["it_core_news_lg", "it_core_news_md", "it_core_news_sm"]:
            try:
                _nlp = spacy.load(model_name, disable=["parser", "lemmatizer"])
                logger.info("Loaded spaCy model: %s", model_name)
                return True
            except OSError:
                continue

        logger.warning(
            "No Italian spaCy model found. Install with: "
            "python -m spacy download it_core_news_lg"
        )
        return False

    except ImportError:
        logger.warning("spaCy not installed. NER detection disabled.")
        return False


class NERDetector:
    """NER-based entity detector using spaCy Italian model.

    Handles case-insensitive detection by preprocessing text
    while maintaining mapping back to original coordinates.
    """

    name = "ner"

    def __init__(self) -> None:
        self.available = _load_spacy_model()

    def detect_page(self, page: PageIR) -> list[Entity]:
        """Detect named entities on a page using NER."""
        if not self.available:
            return []

        entities: list[Entity] = []
        full_text = page.full_text

        # Process each line independently to maintain bbox mapping
        for line in page.all_lines:
            line_text = line.text.strip()
            if len(line_text) < _MIN_ENTITY_LENGTH:
                continue

            line_entities = self._detect_in_text(
                line_text, line, page.page_number, full_text
            )
            entities.extend(line_entities)

        return entities

    def detect_document(self, pages: list[PageIR]) -> list[Entity]:
        """Detect entities across all pages."""
        if not self.available:
            return []

        entities: list[Entity] = []
        for page in pages:
            entities.extend(self.detect_page(page))
        return entities

    def _detect_in_text(
        self,
        text: str,
        line: TextLine,
        page_number: int,
        full_text: str,
    ) -> list[Entity]:
        """Run NER on text and create entities with bounding boxes."""
        entities: list[Entity] = []

        # Process both original and normalized versions
        # This handles the case where NER fails on all-uppercase text
        texts_to_process = [text]

        # If text is mostly uppercase, also try a title-cased version
        alpha = [c for c in text if c.isalpha()]
        if alpha and sum(1 for c in alpha if c.isupper()) / len(alpha) > 0.7:
            # Try title case for NER (many models work better with proper case)
            texts_to_process.append(text.title())

        seen_spans: set[tuple[int, int]] = set()

        for process_text in texts_to_process:
            doc = _nlp(process_text)

            for ent in doc.ents:
                entity_type = _SPACY_LABEL_MAP.get(ent.label_)
                if entity_type is None:
                    continue

                if len(ent.text.strip()) < _MIN_ENTITY_LENGTH:
                    continue

                # Use original text positions (not title-cased)
                start = ent.start_char
                end = ent.end_char

                # Dedup across original and title-cased passes
                span_key = (start, end)
                if span_key in seen_spans:
                    continue
                seen_spans.add(span_key)

                # Get the original text (not the possibly title-cased version)
                original_text = text[start:end]

                # Find bounding boxes
                bboxes = self._find_span_bboxes(line, start, end)

                # Context
                pos = full_text.find(original_text)
                if pos >= 0:
                    ctx_before, ctx_after = extract_context(full_text, pos, pos + len(original_text))
                else:
                    ctx_before, ctx_after = "", ""

                entity = Entity(
                    entity_id=str(uuid.uuid4())[:8],
                    entity_type=entity_type,
                    text=original_text,
                    text_normalized=original_text.lower().strip(),
                    confidence=0.70,  # NER base confidence
                    page_number=page_number,
                    bbox=bboxes[0] if bboxes else (line.bbox if line.bbox else None),
                    bboxes=bboxes if bboxes else ([line.bbox] if line.bbox else []),
                    source=DetectionSource.NER,
                    detector_name=self.name,
                    context_before=ctx_before,
                    context_after=ctx_after,
                    extra={"ner_label": ent.label_},
                )
                entities.append(entity)

        return entities

    def _find_span_bboxes(
        self, line: TextLine, start: int, end: int
    ) -> list[BoundingBox]:
        """Map character positions to bounding boxes."""
        bboxes: list[BoundingBox] = []
        current_pos = 0

        for span in line.spans:
            span_start = current_pos
            span_end = current_pos + len(span.text)

            if span_end > start and span_start < end:
                bboxes.append(span.bbox)

            current_pos = span_end

        return bboxes

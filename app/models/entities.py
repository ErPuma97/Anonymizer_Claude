"""Entity models for detected sensitive data."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from app.models.document import BoundingBox


class EntityType(str, Enum):
    """Types of sensitive entities."""

    PERSON = "PERSON"
    ADDRESS = "ADDRESS"
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    CODICE_FISCALE = "CODICE_FISCALE"
    PARTITA_IVA = "PARTITA_IVA"
    IBAN = "IBAN"
    DATE_OF_BIRTH = "DATE_OF_BIRTH"
    PLACE_OF_BIRTH = "PLACE_OF_BIRTH"
    LICENSE_PLATE = "LICENSE_PLATE"
    DOCUMENT_NUMBER = "DOCUMENT_NUMBER"
    POLICY_NUMBER = "POLICY_NUMBER"
    GENERIC_ID = "GENERIC_ID"
    UNKNOWN = "UNKNOWN"


class DetectionSource(str, Enum):
    """Source detector that identified the entity."""

    PATTERN = "pattern"
    NER = "ner"
    LAYOUT = "layout"
    POLICY = "policy"
    LLM = "llm"
    MANUAL = "manual"


class RedactionAction(str, Enum):
    """Action to apply to a detected entity."""

    REDACT_FULL = "redact_full"
    REDACT_PARTIAL = "redact_partial"
    PSEUDONYMIZE = "pseudonymize"
    KEEP = "keep"


class Entity(BaseModel):
    """A detected sensitive entity with full provenance."""

    entity_id: str = ""
    entity_type: EntityType
    text: str
    text_normalized: str = ""
    confidence: float = 0.0
    page_number: int = 0
    bbox: BoundingBox | None = None
    # All bounding boxes if entity spans multiple spans/lines
    bboxes: list[BoundingBox] = Field(default_factory=list)
    source: DetectionSource = DetectionSource.PATTERN
    detector_name: str = ""
    # Context around the entity for audit
    context_before: str = ""
    context_after: str = ""
    # Validation result
    is_valid: bool = True
    validation_details: str = ""
    # Resolution
    canonical_form: str = ""
    group_id: str = ""
    # Proposed action
    action: RedactionAction = RedactionAction.REDACT_FULL
    # User override
    user_enabled: bool = True
    # Extra metadata
    extra: dict[str, Any] = Field(default_factory=dict)

    def effective_bboxes(self) -> list[BoundingBox]:
        """Return all bounding boxes for this entity."""
        if self.bboxes:
            return self.bboxes
        if self.bbox:
            return [self.bbox]
        return []


class EntityGroup(BaseModel):
    """A group of entities resolved as the same real-world entity."""

    group_id: str
    canonical_form: str
    entity_type: EntityType
    entities: list[Entity] = Field(default_factory=list)
    occurrences: int = 0


class RedactionPlanItem(BaseModel):
    """A single redaction operation to apply."""

    entity: Entity
    page_number: int
    bboxes: list[BoundingBox]
    action: RedactionAction
    replacement_text: str = ""


class RedactionPlan(BaseModel):
    """Complete plan for redacting a document."""

    document_path: str
    items: list[RedactionPlanItem] = Field(default_factory=list)
    total_entities: int = 0
    entities_by_type: dict[str, int] = Field(default_factory=dict)
    policy_mode: str = "balanced"

    @property
    def pages_affected(self) -> set[int]:
        return {item.page_number for item in self.items}

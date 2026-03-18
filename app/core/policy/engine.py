"""Policy engine for deciding redaction actions.

Applies configurable rules to determine what to redact, based on
entity type, confidence, context, and the selected policy mode.
"""

from __future__ import annotations

import logging

from app.models.config import AppConfig
from app.models.entities import (
    Entity,
    EntityType,
    RedactionAction,
    RedactionPlan,
    RedactionPlanItem,
)

logger = logging.getLogger(__name__)

# Entity types that should always be redacted when detected (in strict mode)
_ALWAYS_REDACT_STRICT = {
    EntityType.CODICE_FISCALE,
    EntityType.PARTITA_IVA,
    EntityType.IBAN,
    EntityType.EMAIL,
    EntityType.PHONE,
}

# Entity types where partial redaction is acceptable
_PARTIAL_REDACT_OK = {
    EntityType.PHONE,
    EntityType.EMAIL,
    EntityType.IBAN,
    EntityType.DATE_OF_BIRTH,
}


class PolicyEngine:
    """Decide redaction actions based on policy mode and entity properties."""

    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()
        self.mode = self.config.policy_mode
        self.threshold = self.config.get_threshold()

    def create_redaction_plan(
        self, entities: list[Entity], document_path: str
    ) -> RedactionPlan:
        """Create a redaction plan from detected entities.

        Applies policy rules to each entity to determine the action.
        """
        plan = RedactionPlan(
            document_path=document_path,
            policy_mode=self.mode,
        )

        entities_by_type: dict[str, int] = {}
        active_count = 0

        for entity in entities:
            action = self._decide_action(entity)
            entity.action = action

            if action == RedactionAction.KEEP:
                continue

            if not entity.user_enabled:
                continue

            bboxes = entity.effective_bboxes()
            if not bboxes:
                logger.warning(
                    "Entity '%s' has no bounding boxes, skipping redaction",
                    entity.text[:30],
                )
                continue

            replacement = self._get_replacement_text(entity, action)

            item = RedactionPlanItem(
                entity=entity,
                page_number=entity.page_number,
                bboxes=bboxes,
                action=action,
                replacement_text=replacement,
            )
            plan.items.append(item)
            active_count += 1

            type_name = entity.entity_type.value
            entities_by_type[type_name] = entities_by_type.get(type_name, 0) + 1

        plan.total_entities = active_count
        plan.entities_by_type = entities_by_type

        logger.info(
            "Redaction plan: %d entities to redact (mode: %s)",
            active_count,
            self.mode,
        )
        return plan

    def _decide_action(self, entity: Entity) -> RedactionAction:
        """Decide what action to take for a given entity."""
        # Filter by confidence threshold
        if entity.confidence < self.threshold:
            if self.mode == "strict":
                # In strict mode, still redact low-confidence structured data
                if entity.entity_type in _ALWAYS_REDACT_STRICT and entity.is_valid:
                    return RedactionAction.REDACT_FULL
            return RedactionAction.KEEP

        # Invalid entities (failed checksum) in conservative mode: skip
        if self.mode == "conservative" and not entity.is_valid:
            return RedactionAction.KEEP

        # Check if entity type is in configured types
        if entity.entity_type.value not in self.config.detection.entity_types:
            return RedactionAction.KEEP

        # Pseudonymization mode
        if self.config.redaction.pseudonymize:
            return RedactionAction.PSEUDONYMIZE

        # Partial redaction for balanced mode on certain types
        if self.mode == "balanced" and entity.entity_type in _PARTIAL_REDACT_OK:
            if entity.confidence < 0.7:
                return RedactionAction.REDACT_PARTIAL

        return RedactionAction.REDACT_FULL

    def _get_replacement_text(
        self, entity: Entity, action: RedactionAction
    ) -> str:
        """Generate replacement text based on action and config."""
        if action == RedactionAction.REDACT_FULL:
            if self.config.redaction.style == "placeholder_text":
                return self.config.redaction.placeholder_template.format(
                    entity_type=entity.entity_type.value
                )
            return ""  # Black box

        if action == RedactionAction.REDACT_PARTIAL:
            return self._partial_mask(entity)

        if action == RedactionAction.PSEUDONYMIZE:
            return f"[{entity.entity_type.value}_{entity.group_id[:4]}]"

        return ""

    def _partial_mask(self, entity: Entity) -> str:
        """Create a partial mask showing only the last few characters."""
        text = entity.text
        if len(text) <= 4:
            return "***"

        visible = max(2, len(text) // 4)
        return "*" * (len(text) - visible) + text[-visible:]

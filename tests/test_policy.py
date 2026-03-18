"""Tests for the policy engine."""

import pytest

from app.core.policy.engine import PolicyEngine
from app.models.config import AppConfig
from app.models.entities import Entity, EntityType, RedactionAction, DetectionSource


def _make_entity(
    entity_type: EntityType,
    confidence: float = 0.8,
    is_valid: bool = True,
) -> Entity:
    return Entity(
        entity_id="test",
        entity_type=entity_type,
        text="test_value",
        confidence=confidence,
        is_valid=is_valid,
        source=DetectionSource.PATTERN,
    )


class TestPolicyEngine:
    """Test policy engine decisions."""

    def test_strict_mode_low_confidence(self):
        config = AppConfig(policy_mode="strict")
        engine = PolicyEngine(config)
        entity = _make_entity(EntityType.CODICE_FISCALE, confidence=0.2)
        plan = engine.create_redaction_plan([entity], "test.pdf")
        # Strict mode should still redact valid structured data
        assert plan.total_entities >= 1

    def test_conservative_mode_invalid_entity(self):
        config = AppConfig(policy_mode="conservative")
        engine = PolicyEngine(config)
        entity = _make_entity(EntityType.CODICE_FISCALE, confidence=0.8, is_valid=False)
        plan = engine.create_redaction_plan([entity], "test.pdf")
        assert plan.total_entities == 0

    def test_balanced_mode_normal(self):
        config = AppConfig(policy_mode="balanced")
        engine = PolicyEngine(config)
        entity = _make_entity(EntityType.EMAIL, confidence=0.9)
        plan = engine.create_redaction_plan([entity], "test.pdf")
        assert plan.total_entities == 1

    def test_below_threshold_kept(self):
        config = AppConfig(policy_mode="conservative")
        engine = PolicyEngine(config)
        entity = _make_entity(EntityType.PERSON, confidence=0.3)
        plan = engine.create_redaction_plan([entity], "test.pdf")
        assert plan.total_entities == 0

    def test_entity_type_filtering(self):
        config = AppConfig(policy_mode="balanced")
        config.detection.entity_types = ["EMAIL"]  # Only email
        engine = PolicyEngine(config)

        entities = [
            _make_entity(EntityType.EMAIL, confidence=0.9),
            _make_entity(EntityType.PHONE, confidence=0.9),
        ]
        plan = engine.create_redaction_plan(entities, "test.pdf")
        assert plan.total_entities == 1

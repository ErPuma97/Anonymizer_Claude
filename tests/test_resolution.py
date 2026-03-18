"""Tests for entity resolution."""

import pytest

from app.core.resolution.resolver import EntityResolver
from app.models.entities import Entity, EntityType, DetectionSource


def _make_entity(text: str, entity_type: EntityType = EntityType.PERSON) -> Entity:
    return Entity(
        entity_id=text[:8],
        entity_type=entity_type,
        text=text,
        text_normalized=text.lower(),
        confidence=0.8,
        source=DetectionSource.PATTERN,
    )


class TestEntityResolver:
    """Test entity resolution and grouping."""

    @pytest.fixture
    def resolver(self):
        return EntityResolver()

    def test_same_person_different_case(self, resolver):
        entities = [
            _make_entity("Mario Rossi"),
            _make_entity("MARIO ROSSI"),
            _make_entity("mario rossi"),
        ]
        entities, groups = resolver.resolve(entities)
        person_groups = [g for g in groups if g.entity_type == EntityType.PERSON]
        assert len(person_groups) == 1
        assert person_groups[0].occurrences == 3

    def test_reversed_name_order(self, resolver):
        entities = [
            _make_entity("Mario Rossi"),
            _make_entity("Rossi Mario"),
        ]
        entities, groups = resolver.resolve(entities)
        person_groups = [g for g in groups if g.entity_type == EntityType.PERSON]
        assert len(person_groups) == 1

    def test_title_stripping(self, resolver):
        entities = [
            _make_entity("Sig. Rossi"),
            _make_entity("Mario Rossi"),
        ]
        entities, groups = resolver.resolve(entities)
        person_groups = [g for g in groups if g.entity_type == EntityType.PERSON]
        # "rossi" is subset of "mario rossi" -> should match
        assert len(person_groups) == 1

    def test_different_people_separate(self, resolver):
        entities = [
            _make_entity("Mario Rossi"),
            _make_entity("Luigi Bianchi"),
        ]
        entities, groups = resolver.resolve(entities)
        person_groups = [g for g in groups if g.entity_type == EntityType.PERSON]
        assert len(person_groups) == 2

    def test_generic_entity_resolution(self, resolver):
        entities = [
            _make_entity("mario.rossi@example.com", EntityType.EMAIL),
            _make_entity("MARIO.ROSSI@EXAMPLE.COM", EntityType.EMAIL),
        ]
        entities, groups = resolver.resolve(entities)
        email_groups = [g for g in groups if g.entity_type == EntityType.EMAIL]
        assert len(email_groups) == 1
        assert email_groups[0].occurrences == 2

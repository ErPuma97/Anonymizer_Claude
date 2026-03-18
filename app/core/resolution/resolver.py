"""Entity resolution: unify entities that refer to the same real-world entity.

Handles case-insensitive matching, name order variations (Mario Rossi / Rossi Mario),
and title/prefix stripping (Sig., Dott., etc.).
"""

from __future__ import annotations

import logging
import re
import uuid
from collections import defaultdict

from app.models.entities import Entity, EntityGroup, EntityType

logger = logging.getLogger(__name__)

# Italian title prefixes to strip for comparison
_TITLES = re.compile(
    r"^(?:sig\.?(?:ra|\.ra)?|dott\.?(?:ssa|\.ssa)?|ing\.?|avv\.?|"
    r"prof\.?(?:ssa|\.ssa)?|geom\.?|rag\.?|arch\.?|on\.?|"
    r"signor[ea]?|dottor(?:essa)?|ingegner[ea]?|avvocat[oa]?|"
    r"professor(?:essa)?|geometra|ragionier[ea]?|architett[oa]?)\s+",
    re.IGNORECASE,
)


class EntityResolver:
    """Resolve and unify entities across the document.

    Groups entities that refer to the same real-world entity,
    maintaining case-insensitive, order-insensitive matching.
    """

    def resolve(self, entities: list[Entity]) -> tuple[list[Entity], list[EntityGroup]]:
        """Resolve entities into groups.

        Returns:
            Tuple of (updated entities with group_id, list of EntityGroups).
        """
        if not entities:
            return [], []

        # Group by entity type first
        by_type: dict[EntityType, list[Entity]] = defaultdict(list)
        for entity in entities:
            by_type[entity.entity_type].append(entity)

        groups: list[EntityGroup] = []

        for entity_type, type_entities in by_type.items():
            if entity_type == EntityType.PERSON:
                type_groups = self._resolve_persons(type_entities)
            else:
                type_groups = self._resolve_generic(type_entities, entity_type)
            groups.extend(type_groups)

        logger.info(
            "Resolved %d entities into %d groups",
            len(entities),
            len(groups),
        )
        return entities, groups

    def _resolve_persons(self, entities: list[Entity]) -> list[EntityGroup]:
        """Resolve person name entities with Italian-aware logic."""
        groups: list[EntityGroup] = []
        assigned: set[str] = set()

        for entity in entities:
            if entity.entity_id in assigned:
                continue

            canonical = self._normalize_person_name(entity.text)
            group_id = str(uuid.uuid4())[:8]
            group = EntityGroup(
                group_id=group_id,
                canonical_form=canonical,
                entity_type=EntityType.PERSON,
                entities=[entity],
                occurrences=1,
            )

            entity.group_id = group_id
            entity.canonical_form = canonical
            assigned.add(entity.entity_id)

            # Find matches
            for other in entities:
                if other.entity_id in assigned:
                    continue
                other_canonical = self._normalize_person_name(other.text)
                if self._names_match(canonical, other_canonical):
                    other.group_id = group_id
                    other.canonical_form = canonical
                    group.entities.append(other)
                    group.occurrences += 1
                    assigned.add(other.entity_id)

            groups.append(group)

        return groups

    def _resolve_generic(
        self, entities: list[Entity], entity_type: EntityType
    ) -> list[EntityGroup]:
        """Resolve non-person entities by normalized text comparison."""
        groups: list[EntityGroup] = []
        assigned: set[str] = set()

        for entity in entities:
            if entity.entity_id in assigned:
                continue

            norm = self._normalize_generic(entity.text)
            group_id = str(uuid.uuid4())[:8]
            group = EntityGroup(
                group_id=group_id,
                canonical_form=entity.text,
                entity_type=entity_type,
                entities=[entity],
                occurrences=1,
            )

            entity.group_id = group_id
            entity.canonical_form = entity.text
            assigned.add(entity.entity_id)

            for other in entities:
                if other.entity_id in assigned:
                    continue
                other_norm = self._normalize_generic(other.text)
                if norm == other_norm:
                    other.group_id = group_id
                    other.canonical_form = entity.text
                    group.entities.append(other)
                    group.occurrences += 1
                    assigned.add(other.entity_id)

            groups.append(group)

        return groups

    def _normalize_person_name(self, name: str) -> str:
        """Normalize a person name for comparison.

        - Lowercase
        - Strip titles
        - Sort name parts (to match 'Mario Rossi' with 'Rossi Mario')
        """
        name = name.strip()
        name = _TITLES.sub("", name)
        parts = name.lower().split()
        parts.sort()
        return " ".join(parts)

    def _normalize_generic(self, text: str) -> str:
        """Normalize generic entity text for comparison."""
        return re.sub(r"\s+", " ", text.strip().lower())

    def _names_match(self, a: str, b: str) -> bool:
        """Check if two normalized names match.

        Handles partial matches (surname only, etc.).
        """
        if a == b:
            return True

        parts_a = set(a.split())
        parts_b = set(b.split())

        # If one name is a subset of the other (e.g., "rossi" vs "mario rossi")
        if parts_a and parts_b:
            if parts_a.issubset(parts_b) or parts_b.issubset(parts_a):
                # Only if the subset has at least 1 part and isn't too short
                smaller = min(parts_a, parts_b, key=len)
                if all(len(p) >= 3 for p in smaller):
                    return True

        return False

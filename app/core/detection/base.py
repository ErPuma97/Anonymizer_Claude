"""Base detector interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.models.document import PageIR
from app.models.entities import Entity


class BaseDetector(ABC):
    """Abstract base class for entity detectors."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this detector."""
        ...

    @abstractmethod
    def detect_page(self, page: PageIR) -> list[Entity]:
        """Detect entities on a single page.

        Args:
            page: Page IR with text and coordinates.

        Returns:
            List of detected entities with bounding boxes.
        """
        ...

    def detect_document(self, pages: list[PageIR]) -> list[Entity]:
        """Detect entities across all pages."""
        entities: list[Entity] = []
        for page in pages:
            entities.extend(self.detect_page(page))
        return entities

"""Basic layout analysis for document structure.

Identifies headers, footers, key-value pairs, and table-like structures
to provide contextual hints for entity detection.
"""

from __future__ import annotations

import logging
import re

from app.models.document import DocumentIR, PageIR, TextBlock

logger = logging.getLogger(__name__)

# Common Italian document field labels (case-insensitive)
KV_LABEL_PATTERNS = [
    r"nome\s*[:.]",
    r"cognome\s*[:.]",
    r"nato\s*(?:a|il)\s*[:.]?",
    r"residente?\s*(?:a|in)\s*[:.]?",
    r"indirizzo\s*[:.]",
    r"via\s*[:.]",
    r"c[\.\s]*f[\.\s]*[:.]",
    r"codice\s*fiscale\s*[:.]",
    r"p[\.\s]*iva\s*[:.]",
    r"partita\s*iva\s*[:.]",
    r"telefono\s*[:.]",
    r"tel[\.\s]*[:.]",
    r"email\s*[:.]",
    r"e[\-\s]*mail\s*[:.]",
    r"pec\s*[:.]",
    r"iban\s*[:.]",
    r"data\s*(?:di\s*)?nascita\s*[:.]?",
    r"luogo\s*(?:di\s*)?nascita\s*[:.]?",
    r"n[\.\s°]*(?:polizza|pratica|sinistro)\s*[:.]?",
    r"targa\s*[:.]",
    r"documento\s*[:.]",
]


class LayoutAnalyzer:
    """Analyze document layout to identify structure and context."""

    def __init__(self) -> None:
        self._kv_patterns = [
            re.compile(p, re.IGNORECASE) for p in KV_LABEL_PATTERNS
        ]

    def analyze(self, doc_ir: DocumentIR) -> DocumentIR:
        """Analyze document layout and annotate blocks with structural info."""
        for page_ir in doc_ir.pages:
            self._classify_blocks(page_ir)
            self._detect_headers_footers(page_ir, doc_ir)

        return doc_ir

    def _classify_blocks(self, page: PageIR) -> None:
        """Classify blocks as text, header, footer, or key-value."""
        page_height = page.height

        for block in page.blocks:
            if not block.bbox:
                continue

            # Header heuristic: top 10% of page
            if block.bbox.y1 < page_height * 0.10:
                block.block_type = "header"
                continue

            # Footer heuristic: bottom 10% of page
            if block.bbox.y0 > page_height * 0.90:
                block.block_type = "footer"
                continue

            # Check if block contains key-value label
            block_text = block.text.strip()
            for pattern in self._kv_patterns:
                if pattern.search(block_text):
                    block.block_type = "key_value"
                    break

    def _detect_headers_footers(
        self, page: PageIR, doc_ir: DocumentIR
    ) -> None:
        """Detect recurring headers/footers across pages.

        If the same text appears at the top/bottom of multiple pages,
        it's likely a header/footer.
        """
        # This is done at document level, comparing across pages
        # For now, page-level classification is sufficient
        pass

    def find_kv_context(self, page: PageIR) -> list[dict[str, str]]:
        """Find key-value pairs in the page based on layout patterns.

        Returns list of {label, value, label_text} dicts.
        """
        results: list[dict[str, str]] = []

        for block in page.blocks:
            text = block.text
            for pattern in self._kv_patterns:
                match = pattern.search(text)
                if match:
                    # Value is the text after the label
                    value_start = match.end()
                    remaining = text[value_start:].strip()
                    # Take until end of line
                    value = remaining.split("\n")[0].strip()
                    if value:
                        results.append({
                            "label": match.group().strip(": ."),
                            "value": value,
                            "label_text": match.group(),
                        })

        return results

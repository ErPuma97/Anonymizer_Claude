"""Text normalization and processing utilities.

This module handles Italian-aware text normalization while preserving
character offset mapping back to the original text. This is critical
for mapping detected entities back to their PDF coordinates.
"""

from __future__ import annotations

import re
import unicodedata


def normalize_unicode(text: str) -> str:
    """Normalize Unicode to NFC form (canonical composition)."""
    return unicodedata.normalize("NFC", text)


def build_normalization_map(original: str, normalized: str) -> list[int]:
    """Build character offset map from normalized text back to original.

    Returns a list where map[i] = index in original for normalized[i].
    This is an approximation that works for simple normalizations.
    """
    if len(original) == len(normalized):
        return list(range(len(normalized)))

    mapping: list[int] = []
    orig_idx = 0
    for norm_idx in range(len(normalized)):
        if orig_idx < len(original):
            mapping.append(orig_idx)
            orig_idx += 1
        else:
            mapping.append(len(original) - 1)

    return mapping


def normalize_text(text: str) -> tuple[str, list[int]]:
    """Normalize text for detection while preserving offset mapping.

    Operations:
    1. Unicode NFC normalization
    2. Lowercase
    3. Collapse multiple whitespace to single space
    4. Strip leading/trailing whitespace

    Returns:
        Tuple of (normalized_text, offset_map) where offset_map[i] gives
        the character index in the original text for normalized char i.
    """
    if not text:
        return "", []

    # Step 1: Unicode normalize
    text_nfc = normalize_unicode(text)

    # Build char-by-char mapping through transformations
    # We track (char, original_index) through each step
    chars_with_idx: list[tuple[str, int]] = [(c, i) for i, c in enumerate(text_nfc)]

    # Step 2: Lowercase
    lowered: list[tuple[str, int]] = [(c.lower(), idx) for c, idx in chars_with_idx]

    # Step 3: Collapse whitespace
    result: list[tuple[str, int]] = []
    prev_was_space = False
    for char, idx in lowered:
        if char in (" ", "\t", "\r", "\xa0"):
            if not prev_was_space:
                result.append((" ", idx))
            prev_was_space = True
        elif char == "\n":
            # Preserve newlines but collapse multiple
            if not prev_was_space:
                result.append(("\n", idx))
            prev_was_space = True
        else:
            result.append((char, idx))
            prev_was_space = False

    # Step 4: Strip
    while result and result[0][0] in (" ", "\n"):
        result.pop(0)
    while result and result[-1][0] in (" ", "\n"):
        result.pop()

    if not result:
        return "", []

    normalized = "".join(c for c, _ in result)
    offset_map = [idx for _, idx in result]

    return normalized, offset_map


def clean_ocr_text(text: str) -> str:
    """Clean common OCR artifacts from text.

    Handles typical Tesseract errors in Italian documents:
    - Stray pipe characters
    - Broken words
    - Common character substitutions
    """
    # Remove stray vertical bars (common OCR artifact)
    text = re.sub(r"(?<!\|)\|(?!\|)", " ", text)

    # Fix common OCR ligature issues
    text = text.replace("ﬁ", "fi")
    text = text.replace("ﬂ", "fl")
    text = text.replace("ﬀ", "ff")
    text = text.replace("ﬃ", "ffi")
    text = text.replace("ﬄ", "ffl")

    # Collapse multiple spaces
    text = re.sub(r"[ \t]+", " ", text)

    return text.strip()


def is_mostly_uppercase(text: str) -> bool:
    """Check if text is predominantly uppercase (common in Italian admin docs)."""
    alpha_chars = [c for c in text if c.isalpha()]
    if not alpha_chars:
        return False
    upper_count = sum(1 for c in alpha_chars if c.isupper())
    return upper_count / len(alpha_chars) > 0.7


def extract_context(full_text: str, start: int, end: int, window: int = 30) -> tuple[str, str]:
    """Extract context before and after a match position."""
    ctx_start = max(0, start - window)
    ctx_end = min(len(full_text), end + window)
    before = full_text[ctx_start:start].strip()
    after = full_text[end:ctx_end].strip()
    return before, after

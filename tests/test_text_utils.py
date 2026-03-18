"""Tests for text normalization utilities."""

import pytest

from app.utils.text import (
    clean_ocr_text,
    extract_context,
    is_mostly_uppercase,
    normalize_text,
    normalize_unicode,
)


class TestNormalizeText:
    """Test text normalization with offset mapping."""

    def test_simple_lowercase(self):
        norm, offsets = normalize_text("HELLO")
        assert norm == "hello"
        assert len(offsets) == 5

    def test_preserves_accents(self):
        norm, _ = normalize_text("città")
        assert "à" in norm

    def test_collapses_spaces(self):
        norm, _ = normalize_text("hello   world")
        assert norm == "hello world"

    def test_strips_whitespace(self):
        norm, _ = normalize_text("  hello  ")
        assert norm == "hello"

    def test_empty_string(self):
        norm, offsets = normalize_text("")
        assert norm == ""
        assert offsets == []

    def test_offset_map_length_matches(self):
        text = "MARIO ROSSI"
        norm, offsets = normalize_text(text)
        assert len(norm) == len(offsets)

    def test_unicode_normalization(self):
        # Composed vs decomposed forms
        norm = normalize_unicode("è")  # should normalize to NFC
        assert len(norm) == 1  # NFC single character


class TestCleanOcrText:
    """Test OCR text cleaning."""

    def test_removes_stray_pipes(self):
        assert clean_ocr_text("hello | world") == "hello world"

    def test_fixes_ligatures(self):
        assert clean_ocr_text("efﬁcace") == "efficace"

    def test_collapses_spaces(self):
        assert clean_ocr_text("hello    world") == "hello world"


class TestIsMostlyUppercase:
    """Test uppercase detection."""

    def test_all_uppercase(self):
        assert is_mostly_uppercase("MARIO ROSSI") is True

    def test_all_lowercase(self):
        assert is_mostly_uppercase("mario rossi") is False

    def test_mixed_case(self):
        assert is_mostly_uppercase("Mario Rossi") is False

    def test_mostly_uppercase(self):
        assert is_mostly_uppercase("MARIO ROSSi") is True

    def test_no_alpha(self):
        assert is_mostly_uppercase("12345") is False


class TestExtractContext:
    """Test context extraction."""

    def test_extracts_context(self):
        text = "Nome: Mario Rossi, nato a Roma"
        before, after = extract_context(text, 6, 18, window=10)
        assert "Nome:" in before
        assert "nato" in after

    def test_handles_boundary(self):
        text = "Hello world"
        before, after = extract_context(text, 0, 5)
        assert before == ""

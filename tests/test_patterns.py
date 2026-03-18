"""Tests for pattern-based entity detection."""

import pytest

from app.core.detection.pattern_detector import PatternDetector
from app.models.entities import EntityType
from tests.conftest import make_page


class TestPatternDetector:
    """Test pattern detection with Italian data."""

    @pytest.fixture
    def detector(self):
        return PatternDetector()

    def test_detects_codice_fiscale(self, detector):
        page = make_page(["Codice Fiscale: RSSMRA85M01H501Z"])
        entities = detector.detect_page(page)
        cf_entities = [e for e in entities if e.entity_type == EntityType.CODICE_FISCALE]
        assert len(cf_entities) >= 1
        assert cf_entities[0].is_valid is True

    def test_detects_cf_lowercase(self, detector):
        page = make_page(["codice fiscale: rssmra85m01h501z"])
        entities = detector.detect_page(page)
        cf_entities = [e for e in entities if e.entity_type == EntityType.CODICE_FISCALE]
        assert len(cf_entities) >= 1

    def test_detects_cf_uppercase(self, detector):
        page = make_page(["CODICE FISCALE: RSSMRA85M01H501Z"])
        entities = detector.detect_page(page)
        cf_entities = [e for e in entities if e.entity_type == EntityType.CODICE_FISCALE]
        assert len(cf_entities) >= 1

    def test_detects_email(self, detector):
        page = make_page(["Email: mario.rossi@example.com"])
        entities = detector.detect_page(page)
        email_entities = [e for e in entities if e.entity_type == EntityType.EMAIL]
        assert len(email_entities) >= 1

    def test_detects_email_uppercase(self, detector):
        page = make_page(["EMAIL: MARIO.ROSSI@EXAMPLE.COM"])
        entities = detector.detect_page(page)
        email_entities = [e for e in entities if e.entity_type == EntityType.EMAIL]
        assert len(email_entities) >= 1

    def test_detects_iban(self, detector):
        page = make_page(["IBAN: IT60X0542811101000000123456"])
        entities = detector.detect_page(page)
        iban_entities = [e for e in entities if e.entity_type == EntityType.IBAN]
        assert len(iban_entities) >= 1
        assert iban_entities[0].is_valid is True

    def test_detects_phone(self, detector):
        page = make_page(["Telefono: +39 02 1234567"])
        entities = detector.detect_page(page)
        phone_entities = [e for e in entities if e.entity_type == EntityType.PHONE]
        assert len(phone_entities) >= 1

    def test_detects_address(self, detector):
        page = make_page(["Via Roma 123, 00100 Roma"])
        entities = detector.detect_page(page)
        addr_entities = [e for e in entities if e.entity_type == EntityType.ADDRESS]
        assert len(addr_entities) >= 1

    def test_detects_address_uppercase(self, detector):
        page = make_page(["VIA ROMA 123, 00100 ROMA"])
        entities = detector.detect_page(page)
        addr_entities = [e for e in entities if e.entity_type == EntityType.ADDRESS]
        assert len(addr_entities) >= 1

    def test_detects_license_plate(self, detector):
        page = make_page(["Targa: AB123CD"])
        entities = detector.detect_page(page)
        plate_entities = [e for e in entities if e.entity_type == EntityType.LICENSE_PLATE]
        assert len(plate_entities) >= 1

    def test_detects_date_of_birth(self, detector):
        page = make_page(["Nato il 01/01/1985"])
        entities = detector.detect_page(page)
        dob_entities = [e for e in entities if e.entity_type == EntityType.DATE_OF_BIRTH]
        assert len(dob_entities) >= 1

    def test_detects_place_of_birth(self, detector):
        page = make_page(["Nato a Milano"])
        entities = detector.detect_page(page)
        pob_entities = [e for e in entities if e.entity_type == EntityType.PLACE_OF_BIRTH]
        assert len(pob_entities) >= 1

    def test_invalid_cf_low_confidence(self, detector):
        page = make_page(["CF: AAAAAA00A00A000X"])
        entities = detector.detect_page(page)
        cf_entities = [e for e in entities if e.entity_type == EntityType.CODICE_FISCALE]
        if cf_entities:
            # Invalid CF should have lower confidence
            assert cf_entities[0].confidence < 0.5

    def test_multiple_entities_one_line(self, detector):
        page = make_page(["Email: a@b.com Tel: 0212345678"])
        entities = detector.detect_page(page)
        assert len(entities) >= 2

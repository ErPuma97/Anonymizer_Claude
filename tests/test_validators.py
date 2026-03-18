"""Tests for Italian data validators."""

import pytest

from app.utils.validators import (
    validate_codice_fiscale,
    validate_email,
    validate_iban,
    validate_italian_phone,
    validate_license_plate,
    validate_partita_iva,
)


class TestCodiceFiscale:
    """Test Italian Codice Fiscale validation."""

    def test_valid_cf(self):
        assert validate_codice_fiscale("RSSMRA85M01H501Z") is True

    def test_valid_cf_lowercase(self):
        assert validate_codice_fiscale("rssmra85m01h501z") is True

    def test_valid_cf_mixed_case(self):
        assert validate_codice_fiscale("RssMRA85m01H501z") is True

    def test_valid_cf_with_spaces(self):
        assert validate_codice_fiscale("RSSMRA 85M01 H501Z") is True

    def test_invalid_cf_wrong_check(self):
        assert validate_codice_fiscale("RSSMRA85M01H501A") is False

    def test_invalid_cf_too_short(self):
        assert validate_codice_fiscale("RSSMRA85") is False

    def test_invalid_cf_wrong_format(self):
        assert validate_codice_fiscale("1234567890123456") is False


class TestPartitaIva:
    """Test Italian Partita IVA validation."""

    def test_valid_piva(self):
        assert validate_partita_iva("12345678903") is True

    def test_valid_piva_with_prefix(self):
        assert validate_partita_iva("IT12345678903") is True

    def test_invalid_piva_all_zeros(self):
        assert validate_partita_iva("00000000000") is False

    def test_invalid_piva_too_short(self):
        assert validate_partita_iva("1234567") is False

    def test_invalid_piva_letters(self):
        assert validate_partita_iva("1234567890A") is False


class TestIBAN:
    """Test IBAN validation."""

    def test_valid_italian_iban(self):
        assert validate_iban("IT60X0542811101000000123456") is True

    def test_valid_iban_with_spaces(self):
        assert validate_iban("IT60 X054 2811 1010 0000 0123 456") is True

    def test_valid_iban_lowercase(self):
        assert validate_iban("it60x0542811101000000123456") is True

    def test_invalid_iban_wrong_check(self):
        assert validate_iban("IT00X0542811101000000123456") is False

    def test_invalid_iban_too_short(self):
        assert validate_iban("IT60") is False


class TestPhone:
    """Test Italian phone number validation."""

    def test_valid_mobile(self):
        assert validate_italian_phone("3331234567") is True

    def test_valid_landline(self):
        assert validate_italian_phone("021234567") is True

    def test_valid_with_prefix(self):
        assert validate_italian_phone("+393331234567") is True

    def test_invalid_too_short(self):
        assert validate_italian_phone("12345") is False


class TestEmail:
    """Test email validation."""

    def test_valid_email(self):
        assert validate_email("mario.rossi@example.com") is True

    def test_valid_email_with_plus(self):
        assert validate_email("mario+tag@example.co.it") is True

    def test_invalid_no_at(self):
        assert validate_email("mario.rossi.example.com") is False

    def test_invalid_no_domain(self):
        assert validate_email("mario@") is False


class TestLicensePlate:
    """Test Italian license plate validation."""

    def test_valid_current_format(self):
        assert validate_license_plate("AB123CD") is True

    def test_valid_with_spaces(self):
        assert validate_license_plate("AB 123 CD") is True

    def test_valid_lowercase(self):
        assert validate_license_plate("ab123cd") is True

    def test_invalid_format(self):
        assert validate_license_plate("12AB34") is False

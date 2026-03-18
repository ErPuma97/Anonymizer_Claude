"""Validators and checksum utilities for Italian structured data."""

from __future__ import annotations

import re
import string


def validate_codice_fiscale(cf: str) -> bool:
    """Validate an Italian Codice Fiscale using the official checksum algorithm.

    Works case-insensitively. Handles both personal (16 chars) and
    temporary/numeric (11 chars) codice fiscale.
    """
    cf = cf.upper().replace(" ", "").replace("-", "")

    if len(cf) == 11 and cf.isdigit():
        return _validate_cf_numeric(cf)

    if len(cf) != 16:
        return False

    # Check format: 6 alpha + 2 digits + 1 alpha + 2 digits + 1 alpha + 3 digits + 1 alpha
    pattern = r"^[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]$"
    if not re.match(pattern, cf):
        return False

    # Validate check character
    odd_values = {
        "0": 1, "1": 0, "2": 5, "3": 7, "4": 9, "5": 13, "6": 15, "7": 17, "8": 19, "9": 21,
        "A": 1, "B": 0, "C": 5, "D": 7, "E": 9, "F": 13, "G": 15, "H": 17, "I": 19, "J": 21,
        "K": 2, "L": 4, "M": 18, "N": 20, "O": 11, "P": 3, "Q": 6, "R": 8, "S": 12, "T": 14,
        "U": 16, "V": 10, "W": 22, "X": 25, "Y": 24, "Z": 23,
    }
    even_values = {
        "0": 0, "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
        "A": 0, "B": 1, "C": 2, "D": 3, "E": 4, "F": 5, "G": 6, "H": 7, "I": 8, "J": 9,
        "K": 10, "L": 11, "M": 12, "N": 13, "O": 14, "P": 15, "Q": 16, "R": 17, "S": 18,
        "T": 19, "U": 20, "V": 21, "W": 22, "X": 23, "Y": 24, "Z": 25,
    }

    total = 0
    for i, char in enumerate(cf[:15]):
        if (i + 1) % 2 == 0:  # even position (1-indexed)
            total += even_values.get(char, 0)
        else:  # odd position
            total += odd_values.get(char, 0)

    expected_check = string.ascii_uppercase[total % 26]
    return cf[15] == expected_check


def _validate_cf_numeric(cf: str) -> bool:
    """Validate 11-digit numeric temporary codice fiscale."""
    if len(cf) != 11 or not cf.isdigit():
        return False
    # Luhn-like check
    total = 0
    for i, digit in enumerate(cf[:10]):
        d = int(digit)
        if (i + 1) % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (total % 10 == 0) or ((10 - total % 10) % 10 == int(cf[10]))


def validate_partita_iva(piva: str) -> bool:
    """Validate an Italian Partita IVA (VAT number) using the Luhn algorithm."""
    piva = piva.replace(" ", "").replace("-", "").replace(".", "")

    # Strip "IT" prefix if present
    if piva.upper().startswith("IT"):
        piva = piva[2:]

    if len(piva) != 11 or not piva.isdigit():
        return False

    # Cannot be all zeros
    if piva == "0" * 11:
        return False

    total = 0
    for i, digit in enumerate(piva):
        d = int(digit)
        if (i + 1) % 2 == 0:  # even position (1-indexed)
            d *= 2
            if d > 9:
                d -= 9
        total += d

    return total % 10 == 0


def validate_iban(iban: str) -> bool:
    """Validate an IBAN using the mod-97 algorithm (ISO 13616)."""
    iban = iban.upper().replace(" ", "").replace("-", "")

    if len(iban) < 5:
        return False

    # Italian IBANs are 27 characters
    if iban.startswith("IT") and len(iban) != 27:
        return False

    if not re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]+$", iban):
        return False

    # Move first 4 characters to end
    rearranged = iban[4:] + iban[:4]

    # Convert letters to numbers (A=10, B=11, ..., Z=35)
    numeric_str = ""
    for char in rearranged:
        if char.isdigit():
            numeric_str += char
        else:
            numeric_str += str(ord(char) - 55)

    return int(numeric_str) % 97 == 1


def validate_italian_phone(phone: str) -> bool:
    """Basic validation for Italian phone numbers."""
    digits = re.sub(r"[^\d]", "", phone)

    # Italian landline: 6-11 digits starting with 0
    # Italian mobile: 10 digits starting with 3
    # With country code +39: add 2 digits
    if digits.startswith("39"):
        digits = digits[2:]

    if len(digits) < 6 or len(digits) > 11:
        return False

    return digits[0] in ("0", "3")


def validate_email(email: str) -> bool:
    """Basic email format validation."""
    pattern = r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
    return bool(re.match(pattern, email.strip()))


def validate_license_plate(plate: str) -> bool:
    """Validate Italian license plate formats."""
    plate = plate.upper().replace(" ", "").replace("-", "")

    # Current format (1994+): AA 000 AA
    if re.match(r"^[A-Z]{2}\d{3}[A-Z]{2}$", plate):
        return True

    # Old format: AA 00000 or similar
    if re.match(r"^[A-Z]{2}\d{5,6}$", plate):
        return True

    return False

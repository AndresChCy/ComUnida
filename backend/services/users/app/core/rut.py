"""Validación y normalización del RUT/RUN chileno (módulo 11)."""

from __future__ import annotations

import re

MIN_BODY_DIGITS = 7  # >= 1.000.000
MAX_BODY_DIGITS = 8  # <= 99.999.999

_CLEAN_RE = re.compile(r"[.\s-]")
_FORMAT_RE = re.compile(rf"^(\d{{{MIN_BODY_DIGITS},{MAX_BODY_DIGITS}}})([\dK])$")


def compute_check_digit(body: str) -> str:
    total, factor = 0, 2
    for digit in reversed(body):
        total += int(digit) * factor
        factor = 2 if factor == 7 else factor + 1
    remainder = 11 - (total % 11)
    if remainder == 11:
        return "0"
    if remainder == 10:
        return "K"
    return str(remainder)


def normalize_rut(value: str) -> str:
    """Devuelve el RUT normalizado ``12345678-5`` o lanza ``ValueError``.

    Acepta ``12.345.678-5``, ``12345678-5``, ``123456785``, ``11.111.111-k``, etc.
    """
    if not isinstance(value, str):
        raise ValueError("RUT inválido")
    cleaned = _CLEAN_RE.sub("", value).upper()
    cleaned = cleaned.lstrip("0")
    match = _FORMAT_RE.match(cleaned)
    if not match:
        raise ValueError("Formato de RUT inválido")
    body, check_digit = match.groups()
    if compute_check_digit(body) != check_digit:
        raise ValueError("Dígito verificador de RUT inválido")
    return f"{body}-{check_digit}"

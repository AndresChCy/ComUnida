"""Validaciones de reglas de negocio compartidas por REST y gRPC.

Pydantic valida el *formato* en la interfaz REST, pero gRPC no pasa por
Pydantic: por eso los servicios de aplicación validan siempre con estas
funciones, y ambas interfaces obtienen exactamente los mismos resultados.
Todas lanzan `BusinessRuleViolation` (HTTP 422 / gRPC INVALID_ARGUMENT).

Dinero: siempre `Decimal`, con a lo sumo 2 decimales. Los `float` se rechazan
en lugar de convertirse (un float ya perdió precisión antes de llegar aquí).
"""

import re
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, TypeVar
from uuid import UUID

from app.shared.exceptions import BusinessRuleViolation

MONEY_QUANTUM = Decimal("0.01")
MAX_MONEY = Decimal("999999999999.99")          # Numeric(14, 2)
QUANTITY_QUANTUM = Decimal("0.001")
MAX_QUANTITY = Decimal("999999999.999")         # Numeric(12, 3)

DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 500

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
# Caracteres de control (salvo \t \n \r, que solo se admiten en texto multilínea).
_CONTROL_SINGLE_LINE = re.compile(r"[\x00-\x1f\x7f]")
_CONTROL_MULTI_LINE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

E = TypeVar("E", bound=Enum)


def clean_text(
    value: Any,
    field: str,
    *,
    max_length: int,
    required: bool = True,
    multiline: bool = False,
) -> str | None:
    """Recorta espacios y valida longitud. Un texto vacío equivale a "sin valor"."""
    if value is None:
        if required:
            raise BusinessRuleViolation(f"{field} is required")
        return None

    if not isinstance(value, str):
        raise BusinessRuleViolation(f"{field} must be a string")

    text = value.strip()

    if not text:
        if required:
            raise BusinessRuleViolation(f"{field} must not be empty")
        return None

    if len(text) > max_length:
        raise BusinessRuleViolation(f"{field} must be at most {max_length} characters")

    control = _CONTROL_MULTI_LINE if multiline else _CONTROL_SINGLE_LINE
    if control.search(text):
        raise BusinessRuleViolation(f"{field} contains invalid control characters")

    return text


def clean_email(value: Any, field: str = "email") -> str:
    email = clean_text(value, field, max_length=254)
    assert email is not None

    if not _EMAIL_RE.match(email):
        raise BusinessRuleViolation(f"{field} is not a valid email address")

    return email


def clean_currency(value: Any, field: str = "currency") -> str:
    code = clean_text(value, field, max_length=3)
    assert code is not None
    code = code.upper()

    if not _CURRENCY_RE.match(code):
        raise BusinessRuleViolation(f"{field} must be a 3-letter ISO 4217 code")

    return code


def _to_decimal(value: Any, field: str) -> Decimal:
    # bool es subclase de int y float pierde precisión: ninguno vale como dinero.
    if isinstance(value, bool) or isinstance(value, float) or value is None:
        raise BusinessRuleViolation(f"{field} must be a decimal number or decimal string")

    if not isinstance(value, (Decimal, int, str)):
        raise BusinessRuleViolation(f"{field} must be a decimal number or decimal string")

    try:
        number = Decimal(value.strip() if isinstance(value, str) else value)
    except InvalidOperation:
        raise BusinessRuleViolation(f"{field} is not a valid decimal number") from None

    if not number.is_finite():
        raise BusinessRuleViolation(f"{field} is not a valid decimal number")

    return number


def parse_money(value: Any, field: str = "price") -> Decimal:
    """Importe >= 0 con a lo sumo 2 decimales. Nunca redondea en silencio."""
    number = _to_decimal(value, field)

    if number < 0:
        raise BusinessRuleViolation(f"{field} must not be negative")

    if number > MAX_MONEY:
        raise BusinessRuleViolation(f"{field} is too large")

    if number != number.quantize(MONEY_QUANTUM):
        raise BusinessRuleViolation(f"{field} must have at most 2 decimal places")

    return number.quantize(MONEY_QUANTUM)


def parse_quantity(value: Any, field: str) -> Decimal:
    """Cantidad > 0 con a lo sumo 3 decimales (contenido de una unidad: 0.5 L, 1 kg)."""
    number = _to_decimal(value, field)

    if number <= 0:
        raise BusinessRuleViolation(f"{field} must be greater than zero")

    if number > MAX_QUANTITY:
        raise BusinessRuleViolation(f"{field} is too large")

    if number != number.quantize(QUANTITY_QUANTUM):
        raise BusinessRuleViolation(f"{field} must have at most 3 decimal places")

    return number.quantize(QUANTITY_QUANTUM)


def parse_positive_int(value: Any, field: str, *, maximum: int = 2_000_000_000) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise BusinessRuleViolation(f"{field} must be an integer")

    if value <= 0:
        raise BusinessRuleViolation(f"{field} must be greater than zero")

    if value > maximum:
        raise BusinessRuleViolation(f"{field} must be at most {maximum}")

    return value


def parse_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise BusinessRuleViolation(f"{field} must be a boolean")

    return value


def parse_uuid(value: Any, field: str) -> UUID:
    if isinstance(value, UUID):
        return value

    if not isinstance(value, str):
        raise BusinessRuleViolation(f"{field} must be a UUID")

    try:
        return UUID(value.strip())
    except ValueError:
        raise BusinessRuleViolation(f"{field} is not a valid UUID") from None


def parse_enum(enum_type: type[E], value: Any, field: str) -> E:
    if isinstance(value, enum_type):
        return value

    try:
        return enum_type(value)
    except ValueError:
        allowed = ", ".join(member.value for member in enum_type)
        raise BusinessRuleViolation(f"{field} must be one of: {allowed}") from None


def page_bounds(limit: int | None, offset: int | None) -> tuple[int, int]:
    """Normaliza la paginación: `limit` vacío/0 -> valor por defecto."""
    limit = DEFAULT_PAGE_SIZE if not limit else limit
    offset = offset or 0

    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_PAGE_SIZE:
        raise BusinessRuleViolation(f"limit must be between 1 and {MAX_PAGE_SIZE}")

    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise BusinessRuleViolation("offset must be zero or greater")

    return limit, offset


def reject_unknown_fields(changes: dict[str, Any], allowed: frozenset[str]) -> None:
    """Valida el diccionario de cambios de una actualización parcial (PATCH)."""
    if not changes:
        raise BusinessRuleViolation("No fields to update")

    unknown = sorted(set(changes) - allowed)

    if unknown:
        raise BusinessRuleViolation(f"Unknown fields: {', '.join(unknown)}")
